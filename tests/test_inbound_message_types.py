import pytest
from pywa.types.others import MessageType
from sqlmodel import select

from app.db.database import async_session_factory
from app.models.message import Message
from app.services.whatsapp.inbound import process_message
from tests.helpers import make_message, media_files


@pytest.mark.parametrize(
    "message_type",
    [
        MessageType.REACTION,
        MessageType.LOCATION,
        MessageType.CONTACTS,
        MessageType.ORDER,
        MessageType.INTERACTIVE,
        MessageType.BUTTON,
        MessageType.REQUEST_WELCOME,
        MessageType.SYSTEM,
        MessageType.EDIT,
        MessageType.REVOKE,
        MessageType.UNKNOWN,
        MessageType.UNSUPPORTED,
    ],
)
async def test_non_media_message_types_are_persisted(message_type: MessageType):
    msg = make_message(
        f"contact-{message_type.value.lower()}",
        f"message-{message_type.value.lower()}",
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
    assert message.message_type == message_type
    assert message.data is not None
    assert message.data["message"]["type"] == message_type.value
    assert media_files() == set()
