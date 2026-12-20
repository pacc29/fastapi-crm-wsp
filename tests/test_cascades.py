from datetime import UTC, datetime

import pytest
from pywa.types.others import MessageType
from pywa_async.types.message_status import MessageStatusType
from sqlalchemy.orm import selectinload
from sqlmodel import select

from app.common.enums.message import MessageDirection
from app.db.database import async_session_factory, session_scope
from app.models.contact import Contact
from app.models.conversation import Conversation
from app.models.media_file import MediaFile
from app.models.message import Message
from app.repository.contact import ContactRepository


@pytest.mark.parametrize("load_relations", [False, True])
async def test_deleting_contact_cascades_to_conversation_message_and_media(
    load_relations: bool,
):
    now = datetime.now(UTC)
    async with session_scope() as session:
        contact = Contact(bsuid="cascade-contact", name="Cascade User")
        session.add(contact)
        await session.flush()
        contact_id = contact.id
        conversation = Conversation(
            contact_id=contact_id, last_inbound_message=now
        )
        session.add(conversation)
        await session.flush()
        conversation_id = conversation.id
        message = Message(
            conversation_id=conversation_id,
            wa_message_id="wamid-cascade",
            direction=MessageDirection.INBOUND,
            status=MessageStatusType.DELIVERED,
            message_type=MessageType.IMAGE,
            sent_at=now,
        )
        session.add(message)
        await session.flush()
        message_id = message.id
        media = MediaFile(
            message_id=message_id,
            storage_path="inbound/IMAGE/cascade.jpg",
            file_size=10,
            mime_type="image/jpeg",
            wa_media_id="media-cascade",
        )
        session.add(media)
        await session.flush()
        media_id = media.id

    async with session_scope() as session:
        statement = select(Contact).where(Contact.id == contact_id)
        if load_relations:
            statement = statement.options(
                selectinload(Contact.conversations)
                .selectinload(Conversation.messages)
                .selectinload(Message.media_file)
            )
        contact = (await session.exec(statement)).first()
        assert contact is not None
        if load_relations:
            assert len(contact.conversations) == 1
            assert len(contact.conversations[0].messages) == 1
            assert contact.conversations[0].messages[0].media_file is not None
        repository = ContactRepository(session)
        await repository.delete(contact)

    async with async_session_factory() as session:
        assert await session.get(Contact, contact_id) is None
        assert await session.get(Conversation, conversation_id) is None
        assert await session.get(Message, message_id) is None
        assert await session.get(MediaFile, media_id) is None
