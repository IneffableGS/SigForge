from enum import Enum


class IntentSource(str, Enum):
    SIGNAL = "SIGNAL"
    AI = "AI"
    HUMAN = "HUMAN"
    EXTERNAL = "EXTERNAL"
