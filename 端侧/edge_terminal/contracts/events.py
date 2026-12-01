from dataclasses import dataclass, field
from time import time
from typing import Any, Dict, Optional


@dataclass
class VoiceStateEvent:
    event_type: str
    state: str
    session_id: Optional[str] = None
    timestamp: float = field(default_factory=time)


@dataclass
class RecognizedTextEvent:
    event_type: str
    text: str
    session_id: Optional[str] = None
    source: str = "voice_input"
    raw_message: Optional[Dict[str, Any]] = None
    timestamp: float = field(default_factory=time)


@dataclass
class EdgeQueryResultEvent:
    event_type: str
    question: str
    answer: str
    risk_level: str
    risk_color: str
    mode: str
    session_id: Optional[str] = None
    timestamp: float = field(default_factory=time)
