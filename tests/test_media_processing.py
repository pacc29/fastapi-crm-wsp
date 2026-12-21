from pathlib import Path

import pytest
from pydantic import ValidationError
from pywa.types.others import MessageType
from sqlalchemy import text
from sqlmodel import func, select

from app.core.settings import settings
from app.db.database import async_session_factory, engine
from app.models.contact import Contact
from app.models.conversation import Conversation  # noqa: F401
from app.models.media_file import MediaFile
from app.models.message import Message
from app.services.whatsapp.inbound import process_message
from sqlmodel.ext.asyncio.session import AsyncSession
from tests.helpers import make_message, media_files


async def row_counts(contact_key: str, message_key: str) -> tuple[int, int, int]:
    async with async_session_factory() as session:
        contact_count = (
            await session.exec(
                select(func.count(Contact.id)).where(
                    Contact.bsuid == f"bsuid-{contact_key}"
                )
            )
        ).one()
        message_count = (
            await session.exec(
                select(func.count(Message.id)).where(
                    Message.wa_message_id == f"wamid-{message_key}"
                )
            )
        ).one()
        media_count = (
            await session.exec(
                select(func.count(MediaFile.id)).where(
                    MediaFile.wa_media_id == f"media-{message_key}"
                )
            )
        ).one()
        return contact_count, message_count, media_count


async def test_media_download_runs_outside_database_transaction():
    idle_counts: list[int] = []

    async def check_idle_transactions() -> None:
        async with engine.connect() as connection:
            count = (
                await connection.execute(
                    text(
                        "select count(*) from pg_stat_activity "
                        "where state = 'idle in transaction' "
                        "and datname = current_database() "
                        "and pid <> pg_backend_pid()"
                    )
                )
            ).scalar_one()
            idle_counts.append(count)

    msg = make_message(
        "media-contact",
        "media-message",
        media_kwargs={"on_stream": check_idle_transactions},
    )
    await process_message(msg)

    assert idle_counts == [0]
    assert await row_counts("media-contact", "media-message") == (1, 1, 1)
    assert len(media_files()) == 1


async def test_duplicate_delivery_skips_second_download():
    msg = make_message("duplicate-contact", "duplicate-message")

    await process_message(msg)
    await process_message(msg)

    assert msg.media.stream_calls == 1
    assert await row_counts("duplicate-contact", "duplicate-message") == (1, 1, 1)
    assert len(media_files()) == 1


async def test_download_failure_leaves_no_rows_or_files():
    msg = make_message(
        "failure-contact",
        "failure-message",
        media_kwargs={"fail": True},
    )

    with pytest.raises(RuntimeError, match="download failed"):
        await process_message(msg)

    assert await row_counts("failure-contact", "failure-message") == (0, 0, 0)
    assert media_files() == set()


async def test_database_failure_after_download_removes_file():
    msg = make_message(
        "db-failure-contact",
        "db-failure-message",
        message_id=f"wamid-{'x' * 300}",
    )

    with pytest.raises(ValidationError):
        await process_message(msg)

    assert await row_counts("db-failure-contact", "db-failure-message") == (0, 0, 0)
    assert media_files() == set()


async def test_text_message_saves_without_media():
    msg = make_message(
        "text-contact",
        "text-message",
        message_type=MessageType.TEXT,
        with_media=False,
    )

    await process_message(msg)

    assert await row_counts("text-contact", "text-message") == (1, 1, 0)
    assert media_files() == set()


@pytest.mark.parametrize(
    ("extension", "expected_suffix"),
    [
        (".JPG", ".jpg"),
        ("../../outside.jpg", ".bin"),
        (".xyz", ".bin"),
        (None, ".bin"),
    ],
)
async def test_media_extension_is_normalized(extension, expected_suffix):
    msg = make_message("extension-contact", "extension-message")
    msg.media.extension = extension

    await process_message(msg)

    async with async_session_factory() as session:
        media = (
            await session.exec(
                select(MediaFile).where(MediaFile.wa_media_id == "media-extension-message")
            )
        ).one()
    storage_path = Path(media.storage_path)
    assert storage_path.suffix == expected_suffix
    assert storage_path.parts[0] == "inbound"
    assert ".." not in storage_path.parts
    assert len(media_files()) == 1


async def test_media_download_exceeding_limit_leaves_no_rows_or_files(monkeypatch):
    monkeypatch.setattr(settings, "MEDIA_MAX_BYTES", 15)
    msg = make_message("limit-contact", "limit-message")

    with pytest.raises(ValueError, match="maximum allowed size"):
        await process_message(msg)

    assert await row_counts("limit-contact", "limit-message") == (0, 0, 0)
    assert media_files() == set()


async def test_media_download_at_limit_succeeds(monkeypatch):
    monkeypatch.setattr(settings, "MEDIA_MAX_BYTES", 23)
    msg = make_message("exact-limit-contact", "exact-limit-message")

    await process_message(msg)

    assert await row_counts("exact-limit-contact", "exact-limit-message") == (1, 1, 1)
    files = media_files()
    assert len(files) == 1
    assert next(iter(files)).stat().st_size == 23


async def test_media_file_removed_when_final_commit_fails(monkeypatch):
    original_commit = AsyncSession.commit
    commit_calls = 0

    async def failing_commit(self):
        nonlocal commit_calls
        commit_calls += 1
        if commit_calls == 2:
            raise RuntimeError("commit failed")
        await original_commit(self)

    monkeypatch.setattr(AsyncSession, "commit", failing_commit)
    msg = make_message("commit-failure-contact", "commit-failure-message")

    with pytest.raises(RuntimeError, match="commit failed"):
        await process_message(msg)

    assert commit_calls == 2
    assert await row_counts("commit-failure-contact", "commit-failure-message") == (
        0,
        0,
        0,
    )
    assert media_files() == set()
