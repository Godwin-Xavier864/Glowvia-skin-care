import json
from datetime import timedelta

from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth.models import User
from django.utils import timezone

from .models import ChatMessage, DoctorAccessPayment, Profile


class ChatConsumer(AsyncWebsocketConsumer):

    # ======================================================
    # CONNECT
    # ======================================================
    async def connect(self):
        user = self.scope.get("user")

        # 🔐 Must be authenticated
        if not user or not user.is_authenticated:
            await self.close()
            return

        self.room_name = self.scope["url_route"]["kwargs"]["room_name"]
        self.group_name = f"chat_{self.room_name}"

        # 🧠 Validate room format
        try:
            _, uid1, uid2 = self.room_name.split("_")
            uid1, uid2 = int(uid1), int(uid2)
        except Exception:
            await self.close()
            return

        if user.id not in (uid1, uid2):
            await self.close()
            return

        # 👤 Role check
        is_doctor = await self.is_doctor_user(user)

        # 💳 Payment required for non-doctor
        if not is_doctor:
            has_access = await self.has_valid_access(user)
            if not has_access:
                await self.accept()
                await self.send(json.dumps({
                    "type": "error",
                    "code": "PAYMENT_REQUIRED",
                    "message": "Pay ₹200 to access doctor chat"
                }))
                await self.close()
                return

        # ✅ Join room
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        # 📜 Send chat history
        messages = await self.get_history(self.room_name)
        await self.send(json.dumps({
            "type": "history",
            "messages": messages
        }))

    # ======================================================
    # DISCONNECT
    # ======================================================
    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.group_name,
            self.channel_name
        )

    # ======================================================
    # RECEIVE
    # ======================================================
    async def receive(self, text_data):
        data = json.loads(text_data)
        msg_type = data.get("type")

        # ==================================================
        # 📹 VIDEO CALL SIGNALING (RELAY ONLY)
        # ==================================================
        if msg_type in (
            "video_call_request",
            "video_call_accept",
            "video_call_reject",
            "video_call_start",   # 🔥 Agora payload
        ):
            await self.channel_layer.group_send(
                self.group_name,
                {
                    "type": "signal.message",
                    "data": data,
                    "sender_id": self.scope["user"].id,
                }
            )
            return

        # ==================================================
        # 💬 TEXT MESSAGE
        # ==================================================
        message_text = data.get("message", "").strip()
        if not message_text:
            return

        user = self.scope["user"]

        _, uid1, uid2 = self.room_name.split("_")
        uid1, uid2 = int(uid1), int(uid2)
        receiver_id = uid2 if user.id == uid1 else uid1

        msg = await self.store_message(
            self.room_name,
            user.id,
            receiver_id,
            message_text
        )

        await self.channel_layer.group_send(
            self.group_name,
            {
                "type": "chat.message",
                "payload": {
                    "id": msg.id,
                    "sender_id": user.id,
                    "sender_username": user.username,
                    "receiver_id": receiver_id,
                    "message": msg.message,
                    "timestamp": msg.timestamp.isoformat(),
                }
            }
        )

    # ======================================================
    # GROUP EVENT HANDLERS
    # ======================================================

    async def chat_message(self, event):
        await self.send(json.dumps({
            "type": "message",
            "message": event["payload"]
        }))

    async def signal_message(self, event):
        """
        🔁 Relay signaling messages AS-IS
        """
        await self.send(json.dumps({
            **event["data"],
            "sender_id": event["sender_id"],
        }))

    # ======================================================
    # DATABASE HELPERS
    # ======================================================

    @database_sync_to_async
    def is_doctor_user(self, user):
        try:
            return user.profile.is_doctor
        except Profile.DoesNotExist:
            return False

    @database_sync_to_async
    def has_valid_access(self, user):
        try:
            p = DoctorAccessPayment.objects.get(user=user)
            return timezone.now() <= p.paid_at + timedelta(hours=24)
        except DoctorAccessPayment.DoesNotExist:
            return False

    @database_sync_to_async
    def store_message(self, room, sender_id, receiver_id, text):
        sender = User.objects.get(id=sender_id)
        receiver = User.objects.get(id=receiver_id)
        return ChatMessage.objects.create(
            room_name=room,
            sender=sender,
            receiver=receiver,
            message=text
        )

    @database_sync_to_async
    def get_history(self, room):
        msgs = (
            ChatMessage.objects
            .filter(room_name=room)
            .order_by("-timestamp")[:50]
        )
        return [{
            "id": m.id,
            "sender_id": m.sender.id,
            "sender_username": m.sender.username,
            "receiver_id": m.receiver.id,
            "message": m.message,
            "timestamp": m.timestamp.isoformat(),
        } for m in reversed(msgs)]
