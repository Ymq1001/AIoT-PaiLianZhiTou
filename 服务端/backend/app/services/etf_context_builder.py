from backend.app.models import ETFBasicInfo
from backend.app.services.emfr_service import build_emfr_result, get_latest_factor


def _find_etf_by_query(query, current_etf_code=None):
    if current_etf_code:
        etf = ETFBasicInfo.query.filter_by(etf_code=current_etf_code).first()
        if etf:
            return etf

    if not query:
        return None

    etf = ETFBasicInfo.query.filter(ETFBasicInfo.etf_code.in_(_extract_codes(query))).first()
    if etf:
        return etf

    all_etfs = ETFBasicInfo.query.all()
    for item in all_etfs:
        if item.etf_name and item.etf_name in query:
            return item
    return None


def _extract_codes(query):
    if not query:
        return []
    code_candidates = []
    current = ""
    for char in query:
        if char.isdigit():
            current += char
        else:
            if len(current) >= 6:
                code_candidates.append(current[:10])
            current = ""
    if len(current) >= 6:
        code_candidates.append(current[:10])
    return code_candidates
def build_etf_context(query, current_etf_code=None):
    etf = _find_etf_by_query(query, current_etf_code=current_etf_code)
    factor = get_latest_factor(etf.etf_code) if etf else None
    emfr_result = build_emfr_result(etf_code=etf.etf_code if etf else None, factor=factor)

    evidence = []
    if etf:
        evidence.extend(
            [
                f"ETF代码：{etf.etf_code}",
                f"ETF名称：{etf.etf_name}",
                f"指数类型：{etf.index_type or '未提供'}",
                f"管理费率：{etf.management_fee_rate if etf.management_fee_rate is not None else '未提供'}",
                f"基金规模：{etf.scale if etf.scale is not None else '未提供'}",
            ]
        )
    if factor:
        evidence.extend(
            [
                f"EMFR统一风险分：{emfr_result['score']}",
                f"EMFR风险等级：{emfr_result['risk_level']}",
                f"因子综合分：{factor.composite_score}",
                f"动量因子：{factor.momentum_factor}",
                f"波动因子：{factor.volatility_factor}",
                f"流动性因子：{factor.liquidity_factor}",
                f"跟踪误差因子：{factor.tracking_error_factor}",
                f"资金流因子：{factor.fund_flow_factor}",
            ]
        )

    return {
        "etf": etf.to_dict() if etf else None,
        "risk_level": emfr_result["risk_level"],
        "risk_color": emfr_result["risk_color"],
        "risk_vector": emfr_result["risk_vector"],
        "emfr_score": emfr_result["score"],
        "emfr_result": emfr_result,
        "evidence": evidence,
    }
