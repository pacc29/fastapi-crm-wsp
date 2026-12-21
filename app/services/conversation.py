from datetime import datetime

from app.models.conversation import Conversation
from app.repository.conversation import ConversationRepository


class ConversationService:
    def __init__(self, conversation_repository: ConversationRepository) -> None:
        self.conversation_repository = conversation_repository

    async def _close_expired_conversations(self, contact_id: int) -> None:
        await self.conversation_repository.close_expired_conversations(contact_id)

    async def get_active_conversation(self, contact_id: int) -> Conversation | None:
        await self._close_expired_conversations(contact_id)
        return await self.conversation_repository.get_active_conversation(contact_id)

    async def create(self, contact_id: int, *, at: datetime) -> Conversation:
        return await self.conversation_repository.create(
            Conversation(contact_id=contact_id, last_inbound_message=at)
        )

    async def create_if_absent(
        self, contact_id: int, *, at: datetime
    ) -> Conversation | None:
        return await self.conversation_repository.create_if_absent(
            Conversation(contact_id=contact_id, last_inbound_message=at)
        )

    async def get_or_create_active_conversation(
        self, contact_id: int, *, at: datetime
    ) -> Conversation:
        conversation = await self.get_active_conversation(contact_id)

        if conversation is None:
            conversation = await self.create_if_absent(contact_id, at=at)

        if conversation is None:
            conversation = await self.get_active_conversation(contact_id)

        if conversation is None:
            raise RuntimeError(
                f"Unable to resolve active conversation for contact {contact_id}"
            )

        if at > conversation.last_inbound_message:
            updated = await self.conversation_repository.update_last_inbound_message(
                conversation.id, at
            )
            if updated is not None:
                conversation = updated

        return conversation
