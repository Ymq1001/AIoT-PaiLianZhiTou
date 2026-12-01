from backend.app.services.education_context_builder import build_education_context
from backend.app.services.etf_context_builder import build_etf_context
from backend.app.services.page_context_service import get_latest_page_context_snapshot
from backend.app.services.qa_service import ask_question
from backend.app.services.realtime_quote_service import fetch_realtime_quote

DETAIL_FIELD_SOURCES = {
    "etf_code": {"label": "ETF代码", "source_type": "静态"},
    "etf_name": {"label": "ETF名称", "source_type": "静态"},
    "index_type": {"label": "指数类型", "source_type": "静态"},
    "current_price": {"label": "当前价", "source_type": "实时"},
    "change": {"label": "涨跌额", "source_type": "实时"},
    "change_rate": {"label": "涨跌幅", "source_type": "实时"},
    "open": {"label": "开盘价", "source_type": "实时"},
    "high": {"label": "最高价", "source_type": "实时"},
    "low": {"label": "最低价", "source_type": "实时"},
    "previous_close": {"label": "昨收价", "source_type": "实时"},
    "volume": {"label": "成交量", "source_type": "实时"},
    "amount": {"label": "成交额", "source_type": "实时"},
    "management_fee": {"label": "管理费率", "source_type": "静态"},
    "custodian_fee": {"label": "托管费率", "source_type": "静态"},
    "market_cap": {"label": "基金规模", "source_type": "静态"},
    "tracking_index": {"label": "跟踪指数", "source_type": "静态"},
    "fund_company": {"label": "基金公司", "source_type": "静态"},
    "establishment_date": {"label": "成立日期", "source_type": "静态"},
    "pe_ttm": {"label": "市盈率PE", "source_type": "静态"},
    "pb": {"label": "市净率PB", "source_type": "静态"},
    "dividend_yield": {"label": "股息率", "source_type": "静态"},
    "composite_score": {"label": "综合评分", "source_type": "静态"},
    "factors": {"label": "因子分析", "source_type": "计算派生"},
    "compare_summary": {"label": "收益风险指标对比", "source_type": "演示"},
    "radar_summary": {"label": "综合能力雷达图", "source_type": "计算派生"},
}

STRICT_PAGE_ANSWER_SCOPE = "page_strict"
STRICT_PAGE_FORBIDDEN_FIELDS = [
    "emfr_score",
    "emfr_result",
    "risk_vector",
    "rdec_payload",
    "momentum_factor",
    "volatility_factor",
    "liquidity_factor",
    "tracking_error_factor",
    "fund_flow_factor",
    "composite_factor",
]


def classify_intent(query):
    query = query or ""
    if any(keyword in query for keyword in ["风险", "波动", "回撤", "跟踪误差"]):
        return "risk_analysis"
    if any(keyword in query for keyword in ["什么是", "区别", "定投", "基础知识", "投教"]):
        return "knowledge_qa"
    if any(keyword in query for keyword in ["ETF", "代码", "基金", "指数"]):
        return "etf_query"
    return "general_qa"


def build_query_context(query, current_etf_code=None, openid=None):
    snapshot = get_latest_page_context_snapshot(openid) if openid else None
    snapshot_payload = snapshot.payload_dict() if snapshot else {}
    snapshot_etf_code = snapshot.etf_code if snapshot else None
    resolved_etf_code = snapshot_etf_code or current_etf_code

    etf_context = build_etf_context(query, current_etf_code=resolved_etf_code)
    education_context = build_education_context(query)
    realtime_quote, quote_error = _load_realtime_quote(resolved_etf_code or (etf_context.get("etf") or {}).get("etf_code"))
    merged_etf = _merge_etf_info(etf_context.get("etf"), snapshot_payload, realtime_quote)

    combined_evidence = _filter_strict_page_evidence(etf_context.get("evidence") or [])
    combined_evidence.extend(_build_detail_snapshot_evidence(snapshot_payload))
    combined_evidence.extend(_build_realtime_quote_evidence(realtime_quote, quote_error))
    combined_evidence.extend(_build_field_source_evidence(snapshot_payload))
    combined_evidence.extend(education_context.get("education_evidence") or [])

    resolved_risk_level = snapshot_payload.get("risk_level") or "页面未提供"
    context = {
        **etf_context,
        "etf": merged_etf,
        "detail_snapshot": snapshot_payload,
        "detail_field_sources": _resolve_detail_field_sources(snapshot_payload),
        "realtime_quote": realtime_quote,
        "quote_error": quote_error,
        "context_source": "page_snapshot" if snapshot else "etf_context",
        "snapshot_etf_code": snapshot_etf_code,
        "education_articles": education_context.get("education_articles") or [],
        "education_summary": education_context.get("education_summary", ""),
        "education_evidence": education_context.get("education_evidence") or [],
        "evidence": combined_evidence,
        "answer_scope": STRICT_PAGE_ANSWER_SCOPE,
        "forbidden_answer_fields": list(STRICT_PAGE_FORBIDDEN_FIELDS),
        "risk_level": resolved_risk_level,
        "risk_color": "gray" if resolved_risk_level == "页面未提供" else etf_context.get("risk_color"),
        "emfr_result": None,
        "emfr_score": None,
        "risk_vector": None,
    }
    context["rdec_payload"] = None
    return context


def handle_edge_query(query, source="raspberry_pi", session_id=None, openid=None, current_etf_code=None, mode="auto"):
    context = build_query_context(query, current_etf_code=current_etf_code, openid=openid)
    qa_result = ask_question(query, context, mode=mode)
    intent = classify_intent(query)
    context_snapshot = {
        "etf": context.get("etf"),
        "detail_snapshot": context.get("detail_snapshot"),
        "detail_field_sources": context.get("detail_field_sources", []),
        "realtime_quote": context.get("realtime_quote"),
        "quote_error": context.get("quote_error"),
        "risk_level": context.get("risk_level"),
        "risk_color": context.get("risk_color"),
        "education_summary": context.get("education_summary", ""),
        "education_articles": context.get("education_articles", []),
        "context_source": context.get("context_source"),
        "snapshot_etf_code": context.get("snapshot_etf_code"),
        "mode": qa_result["mode"],
        "answer_scope": context.get("answer_scope"),
        "forbidden_answer_fields": context.get("forbidden_answer_fields", []),
    }

    return {
        "intent": intent,
        "answer": qa_result["answer"],
        "risk_level": context["risk_level"],
        "risk_color": context["risk_color"],
        "etf": context["etf"],
        "evidence": context["evidence"],
        "education_articles": context.get("education_articles", []),
        "mode": qa_result["mode"],
        "context_snapshot": context_snapshot,
        "display_payload": {
            "title": "ETF智能终端",
            "session_id": session_id,
            "source": source,
            "openid": openid,
            "question": query,
            "answer": qa_result["answer"],
            "risk_level": context["risk_level"],
        },
    }


def _filter_strict_page_evidence(evidence_items):
    filtered = []
    forbidden_keywords = ("EMFR", "因子综合分", "动量因子", "波动因子", "流动性因子", "跟踪误差因子", "资金流因子")
    for item in evidence_items or []:
        text = str(item)
        if any(keyword in text for keyword in forbidden_keywords):
            continue
        filtered.append(text)
    return filtered


def _load_realtime_quote(etf_code):
    if not etf_code:
        return None, None

    try:
        return fetch_realtime_quote(etf_code), None
    except Exception as error:
        return None, str(error)


def _merge_etf_info(base_etf, snapshot_payload, realtime_quote):
    merged = dict(base_etf or {})
    detail_payload = snapshot_payload or {}
    quote_payload = realtime_quote or {}

    detail_mapping = {
        "etf_code": "etf_code",
        "etf_name": "etf_name",
        "index_type": "index_type",
        "tracking_index": "tracking_index",
        "fund_company": "fund_company",
        "establishment_date": "establishment_date",
        "management_fee": "management_fee",
        "custodian_fee": "custodian_fee",
        "market_cap": "market_cap",
        "pe_ttm": "pe_ttm",
        "pb": "pb",
        "dividend_yield": "dividend_yield",
        "composite_score": "composite_score",
    }
    for target_key, source_key in detail_mapping.items():
        value = detail_payload.get(source_key)
        if value is not None:
            merged[target_key] = value

    if detail_payload.get("fund_company") and not merged.get("fund_manager"):
        merged["fund_manager"] = detail_payload.get("fund_company")
    if detail_payload.get("establishment_date") and not merged.get("establish_date"):
        merged["establish_date"] = detail_payload.get("establishment_date")
    if detail_payload.get("management_fee") is not None and not merged.get("management_fee_rate"):
        merged["management_fee_rate"] = detail_payload.get("management_fee")
    if detail_payload.get("current_price") is not None:
        merged["current_price"] = detail_payload.get("current_price")

    quote_mapping = {
        "current_price": "current_price",
        "change": "change",
        "change_rate": "change_rate",
        "open": "open",
        "high": "high",
        "low": "low",
        "previous_close": "previous_close",
        "volume": "volume",
        "amount": "amount",
        "quote_time": "quote_time",
        "quote_source": "quote_source",
    }
    for target_key, source_key in quote_mapping.items():
        value = quote_payload.get(source_key)
        if value is not None:
            merged[target_key] = value

    return merged or None


def _build_detail_snapshot_evidence(detail_payload):
    if not detail_payload:
        return []

    field_mapping = [
        ("详情页ETF代码", "etf_code"),
        ("详情页ETF名称", "etf_name"),
        ("详情页指数类型", "index_type"),
        ("详情页管理费", "management_fee"),
        ("详情页托管费", "custodian_fee"),
        ("详情页基金规模", "market_cap"),
        ("详情页跟踪指数", "tracking_index"),
        ("详情页基金公司", "fund_company"),
        ("详情页成立日期", "establishment_date"),
        ("详情页PE", "pe_ttm"),
        ("详情页PB", "pb"),
        ("详情页综合评分", "composite_score"),
    ]
    evidence = []
    for label, key in field_mapping:
        value = detail_payload.get(key)
        if value is not None and value != "":
            if key == "composite_score":
                evidence.append(f"{label}：{value}分")
                continue
            evidence.append(f"{label}：{value}")
    return evidence


def _resolve_detail_field_sources(detail_payload):
    payload = detail_payload or {}
    field_sources = payload.get("field_sources")
    if isinstance(field_sources, list) and field_sources:
        return field_sources

    resolved = []
    for key, meta in DETAIL_FIELD_SOURCES.items():
        if key not in payload:
            continue
        resolved.append(
            {
                "field": key,
                "label": meta["label"],
                "source_type": meta["source_type"],
            }
        )
    return resolved


def _build_field_source_evidence(detail_payload):
    field_sources = _resolve_detail_field_sources(detail_payload)
    evidence = []
    for item in field_sources:
        if item.get("field") == "composite_score":
            evidence.append("详情页综合评分属于静态页面展示分，不是实时行情，也不是后端因子综合分。")
            break
    return evidence


def _build_realtime_quote_evidence(realtime_quote, quote_error):
    if not realtime_quote:
        return [f"实时行情暂不可用：{quote_error}"] if quote_error else []

    field_mapping = [
        ("实时价格", "current_price"),
        ("实时涨跌额", "change"),
        ("实时涨跌幅", "change_rate"),
        ("实时开盘价", "open"),
        ("实时最高价", "high"),
        ("实时最低价", "low"),
        ("实时昨收价", "previous_close"),
        ("实时成交量", "volume"),
        ("实时成交额", "amount"),
        ("实时行情时间", "quote_time"),
    ]
    evidence = []
    for label, key in field_mapping:
        value = realtime_quote.get(key)
        if value is not None and value != "":
            evidence.append(f"{label}：{value}")
    return evidence
