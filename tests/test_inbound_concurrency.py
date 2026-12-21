import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlmodel import func, select

from app.common.enums.conversation import ConversationStatus
from app.db.database import async_session_factory, session_scope
from app.models.contact import Contact
from app.models.conversation import Conversation
from app.models.media_file import MediaFile
from app.models.message import Message
from app.repository.conversation import ConversationRepository
from app.services.conversation import ConversationService
from app.services.whatsapp.inbound import process_message
from tests.helpers import make_message, media_files


async def contact_id_for(contact_key: str) -> int:
    async with async_session_factory() as session:
        contact = (
            await session.exec(
                select(Contact).where(Contact.bsuid == f"bsuid-{contact_key}")
            )
        ).first()
        assert contact is not None
        return contact.id


async def test_concurrent_duplicate_media_deliveries_store_one_message():
    barrier = asyncio.Barrier(2)
    first = make_message(
        "shared-contact",
        "shared-message",
        media_kwargs={"barrier": barrier},
    )
    second = make_message(
        "shared-contact",
        "shared-message",
        media_kwargs={"barrier": barrier},
    )

    results = await asyncio.gather(
        process_message(first),
        process_message(second),
        return_exceptions=True,
    )

    assert results == [None, None]
    async with async_session_factory() as session:
        contact_count = (
            await session.exec(
                select(func.count(Contact.id)).where(
                    Contact.bsuid == "bsuid-shared-contact"
                )
            )
        ).one()
        message_count = (
            await session.exec(
                select(func.count(Message.id)).where(
                    Message.wa_message_id == "wamid-shared-message"
                )
            )
        ).one()
        media_count = (
            await session.exec(
                select(func.count(MediaFile.id)).where(
                    MediaFile.wa_media_id == "media-shared-message"
                )
            )
        ).one()
    assert (contact_count, message_count, media_count) == (1, 1, 1)
    assert len(media_files()) == 1


async def test_concurrent_first_messages_share_one_open_conversation():
    now = datetime.now(UTC)
    barrier = asyncio.Barrier(2)
    first = make_message(
        "first-contact",
        "first-message-a",
        at=now,
        media_kwargs={"barrier": barrier},
    )
    second = make_message(
        "first-contact",
        "first-message-b",
        at=now + timedelta(seconds=1),
        media_kwargs={"barrier": barrier},
    )

    results = await asyncio.gather(
        process_message(first),
        process_message(second),
        return_exceptions=True,
    )

    assert results == [None, None]
    contact_id = await contact_id_for("first-contact")
    async with async_session_factory() as session:
        open_conversations = (
            await session.exec(
                select(Conversation).where(
                    Conversation.contact_id == contact_id,
                    Conversation.status == ConversationStatus.OPEN,
                )
            )
        ).all()
        messages = (
            await session.exec(
                select(Message).where(
                    Message.wa_message_id.in_(
                        ["wamid-first-message-a", "wamid-first-message-b"]
                    )
                )
            )
        ).all()
    assert len(open_conversations) == 1
    assert len(messages) == 2
    assert {message.conversation_id for message in messages} == {
        open_conversations[0].id
    }
    assert open_conversations[0].last_inbound_message == second.timestamp


async def test_conversation_conflict_keeps_one_open_conversation():
    now = datetime.now(UTC)
    async with session_scope() as session:
        contact = Contact(bsuid="bsuid-conflict-contact", name="Conflict User")
        session.add(contact)
        await session.flush()
        contact_id = contact.id

    barrier = asyncio.Barrier(2)

    async def worker(at: datetime) -> int:
        async with async_session_factory() as session:
            service = ConversationService(ConversationRepository(session))
            existing = await service.get_active_conversation(contact_id)
            await barrier.wait()
            conversation = existing or await service.create_if_absent(
                contact_id, at=at
            )
            if conversation is None:
                conversation = await service.get_active_conversation(contact_id)
            assert conversation is not None
            if at > conversation.last_inbound_message:
                conversation.last_inbound_message = at
                await service.conversation_repository.update(conversation)
            conversation_id = conversation.id
            await session.commit()
            return conversation_id

    ids = await asyncio.gather(worker(now), worker(now + timedelta(seconds=1)))

    assert ids[0] == ids[1]
    async with async_session_factory() as session:
        open_conversations = (
            await session.exec(
                select(Conversation).where(
                    Conversation.contact_id == contact_id,
                    Conversation.status == ConversationStatus.OPEN,
                )
            )
        ).all()
    assert len(open_conversations) == 1
    assert open_conversations[0].last_inbound_message == now + timedelta(seconds=1)


async def test_concurrent_conversation_updates_keep_latest_timestamp():
    base = datetime.now(UTC)
    async with session_scope() as session:
        contact = Contact(bsuid="bsuid-timestamp-contact", name="Timestamp User")
        session.add(contact)
        await session.flush()
        conversation = Conversation(
            contact_id=contact.id, last_inbound_message=base
        )
        session.add(conversation)
        await session.flush()
        contact_id = contact.id
        conversation_id = conversation.id

    new_at = base + timedelta(seconds=10)
    old_at = base + timedelta(seconds=5)
    read_barrier = asyncio.Barrier(2)
    new_committed = asyncio.Event()

    async def worker(at: datetime, *, is_old: bool) -> None:
        async with async_session_factory() as session:
            service = ConversationService(ConversationRepository(session))
            original_get_active = service.get_active_conversation

            async def wrapped_get_active(cid: int):
                stale_conversation = await original_get_active(cid)
                await read_barrier.wait()
                if is_old:
                    await new_committed.wait()
                return stale_conversation

            service.get_active_conversation = wrapped_get_active
            await service.get_or_create_active_conversation(contact_id, at=at)
            await session.commit()
            if not is_old:
                new_committed.set()

    await asyncio.gather(
        worker(new_at, is_old=False),
        worker(old_at, is_old=True),
    )

    async with async_session_factory() as session:
        conversation = await session.get(Conversation, conversation_id)
    assert conversation is not None
    assert conversation.last_inbound_message == new_at
