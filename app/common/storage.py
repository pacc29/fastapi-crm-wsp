from collections.abc import AsyncGenerator, Awaitable
from pathlib import Path
from uuid import uuid4

import aiofiles

from app.common.types import MediaPath
from app.core.settings import settings

ALLOWED_MEDIA_EXTENSIONS = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".gif",
        ".bmp",
        ".heic",
        ".tif",
        ".tiff",
        ".mp4",
        ".3gp",
        ".mov",
        ".mkv",
        ".webm",
        ".m4v",
        ".avi",
        ".mp3",
        ".ogg",
        ".opus",
        ".aac",
        ".m4a",
        ".amr",
        ".wav",
        ".flac",
        ".pdf",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".txt",
        ".csv",
        ".rtf",
        ".json",
        ".xml",
        ".zip",
        ".rar",
        ".7z",
        ".tar",
        ".gz",
        ".bin",
    }
)


def normalize_extension(extension: str | None) -> str:
    normalized = (extension or "").strip().lower()
    return normalized if normalized in ALLOWED_MEDIA_EXTENSIONS else ".bin"


def build_media_path(
    relative_dir: str,
    extension: str | None,
    *,
    root: Path | None = None,
) -> MediaPath:
    base = root if root is not None else settings.MEDIA_ROOT
    relative = Path(relative_dir) / f"{uuid4().hex}{normalize_extension(extension)}"
    return MediaPath(base / relative, relative.as_posix())


async def save_file_to_path(
    stream: Awaitable[AsyncGenerator[bytes]],
    path: Path,
    *,
    max_bytes: int | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    total_bytes = 0

    try:
        async with aiofiles.open(str(path), "wb") as f:
            async for chunk in await stream:
                total_bytes += len(chunk)
                if max_bytes is not None and total_bytes > max_bytes:
                    raise ValueError("Media file exceeds maximum allowed size")
                await f.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
