

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from .models import Profile, PushSubscription
from .tasks import send_push_to_all
import requests, re, torch
from PIL import Image
from transformers import AutoProcessor, AutoModelForImageClassification
from groq import Groq
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions
from django.db.models import Q
from django.shortcuts import get_object_or_404
from core.models import ChatMessage,RefundRequest

from datetime import datetime



# ----------------- GROQ Chatbot Setup -----------------
client = Groq(api_key="API_KEY")

# Remove global chat_history and make it per-user or per-session
user_chat_histories = {}

def get_groq_response(user_input, user_id=None):
    """
    Get response from Groq API with user-specific chat history
    """
    try:
        # Initialize or get user's chat history
        if user_id not in user_chat_histories:
            user_chat_histories[user_id] = [
                {"role": "system", "content": "You are a helpful skin care assistant. Provide helpful advice about skin care, routines, products, and skin conditions. Keep responses concise and practical."}
            ]
        
        chat_history = user_chat_histories[user_id]
        
        # Add user message to history
        chat_history.append({"role": "user", "content": user_input})
        
        # Call Groq API
        chat_completion = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=chat_history,
            max_tokens=150,
            temperature=0.7
        )
        
        response = chat_completion.choices[0].message.content
        
        # Format response 
        response = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', response)
        
        # Add assistant response to history
        chat_history.append({"role": "assistant", "content": response})
        
        # Keep only last 10 messages to prevent history from growing too large
        if len(chat_history) > 10:
            chat_history = [chat_history[0]] + chat_history[-9:]
            user_chat_histories[user_id] = chat_history
        
        return response
        
    except Exception as e:
        print(f"Groq API error: {e}")
        return "I'm sorry, I'm having trouble connecting to my knowledge base right now. Please try again later."

# ----------------- CSRF-EXEMPT Signup & Login -----------------
@method_decorator(csrf_exempt, name='dispatch')
class SignupAPI(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        username = request.data.get("username")
        email = request.data.get("email")
        password = request.data.get("password")
        location = request.data.get("location")  # format "lat,lon"

        if not username or not password:
            return Response({"error": "Username and password required"}, status=400)

        if User.objects.filter(username=username).exists():
            return Response({"error": "Username already exists"}, status=400)

        user = User.objects.create(
            username=username,
            email=email,
            password=make_password(password)
        )

        place_name = "Unknown Location"
        if location:
            try:
                lat, lon = location.split(",")
                url = f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lon}&format=json"
                resp = requests.get(url, headers={"User-Agent": "DjangoApp"})
                if resp.status_code == 200:
                    place_name = resp.json().get("display_name", place_name)
            except Exception:
                pass

        Profile.objects.create(user=user, location=place_name)
        login(request, user)
        return Response({
    "message": "Signup successful",
    "user": {
        "id": user.id,
        "username": user.username
    }
})


@method_decorator(csrf_exempt, name='dispatch')
class LoginAPI(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        username = request.data.get("username")
        password = request.data.get("password")
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return Response({
    "message": "Login successful",
    "user": {
        "id": user.id,
        "username": user.username
    }
})

        return Response({"error": "Invalid username or password"}, status=401)

# ----------------- Logout -----------------
@method_decorator(csrf_exempt, name='dispatch')
class LogoutAPI(APIView):
    def post(self, request):
        logout(request)
        return Response({"message": "Logged out successfully"})
    
    
 # ----------------- Skin Disease Analysis -----------------

from transformers import AutoImageProcessor, AutoModelForImageClassification
from PIL import Image
import torch

disease_processor = None
disease_model = None

def get_skin_disease_model():
    global disease_processor, disease_model

    if disease_processor is None or disease_model is None:
        try:
            disease_processor = AutoImageProcessor.from_pretrained(
                "Jayanth2002/dinov2-base-finetuned-SkinDisease"
            )
            disease_model = AutoModelForImageClassification.from_pretrained(
                "Jayanth2002/dinov2-base-finetuned-SkinDisease"
            )
            disease_model.eval()
        except Exception as e:
            print(f"Error loading skin disease model: {e}")
            return None, None

    return disease_processor, disease_model



def analyze_skin_disease(image_file):
    try:
        processor, model = get_skin_disease_model()
        if processor is None or model is None:
            return "model_not_loaded"

        image = Image.open(image_file).convert("RGB")
        inputs = processor(images=image, return_tensors="pt")

        with torch.no_grad():
            outputs = model(**inputs)
            predicted_id = outputs.logits.argmax(-1).item()
            label = model.config.id2label[predicted_id]

        return label.lower()

    except Exception as e:
        print(f"Skin disease analysis error: {e}")
        return "analysis_failed"
   
    


# ----------------- Chatbot -----------------
@method_decorator(csrf_exempt, name='dispatch')
class ChatbotAPI(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        try:
            user_input = (
                request.data.get("userInput")
                or request.POST.get("userInput")
            )

            image_file = request.FILES.get("skin_image")

            if not user_input and not image_file:
                return Response(
                    {"error": "No input or image provided"},
                    status=400
                )

            if request.user.is_authenticated:
                user_id = request.user.id
            else:
                user_id = request.session.session_key

            # IMAGE + DISEASE ANALYSIS
            if image_file:
                detected_disease = analyze_skin_disease(image_file)

                prompt = f"""
User uploaded a skin image.

Detected condition (AI vision model): {detected_disease}

User message: {user_input or "Explain what this condition could be and give safe skin care advice."}

Rules:
- Do NOT give medical diagnosis
- Mention this is informational only
- Suggest seeing a dermatologist if severe
"""

                bot_response = get_groq_response(prompt, user_id)

                return Response({
                    "response": bot_response,
                    "type": "skin_disease_analysis",
                    "detected_disease": detected_disease,
                    "status": "success"
                })

            # 💬 TEXT-ONLY CHAT
            bot_response = get_groq_response(user_input, user_id)

            return Response({
                "response": bot_response,
                "type": "text_chat",
                "status": "success"
            })

        except Exception as e:
            print(f"Chatbot API error: {str(e)}")
            return Response(
                {"error": f"Chatbot service unavailable: {str(e)}"},
                status=500
            )



# ----------------- Home -----------------
from rest_framework.authentication import SessionAuthentication

class HomeAPI(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)

        return Response({
            "username": request.user.username,
            "location": profile.location
        })


# ----------------- Push Notifications -----------------
@method_decorator(csrf_exempt, name='dispatch')
class SaveSubscriptionAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            data = request.data
            user = request.user
            token = data.get("endpoint", "").split("/")[-1]
            PushSubscription.objects.update_or_create(
                user=user,
                defaults={"subscription_json": data, "token": token}
            )
            return Response({"status": "ok"})
        except Exception as e:
            return Response({"error": str(e)}, status=500)

@method_decorator(csrf_exempt, name='dispatch')
class SendPushAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            result = send_push_to_all(title="Test Push", body="Hello from Django!")
            return Response({"message": result})
        except Exception as e:
            return Response({"error": str(e)}, status=500)

# ----------------- Skin Type Analysis -----------------
processor = None
model = None

def get_skin_model():
    """
    Lazy loading of skin analysis model
    """
    global processor, model
    if processor is None or model is None:
        try:
            processor = AutoProcessor.from_pretrained("dima806/skin_types_image_detection")
            model = AutoModelForImageClassification.from_pretrained("dima806/skin_types_image_detection")
        except Exception as e:
            print(f"Error loading skin model: {e}")
    return processor, model

def analyze_skin_type(image_file):
    try:
        processor, model = get_skin_model()
        if processor is None or model is None:
            return "model_not_loaded"
        
        image = Image.open(image_file).convert("RGB")
        inputs = processor(images=image, return_tensors="pt")
        with torch.no_grad():
            outputs = model(**inputs)
            predicted_id = outputs.logits.argmax(-1).item()
            label = model.config.id2label[predicted_id].lower()
        return label
    except Exception as e:
        print(f"Skin analysis error: {e}")
        return "analysis_failed"



@method_decorator(csrf_exempt, name='dispatch')
class UpdateProfileAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            profile, _ = Profile.objects.get_or_create(user=request.user)

            #  Read inputs
            skin_condition = request.data.get("skin_condition")
            additional_info = request.data.get("additional_info")
            location = request.data.get("location")  # ✅ NEW
            image_file = request.FILES.get("skin_image")

            detected_type = None

            #  Skin type detection from image
            if image_file:
                detected_type = analyze_skin_type(image_file)
                if detected_type not in ["model_not_loaded", "analysis_failed"]:
                    profile.skin_type = detected_type

            #  Update profile fields safely
            if skin_condition is not None:
                profile.skin_condition = skin_condition

            if additional_info is not None:
                profile.additional_info = additional_info

            if location:  #  SAVE LOCATION
                profile.location = location

            profile.save()

            #  Response
            response_data = {
                "message": "Profile updated successfully",
                "username": request.user.username,
                "location": profile.location,
                "skin_type": profile.skin_type,
                "skin_condition": profile.skin_condition,
            }

            if detected_type:
                response_data["detected_skin_type"] = detected_type
                response_data["skin_analysis"] = (
                    f"Detected skin type: {detected_type}"
                    if detected_type not in ["model_not_loaded", "analysis_failed"]
                    else "Skin analysis unavailable"
                )

            return Response(response_data)

        except Exception as e:
            print(f"Update profile error: {e}")
            return Response(
                {"error": "Profile update failed"},
                status=500
            )


@method_decorator(csrf_exempt, name='dispatch')
class ProfileDetailAPI(APIView):
    permission_classes = [permissions.AllowAny]  # Changed to AllowAny for testing

    def get(self, request):
        if not request.user.is_authenticated:
            return Response({"error": "Authentication required"}, status=401)
            
        try:
            profile, _ = Profile.objects.get_or_create(user=request.user)
            return Response({
                "username": request.user.username,
                "location": profile.location,
                "skin_type": profile.skin_type,
                "skin_condition": profile.skin_condition,
                "additional_info": profile.additional_info
            })
        except Exception as e:
            return Response({"error": str(e)}, status=500)
        
        
        
#-----------Dummy Payment-----------------------------
# utils.py (or inside views file)
from .models import DoctorAccessPayment

def has_valid_doctor_access(user):
    try:
        payment = DoctorAccessPayment.objects.get(user=user)
        return payment.is_valid()
    except DoctorAccessPayment.DoesNotExist:
        return False


from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from .models import DoctorAccessPayment

class DummyDoctorPaymentAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        DoctorAccessPayment.objects.update_or_create(
            user=request.user,
            defaults={"paid_at": timezone.now(), "amount": 200}
        )

        return Response({
            "message": "Payment successful",
            "access_valid_for_hours": 24
        })
        
        

        
        
        
from .utils import has_valid_doctor_access

class DoctorListAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):

        if not has_valid_doctor_access(request.user):
            return Response(
                {"error": "Pay ₹200 to access doctors for 24 hours"},
                status=402
            )

        doctors = Profile.objects.filter(
    is_doctor=True,
    is_doctor_approved=True
).select_related("user")


        data = [{
            "id": d.user.id,
            "username": d.user.username,
            "doctor_id": d.doctor_id,
        } for d in doctors]

        return Response({"doctors": data})


class UserInboxAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):

        if request.user.profile.is_doctor:
            return Response(
                {"error": "Doctors cannot access user inbox"},
                status=403
            )

        if not has_valid_doctor_access(request.user):
            return Response(
                {"error": "Pay ₹200 to access chat for 24 hours"},
                status=402
            )

        messages = ChatMessage.objects.filter(
            Q(sender=request.user) | Q(receiver=request.user)
        ).select_related("sender", "receiver").order_by("-timestamp")

        conversations = {}

        for msg in messages:
            doctor = None
            if msg.sender != request.user and msg.sender.profile.is_doctor:
                doctor = msg.sender
            elif msg.receiver != request.user and msg.receiver.profile.is_doctor:
                doctor = msg.receiver

            if doctor and doctor.id not in conversations:
                conversations[doctor.id] = {
                    "doctor_id": doctor.id,
                    "doctor_name": doctor.username,
                    "last_message": msg.message,
                    "last_time": msg.timestamp.isoformat(),
                }

        return Response({"conversations": list(conversations.values())})


class ChatHistoryAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, doctor_id):

        if not has_valid_doctor_access(request.user):
            return Response(
                {"error": "Chat access expired. Please pay ₹200"},
                status=402
            )

        doctor = get_object_or_404(User, id=doctor_id)

        if not doctor.profile.is_doctor:
            return Response({"error": "Target user is not a doctor"}, status=400)

        room_name = canonical_room_name(request.user.id, doctor.id)

        messages = ChatMessage.objects.filter(
            room_name=room_name
        ).order_by("timestamp")

        data = [{
            "sender": m.sender.username,
            "message": m.message,
            "timestamp": m.timestamp.isoformat(),
            "is_me": m.sender == request.user
        } for m in messages]

        return Response({"room": room_name, "messages": data})


def canonical_room_name(user_a_id: int, user_b_id: int) -> str:
    a, b = sorted([int(user_a_id), int(user_b_id)])
    return f"room_{a}_{b}"


@method_decorator(csrf_exempt, name="dispatch")
class SendMessageAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):

        if not has_valid_doctor_access(request.user):
            return Response(
                {"error": "Pay ₹200 to send messages"},
                status=402
            )

        doctor_id = request.data.get("doctor_id")
        message = request.data.get("message")

        if not message:
            return Response({"error": "Message required"}, status=400)

        doctor = get_object_or_404(User, id=doctor_id)

        if not doctor.profile.is_doctor:
            return Response({"error": "Receiver is not a doctor"}, status=400)

        room_name = canonical_room_name(request.user.id, doctor.id)

        ChatMessage.objects.create(
            room_name=room_name,
            sender=request.user,
            receiver=doctor,
            message=message
        )

        return Response({"status": "sent", "room": room_name})




def get_season_from_month(month: int):
    if month in [3, 4, 5]:
        return "summer"
    elif month in [6, 7, 8, 9]:
        return "monsoon"
    elif month in [10, 11]:
        return "autumn"
    elif month in [12, 1]:
        return "winter"
    elif month == 2:
        return "late winter"
    return "general"


def build_skincare_prompt(profile):
    month = datetime.now().month
    season = get_season_from_month(month)

    skin_type = profile.skin_type or "normal"
    skin_condition = profile.skin_condition or "none"
    location = profile.location or "India"

    return f"""
You are a professional dermatologist AI.

Create a DAILY skincare routine for separate day and night based on:
- Skin type: {skin_type}
- Skin conditions: {skin_condition}
- Season: {season}
- Location: {location}

Rules:
- Keep routine practical and affordable
- No medical claims
- Avoid brand names
- Use bullet points
- Separate Morning, Afternoon, Night
- Add 2–3 seasonal care tips
- Mention ingredient types instead of products
-Give personalized diet plans also

Return clean HTML with <b> headings and <ul> lists.
"""


def build_daily_diet_prompt(skin_type: str, skin_condition: str):
    skin_type = skin_type or "normal"
    skin_condition = skin_condition or "none"

    return f"""
You are a professional skin-health nutrition assistant.

Create a practical DAILY diet plan personalized for:
- Skin type: {skin_type}
- Skin condition: {skin_condition}

Rules:
- Keep it affordable and easy to follow
- Include Morning, Breakfast, Lunch, Evening Snack, Dinner
- Add hydration guidance for the day
- Suggest foods to prefer and foods to limit
- Avoid medical claims and diagnosis
- Keep the response concise with clear bullets

Return clean HTML with <b> headings and <ul> lists.
"""


@method_decorator(csrf_exempt, name="dispatch")
class DailySkincareRoutineAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        try:
            profile = request.user.profile

            prompt = build_skincare_prompt(profile)

            ai_response = get_groq_response(
                user_input=prompt,
                user_id=f"skincare_{request.user.id}"
            )

            return Response({
                "season": get_season_from_month(datetime.now().month),
                "skin_type": profile.skin_type,
                "skin_condition": profile.skin_condition,
                "routine_html": ai_response
            })

        except Exception as e:
            return Response({"error": str(e)}, status=500)


@method_decorator(csrf_exempt, name="dispatch")
class DailyDietPlanSuggestionAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            profile = request.user.profile
            skin_type = request.data.get("skin_type") or profile.skin_type or "normal"
            skin_condition = request.data.get("skin_condition") or profile.skin_condition or "none"

            prompt = build_daily_diet_prompt(
                skin_type=skin_type,
                skin_condition=skin_condition,
            )

            ai_response = get_groq_response(
                user_input=prompt,
                user_id=f"diet_{request.user.id}"
            )

            return Response({
                "skin_type": skin_type,
                "skin_condition": skin_condition,
                "diet_plan_html": ai_response
            })
        except Exception as e:
            return Response({"error": str(e)}, status=500)


from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions
from django.shortcuts import get_object_or_404

from .utils import generate_agora_token
from django.conf import settings
from rest_framework.authentication import SessionAuthentication

class CsrfExemptSessionAuthentication(SessionAuthentication):
    def enforce_csrf(self, request):
        return  # 🔥 disables CSRF check
class StartVideoCallAPI(APIView):
    authentication_classes = [CsrfExemptSessionAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        # 🔐 Payment check (only for non-doctors if needed)
        if not has_valid_doctor_access(request.user):
            return Response(
                {"error": "Video call access expired. Please pay ₹200"},
                status=402
            )

        doctor_id = request.data.get("doctor_id")
        if not doctor_id:
            return Response({"error": "doctor_id required"}, status=400)

        doctor = get_object_or_404(User, id=doctor_id)

        if not hasattr(doctor, "profile") or not doctor.profile.is_doctor:
            return Response(
                {"error": "Target user is not a doctor"},
                status=400
            )

        # SAME CHANNEL FOR BOTH
        channel_name = canonical_room_name(request.user.id, doctor.id)

        #  UNIQUE UID PER USER
        uid = request.user.id

        # TOKEN GENERATED PER USER
        token = generate_agora_token(channel_name, uid)

        return Response({
            "channel_name": channel_name,
            "agora_app_id": settings.AGORA_APP_ID,
            "agora_token": token,
            "uid": uid,
            "expires_in": settings.AGORA_TOKEN_EXPIRY,
        })




import json
import random
import requests

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required


def generate_random_phone():
    """Generate a random 10-digit Indian-style phone number starting with 9 or 8"""
    start = random.choice(["9", "8"])
    return start + "".join(str(random.randint(0, 9)) for _ in range(9))


@csrf_exempt
@login_required   
def map_search_api(request):
    """
    POST /api/map-search/
    {
        "lat": 11.0168,
        "lon": 76.9558,
        "query": "hospital"
    }
    """

    if request.method != "POST":
        return JsonResponse({"error": "POST method required"}, status=405)

    # ---------- PARSE BODY ----------
    try:
        body = json.loads(request.body.decode("utf-8"))
    except ValueError:
        return JsonResponse({"error": "Invalid JSON body"}, status=400)

    lat = body.get("lat")
    lon = body.get("lon")
    query = (body.get("query") or "hospital").strip().lower()

    if lat is None or lon is None:
        return JsonResponse(
            {"error": "Latitude and longitude are required"},
            status=400,
        )

    # ---------- OVERPASS QUERY ----------
    around_distance = 3000  # meters

    overpass_query = f"""
    [out:json];
    (
      node["amenity"~"{query}"](around:{around_distance},{lat},{lon});
      way["amenity"~"{query}"](around:{around_distance},{lat},{lon});
      relation["amenity"~"{query}"](around:{around_distance},{lat},{lon});
    );
    out center tags;
    """

    overpass_servers = [
        "https://overpass-api.de/api/interpreter",
        "https://lz4.overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass.openstreetmap.fr/api/interpreter",
    ]

    overpass_data = None

    for server in overpass_servers:
        try:
            r = requests.get(
                server,
                params={"data": overpass_query},
                timeout=20,
            )
            if r.status_code != 200:
                continue
            try:
                overpass_data = r.json()
                break
            except ValueError:
                continue
        except requests.RequestException:
            continue

    if not overpass_data:
        # Overpass unavailable – return empty list, NOT an error
        return JsonResponse({"results": []}, status=200)

    # ---------- PROCESS RESULTS ----------
    results = []
    seen = set()

    for e in overpass_data.get("elements", []):
        tags = e.get("tags") or {}

        lat_e = e.get("lat")
        lon_e = e.get("lon")

        center = e.get("center") or {}
        lat_e = lat_e or center.get("lat")
        lon_e = lon_e or center.get("lon")

        if lat_e is None or lon_e is None:
            continue

        key = (round(lat_e, 4), round(lon_e, 4))
        if key in seen:
            continue
        seen.add(key)

        phone = (
            tags.get("phone")
            or tags.get("contact:phone")
            or generate_random_phone()
        )

        results.append({
            "name": tags.get("name", query.title()),
            "lat": lat_e,
            "lon": lon_e,
            "phone": phone,
            "website": (
                tags.get("website")
                or tags.get("contact:website")
                or "N/A"
            ),
            "hours": tags.get("opening_hours") or "N/A",
        })

    return JsonResponse({"results": results}, status=200)




@method_decorator(csrf_exempt, name="dispatch")
class RequestRefundAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):

        reason = request.data.get("reason")
        image_file = request.FILES.get("image_proof")

        if not reason:
            return Response(
                {"error": "Refund reason is required"},
                status=400
            )

        # Check if user has paid
        try:
            payment = DoctorAccessPayment.objects.get(user=request.user)
        except DoctorAccessPayment.DoesNotExist:
            return Response(
                {"error": "No payment found to refund"},
                status=400
            )

        # Prevent multiple pending refund requests
        existing = RefundRequest.objects.filter(
            user=request.user,
            payment=payment,
            status="pending"
        ).exists()

        if existing:
            return Response(
                {"error": "You already have a pending refund request"},
                status=400
            )

        refund = RefundRequest.objects.create(
            user=request.user,
            payment=payment,
            reason=reason,
            image_proof=image_file
        )

        return Response({
            "message": "Refund request submitted successfully",
            "refund_id": refund.id,
            "status": refund.status
        })
