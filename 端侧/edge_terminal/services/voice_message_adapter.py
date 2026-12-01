def build_recognized_message(text, source="voice_input"):
    normalized_text = (text or "").strip()
    return {
        "type": "asr",
        "role": "user",
        "state": "recognized",
        "text": normalized_text,
        "source": source,
    }
