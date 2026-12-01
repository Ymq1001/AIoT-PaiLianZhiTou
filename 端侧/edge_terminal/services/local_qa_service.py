class LocalQAService:
    def __init__(self, ollama_client):
        self.ollama_client = ollama_client

    def answer(self, question, cached_payload):
        if not cached_payload:
            return "当前离线且未找到本地缓存，请先联网成功问答一次。"

        direct_answer = self._try_answer_from_cache(question, cached_payload)
        if direct_answer:
            return direct_answer

        prompt = self._build_prompt(question, cached_payload)
        answer = self.ollama_client.generate(prompt)
        return self._normalize_answer(answer)

    def _build_prompt(self, question, cached_payload):
        context_snapshot = cached_payload.get("context_snapshot") or {}
        etf = context_snapshot.get("etf") or {}
        detail_snapshot = context_snapshot.get("detail_snapshot") or {}
        realtime_quote = context_snapshot.get("realtime_quote") or {}
        etf_name = etf.get("etf_name") or "当前ETF"
        etf_code = etf.get("etf_code") or cached_payload.get("current_etf_code") or "未指定"
        updated_at = cached_payload.get("updated_at") or "未知时间"

        if cached_payload.get("cache_status") == "missing":
            return (
                "你是树莓派上的ETF本地保底问答助手。当前系统离线，且没有找到任何本地缓存。"
                "用户此时只需要明确提示，不能编造实时数据、评分或详情字段。\n\n"
                f"用户问题：{question}\n"
                "请直接回答：当前离线且未找到本地缓存，请先联网成功问答一次。"
            )

        detail_lines = self._format_key_values(
            detail_snapshot,
            [
                ("etf_code", "ETF代码"),
                ("etf_name", "ETF名称"),
                ("tracking_index", "跟踪指数"),
                ("management_fee", "管理费"),
                ("custodian_fee", "托管费"),
                ("market_cap", "基金规模"),
                ("fund_company", "基金公司"),
                ("composite_score", "综合评分"),
            ],
            score_keys={"composite_score"},
        )
        quote_lines = self._format_key_values(
            realtime_quote,
            [
                ("current_price", "现价"),
                ("change", "涨跌额"),
                ("change_rate", "涨跌幅"),
                ("open", "开盘"),
                ("high", "最高"),
                ("low", "最低"),
                ("previous_close", "昨收"),
                ("volume", "成交量"),
                ("amount", "成交额"),
                ("quote_time", "更新时间"),
            ],
        )
        factor_lines = self._format_key_values(
            detail_snapshot.get("factors") or {},
            [
                ("momentum_factor", "动量因子"),
                ("volatility_factor", "波动因子"),
                ("liquidity_factor", "流动性因子"),
                ("tracking_error_factor", "跟踪误差因子"),
            ],
            percent_keys={"momentum_factor", "volatility_factor", "liquidity_factor", "tracking_error_factor"},
        )

        return (
            "你是部署在树莓派上的ETF本地保底问答助手。"
            "当前网络可能不可用，所以你必须优先基于已缓存的当前ETF上下文回答。"
            "请围绕当前页面选中的ETF做定向解释，不要泛泛讲基金常识。"
            "如果缓存里没有实时行情，就明确说明当前为离线保底回答，实时数据可能不是最新。"
            "你只能使用已缓存的页面详情字段、实时行情字段和页面展示的因子分析字段回答。"
            "如果页面没有某个字段，你必须明确说没有，绝对不能补充后端模型风险分、EMFR分或RDEC驱动因子。"
            "不要编造不存在的数据，不要给出买卖建议、目标价和收益承诺。"
            "回答控制在180字以内，适合直接播报。\n\n"
            f"当前ETF：{etf_name}（{etf_code}）\n"
            f"最近一次联网缓存时间：{updated_at}\n"
            f"详情页缓存：\n{detail_lines}\n\n"
            f"实时行情缓存：\n{quote_lines}\n\n"
            f"页面因子缓存：\n{factor_lines}\n\n"
            f"用户问题：{question}\n"
            "请直接给出中文回答。"
        )

    def _try_answer_from_cache(self, question, cached_payload):
        normalized_question = self._normalize_question(question)
        context_snapshot = cached_payload.get("context_snapshot") or {}
        etf = context_snapshot.get("etf") or {}
        detail_snapshot = context_snapshot.get("detail_snapshot") or {}
        realtime_quote = context_snapshot.get("realtime_quote") or {}
        factors = detail_snapshot.get("factors") or {}
        etf_name = detail_snapshot.get("etf_name") or etf.get("etf_name") or "当前ETF"
        etf_code = detail_snapshot.get("etf_code") or etf.get("etf_code")

        if not detail_snapshot and not realtime_quote:
            return (
                "当前本地缓存未绑定有效ETF详情页上下文。"
                "请先在小程序打开ETF详情页，确认 EDGE_OPENID 与小程序 openid 一致，再联网成功问答一次。"
            )

        if any(keyword in normalized_question for keyword in ("风险分", "emfr", "统一风险")):
            return "当前页面未展示风险分或EMFR分，本地保底回答不会补充页面外模型分。"
        if "资金流因子" in normalized_question:
            return "当前页面未展示资金流因子，本地保底回答不会补充页面外因子。"

        detail_prefix = self._build_subject(etf_name, etf_code)
        realtime_prefix = "根据最近一次页面缓存"

        direct_rules = [
            (("名字", "名称"), lambda: self._answer_detail_field(detail_prefix, detail_snapshot, "etf_name", "ETF名称")),
            (("代码",), lambda: self._answer_detail_field(detail_prefix, detail_snapshot, "etf_code", "ETF代码")),
            (("跟踪指数", "指数"), lambda: self._answer_detail_field(detail_prefix, detail_snapshot, "tracking_index", "跟踪指数")),
            (("管理费",), lambda: self._answer_detail_field(detail_prefix, detail_snapshot, "management_fee", "管理费", unit="%")),
            (("托管费",), lambda: self._answer_detail_field(detail_prefix, detail_snapshot, "custodian_fee", "托管费", unit="%")),
            (("基金规模", "规模"), lambda: self._answer_detail_field(detail_prefix, detail_snapshot, "market_cap", "基金规模", unit="亿元")),
            (("综合评分", "评分"), lambda: self._answer_detail_field(detail_prefix, detail_snapshot, "composite_score", "综合评分", unit="分")),
            (("现价", "当前价", "价格"), lambda: self._answer_quote_field(realtime_prefix, realtime_quote, "current_price", "现价", unit="元")),
            (("涨跌幅", "涨幅"), lambda: self._answer_quote_field(realtime_prefix, realtime_quote, "change_rate", "涨跌幅", unit="%")),
            (("涨跌额",), lambda: self._answer_quote_field(realtime_prefix, realtime_quote, "change", "涨跌额", unit="元")),
            (("开盘",), lambda: self._answer_quote_field(realtime_prefix, realtime_quote, "open", "今日开盘价", unit="元")),
            (("最高",), lambda: self._answer_quote_field(realtime_prefix, realtime_quote, "high", "今日最高价", unit="元")),
            (("最低",), lambda: self._answer_quote_field(realtime_prefix, realtime_quote, "low", "今日最低价", unit="元")),
            (("成交量",), lambda: self._answer_quote_field(realtime_prefix, realtime_quote, "volume", "成交量")),
            (("成交额",), lambda: self._answer_quote_field(realtime_prefix, realtime_quote, "amount", "成交额", unit="亿")),
            (("动量因子",), lambda: self._answer_factor_field(factors, "momentum_factor", "动量因子")),
            (("波动因子",), lambda: self._answer_factor_field(factors, "volatility_factor", "波动因子")),
            (("流动性因子",), lambda: self._answer_factor_field(factors, "liquidity_factor", "流动性因子")),
            (("跟踪误差因子", "跟踪误差"), lambda: self._answer_factor_field(factors, "tracking_error_factor", "跟踪误差因子")),
        ]

        for keywords, responder in direct_rules:
            if any(keyword in normalized_question for keyword in keywords):
                return responder()
        return None

    def _answer_detail_field(self, subject, detail_snapshot, field, label, unit=None):
        value = detail_snapshot.get(field)
        if value is None or value == "":
            return f"当前页面未展示{label}，请先确认小程序详情页已同步。"
        formatted = self._format_value(value, unit=unit)
        return f"{subject}的{label}为{formatted}。"

    def _answer_quote_field(self, prefix, realtime_quote, field, label, unit=None):
        value = realtime_quote.get(field)
        if value is None or value == "":
            return f"当前离线保底缓存未包含{label}，请先联网更新当前ETF页面后再试。"
        formatted = self._format_value(value, unit=unit)
        return f"{prefix}，{label}为{formatted}。"

    def _answer_factor_field(self, factors, field, label):
        value = factors.get(field)
        if value is None or value == "":
            return f"当前页面未展示{label}，请先确认详情页因子分析区域已同步。"
        formatted = self._format_value(value, unit="%")
        return f"当前页面显示，{label}为{formatted}。"

    @staticmethod
    def _format_key_values(payload, field_mappings, score_keys=None, percent_keys=None):
        if not payload:
            return "暂无缓存"
        score_keys = score_keys or set()
        percent_keys = percent_keys or set()
        lines = []
        for key, label in field_mappings:
            value = payload.get(key)
            if value is None or value == "":
                continue
            suffix = ""
            if key in score_keys:
                suffix = "分"
            elif key in percent_keys:
                suffix = "%"
            lines.append(f"- {label}：{value}{suffix}")
        return "\n".join(lines) if lines else "暂无缓存"

    @staticmethod
    def _normalize_answer(answer):
        content = (answer or "").strip()
        # deepseek-r1 等推理模型会把思考链以 <think>...</think> 形式混入回答，
        # 仅展示剥离后的最终回答，避免 GUI/语音播报出现思考过程。
        if "</think>" in content:
            content = content.split("</think>", 1)[1].strip()
        content = content.replace("<think>", "").strip()
        if not content:
            raise RuntimeError("本地模型未返回有效回答")
        return content

    @staticmethod
    def _normalize_question(question):
        return "".join((question or "").strip().lower().split())

    @staticmethod
    def _build_subject(etf_name, etf_code):
        if etf_name and etf_code:
            return f"{etf_name}（{etf_code}）"
        if etf_name:
            return etf_name
        if etf_code:
            return f"当前ETF（{etf_code}）"
        return "当前ETF"

    @staticmethod
    def _format_value(value, unit=None):
        text = str(value).strip()
        if not text:
            return text
        if unit and not text.endswith(unit):
            return f"{text}{unit}"
        return text
