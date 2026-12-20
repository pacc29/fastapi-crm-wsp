from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

type JsonB = dict[str, Any]


class MediaPath(NamedTuple):
    absolute: Path
    relative: str


@dataclass(frozen=True, slots=True)
class PreparedMedia:
    path: MediaPath
    file_size: int
