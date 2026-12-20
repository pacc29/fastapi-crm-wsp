from pywa.types.others import MessageType
from sqlmodel import select

from app.db.database import async_session_factory
from app.models.contact import Contact
from app.models.message import Message
from app.services.whatsapp.inbound import process_message
from tests.helpers import make_message


async def test_inbound_accepts_one_character_name():
    msg = make_message(
        "short-name-contact",
        "short-name-message",
        message_type=MessageType.TEXT,
        with_media=False,
        name="A",
    )

    await process_message(msg)

    async with async_session_factory() as session:
        contact = (
            await session.exec(
                select(Contact).where(Contact.bsuid == "bsuid-short-name-contact")
            )
        ).one()
        message = (
            await session.exec(
                select(Message).where(Message.wa_message_id == msg.id)
            )
        ).one()
    assert contact.name == "A"
    assert message.wa_message_id == msg.id


async def test_inbound_accepts_short_wa_id():
    msg = make_message(
        "short-wa-id-contact",
        "short-wa-id-message",
        message_type=MessageType.TEXT,
        with_media=False,
        wa_id="12345678",
    )

    await process_message(msg)

    async with async_session_factory() as session:
        contact = (
            await session.exec(
                select(Contact).where(Contact.bsuid == "bsuid-short-wa-id-contact")
            )
        ).one()
        message = (
            await session.exec(
                select(Message).where(Message.wa_message_id == msg.id)
            )
        ).one()
    assert contact.wa_id == "12345678"
    assert message.wa_message_id == msg.id
