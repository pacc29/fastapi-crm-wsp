import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from pywa.types.others import MessageType

from app.core.settings import settings


class FakeMedia:
    extension = ".jpg"
    filename = "photo.jpg"
    mime_type = "image/jpeg"

    def __init__(
        self,
        media_id: str,
        *,
        barrier: asyncio.Barrier | None = None,
        fail: bool = False,
        on_stream: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.id = media_id
        self.barrier = barrier
        self.fail = fail
        self.on_stream = on_stream
        self.stream_calls = 0

    async def stream(self):
        self.stream_calls += 1

        async def chunks():
            yield b"first-chunk"
            if self.on_stream is not None:
                await self.on_stream()
            if self.barrier is not None:
                await self.barrier.wait()
            if self.fail:
                raise RuntimeError("download failed")
            yield b"second-chunk"

        return chunks()


def make_message(
    contact_key: str,
    message_key: str,
    *,
    message_type: MessageType = MessageType.IMAGE,
    with_media: bool = True,
    at: datetime | None = None,
    message_id: str | None = None,
    media_kwargs: dict | None = None,
    name: str = "Test User",
    wa_id: str = "123456789",
):
    timestamp = at or datetime.now(UTC)
    wa_message_id = message_id or f"wamid-{message_key}"
    media = (
        FakeMedia(f"media-{message_key}", **(media_kwargs or {}))
        if with_media
        else None
    )
    raw = SimpleNamespace(
        value={
            "messages": [{"id": wa_message_id, "type": message_type.value}],
            "contacts": [{"wa_id": wa_id}],
            "metadata": {},
        }
    )
    return SimpleNamespace(
        id=wa_message_id,
        type=message_type,
        timestamp=timestamp,
        from_user=SimpleNamespace(
            bsuid=f"bsuid-{contact_key}",
            wa_id=wa_id,
            name=name,
            username=None,
        ),
        raw=raw,
        media=media,
        unsupported=None,
        error=None,
    )


def media_files() -> set[Path]:
    root = Path(settings.MEDIA_ROOT)
    if not root.exists():
        return set()
    return {path for path in root.rglob("*") if path.is_file()}
