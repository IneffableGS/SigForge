from enum import Enum


class AiOutputLevel(str, Enum):
    RESEARCH = "RESEARCH"
    PREDICTION = "PREDICTION"
    SIGNAL = "SIGNAL"
    INTENT = "INTENT"
