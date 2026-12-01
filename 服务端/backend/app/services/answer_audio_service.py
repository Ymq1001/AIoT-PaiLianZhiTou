import os
import platform
import re
import tempfile
import sys

_BACKEND_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_VENDOR_PATH = os.path.join(_BACKEND_ROOT, "_vendor")
if os.path.isdir(_VENDOR_PATH):
    # 运行时加入的 sys.path 目录不会执行其中的 pywin32.pth，
    # 这里手动补上 .pth 声明的 win32 相关搜索路径，
    # 否则 import pywintypes / _win32sysloader 会报 ModuleNotFoundError
    _VENDOR_SEARCH_PATHS = (
        _VENDOR_PATH,
        os.path.join(_VENDOR_PATH, "win32"),
        os.path.join(_VENDOR_PATH, "win32", "lib"),
        os.path.join(_VENDOR_PATH, "pywin32_system32"),
    )
    for _search_path in _VENDOR_SEARCH_PATHS:
        if os.path.isdir(_search_path) and _search_path not in sys.path:
            sys.path.append(_search_path)
    if _VENDOR_PATH not in sys.path:
        sys.path.insert(0, _VENDOR_PATH)

try:
    import pyttsx3
except ImportError:  # pragma: no cover - dependency validated at runtime
    pyttsx3 = None


_DEFAULT_RATE = -2
_DEFAULT_VOLUME = 100
_DIGIT_TO_CN = {
    "0": "零",
    "1": "一",
    "2": "二",
    "3": "三",
    "4": "四",
    "5": "五",
    "6": "六",
    "7": "七",
    "8": "八",
    "9": "九",
}


def synthesize_answer_audio_bytes(text, voice_keyword=None, voice_name=None, voice_id=None):
    normalized_text = normalize_answer_text(text)
    if not normalized_text:
        raise ValueError("缺少可播报文本")

    current_system = platform.system().lower()
    if current_system != "windows":
        raise RuntimeError("当前中文音频生成仅支持 Windows 后端环境")

    return _synthesize_with_windows_speech(
        normalized_text,
        voice_keyword=voice_keyword or os.environ.get("EDGE_ANSWER_AUDIO_VOICE_KEYWORD", "zh"),
        voice_name=voice_name or os.environ.get("EDGE_ANSWER_AUDIO_VOICE_NAME", ""),
        voice_id=voice_id or os.environ.get("EDGE_ANSWER_AUDIO_VOICE_ID", ""),
        rate=int(os.environ.get("EDGE_ANSWER_AUDIO_RATE", str(_DEFAULT_RATE))),
        volume=int(os.environ.get("EDGE_ANSWER_AUDIO_VOLUME", str(_DEFAULT_VOLUME))),
    )


def normalize_answer_text(text):
    content = (text or "").strip()
    if not content:
        return ""

    content = content.replace("**", "")
    content = re.sub(r"`([^`]*)`", r"\1", content)
    content = re.sub(r"\[(.*?)\]\((.*?)\)", r"\1", content)
    content = re.sub(r"[#>*_]+", " ", content)
    content = _build_speech_text(content)
    content = _normalize_speech_text(content)
    content = re.sub(r"\s+", " ", content)
    return content.strip()


def _build_speech_text(content):
    speech_text = (content or "").strip()
    if not speech_text:
        return ""

    speech_text = re.sub(r"^\s*(后端实时答案|后端答案|本地保底回答|回答结果)\s*[:：]\s*", "", speech_text)
    speech_text = re.sub(r"以上内容仅供学习参考[^。！？]*[。！？]?", "", speech_text)
    speech_text = re.sub(r"不构成投资建议[^。！？]*[。！？]?", "", speech_text)
    speech_text = re.sub(r"合规提示[^。！？]*[。！？]?", "", speech_text)
    speech_text = re.sub(r"证据[:：][^。！？]*[。！？]?", "", speech_text)
    speech_text = re.sub(r"\s+", " ", speech_text).strip()

    key_patterns = [
        (
            r"(.+?)的(管理费|托管费|跟踪指数|基金规模|综合评分)为(.+?)[。！]?$",
            lambda m: f"当前基金的{m.group(2)}为{m.group(3)}。",
        ),
        (
            r"(.+?)当前(现价|价格)为(.+?)[。！]?$",
            lambda m: f"当前基金的{m.group(2)}为{m.group(3)}。",
        ),
        (
            r"(.+?)的(动量因子|波动因子|流动性因子|跟踪误差因子)为(.+?)[。！]?$",
            lambda m: f"当前基金的{m.group(2)}为{m.group(3)}。",
        ),
    ]
    for pattern, formatter in key_patterns:
        match = re.fullmatch(pattern, speech_text)
        if match:
            return formatter(match)
    return speech_text


def _normalize_speech_text(content):
    normalized = content
    normalized = normalized.replace("AI", "人工智能")
    normalized = normalized.replace("ETF", "基金")
    normalized = normalized.replace("PE", "市盈率")
    normalized = normalized.replace("PB", "市净率")
    normalized = re.sub(r"(?i)percent", "%", normalized)
    normalized = re.sub(r"[（(]\s*\d{6}\s*[)）]", "", normalized)
    normalized = re.sub(r"[（）()]", "，", normalized)
    normalized = re.sub(r"([+-])\s*(\d+(?:\.\d+)?)\s*%", _replace_signed_percent, normalized)
    normalized = re.sub(r"(\d+(?:\.\d+)?)\s*%", lambda m: f"百分之{_number_to_chinese(m.group(1))}", normalized)
    normalized = re.sub(
        r"(?<=[\u4e00-\u9fff])(\d{2,4})(?=(基金|指数))",
        lambda m: _int_to_chinese(m.group(1)),
        normalized,
    )
    normalized = re.sub(r"\b(\d{6})\b", lambda m: _digits_to_chinese(m.group(1)), normalized)
    normalized = re.sub(
        r"([+-]?\d+(?:\.\d+)?)(?=(元|分|倍|亿|万|天|月|年))",
        lambda m: _number_to_chinese(m.group(1)),
        normalized,
    )
    normalized = re.sub(r"STXXL|STXX", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"[,:;]", "，", normalized)
    normalized = re.sub(r"。+", "。", normalized)
    normalized = re.sub(r"，+", "，", normalized)
    normalized = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", normalized)
    normalized = re.sub(r"\s*点\s*", "点", normalized)
    normalized = re.sub(r"^，|，$|\.$", "", normalized)
    return normalized


def _replace_signed_percent(match):
    sign = match.group(1)
    number = match.group(2)
    prefix = "上涨" if sign == "+" else "下跌"
    return f"{prefix}百分之{_number_to_chinese(number)}"


def _digits_to_chinese(value):
    return "".join(_DIGIT_TO_CN.get(char, char) for char in str(value))


def _number_to_chinese(value):
    text = str(value).strip()
    if not text:
        return text
    negative = text.startswith("-")
    if negative:
        text = text[1:]
    if text.startswith("+"):
        text = text[1:]
    if "." in text:
        integer_part, decimal_part = text.split(".", 1)
        integer_spoken = _int_to_chinese(integer_part or "0")
        decimal_spoken = "".join(_DIGIT_TO_CN.get(char, char) for char in decimal_part if char.isdigit())
        spoken = f"{integer_spoken}点{decimal_spoken}" if decimal_spoken else integer_spoken
    else:
        spoken = _int_to_chinese(text)
    return f"负{spoken}" if negative else spoken


def _int_to_chinese(value):
    text = str(value).lstrip("0") or "0"
    number = int(text)
    if number == 0:
        return "零"
    if number < 10:
        return _DIGIT_TO_CN[str(number)]
    units = ["", "十", "百", "千"]
    sections = ["", "万", "亿"]
    section_index = 0
    parts = []
    while number > 0:
        section = number % 10000
        if section:
            section_text = _section_to_chinese(section, units)
            if sections[section_index]:
                section_text = f"{section_text}{sections[section_index]}"
            parts.insert(0, section_text)
        elif parts and not parts[0].startswith("零"):
            parts.insert(0, "零")
        number //= 10000
        section_index += 1
    spoken = "".join(parts)
    spoken = re.sub(r"零+", "零", spoken).rstrip("零")
    spoken = re.sub(r"^一十", "十", spoken)
    return spoken or "零"


def _section_to_chinese(number, units):
    digits = []
    unit_index = 0
    zero_pending = False
    while number > 0:
        digit = number % 10
        if digit == 0:
            zero_pending = bool(digits)
        else:
            part = f"{_DIGIT_TO_CN[str(digit)]}{units[unit_index]}"
            if zero_pending:
                part = f"零{part}"
                zero_pending = False
            digits.insert(0, part)
        unit_index += 1
        number //= 10
    return "".join(digits)


def _synthesize_with_windows_speech(text, voice_keyword, voice_name, voice_id, rate, volume):
    if pyttsx3 is None:
        raise RuntimeError("缺少 pyttsx3 依赖，请先安装 pyttsx3 和 pywin32")

    with tempfile.TemporaryDirectory(prefix="edge_answer_audio_") as temp_dir:
        output_path = os.path.join(temp_dir, "answer.wav")
        engine = pyttsx3.init(driverName="sapi5")
        voices = engine.getProperty("voices") or []
        target_voice = _select_windows_voice(
            voices,
            voice_keyword=voice_keyword,
            preferred_name=voice_name,
            preferred_id=voice_id,
        )
        if not target_voice:
            voice_dump = _format_voice_dump(voices)
            raise RuntimeError(
                "未找到可用中文语音，请先在 Windows 安装中文语音包。"
                f"已检测语音：{voice_dump}"
            )

        engine.setProperty("voice", target_voice.id)
        engine.setProperty("rate", _map_rate_to_pyttsx3(rate))
        engine.setProperty("volume", max(0.0, min(1.0, volume / 100.0)))
        engine.save_to_file(text, output_path)
        engine.runAndWait()
        try:
            engine.stop()
        except Exception:
            pass

        with open(output_path, "rb") as audio_file:
            return audio_file.read()


def _select_windows_voice(voices, voice_keyword, preferred_name=None, preferred_id=None):
    keyword = (voice_keyword or "zh").strip().lower()
    preferred_name = (preferred_name or "").strip().lower()
    preferred_id = (preferred_id or "").strip().lower()

    if preferred_id:
        for voice in voices:
            voice_id = (getattr(voice, "id", "") or "").lower()
            if preferred_id == voice_id:
                return voice

    if preferred_name:
        for voice in voices:
            voice_name = (getattr(voice, "name", "") or "").lower()
            if preferred_name in voice_name:
                return voice

    by_culture = []
    by_keyword = []
    for voice in voices:
        culture = _voice_culture_string(voice).lower()
        name = (getattr(voice, "name", "") or "").lower()
        if culture.startswith("zh"):
            by_culture.append(voice)
        elif keyword and (keyword in culture or keyword in name):
            by_keyword.append(voice)

    if by_culture:
        return _pick_best_voice(by_culture)
    if by_keyword:
        return _pick_best_voice(by_keyword)
    return None


def list_available_voices():
    if pyttsx3 is None:
        raise RuntimeError("缺少 pyttsx3 依赖，请先安装 pyttsx3 和 pywin32")
    engine = pyttsx3.init(driverName="sapi5")
    try:
        voices = engine.getProperty("voices") or []
        return [
            {
                "id": getattr(voice, "id", "") or "",
                "name": getattr(voice, "name", "") or "",
                "culture": _voice_culture_string(voice),
            }
            for voice in voices
        ]
    finally:
        try:
            engine.stop()
        except Exception:
            pass


def _pick_best_voice(voices):
    preferred_keywords = [
        "xiaoxiao",
        "xiaoyi",
        "yaoyao",
        "huihui",
        "tingting",
        "yunxi",
        "yunyang",
        "female",
        "女",
    ]
    ranked = sorted(
        voices,
        key=lambda voice: _voice_priority_score(voice, preferred_keywords),
    )
    return ranked[0] if ranked else None


def _voice_priority_score(voice, preferred_keywords):
    name = (getattr(voice, "name", "") or "").lower()
    voice_id = (getattr(voice, "id", "") or "").lower()
    haystack = f"{name} {voice_id}"
    for index, keyword in enumerate(preferred_keywords):
        if keyword in haystack:
            return index
    return len(preferred_keywords) + 1


def _voice_culture_string(voice):
    languages = getattr(voice, "languages", None) or []
    for language in languages:
        if isinstance(language, bytes):
            try:
                decoded = language.decode("utf-8", errors="ignore")
            except Exception:
                decoded = ""
            if decoded:
                return decoded
        elif isinstance(language, str) and language:
            return language
    voice_id = getattr(voice, "id", "") or ""
    match = re.search(r"([a-z]{2}-[A-Z]{2})", voice_id)
    if match:
        return match.group(1)
    return ""


def _format_voice_dump(voices):
    items = []
    for voice in voices:
        items.append({
            "id": getattr(voice, "id", "") or "",
            "name": getattr(voice, "name", "") or "",
            "culture": _voice_culture_string(voice),
        })
    return str(items)


def _map_rate_to_pyttsx3(rate):
    base_rate = 165
    mapped_rate = base_rate + int(rate) * 15
    return max(110, min(220, mapped_rate))
