from backend.app.models import ETFFactors


RISK_COLOR_MAP = {
    "低风险": "green",
    "中风险": "yellow",
    "较高风险": "orange",
    "高风险": "red",
}


def _normalize_score(value, fallback=0.5):
    if value is None:
        return fallback
    return max(0.0, min(float(value), 1.0))


def get_latest_factor(etf_code):
    if not etf_code:
        return None
    return (
        ETFFactors.query.filter_by(etf_code=etf_code)
        .order_by(ETFFactors.date.desc())
        .first()
    )


def build_emfr_result(etf_code=None, factor=None):
    resolved_factor = factor or get_latest_factor(etf_code)
    if not resolved_factor:
        return {
            "score": 50.0,
            "risk_level": "中风险",
            "risk_color": RISK_COLOR_MAP["中风险"],
            "risk_vector": {
                "收益能力": 50,
                "流动性": 50,
                "波动性": 50,
                "回撤水平": 50,
                "跟踪误差": 50,
                "稳定性": 50,
            },
            "factor_breakdown": {},
        }

    momentum = _normalize_score(resolved_factor.momentum_factor)
    volatility = _normalize_score(resolved_factor.volatility_factor)
    liquidity = _normalize_score(resolved_factor.liquidity_factor)
    tracking_error = _normalize_score(resolved_factor.tracking_error_factor)
    fund_flow = _normalize_score(resolved_factor.fund_flow_factor)
    composite = _normalize_score(resolved_factor.composite_score)

    score_normalized = (
        momentum * 0.18
        + (1 - volatility) * 0.30
        + liquidity * 0.18
        + tracking_error * 0.14
        + fund_flow * 0.10
        + composite * 0.10
    )
    score = round(score_normalized * 100, 2)

    if score >= 80:
        risk_level = "低风险"
    elif score >= 65:
        risk_level = "中风险"
    elif score >= 50:
        risk_level = "较高风险"
    else:
        risk_level = "高风险"

    factor_breakdown = {
        "momentum_factor": round(momentum, 4),
        "volatility_factor": round(volatility, 4),
        "liquidity_factor": round(liquidity, 4),
        "tracking_error_factor": round(tracking_error, 4),
        "fund_flow_factor": round(fund_flow, 4),
        "composite_factor": round(composite, 4),
    }

    risk_vector = {
        "收益能力": int(momentum * 100),
        "流动性": int(liquidity * 100),
        "波动性": int((1 - volatility) * 100),
        "回撤水平": int((0.5 * (1 - volatility) + 0.5 * composite) * 100),
        "跟踪误差": int(tracking_error * 100),
        "稳定性": int((0.6 * composite + 0.4 * fund_flow) * 100),
    }

    return {
        "score": score,
        "risk_level": risk_level,
        "risk_color": RISK_COLOR_MAP[risk_level],
        "risk_vector": risk_vector,
        "factor_breakdown": factor_breakdown,
    }
