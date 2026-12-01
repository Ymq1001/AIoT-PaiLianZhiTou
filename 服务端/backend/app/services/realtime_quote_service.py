from datetime import datetime

import requests


SINA_QUOTE_URL = "https://hq.sinajs.cn/list={market}{code}"
REQUEST_TIMEOUT_SECONDS = 5


def fetch_realtime_quote(etf_code):
    if not etf_code:
        return None

    for market in _candidate_markets(etf_code):
        quote = _fetch_market_quote(market, etf_code)
        if quote:
            return quote
    return None


def _candidate_markets(etf_code):
    if str(etf_code).startswith("5"):
        return ["sh", "sz"]
    return ["sz", "sh"]


def _fetch_market_quote(market, etf_code):
    response = requests.get(
        SINA_QUOTE_URL.format(market=market, code=etf_code),
        headers={"Referer": "https://finance.sina.com.cn"},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    response.encoding = "gbk"
    text = (response.text or "").strip()
    if not text:
        return None

    fields = _extract_fields(text)
    if not fields or not fields[0].strip() or len(fields) < 10:
        return None

    quote_time = None
    if len(fields) >= 32 and fields[30] and fields[31]:
        quote_time = f"{fields[30]} {fields[31]}"

    previous_close = _safe_float(fields[2])
    current_price = _safe_float(fields[3])
    change = None
    change_rate = None
    if previous_close not in (None, 0) and current_price is not None:
        change = current_price - previous_close
        change_rate = round(change / previous_close * 100, 2)

    return {
        "market": market,
        "etf_code": etf_code,
        "etf_name": fields[0],
        "open": _safe_float(fields[1]),
        "previous_close": previous_close,
        "current_price": current_price,
        "high": _safe_float(fields[4]),
        "low": _safe_float(fields[5]),
        "volume": _safe_int(fields[8]),
        "amount": _safe_float(fields[9]),
        "change": round(change, 4) if change is not None else None,
        "change_rate": change_rate,
        "quote_source": "sina",
        "quote_time": quote_time or datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
    }


def _extract_fields(payload_text):
    start = payload_text.find('"')
    end = payload_text.rfind('"')
    if start == -1 or end <= start:
        return []
    return payload_text[start + 1:end].split(",")


def _safe_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None
