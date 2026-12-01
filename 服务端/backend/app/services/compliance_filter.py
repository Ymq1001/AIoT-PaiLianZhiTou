import re


RESTRICTED_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in [
        r"买入",
        r"卖出",
        r"抄底",
        r"满仓",
        r"减仓",
        r"清仓",
        r"明天.*涨",
        r"明天.*跌",
        r"会不会涨",
        r"会不会跌",
        r"目标价",
        r"预测",
    ]
]

COMPLIANCE_NOTICE = "以上内容仅供学习参考，不构成投资建议。"


def query_has_restricted_intent(text):
    if not text:
        return False
    return any(pattern.search(text) for pattern in RESTRICTED_PATTERNS)


def build_restricted_guidance(text):
    return (
        "我不能提供直接的买卖建议或涨跌预测。"
        "如果你愿意，我可以基于ETF的风险等级、波动性、流动性和跟踪误差，"
        "帮助你理解产品特征与潜在风险，再结合你的风险承受能力做学习性分析。"
    )


def apply_compliance(answer, user_query):
    if query_has_restricted_intent(user_query):
        return f"{build_restricted_guidance(user_query)}\n\n{COMPLIANCE_NOTICE}"

    cleaned = (answer or "").strip()
    if not cleaned:
        cleaned = "当前未生成有效回答，请稍后再试。"

    if COMPLIANCE_NOTICE not in cleaned:
        cleaned = f"{cleaned}\n\n{COMPLIANCE_NOTICE}"
    return cleaned
