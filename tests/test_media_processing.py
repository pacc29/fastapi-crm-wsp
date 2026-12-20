import pytest
from pydantic import ValidationError
from pywa.types.others import MessageType
from sqlalchemy import text
from sqlmodel import func, select

from app.db.database import async_session_factory, engine
from app.models.contact import Contact
from app.models.conversation import Conversation  # noqa: F401
from app.models.media_file import MediaFile
from app.models.message import Message
from app.services.whatsapp.inbound import process_message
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
