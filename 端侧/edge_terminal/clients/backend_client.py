import requests


class BackendClient:
    def __init__(self, base_url, edge_query_path, timeout=15):
        self.base_url = base_url.rstrip("/")
        self.edge_query_path = edge_query_path
        self.timeout = timeout

    def post_edge_query(self, query, session_id=None, openid=None, current_etf_code=None, mode="auto"):
        response = requests.post(
            f"{self.base_url}{self.edge_query_path}",
            json={
                "query": query,
                "source": "raspberry_pi",
                "session_id": session_id,
                "openid": openid,
                "current_etf_code": current_etf_code,
                "mode": mode,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("code") != 200:
            raise RuntimeError(payload.get("message", "edge query failed"))
        return payload.get("data", {})

    def post_answer_audio(self, answer, voice_keyword=None, voice_name=None, voice_id=None):
        response = requests.post(
            f"{self.base_url}/edge/answer-audio",
            json={
                "answer": answer,
                "voice_keyword": voice_keyword,
                "voice_name": voice_name,
                "voice_id": voice_id,
            },
            timeout=max(self.timeout, 60),
        )
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "")
        if "audio/" not in content_type:
            raise RuntimeError(f"unexpected audio content type: {content_type or 'unknown'}")
        return response.content

    def poll_commands(self, device_id, timeout=5):
        """拉取后端 HTTP 指令队列中该设备最早的指令；无指令时返回 None。"""
        response = requests.get(
            f"{self.base_url}/edge/commands",
            params={"device_id": device_id},
            timeout=timeout,
        )
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 200:
            raise RuntimeError(body.get("message", "poll commands failed"))
        return body.get("data")

    def ack_command(self, command_id, status="acknowledged", result=None, detail=None):
        """回执 HTTP 指令执行结果。"""
        response = requests.post(
            f"{self.base_url}/edge/commands/ack",
            json={
                "command_id": command_id,
                "status": status,
                "result": result,
                "detail": detail,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 200:
            raise RuntimeError(body.get("message", "ack command failed"))
        return body.get("data", {})

    def post_heartbeat(self, device_id, payload, timeout=5):
        """上报设备心跳；payload 与 MQTT 心跳消息同构。"""
        response = requests.post(
            f"{self.base_url}/edge/heartbeat",
            json={"device_id": device_id, "payload": payload},
            timeout=timeout,
        )
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 200:
            raise RuntimeError(body.get("message", "heartbeat failed"))
        return body.get("data", {})

    def post_gesture_action(
        self,
        action,
        openid="local_user",
        etf_code=None,
        page="etf_detail",
        source="raspberry_pi",
        detail=None,
        device_id="raspberry_pi",
        enqueue_control=True,
        payload=None,
    ):
        response = requests.post(
            f"{self.base_url}/gesture/action",
            json={
                "openid": openid,
                "action": action,
                "etf_code": etf_code,
                "page": page,
                "source": source,
                "detail": detail,
                "device_id": device_id,
                "enqueue_control": enqueue_control,
                "payload": payload or {},
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("code") != 200:
            raise RuntimeError(payload.get("message", "gesture action failed"))
        return payload.get("data", {})
