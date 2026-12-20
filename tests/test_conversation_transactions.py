from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from app.common.enums.conversation import ConversationStatus
from app.db.database import async_session_factory, session_scope
from app.models.contact import Contact
from app.models.conversation import Conversation
from app.models.media_file import MediaFile  # noqa: F401
from app.models.message import Message  # noqa: F401
from app.repository.conversation import ConversationRepository
from app.services.conversation import ConversationService


async def get_contact(bsuid: str) -> Contact | None:
    async with async_session_factory() as session:
        result = await session.exec(select(Contact).where(Contact.bsuid == bsuid))
        return result.first()


async def get_conversation(conversation_id: int) -> Conversation | None:
    async with async_session_factory() as session:
        return await session.get(Conversation, conversation_id)


async def test_failed_transaction_does_not_persist_contact_or_close_other_contacts():
    expired_at = datetime.now(UTC) - timedelta(hours=25)

    async with session_scope() as session:
        subject = Contact(bsuid="subject")
        bystander = Contact(bsuid="bystander")
        session.add(subject)
        session.add(bystander)
        await session.flush()
        subject_conversation = Conversation(
            contact_id=subject.id, last_inbound_message=expired_at
        )
        bystander_conversation = Conversation(
            contact_id=bystander.id, last_inbound_message=expired_at
        )
        session.add(subject_conversation)
        session.add(bystander_conversation)
        await session.flush()
        subject_conversation_id = subject_conversation.id
        bystander_conversation_id = bystander_conversation.id

    with pytest.raises(RuntimeError):
        async with session_scope() as session:
            failed_contact = Contact(bsuid="failed-contact")
            session.add(failed_contact)
            await session.flush()
            service = ConversationService(ConversationRepository(session))
            await service.get_active_conversation(failed_contact.id)
            raise RuntimeError("simulated handler failure")

    assert await get_contact("failed-contact") is None
    subject_conversation = await get_conversation(subject_conversation_id)
    bystander_conversation = await get_conversation(bystander_conversation_id)
    assert subject_conversation is not None
    assert bystander_conversation is not None
    assert subject_conversation.status == ConversationStatus.OPEN
    assert bystander_conversation.status == ConversationStatus.OPEN


async def test_expiry_closes_only_target_contact_and_creates_new_open_conversation():
    now = datetime.now(UTC)
    expired_at = now - timedelta(hours=25)

    async with session_scope() as session:
        subject = Contact(bsuid="subject")
        bystander = Contact(bsuid="bystander")
        session.add(subject)
        session.add(bystander)
        await session.flush()
        subject_old = Conversation(
            contact_id=subject.id, last_inbound_message=expired_at
        )
        bystander_old = Conversation(
            contact_id=bystander.id, last_inbound_message=expired_at
        )
        session.add(subject_old)
        session.add(bystander_old)
        await session.flush()
        subject_id = subject.id
        bystander_id = bystander.id
        subject_old_id = subject_old.id
        bystander_old_id = bystander_old.id

    async with session_scope() as session:
        service = ConversationService(ConversationRepository(session))
        active = await service.get_or_create_active_conversation(subject_id, at=now)
        active_id = active.id

    async with async_session_factory() as session:
        subject_old = await session.get(Conversation, subject_old_id)
        bystander_old = await session.get(Conversation, bystander_old_id)
        active = await session.get(Conversation, active_id)
        subject_rows = (
            await session.exec(
                select(Conversation).where(Conversation.contact_id == subject_id)
            )
        ).all()
        bystander_rows = (
            await session.exec(
                select(Conversation).where(Conversation.contact_id == bystander_id)
            )
        ).all()
        assert subject_old is not None
        assert bystander_old is not None
        assert active is not None
        assert subject_old.status == ConversationStatus.CLOSED
        assert bystander_old.status == ConversationStatus.OPEN
        assert active.status == ConversationStatus.OPEN
        assert active.last_inbound_message == now
        assert len(subject_rows) == 2
        assert len(bystander_rows) == 1
