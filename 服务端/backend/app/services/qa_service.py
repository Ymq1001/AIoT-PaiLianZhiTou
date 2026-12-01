import requests
from flask import current_app

from backend.app.services.compliance_filter import apply_compliance


FALLBACK_PREFIX = "当前已切换为本地兜底回答。"
STRICT_PAGE_SCOPE = "page_strict"
STRICT_PAGE_FACTOR_LABELS = [
    ("动量因子", "momentum_factor"),
    ("波动因子", "volatility_factor"),
    ("流动性因子", "liquidity_factor"),
    ("跟踪误差因子", "tracking_error_factor"),
]


def _has_keyword(question, keywords):
    question = question or ""
    return any(keyword in question for keyword in keywords)


def _build_education_block(context):
    articles = context.get("education_articles") or []
    summary = context.get("education_summary", "").strip()

    if summary:
        return summary

    if not articles:
        return "暂无匹配的小程序投教内容"

    lines = []
    for item in articles:
        key_points = "；".join(item.get("key_points") or [])
        lines.append(f"{item.get('title')}：{item.get('content', '')} 关键点：{key_points}")
    return "\n".join(lines)


def _build_detail_snapshot_block(context):
    snapshot = context.get("detail_snapshot") or {}
    if not snapshot:
        return "暂无小程序详情页同步字段"

    field_mapping = [
        ("ETF代码", "etf_code"),
        ("ETF名称", "etf_name"),
        ("指数类型", "index_type"),
        ("管理费", "management_fee"),
        ("托管费", "custodian_fee"),
        ("基金规模", "market_cap"),
        ("跟踪指数", "tracking_index"),
        ("基金公司", "fund_company"),
        ("成立日期", "establishment_date"),
        ("PE", "pe_ttm"),
        ("PB", "pb"),
        ("综合评分", "composite_score"),
    ]
    lines = []
    for label, key in field_mapping:
        value = snapshot.get(key)
        if value is not None and value != "":
            if key == "composite_score":
                lines.append(f"{label}：{value}分")
                continue
            lines.append(f"{label}：{value}")
    return "\n".join(lines) if lines else "暂无小程序详情页同步字段"


def _build_field_source_block(context):
    items = context.get("detail_field_sources") or []
    if not items:
        return "暂无字段来源分级"

    lines = []
    for item in items:
        label = item.get("label")
        source_type = item.get("source_type")
        if label and source_type:
            lines.append(f"{label}：{source_type}")
    return "\n".join(lines) if lines else "暂无字段来源分级"


def _build_realtime_quote_block(context):
    quote = context.get("realtime_quote") or {}
    if not quote:
        quote_error = context.get("quote_error")
        if quote_error:
            return f"实时行情暂不可用：{quote_error}"
        return "暂无实时行情"

    field_mapping = [
        ("现价", "current_price"),
        ("涨跌额", "change"),
        ("涨跌幅", "change_rate"),
        ("开盘", "open"),
        ("最高", "high"),
        ("最低", "low"),
        ("昨收", "previous_close"),
        ("成交量", "volume"),
        ("成交额", "amount"),
        ("更新时间", "quote_time"),
    ]
    lines = []
    for label, key in field_mapping:
        value = quote.get(key)
        if value is not None and value != "":
            lines.append(f"{label}：{value}")
    return "\n".join(lines) if lines else "暂无实时行情"


def _is_page_strict(context):
    return (context or {}).get("answer_scope") == STRICT_PAGE_SCOPE


def _build_factor_block(context):
    snapshot = context.get("detail_snapshot") or {}
    factors = snapshot.get("factors") or {}
    if not isinstance(factors, dict) or not factors:
        return "当前页面未展示因子分析"

    lines = []
    for label, key in STRICT_PAGE_FACTOR_LABELS:
        value = factors.get(key)
        if value is None or value == "":
            continue
        lines.append(f"{label}：{value}%")
    return "\n".join(lines) if lines else "当前页面未展示因子分析"


def _build_page_strict_prompt(context):
    etf = context.get("etf") or {}
    education_block = _build_education_block(context)
    detail_snapshot_block = _build_detail_snapshot_block(context)
    field_source_block = _build_field_source_block(context)
    realtime_quote_block = _build_realtime_quote_block(context)
    factor_block = _build_factor_block(context)

    return (
        "你是一位严格按照当前小程序页面数据回答的ETF助手。"
        "你只能使用当前详情页同步字段、当前实时行情，以及页面展示的因子分析字段回答。"
        "如果页面没有某个字段，或者实时行情当前不可用，你必须明确说明没有，绝对不能编造。"
        "禁止输出EMFR风险分、EMFR风险等级、RDEC证据链、数据库模型因子，除非页面本身明确展示了这些字段。"
        "如果用户问综合评分，必须回答详情页同步的页面综合评分。"
        "如果用户问动量因子、波动因子、流动性因子、跟踪误差因子，只有页面展示了这些因子时才能回答。"
        "不要输出页面里没有的风险分、资金流因子或模型驱动解释。"
        "回答控制在220字以内，使用简洁中文，适合直接显示在小程序或树莓派界面。\n\n"
        f"当前ETF：{etf.get('etf_name', '未指定')}（{etf.get('etf_code', '未指定')}）\n"
        f"实时行情字段：\n{realtime_quote_block}\n\n"
        f"小程序详情页同步字段：\n{detail_snapshot_block}\n\n"
        f"页面因子分析字段：\n{factor_block}\n\n"
        f"详情页字段分级：\n{field_source_block}\n\n"
        f"小程序投教内容：\n{education_block}"
    )


def _build_system_prompt(context):
    if _is_page_strict(context):
        return _build_page_strict_prompt(context)

    etf = context.get("etf") or {}
    risk_level = context.get("risk_level", "中风险")
    rdec_payload = context.get("rdec_payload") or {}
    education_block = _build_education_block(context)
    detail_snapshot_block = _build_detail_snapshot_block(context)
    field_source_block = _build_field_source_block(context)
    realtime_quote_block = _build_realtime_quote_block(context)
    rdec_block = "暂无RDEC证据链"

    return (
        "你是一位专业的ETF投教与风险解释助手。"
        "请优先回答当前页面ETF的基础知识、风险解释、投资者教育相关问题。"
        "回答时优先围绕当前页面选中的ETF做定向解读，不要泛泛而谈其他基金。"
        "回答时优先参考当前小程序详情页同步字段和实时行情，其次再参考当前小程序教育模块提供的内容，最后结合ETF结构化证据。"
        "请严格采用RDEC证据链式表达：先给风险结论，再说明驱动因子，再引用证据，最后补一句合规提示。"
        "如果问题询问价格、涨跌、成交量、成交额、开高低等，请优先使用实时行情字段。"
        "如果问题询问费率、规模、基金公司、跟踪指数、评分等，请优先使用详情页同步字段。"
        "如果问题询问综合评分、页面评分或详情页评分，必须优先回答详情页同步的页面展示综合评分。"
        "数据库中的0到1因子分只能称为因子综合分或模型因子分，禁止把它直接说成综合评分。"
        "如果实时行情不可用，要明确说明实时数据暂不可得，不要编造数字。"
        "详情页同步字段中可能包含静态或演示数据，回答时不要把这类字段表述为实时行情。"
        "不要给出直接买卖建议、涨跌预测或目标价。"
        "回答控制在300字以内，使用简洁中文，适合直接显示在小程序或树莓派界面。\n\n"
        f"当前ETF：{etf.get('etf_name', '未指定')}（{etf.get('etf_code', '未指定')}）\n"
        f"当前风险等级：{risk_level}\n"
        f"实时行情字段：\n{realtime_quote_block}\n\n"
        f"小程序详情页同步字段：\n{detail_snapshot_block}\n\n"
        f"详情页字段分级：\n{field_source_block}\n\n"
        f"RDEC证据链：\n{rdec_block}\n\n"
        f"小程序投教内容：\n{education_block}"
    )


def _build_education_fallback(item):
    key_points = item.get("key_points") or []
    key_point_text = "；".join(key_points[:2])
    answer = item.get("content", "")
    if key_point_text:
        answer = f"{answer} 你可以重点理解：{key_point_text}。"
    return answer


def _fallback_answer(question, context):
    etf = context.get("etf") or {}
    etf_name = etf.get("etf_name", "该ETF")
    risk_level = context.get("risk_level", "中风险")
    rdec_payload = context.get("rdec_payload") or {}
    education_articles = context.get("education_articles") or []
    top_article = education_articles[0] if education_articles else None
    detail_answer = _build_detail_field_answer(question, context)
    if detail_answer:
        return f"{FALLBACK_PREFIX}\n\n{detail_answer}"

    if _is_page_strict(context):
        if top_article and _has_keyword(question, ["什么是", "区别", "定投", "误区", "基础知识", "投教"]):
            return f"{FALLBACK_PREFIX}\n\n{_build_education_fallback(top_article)}"
        return (
            f"{FALLBACK_PREFIX}\n\n"
            f"{etf_name}当前语音问答只按页面同步字段和实时行情回答。"
            "如果你愿意，可以继续问现价、涨跌幅、管理费、基金规模、跟踪指数、综合评分或页面展示的因子分析。"
        )

    if top_article and _has_keyword(question, ["什么是", "区别", "定投", "误区", "基础知识", "投教"]):
        answer = _build_education_fallback(top_article)
    elif top_article and _has_keyword(question, ["风险", "收益", "波动", "回撤", "跟踪误差", "流动性"]):
        answer = (
            f"{rdec_payload.get('risk_conclusion') or f'{etf_name}当前可参考的风险等级为{risk_level}。'}"
            f"{_build_education_fallback(top_article)}"
        )
    elif _has_keyword(question, ["风险高吗", "风险等级", "适合什么风险", "波动大吗", "适合哪类投资者"]):
        answer = (
            f"{rdec_payload.get('risk_conclusion') or f'{etf_name}当前可参考的风险等级为{risk_level}。'}"
            f"{rdec_payload.get('comparison') or '你可以重点结合波动性、流动性、跟踪误差和详情页同步指标来理解它的风险特征。'}"
        )
    elif "ETF" in question or "什么是" in question:
        answer = (
            "ETF是交易型开放式指数基金，可以像股票一样在交易所买卖，"
            "同时具备分散投资、费率较低和透明度较高等特点。"
        )
    elif "风险" in question:
        answer = (
            f"{rdec_payload.get('risk_conclusion') or f'{etf_name}当前可参考的风险等级为{risk_level}。'}"
            "理解ETF风险时可重点结合RDEC证据链中的驱动因子和关键证据做学习性分析。"
        )
    elif "定投" in question:
        answer = (
            "ETF定投适合长期、纪律性投入。它通过固定时间、固定金额买入，"
            "帮助平滑择时风险，更适合作为投教和资产配置的学习场景。"
        )
    else:
        answer = (
            f"{etf_name}可从指数类型、费率、规模、流动性和风险等级等维度理解。"
            "如果你愿意，我可以进一步结合当前ETF指标做风险解释。"
        )

    return f"{FALLBACK_PREFIX}\n\n{answer}"


def _build_detail_field_answer(question, context):
    etf = context.get("etf") or {}
    snapshot = context.get("detail_snapshot") or {}
    quote = context.get("realtime_quote") or {}
    quote_error = context.get("quote_error")
    etf_name = etf.get("etf_name", "当前ETF")
    factors = snapshot.get("factors") or {}

    if _has_keyword(question, ["风险分", "EMFR", "统一风险分", "模型风险分"]):
        return (
            f"{etf_name}当前页面没有展示实时风险分。"
            "这轮语音问答只按页面同步字段和实时行情回答，因此不输出后端模型风险分。"
        )

    if _has_keyword(question, ["资金流因子", "综合因子分", "因子综合分", "模型因子分"]):
        return f"{etf_name}当前页面没有展示这个字段，因此语音问答不输出后端模型因子值。"

    factor_mapping = [
        (["动量因子"], "动量因子", factors.get("momentum_factor")),
        (["波动因子"], "波动因子", factors.get("volatility_factor")),
        (["流动性因子"], "流动性因子", factors.get("liquidity_factor")),
        (["跟踪误差因子"], "跟踪误差因子", factors.get("tracking_error_factor")),
    ]
    matched_factor_answers = []
    for keywords, label, value in factor_mapping:
        if _has_keyword(question, keywords):
            if value is None or value == "":
                matched_factor_answers.append(f"{label}当前页面没有展示")
                continue
            matched_factor_answers.append(f"{label}为{_format_metric(value, '%')}")
    if matched_factor_answers:
        return f"{etf_name}当前页面展示的" + "，".join(matched_factor_answers) + "。"

    if _has_keyword(question, ["评分", "综合评分", "页面评分", "详情页评分"]):
        score_value = etf.get("composite_score")
        if score_value is None or score_value == "":
            return f"{etf_name}的综合评分当前没有可用详情页数据。"
        score_text = _format_metric(score_value)
        if _has_keyword(question, ["逻辑", "怎么算", "怎么来的", "是否实时", "是不是实时"]):
            return (
                f"{etf_name}当前详情页展示的综合评分为{score_text}分。"
                "这个分数属于页面展示分，不是实时行情，也不是后端因子综合分。"
            )
        return f"{etf_name}当前详情页展示的综合评分为{score_text}分。"

    realtime_mapping = [
        (["实时", "现价", "价格", "多少钱", "最新价"], "当前价格", quote.get("current_price")),
        (["涨跌幅", "涨幅", "跌幅"], "涨跌幅", quote.get("change_rate"), "%"),
        (["涨跌额", "涨了多少", "跌了多少"], "涨跌额", quote.get("change")),
        (["开盘"], "开盘价", quote.get("open")),
        (["最高"], "最高价", quote.get("high")),
        (["最低"], "最低价", quote.get("low")),
        (["昨收", "昨收价"], "昨收价", quote.get("previous_close")),
        (["成交量"], "成交量", quote.get("volume")),
        (["成交额"], "成交额", quote.get("amount")),
    ]
    for keywords, label, value, *suffix in realtime_mapping:
        if _has_keyword(question, keywords):
            if value is None:
                if quote_error:
                    return f"{etf_name}的{label}暂时获取失败，实时行情当前不可用。"
                return f"{etf_name}的{label}暂时没有可用实时数据。"
            text = _format_metric(value, suffix[0] if suffix else "")
            return f"{etf_name}当前{label}为{text}。"

    detail_mapping = [
        (["管理费"], "管理费", etf.get("management_fee"), "%"),
        (["托管费"], "托管费", etf.get("custodian_fee"), "%"),
        (["规模", "市值"], "基金规模", etf.get("market_cap")),
        (["基金公司", "管理人"], "基金公司", etf.get("fund_company") or etf.get("fund_manager")),
        (["跟踪指数", "跟踪什么指数", "跟踪的指数", "跟踪哪个指数", "追踪指数"], "跟踪指数", etf.get("tracking_index")),
        (["指数类型"], "指数类型", etf.get("index_type")),
        (["成立日期", "成立时间"], "成立日期", etf.get("establishment_date") or etf.get("establish_date")),
        (["PE"], "PE", etf.get("pe_ttm")),
        (["PB"], "PB", etf.get("pb")),
    ]
    for keywords, label, value, *suffix in detail_mapping:
        if _has_keyword(question, keywords):
            if value is None or value == "":
                return f"{etf_name}的{label}当前没有可用详情页数据。"
            text = _format_metric(value, suffix[0] if suffix else "")
            return f"{etf_name}的{label}为{text}。"
    return None


def _format_metric(value, suffix=""):
    if isinstance(value, float):
        text = f"{value:.4f}".rstrip("0").rstrip(".")
    else:
        text = str(value)
    return f"{text}{suffix}"


def _call_deepseek(question, context):
    api_key = current_app.config.get("DEEPSEEK_API_KEY")
    api_base = current_app.config.get("DEEPSEEK_API_BASE")
    model = current_app.config.get("DEEPSEEK_MODEL")
    timeout = current_app.config.get("DEEPSEEK_TIMEOUT", 30)

    if not api_key:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置")

    response = requests.post(
        f"{api_base}/chat/completions",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": _build_system_prompt(context)},
                {"role": "user", "content": question},
            ],
            "max_tokens": 512,
            "temperature": 0.4,
            "top_p": 0.8,
        },
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()
    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError("DeepSeek 未返回有效 choices")
    message = choices[0].get("message") or {}
    content = (message.get("content") or "").strip()
    if not content:
        raise RuntimeError("DeepSeek 返回内容为空")
    return content


def _build_debug_reason(error):
    if isinstance(error, requests.Timeout):
        return "DeepSeek 请求超时"

    if isinstance(error, requests.HTTPError):
        response = error.response
        status_code = response.status_code if response is not None else "unknown"
        response_text = ""
        if response is not None:
            response_text = (response.text or "").strip().replace("\n", " ")
        response_text = response_text[:200]
        if response_text:
            return f"DeepSeek 接口报错（HTTP {status_code}）：{response_text}"
        return f"DeepSeek 接口报错（HTTP {status_code}）"

    if isinstance(error, requests.RequestException):
        message = str(error).strip()
        if message:
            return f"DeepSeek 网络请求失败：{message}"
        return "DeepSeek 网络请求失败"

    message = str(error).strip()
    if message:
        return message
    return error.__class__.__name__


def ask_question(question, context, mode="cloud"):
    raw_answer = ""
    resolved_mode = mode
    debug_reason = None

    if mode in ("cloud", "auto"):
        try:
            raw_answer = _call_deepseek(question, context)
            resolved_mode = "cloud"
        except Exception as error:
            debug_reason = _build_debug_reason(error)
            current_app.logger.exception("DeepSeek 调用失败：%s", debug_reason)
            raw_answer = _fallback_answer(question, context)
            resolved_mode = "fallback"
    else:
        raw_answer = _fallback_answer(question, context)
        resolved_mode = "local"

    final_answer = apply_compliance(raw_answer, question)
    return {
        "answer": final_answer,
        "mode": resolved_mode,
        "disclaimer": "以上内容仅供学习参考，不构成投资建议。",
        "debug_reason": debug_reason,
    }
