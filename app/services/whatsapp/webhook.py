from pywa_async.client import WhatsApp
from pywa_async.types.message import Message as MessageAsync

from app.services.whatsapp.inbound import process_message


def register_handlers(wa: WhatsApp) -> None:
    @wa.on_message()
    async def handle_message(client: WhatsApp, msg: MessageAsync):
        await process_message(msg)
