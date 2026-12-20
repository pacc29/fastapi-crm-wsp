from app.models.message import Message
from app.repository.message import MessageRepository
from app.schemas.message import MessageCreate


class MessageService:
    def __init__(self, message_repository: MessageRepository) -> None:
        self.message_repository = message_repository

    async def create(self, message_create: MessageCreate) -> Message:
        message = Message.model_validate(message_create)
        return await self.message_repository.create(message)

    async def create_if_absent(self, message_create: MessageCreate) -> Message | None:
        message = Message.model_validate(message_create)
        return await self.message_repository.create_if_absent(message)

    async def get_by_wa_message_id(self, wa_message_id: str) -> Message | None:
        return await self.message_repository.get_by_wa_message_id(wa_message_id)
