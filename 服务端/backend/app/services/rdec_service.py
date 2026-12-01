def build_rdec_payload(context):
    context = context or {}
    etf = context.get("etf") or {}
    detail_snapshot = context.get("detail_snapshot") or {}
    realtime_quote = context.get("realtime_quote") or {}
    quote_error = context.get("quote_error")
    emfr_result = context.get("emfr_result") or {}
    education_summary = context.get("education_summary") or "暂无额外投教摘要"

    etf_name = etf.get("etf_name") or detail_snapshot.get("etf_name") or "当前ETF"
    risk_level = context.get("risk_level") or emfr_result.get("risk_level") or "中风险"
    emfr_score = context.get("emfr_score") or emfr_result.get("score") or 50

    drivers = []
    factor_breakdown = emfr_result.get("factor_breakdown") or {}
    for label, key in (
        ("动量因子", "momentum_factor"),
        ("波动因子", "volatility_factor"),
        ("流动性因子", "liquidity_factor"),
        ("跟踪误差因子", "tracking_error_factor"),
        ("资金流因子", "fund_flow_factor"),
        ("因子综合分", "composite_factor"),
    ):
        value = factor_breakdown.get(key)
        if value is None:
            continue
        drivers.append({"label": label, "value": value})

    evidence = []
    if realtime_quote:
        for label, key in (
            ("当前价", "current_price"),
            ("涨跌额", "change"),
            ("涨跌幅", "change_rate"),
            ("开盘价", "open"),
            ("最高价", "high"),
            ("最低价", "low"),
            ("成交量", "volume"),
            ("成交额", "amount"),
            ("更新时间", "quote_time"),
        ):
            value = realtime_quote.get(key)
            if value is not None and value != "":
                evidence.append(f"{label}：{value}")
    elif quote_error:
        evidence.append(f"实时行情暂不可用：{quote_error}")

    for label, key, suffix in (
        ("管理费率", "management_fee", "%"),
        ("托管费率", "custodian_fee", "%"),
        ("基金规模", "market_cap", ""),
        ("跟踪指数", "tracking_index", ""),
        ("基金公司", "fund_company", ""),
        ("成立日期", "establishment_date", ""),
        ("PE", "pe_ttm", ""),
        ("PB", "pb", ""),
        ("综合评分", "composite_score", "分"),
    ):
        value = detail_snapshot.get(key)
        if value is not None and value != "":
            evidence.append(f"{label}：{value}{suffix}")

    if education_summary:
        evidence.append(f"投教摘要：{education_summary}")

    if emfr_score >= 80:
        comparison = "整体风险暴露较低，更偏向稳健型特征。"
    elif emfr_score >= 65:
        comparison = "整体风险处于中等区间，需结合波动与流动性理解。"
    elif emfr_score >= 50:
        comparison = "整体风险偏高，价格波动和市场环境变化更值得关注。"
    else:
        comparison = "整体风险较高，短期波动和回撤压力需要重点提示。"

    risk_conclusion = f"{etf_name}当前EMFR统一风险等级为{risk_level}，统一风险分为{emfr_score}分。"
    return {
        "risk_conclusion": risk_conclusion,
        "drivers": drivers,
        "evidence": evidence,
        "comparison": comparison,
        "disclaimer": "以上内容仅供学习参考，不构成投资建议。",
    }


def render_rdec_block(rdec_payload):
    payload = rdec_payload or {}
    drivers = payload.get("drivers") or []
    evidence = payload.get("evidence") or []

    driver_lines = "\n".join(
        f"- {item.get('label')}：{item.get('value')}" for item in drivers if item.get("label") is not None
    ) or "- 暂无风险驱动因子"
    evidence_lines = "\n".join(f"- {item}" for item in evidence) if evidence else "- 暂无证据"

    return (
        f"风险结论：{payload.get('risk_conclusion', '暂无风险结论')}\n"
        f"风险驱动：\n{driver_lines}\n"
        f"证据列表：\n{evidence_lines}\n"
        f"对比解释：{payload.get('comparison', '暂无对比解释')}\n"
        f"合规提示：{payload.get('disclaimer', '以上内容仅供学习参考，不构成投资建议。')}"
    )
