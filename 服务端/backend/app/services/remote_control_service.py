"""远程指令/手势日志的共享落库逻辑。

HTTP 路由与 WebSocket 桥接共用这一层，保证两条通道的命令入队、ack 语义完全一致。
本模块不依赖 routes.py，避免循环导入。
"""
import json
from datetime import datetime

from backend.app import db
from backend.app.models import GestureOperationLog, RemoteControlCommand


ACTION_LABELS = {
    'prev_period': '已切换到上一个K线周期',
    'next_period': '已切换到下一个K线周期',
    'zoom_in': '已放大K线',
    'zoom_out': '已缩小K线',
    'toggle_favorite': '已切换收藏状态',
}

VALID_GESTURE_ACTIONS = set(ACTION_LABELS.keys())


def create_gesture_log(
    openid,
    action,
    page='etf_detail',
    etf_code=None,
    source='gesture',
    detail=None,
    device_id=None,
    status='success',
    action_label=None,
):
    """写一条手势/远程操作日志（只 add，不 commit，由调用方控制事务）。"""
    log_item = GestureOperationLog(
        openid=openid,
        action=action,
        page=page,
        etf_code=etf_code,
        source=source,
        detail=detail,
        device_id=device_id,
        status=status,
        action_label=action_label or ACTION_LABELS.get(action, action),
    )
    db.session.add(log_item)
    return log_item


def enqueue_remote_command(
    openid,
    command_name,
    page='etf_detail',
    etf_code=None,
    payload=None,
    source='backend',
    commit=True,
):
    """创建一条待小程序执行的远程指令。

    commit=False 时只 add，由调用方与日志/其他记录一起提交。
    """
    command = RemoteControlCommand(
        openid=openid,
        page=page,
        etf_code=etf_code,
        command=command_name,
        payload=json.dumps(payload or {}, ensure_ascii=False),
        source=source,
        status='pending',
    )
    db.session.add(command)
    if commit:
        db.session.commit()
    return command


def apply_ack(command_id, status='acknowledged', result=None, detail=None):
    """记录小程序对远程指令的 ack（HTTP 与 WebSocket 共用）。

    幂等：命令不存在时返回 None；已 ack 的命令重复 ack 只更新状态与结果，不再重复写日志。
    """
    command = db.session.get(RemoteControlCommand, command_id)
    if not command:
        return None

    already_acked = command.status and command.status != 'pending'
    command.status = status or 'acknowledged'
    command.result = result
    command.acknowledged_at = datetime.utcnow()

    if not already_acked:
        create_gesture_log(
            openid=command.openid,
            action=command.command,
            page=command.page,
            etf_code=command.etf_code,
            source='remote_control',
            detail=detail or command.result or f"远程接管已执行：{ACTION_LABELS.get(command.command, command.command)}",
            status=command.status,
            action_label=ACTION_LABELS.get(command.command, command.command),
        )

    db.session.commit()
    return command
