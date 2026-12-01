from backend.app.services.education_content_service import get_all_education_details


KEYWORD_HINTS = {
    1: ["什么是etf", "etf是什么", "什么叫etf", "基础知识"],
    2: ["宽基", "行业etf", "区别", "沪深300", "上证50", "中证500"],
    3: ["定投", "定期定额", "长期投入"],
    4: ["怎么选", "如何选择", "适合自己的", "选择etf"],
    5: ["风险", "收益", "波动", "回撤", "跟踪误差", "流动性"],
    6: ["误区", "盲目", "跟风", "无风险", "短期涨跌"],
}


def _normalize_text(text):
    return (text or "").strip().lower()


def _score_item(query_text, item):
    score = 0

    title = _normalize_text(item.get("title"))
    category = _normalize_text(item.get("category"))
    content = _normalize_text(item.get("content"))
    key_points = [_normalize_text(point) for point in item.get("key_points") or []]

    if title and title in query_text:
        score += 6
    if category and category in query_text:
        score += 2

    for hint in KEYWORD_HINTS.get(item["id"], []):
        if hint in query_text:
            score += 4

    for point in key_points:
        if point and any(token in point for token in query_text.split()):
            score += 1

    if content:
        content_hits = sum(1 for token in query_text.split() if token and token in content)
        score += min(content_hits, 3)

    return score


def build_education_context(query):
    query_text = _normalize_text(query)
    items = get_all_education_details()
    scored_items = []

    for item in items:
        score = _score_item(query_text, item)
        if score > 0:
            scored_items.append((score, item))

    scored_items.sort(key=lambda entry: (-entry[0], entry[1]["id"]))
    top_items = [item for _, item in scored_items[:2]]

    evidence = []
    summaries = []
    for item in top_items:
        evidence.append(f"投教主题：{item['title']}（{item['category']}）")
        for point in item.get("key_points") or []:
            evidence.append(f"知识点：{point}")
        summaries.append(
            f"{item['title']}：{item['content']} 关键点包括："
            + "；".join(item.get("key_points") or [])
        )

    return {
        "education_articles": top_items,
        "education_summary": "\n".join(summaries),
        "education_evidence": evidence,
    }
