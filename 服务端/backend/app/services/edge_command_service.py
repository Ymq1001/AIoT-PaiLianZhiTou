"""后端 -> 树莓派 HTTP 指令队列与回执（进程内，无数据库依赖）。

后端把指令放进进程内队列（按设备分队列），树莓派每
``EDGE_COMMAND_POLL_INTERVAL`` 秒 GET ``/api/edge/commands`` 拉取，执行后
POST ``/api/edge/commands/ack`` 回执；未回执的指令超时重新下发。

队列是进程内状态，适用于 Flask 开发服务器（单进程）；多 worker 部署需按设备
粘性路由或改用 Redis。
"""
import threading
import time
import uuid
from datetime import datetime

from backend.app.services.ws_bridge import sanitize_name

# 未 ack 的指令超过该时长视为过期，避免服务重启后旧指令突然执行
COMMAND_TTL_SECONDS = 10 * 60
# 已被拉取但未 ack 的指令，超过该时长允许重新下发（至少一次语义，防回执丢失）
REDELIVER_SECONDS = 15
# 单设备 pending 队列上限，超出时丢弃最旧的
MAX_PENDING_PER_DEVICE = 20
# 已回执记录保留上限（用于 ack 幂等与排障）
MAX_ACKED_RECORDS = 200

_lock = threading.RLock()
_pending = {}
_acked = {}
_acked_order = []


def _now_iso():
    return datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')


def _public(record):
    """去掉仅内部使用的浮点时间戳，保证响应可直接 JSON 序列化。"""
    return {
        key: value for key, value in record.items()
        if key not in ('created_ts', 'delivered_ts')
    }


def reset_state():
    """清空内存队列（测试/排障用）。"""
    with _lock:
        _pending.clear()
        _acked.clear()
        _acked_order.clear()


def _prune_locked(device_id, now):
    """丢弃过期 pending 指令；返回当前队列（调用方持锁）。"""
    queue = _pending.get(device_id)
    if not queue:
        return []
    kept = [item for item in queue if now - item['created_ts'] <= COMMAND_TTL_SECONDS]
    if kept:
        _pending[device_id] = kept
    else:
        _pending.pop(device_id, None)
    return kept


def enqueue_command(device_id, command, payload=None, command_id=None):
    """指令入队；返回 command_id。同一设备队列满时丢弃最旧的 pending 指令。"""
    device_id = sanitize_name(device_id)
    if not command:
        raise ValueError('缺少 command')

    now = time.time()
    record = {
        'command_id': command_id or f'http-{int(now * 1000)}-{uuid.uuid4().hex[:6]}',
        'device_id': device_id,
        'type': 'command',
        'command': command,
        'payload': payload or {},
        'status': 'pending',
        'created_at': _now_iso(),
        'created_ts': now,
        'delivered_at': None,
        'delivered_ts': None,
        'attempts': 0,
    }

    with _lock:
        queue = _prune_locked(device_id, now)
        if len(queue) >= MAX_PENDING_PER_DEVICE:
            queue.pop(0)
        queue.append(record)
        _pending[device_id] = queue

    return record['command_id']


def poll_commands(device_id):
    """返回该设备最早的可下发指令；无指令时返回 None。

    已拉取但未 ack 的指令在 ``REDELIVER_SECONDS`` 内不会重复返回，
    超时后允许重新下发，避免树莓派 ack 丢失导致指令永久卡住。
    """
    device_id = sanitize_name(device_id)
    now = time.time()

    with _lock:
        queue = _prune_locked(device_id, now)
        for record in queue:
            if record.get('status') != 'pending':
                continue
            delivered_ts = record.get('delivered_ts')
            if delivered_ts is None or now - delivered_ts >= REDELIVER_SECONDS:
                record['delivered_at'] = _now_iso()
                record['delivered_ts'] = now
                record['attempts'] = int(record.get('attempts') or 0) + 1
                return _public(record)

    return None


def ack_command(command_id, status='acknowledged', result=None, detail=None):
    """记录执行结果并移出 pending 队列；重复 ack 幂等返回已记录结果。"""
    command_id = str(command_id or '').strip()
    if not command_id:
        return None

    with _lock:
        existing = _acked.get(command_id)
        if existing is not None:
            return dict(existing)

        found = None
        for device_id, queue in list(_pending.items()):
            for index, record in enumerate(queue):
                if record['command_id'] == command_id:
                    found = queue.pop(index)
                    if not queue:
                        _pending.pop(device_id, None)
                    break
            if found is not None:
                break

        if found is None:
            return None

        found['status'] = status or 'acknowledged'
        found['result'] = result
        found['detail'] = detail
        found['acked_at'] = _now_iso()
        public = _public(found)

        _acked[command_id] = public
        _acked_order.append(command_id)
        while len(_acked_order) > MAX_ACKED_RECORDS:
            oldest = _acked_order.pop(0)
            _acked.pop(oldest, None)

    return dict(public)


def send_device_command(device_id, command, payload=None, command_id=None):
    """统一指令入口：写入 HTTP 指令队列，由树莓派轮询取走执行。"""
    device_id = sanitize_name(device_id)
    if not command:
        raise ValueError('缺少 command')

    command_id = command_id or f'http-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}'
    enqueue_command(device_id, command, payload, command_id=command_id)

    return {
        'device_id': device_id,
        'command': command,
        'command_id': command_id,
        'queued': True,
    }
