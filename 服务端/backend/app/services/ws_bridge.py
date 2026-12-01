"""小程序 WebSocket 桥接（进程内实时通道）。

小程序连接后端本模块提供的 ``/ws/mqtt`` 端点（历史命名），消息在 Flask 进程
内处理，不经过任何 MQTT broker，也不依赖 OneNET 凭证：

- 小程序 -> 后端：``ack`` 落库（与 HTTP ack 同一套 ``apply_ack`` 语义）；
  ``device_command`` 经 ``edge_command_service`` 写入 HTTP 指令队列，由树莓派
  轮询 ``/api/edge/commands`` 取走执行。
- 后端 -> 小程序：指令入队后按 openid 广播 ``{type: 'command', command: ...}``。

HTTP 3 秒轮询仍是兜底，本模块任何异常都不影响 HTTP 主链路。

线程模型：simple-websocket 的 ``send()`` 无内部锁，多个线程同时 send 会交织
帧。因此每条连接都有一条独立的写线程 + 出站队列，HTTP 请求线程只向队列投递，
绝不直接调用 ``ws.send``。
"""
import json
import logging
import queue
import re
import threading
from datetime import datetime

from flask import request

try:  # 未安装 flask-sock 时后端仍可启动，小程序自动回退 HTTP 轮询
    from flask_sock import Sock
except ImportError:  # pragma: no cover - 依赖缺失时的降级分支
    Sock = None

from backend.app import db
from backend.app.services.remote_control_service import apply_ack

logger = logging.getLogger(__name__)

PROTOCOL_VERSION = 1
MAX_CONNECTIONS_PER_OPENID = 16
OUT_QUEUE_MAXSIZE = 64

_SAFE_NAME_RE = re.compile(r'[^A-Za-z0-9_\-]')

sock = Sock() if Sock is not None else None

_app = None
_connections = {}
_lock = threading.RLock()
_conn_seq = 0


def sanitize_name(value, fallback='device'):
    """清洗 openid/设备名：只保留字母数字下划线短横线。"""
    cleaned = _SAFE_NAME_RE.sub('_', str(value or '').strip())
    cleaned = cleaned.strip('_')
    return cleaned[:64] or fallback


def _iso_now():
    return datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')


def _log_info(message):
    if _app is not None:
        _app.logger.info(message)
    else:  # pragma: no cover
        logger.info(message)


def _log_warning(message):
    if _app is not None:
        _app.logger.warning(message)
    else:  # pragma: no cover
        logger.warning(message)


# ---------------------------------------------------------------------- 连接管理
class _Connection:
    """一条小程序 WebSocket 连接：出站队列 + 单写线程。"""

    def __init__(self, conn_id, ws, openid):
        self.conn_id = conn_id
        self.ws = ws
        self.openid = openid
        self.out_queue = queue.Queue(maxsize=OUT_QUEUE_MAXSIZE)
        self.closed = False
        self.writer = threading.Thread(
            target=self._write_loop, name=f'ws-writer-{conn_id}', daemon=True
        )

    def start(self):
        self.writer.start()

    def enqueue(self, text):
        if self.closed:
            return False
        try:
            self.out_queue.put_nowait(text)
            return True
        except queue.Full:
            return False

    def close(self):
        self.closed = True
        try:
            self.out_queue.put_nowait(None)
        except queue.Full:
            pass

    def _write_loop(self):
        while True:
            try:
                item = self.out_queue.get(timeout=1)
            except queue.Empty:
                if self.closed:
                    return
                continue
            if item is None:
                return
            try:
                self.ws.send(item)
            except Exception:
                return


def _register(ws, openid):
    global _conn_seq
    with _lock:
        entries = _connections.setdefault(openid, [])
        if len(entries) >= MAX_CONNECTIONS_PER_OPENID:
            return None
        _conn_seq += 1
        conn = _Connection(_conn_seq, ws, openid)
        entries.append(conn)
    return conn


def _unregister(conn):
    with _lock:
        entries = _connections.get(conn.openid)
        if entries and conn in entries:
            entries.remove(conn)
        if entries is not None and not entries:
            _connections.pop(conn.openid, None)


def _connections_for(openid):
    with _lock:
        return list(_connections.get(openid, ()))


# ---------------------------------------------------------------------- 小程序 -> 后端
def process_mini_message(payload):
    """处理小程序上行消息；可从任意线程调用（内部自带 app context）。"""
    app = _app
    if app is None or not isinstance(payload, dict):
        return
    with app.app_context():
        try:
            _dispatch_mini_message(payload)
        except Exception as exc:  # pragma: no cover - 兜底，不影响连接线程
            try:
                db.session.rollback()
            except Exception:
                pass
            app.logger.exception('WebSocket 消息处理失败：%s', exc)


def _dispatch_mini_message(payload):
    msg_type = payload.get('type')

    if msg_type == 'ack':
        command_id = payload.get('command_id')
        if command_id is None:
            _log_warning('收到缺少 command_id 的 WebSocket ack，已忽略')
            return
        command = apply_ack(
            command_id,
            status=payload.get('status') or 'acknowledged',
            result=payload.get('result'),
            detail=payload.get('detail'),
        )
        if command is None:
            _log_warning(f'WebSocket ack 对应的指令不存在：{command_id}')
        else:
            _log_info(f'WebSocket ack 已落库：command #{command_id} -> {command.status}')
        return

    if msg_type == 'device_command':
        # 惰性导入：edge_command_service 顶层导入本模块的 sanitize_name，避免循环依赖
        from backend.app.services.edge_command_service import send_device_command

        device_id = sanitize_name(
            payload.get('device_id') or _app.config.get('EDGE_DEFAULT_DEVICE_ID') or 'raspberry_pi'
        )
        command_name = payload.get('command')
        if not command_name:
            _log_warning('收到缺少 command 的 device_command，已忽略')
            return
        result = send_device_command(
            device_id,
            command_name,
            payload.get('payload') or {},
            command_id=payload.get('command_id')
            or f'ws-{int(datetime.utcnow().timestamp() * 1000)}',
        )
        _log_info(
            f'小程序指令入队到设备 {device_id}：{command_name}'
            f'（queued={result["queued"]}）'
        )
        return

    if msg_type == 'hello':
        _log_info(f'小程序 WebSocket 上线：{payload.get("openid") or "unknown"}')


# ---------------------------------------------------------------------- 后端 -> 小程序
def broadcast_command(command_dict):
    """把 RemoteControlCommand.to_dict() 实时推送到该 openid 的全部连接。

    返回 True 表示至少一条连接已入队；False 表示无连接（HTTP 轮询兜底）。
    """
    app = _app
    if not command_dict or app is None:
        return False
    openid = sanitize_name(
        command_dict.get('openid') or app.config.get('WS_DEFAULT_OPENID') or 'local_user', 'user'
    )
    message = json.dumps({
        'v': PROTOCOL_VERSION,
        'ts': _iso_now(),
        'type': 'command',
        'command': command_dict,
    }, ensure_ascii=False)

    delivered = False
    for conn in _connections_for(openid):
        if conn.enqueue(message):
            delivered = True
    return delivered


def notify_command_created(command_dict):
    """指令入队后调用；推送失败只返回 False，由 HTTP 轮询兜底。"""
    try:
        return broadcast_command(command_dict)
    except Exception:  # pragma: no cover - 不得影响请求线程
        return False


def status():
    """供 /api/mqtt/status 展示：启用状态与各 openid 连接数。"""
    with _lock:
        per_openid = {openid: len(entries) for openid, entries in _connections.items() if entries}
    enabled = bool(_app is not None and sock is not None and _app.config.get('WS_BRIDGE_ENABLED'))
    return {
        'enabled': enabled,
        'connections': per_openid,
        'total': sum(per_openid.values()),
    }


def is_available():
    """flask-sock 是否已安装（决定小程序能否拿到 ws_url）。"""
    return sock is not None


def _reset_for_tests():
    """仅测试隔离用：清空连接注册表（不主动关闭底层 socket）。"""
    with _lock:
        _connections.clear()


# ---------------------------------------------------------------------- Flask 注册
def init_app(app):
    """注册 WebSocket 路由；可安全地随 create_app() 多次调用。

    路由挂在 Flask app 根（不在 /api 蓝图下），与 /api 的 url_prefix 无关。
    """
    global _app
    _app = app
    if sock is None:
        app.logger.warning('未安装 flask-sock，WebSocket 桥接不可用，小程序将走 HTTP 轮询。')
        return
    sock.init_app(app)
    path = app.config.get('WS_BRIDGE_PATH') or '/ws/mqtt'
    sock.route(path)(_ws_handler)


def _ws_handler(ws):
    app = _app
    if app is None or not app.config.get('WS_BRIDGE_ENABLED'):
        try:
            ws.close()
        except Exception:
            pass
        return

    openid = sanitize_name(
        request.args.get('openid') or app.config.get('WS_DEFAULT_OPENID') or 'local_user',
        'user',
    )
    conn = _register(ws, openid)
    if conn is None:
        _log_warning(f'openid {openid} 的 WebSocket 连接数超限，拒绝新连接')
        try:
            ws.close()
        except Exception:
            pass
        return

    conn.start()
    # 欢迎帧同时作为「注册完成」信号（握手 101 早于注册，集成测试依赖此帧）
    conn.enqueue(json.dumps({
        'v': PROTOCOL_VERSION,
        'ts': _iso_now(),
        'type': 'connected',
        'openid': openid,
    }, ensure_ascii=False))

    try:
        while True:
            data = ws.receive(timeout=30)  # 超时返回 None，连接关闭时抛 ConnectionClosed
            if data is None:
                continue
            if isinstance(data, (bytes, bytearray)):
                text = data.decode('utf-8', errors='replace')
            else:
                text = str(data)
            try:
                payload = json.loads(text)
            except ValueError:
                continue
            if isinstance(payload, dict):
                process_mini_message(payload)
    except Exception:
        # ConnectionClosed 等：统一走 finally 清理
        pass
    finally:
        _unregister(conn)
        conn.close()
