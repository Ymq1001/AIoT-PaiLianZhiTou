import json
import os
from datetime import datetime


class ContextCacheService:
    def __init__(self, cache_file):
        self.cache_file = os.path.abspath(cache_file)

    def save(self, question, result, current_etf_code=None):
        context_snapshot = (result or {}).get("context_snapshot") or {}
        etf = context_snapshot.get("etf") or {}
        sanitized_snapshot = dict(context_snapshot)
        sanitized_snapshot.pop("emfr_score", None)
        sanitized_snapshot.pop("emfr_result", None)
        sanitized_snapshot.pop("risk_vector", None)
        sanitized_snapshot.pop("rdec_payload", None)
        payload = {
            "updated_at": datetime.utcnow().isoformat() + "Z",
            "question": question,
            "current_etf_code": current_etf_code or etf.get("etf_code"),
            "answer": (result or {}).get("answer"),
            "risk_level": (result or {}).get("risk_level"),
            "risk_color": (result or {}).get("risk_color"),
            "mode": (result or {}).get("mode"),
            "context_snapshot": sanitized_snapshot,
        }
        self._ensure_parent_dir()
        with open(self.cache_file, "w", encoding="utf-8") as cache_file:
            json.dump(payload, cache_file, ensure_ascii=False, indent=2)
        return payload

    def load(self):
        if not os.path.exists(self.cache_file):
            return None
        try:
            with open(self.cache_file, "r", encoding="utf-8") as cache_file:
                return json.load(cache_file)
        except (OSError, ValueError, TypeError):
            return None

    def describe_payload(self, payload):
        snapshot = (payload or {}).get("context_snapshot") or {}
        etf = snapshot.get("etf") or {}
        detail_snapshot = snapshot.get("detail_snapshot") or {}
        realtime_quote = snapshot.get("realtime_quote") or {}
        detail_sources = snapshot.get("detail_field_sources") or []
        weak_reasons = []

        if not etf.get("etf_code") and not detail_snapshot.get("etf_code"):
            weak_reasons.append("缺少ETF代码")
        if not detail_snapshot:
            weak_reasons.append("缺少详情页字段")
        if not detail_sources:
            weak_reasons.append("缺少页面同步来源")

        return {
            "cache_file": self.cache_file,
            "updated_at": (payload or {}).get("updated_at"),
            "has_detail_snapshot": bool(detail_snapshot),
            "has_realtime_quote": bool(realtime_quote),
            "has_etf_code": bool(etf.get("etf_code") or detail_snapshot.get("etf_code")),
            "weak_reasons": weak_reasons,
            "is_weak": bool(weak_reasons),
        }

    def _ensure_parent_dir(self):
        parent_dir = os.path.dirname(self.cache_file)
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)
