"""设备在线状态与心跳记录（进程内，无数据库依赖）。

OneNET 应用长连接删除后，设备状态改由 HTTP 心跳维护：树莓派
``POST /api/edge/heartbeat`` -> ``record_device_http_heartbeat``，字段形状与
原 MQTT ``status`` 属性心跳一致。``get_status()`` 供 ``GET /api/mqtt/status``
（历史命名）展示设备记录与小程序 WebSocket 连接统计。

队列/状态均为进程内内存，适用于 Flask 开发服务器（单进程）；多 worker 部署
需按设备粘性路由或改用 Redis。
"""
import json
import threading
from datetime import datetime

from backend.app.services.ws_bridge import sanitize_name
from backend.app.services.ws_bridge import status as ws_bridge_status

_lock = threading.RLock()
_devices = {}


def _iso_now():
    return datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')


def reset_state():
    """清空内存设备记录（测试/排障用）。"""
    with _lock:
        _devices.clear()


def record_heartbeat(device_name, message):
    """记录一次设备心跳；字段形状与原 MQTT status 属性一致。"""
    if not isinstance(message, dict):
        return False

    data = dict(message)
    data.setdefault('type', 'heartbeat')
    device_id = data.get('device_id') or device_name

    with _lock:
        record = dict(data)
        record['device_id'] = device_id
        record['online'] = True
        record['received_at'] = _iso_now()
        _devices[sanitize_name(device_name, 'device')] = record
    return True


def record_device_http_heartbeat(device_name, message):
    """HTTP 心跳路由调用；记录失败不得影响请求线程。"""
    try:
        return record_heartbeat(device_name, message)
    except Exception:  # pragma: no cover - 防御：心跳异常不得影响 HTTP 主链路
        return False


def get_status():
    """设备记录 + 最近心跳时间 + 小程序 WS 连接统计。"""
    with _lock:
        devices = json.loads(json.dumps(_devices, ensure_ascii=False, default=str))
        received_times = [
            record.get('received_at') for record in devices.values()
            if isinstance(record, dict) and record.get('received_at')
        ]
    return {
        'devices': devices,
        'last_heartbeat': max(received_times) if received_times else None,
        'mini_clients': ws_bridge_status(),
    }
