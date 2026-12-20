import pytest
from pywa.types.others import MessageType as WaMessageType
from sqlmodel import select

from app.common.enums.conversation import ChatType, ConversationStatus
from app.common.enums.message import MessageDirection, MessageStatus, MessageType
from app.db.database import async_session_factory
from app.models.conversation import Conversation
from app.models.message import Message
from app.services.whatsapp.inbound import process_message
from tests.helpers import make_message, media_files


@pytest.mark.parametrize(
    "message_type",
    [
        WaMessageType.REACTION,
        WaMessageType.LOCATION,
        WaMessageType.CONTACTS,
        WaMessageType.ORDER,
        WaMessageType.INTERACTIVE,
        WaMessageType.BUTTON,
        WaMessageType.REQUEST_WELCOME,
        WaMessageType.SYSTEM,
        WaMessageType.EDIT,
        WaMessageType.REVOKE,
        WaMessageType.UNKNOWN,
        WaMessageType.UNSUPPORTED,
    ],
)
async def test_non_media_message_types_are_persisted(message_type: WaMessageType):
    msg = make_message(
        f"contact-{message_type.name.lower()}",
        f"message-{message_type.name.lower()}",
        message_type=message_type,
        with_media=False,
    )

    await process_message(msg)

    async with async_session_factory() as session:
        messages = (
            await session.exec(
                select(Message).where(Message.wa_message_id == msg.id)
            )
        ).all()
    assert len(messages) == 1
    message = messages[0]
    assert message.message_type == MessageType[message_type.name]
    assert message.data is not None
    assert message.data["message"]["type"] == message_type.value
    assert media_files() == set()


async def test_inbound_maps_wa_values_to_domain_enums():
    msg = make_message(
        "enum-contact",
        "enum-message",
        message_type=WaMessageType.TEXT,
        with_media=False,
    )

    await process_message(msg)

    async with async_session_factory() as session:
        message = (
            await session.exec(
                select(Message).where(Message.wa_message_id == msg.id)
            )
        ).one()
        conversation = await session.get(Conversation, message.conversation_id)
    assert message.direction == MessageDirection.INBOUND
    assert message.status == MessageStatus.DELIVERED
    assert message.message_type == MessageType.TEXT
    assert conversation is not None
    assert conversation.chat_type == ChatType.PRIVATE
    assert conversation.status == ConversationStatus.OPEN
