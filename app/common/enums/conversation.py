from enum import StrEnum


class ConversationStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class ChatType(StrEnum):
    PRIVATE = "PRIVATE"
    GROUP = "GROUP"
    UNKNOWN = "UNKNOWN"
