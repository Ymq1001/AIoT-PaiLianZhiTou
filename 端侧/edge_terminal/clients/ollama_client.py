import os

import requests


class OllamaClientError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, base_url, model, timeout=45):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def preflight_check(self, timeout=None):
        try:
            response = requests.get(
                f"{self.base_url}/api/tags",
                timeout=timeout or self.timeout,
            )
        except requests.exceptions.ConnectionError as exc:
            raise OllamaClientError(
                f"本地 Ollama 服务未连接，请确认 {self.base_url} 是否可访问，并检查 `ollama serve` 是否正常运行。"
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise OllamaClientError("本地 Ollama 预检超时，请检查树莓派负载和 Ollama 服务状态。") from exc
        except requests.exceptions.RequestException as exc:
            raise OllamaClientError(f"本地 Ollama 预检失败：{exc}") from exc

        if response.status_code == 404:
            raise OllamaClientError(
                "本地 Ollama 接口异常：11434 端口可达，但 `/api/tags` 返回 404。"
                "这通常说明树莓派上的 Ollama 安装异常，或当前端口上的服务不是完整 Ollama API。"
            )
        if response.status_code >= 400:
            raise OllamaClientError(f"本地 Ollama 预检失败：HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise OllamaClientError("本地 Ollama 预检失败：返回内容不是合法 JSON。") from exc

        models = [
            (item.get("model") or item.get("name") or "").strip()
            for item in payload.get("models", [])
            if isinstance(item, dict)
        ]
        if self.model and self.model not in models:
            raise OllamaClientError(
                f"本地 Ollama 模型未准备：{self.model}。请先执行 `ollama pull {self.model}`。"
            )
        return {
            "base_url": self.base_url,
            "model": self.model,
            "models": models,
        }

    def generate(self, prompt, model=None, timeout=None):
        resolved_model = model or self.model
        # 限制本地生成 token 数：deepseek-r1 等推理模型的思考链长度不受控，
        # Pi 5 上 2–3 token/s，不封顶时会突破客户端超时；本地兜底本就面向短答场景。
        num_predict = int(os.environ.get("EDGE_OLLAMA_NUM_PREDICT", "256"))
        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": resolved_model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"num_predict": num_predict},
                },
                timeout=timeout or self.timeout,
            )
        except requests.exceptions.ConnectionError as exc:
            raise OllamaClientError(
                f"本地 Ollama 服务未连接，请确认 {self.base_url} 是否可访问，并检查 `ollama serve` 是否正常运行。"
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise OllamaClientError("本地 Ollama 回答超时，请检查模型加载状态或适当增大超时。") from exc
        except requests.exceptions.RequestException as exc:
            raise OllamaClientError(f"本地 Ollama 请求失败：{exc}") from exc

        if response.status_code == 404:
            raise OllamaClientError(
                "本地 Ollama 接口异常：`/api/generate` 返回 404。"
                "这通常说明树莓派上的 Ollama 安装异常，或当前端口上的服务不是完整 Ollama API。"
            )
        if response.status_code >= 400:
            body = (response.text or "").strip()
            raise OllamaClientError(
                f"本地 Ollama 调用失败：HTTP {response.status_code}"
                + (f"，详情：{body[:200]}" if body else "")
            )

        payload = response.json()
        answer = (payload.get("response") or "").strip()
        if not answer:
            raise OllamaClientError("本地 Ollama 返回内容为空")
        return answer
