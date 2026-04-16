from django.db import models
from django.contrib.auth.models import User
from datetime import timedelta
from django.utils import timezone

class Profile(models.Model):
    SKIN_TYPES = [
        ('oily', 'Oily'),
        ('dry', 'Dry'),
        ('normal', 'Normal'),
        ('combination', 'Combination'),
        ('sensitive', 'Sensitive'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE)

    skin_type = models.CharField(max_length=20, choices=SKIN_TYPES, blank=True)
    skin_condition = models.CharField(max_length=100, blank=True)
    age = models.PositiveIntegerField(null=True, blank=True)
    allergies = models.TextField(blank=True)
    additional_info = models.TextField(blank=True)
    location = models.CharField(max_length=255, blank=True, null=True)

    # Doctor flags
    is_doctor = models.BooleanField(default=False)            # doctor signup
    is_doctor_approved = models.BooleanField(default=False)  # admin approval
    doctor_id = models.CharField(max_length=50, blank=True, null=True)

    def __str__(self):
        return f"{self.user.username}'s Profile"



# ---------------- Push Subscription Model ----------------
class PushSubscription(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    subscription_json = models.JSONField()
    token = models.CharField(max_length=256, blank=True, null=True) 
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"{self.user.username}'s Push Subscription"


class ChatMessage(models.Model):
    """
    Stores one-to-one chat messages between users.
    room_name = "room_<smallID>_<bigID>"
    """
    room_name = models.CharField(max_length=255, db_index=True)
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_chat_messages")
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_chat_messages")
    message = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["timestamp"]

    def __str__(self):
        return f"{self.sender} → {self.receiver}: {self.message[:20]}"
    
    
class DoctorAccessPayment(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    amount = models.IntegerField(default=200)
    paid_at = models.DateTimeField(auto_now_add=True)

    def is_valid(self):
        return timezone.now() <= self.paid_at + timedelta(hours=24)

    def __str__(self):
        return f"{self.user.username} - ₹{self.amount}"
    
    
    
    
    

class RefundRequest(models.Model):

    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    payment = models.ForeignKey(
        DoctorAccessPayment,
        on_delete=models.CASCADE,
        related_name="refund_requests"
    )

    reason = models.TextField()
    image_proof = models.ImageField(
        upload_to="refund_proofs/",
        null=True,
        blank=True
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.status}"
