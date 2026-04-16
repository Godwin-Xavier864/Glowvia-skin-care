# tasks.py
from celery import shared_task
import json
import requests
from google.oauth2 import service_account
from google.auth.transport.requests import Request
from .models import PushSubscription

# Path to your downloaded service account JSON
SERVICE_ACCOUNT_FILE = r"C:\Users\ASUS\Downloads\skincare-c1767-firebase-adminsdk-fbsvc-053d9b4524.json"

# Firebase project ID
PROJECT_ID = "skincare-c1767"

# FCM v1 API URL
FCM_SEND_URL = f"https://fcm.googleapis.com/v1/projects/{PROJECT_ID}/messages:send"

# Load credentials
credentials = service_account.Credentials.from_service_account_file(
    SERVICE_ACCOUNT_FILE,
    scopes=["https://www.googleapis.com/auth/firebase.messaging"]
)

def get_access_token():
    """Refresh and get OAuth2 access token from service account."""
    credentials.refresh(Request())
    return credentials.token

@shared_task
def send_push_to_all(title="Hello from Django!", body="This is a test notification."):
    subscriptions = PushSubscription.objects.all()
    successful = 0
    failed = 0

    access_token = get_access_token()
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; UTF-8"
    }

    for sub in subscriptions:
        # Make sure the subscription has a token
        token = sub.subscription_json.get("token")
        if not token:
            print(f"✗ Missing token for {sub.user.username}")
            failed += 1
            continue

        payload = {
            "message": {
                "token": token,
                "notification": {
                    "title": title,
                    "body": body,
                    "icon": "/static/favicon.png"
                },
                "webpush": {
                    "fcm_options": {
                        "link": "/"  # Open root on click
                    }
                }
            }
        }

        try:
            response = requests.post(FCM_SEND_URL, headers=headers, json=payload)
            if response.status_code == 200:
                print(f"✓ Push sent successfully to {sub.user.username}")
                successful += 1
            else:
                print(f"✗ Failed to send push to {sub.user.username}: {response.text}")
                failed += 1
        except Exception as e:
            print(f"✗ Exception for {sub.user.username}: {e}")
            failed += 1

    result = f"{successful} successful, {failed} failed"
    print(f"Push batch completed: {result}")
    return result
