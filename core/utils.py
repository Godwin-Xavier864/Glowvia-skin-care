from .models import DoctorAccessPayment

def has_valid_doctor_access(user):
    try:
        payment = DoctorAccessPayment.objects.get(user=user)
        return payment.is_valid()
    except DoctorAccessPayment.DoesNotExist:
        return False



from agora_token_builder import RtcTokenBuilder
from django.conf import settings
import time

def generate_agora_token(channel_name, uid):
    expiration = settings.AGORA_TOKEN_EXPIRY
    current_time = int(time.time())
    privilege_expired_ts = current_time + expiration

    token = RtcTokenBuilder.buildTokenWithUid(
        settings.AGORA_APP_ID,
        settings.AGORA_APP_CERTIFICATE,
        channel_name,
        uid,
        1,  # ROLE_PUBLISHER
        privilege_expired_ts
    )

    return token
