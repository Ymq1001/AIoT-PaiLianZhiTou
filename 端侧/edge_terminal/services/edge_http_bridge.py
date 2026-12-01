"""HTTP 云端链路：指令轮询 + 心跳上报（不依赖 OneNET）。

OneNET 新版控制台已无旧版项目/分组机制，后端应用长连接拿不到设备主题权限，
因此后端 -> 树莓派的实时指令改由本服务轮询 ``/api/edge/commands`` 获取，
执行后回执 ``/api/edge/commands/ack``；同时定期 ``POST /api/edge/heartbeat``，
让后端在 MQTT 关闭时仍能展示设备在线状态。

两个循环互相独立，任一失败只记日志，不影响语音/手势/问答等 HTTP 主业务。
"""

import logging
import threading
import time


class EdgeHttpBridgeService:
    def __init__(
        self,
        backend_client,
        config,
        device_name,
        build_heartbeat_message,
        on_command=None,
    ):
        self.backend_client = backend_client
        self.config = config
        self.device_name = device_name
        self.build_heartbeat_message = build_heartbeat_message
        self.on_command = on_command
        self._stop_event = threading.Event()
        self._threads = []
        self._last_error = None
        self._last_error_at = 0.0

    def start(self):
        """启动已启用的循环；返回是否启动了至少一个线程。"""
        if getattr(self.config, "COMMAND_POLL_ENABLED", True):
            self._threads.append(
                threading.Thread(
                    target=self._command_poll_loop,
                    name="edge-command-poll",
                    daemon=True,
                )
            )
        if getattr(self.config, "HTTP_HEARTBEAT_ENABLED", True):
            self._threads.append(
                threading.Thread(
                    target=self._heartbeat_loop,
                    name="edge-http-heartbeat",
                    daemon=True,
                )
            )
        for thread in self._threads:
            thread.start()
        return bool(self._threads)

    def stop(self):
        self._stop_event.set()
        for thread in self._threads:
            thread.join(timeout=2)

    # ------------------------------------------------------------------ 单次操作
    def send_heartbeat_once(self):
        message = self.build_heartbeat_message()
        try:
            self.backend_client.post_heartbeat(self.device_name, message)
            return True
        except Exception as exc:
            self._log_throttled(f"HTTP 心跳上报失败: {exc}")
            return False

    def poll_once(self):
        """拉取并执行一条指令（如有）；返回该指令 dict 或 None。"""
        command = self.backend_client.poll_commands(self.device_name)
        if not command:
            return None
        self.execute_command(command)
        return command

    def execute_command(self, command):
        command_id = command.get("command_id")
        status = "acknowledged"
        try:
            result = self.on_command(command) if self.on_command else "未配置指令处理"
        except Exception as exc:
            status = "failed"
            result = str(exc)
            logging.warning("HTTP 指令执行失败 %s: %s", command_id, exc)

        try:
            self.backend_client.ack_command(
                command_id, status=status, result=result
            )
        except Exception as exc:
            # ack 丢失时后端会在 REDELIVER_SECONDS 后重新下发（至少一次语义）
            self._log_throttled(f"HTTP 指令回执失败 {command_id}: {exc}")

        return status, result

    # ------------------------------------------------------------------ 循环
    def _command_poll_loop(self):
        interval = max(0.5, float(getattr(self.config, "COMMAND_POLL_INTERVAL", 2.5)))
        while not self._stop_event.is_set():
            try:
                self.poll_once()
            except Exception as exc:
                self._log_throttled(f"HTTP 指令轮询失败: {exc}")
            self._stop_event.wait(interval)

    def _heartbeat_loop(self):
        interval = max(5.0, float(getattr(self.config, "HTTP_HEARTBEAT_INTERVAL", 20)))
        while not self._stop_event.is_set():
            self.send_heartbeat_once()
            self._stop_event.wait(interval)

    def _log_throttled(self, message):
        """后端短暂不可用时避免每 2.5 秒刷一条 warning。"""
        now = time.time()
        if message == self._last_error and now - self._last_error_at < 60:
            return
        self._last_error = message
        self._last_error_at = now
        logging.warning(message)
