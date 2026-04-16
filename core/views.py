from django.shortcuts import render, redirect
from django.views import View
from django.http import JsonResponse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from .models import Profile, PushSubscription,RefundRequest
import json, re, requests
from django.contrib.auth.hashers import make_password
from django.db.models import Q


# ----------------- GROQ Chatbot Setup -----------------
from groq import Groq

client = Groq(api_key="API_KEY")

chat_history = [
    {"role": "system", "content": "You are a helpful assistant. Reply with short answers."}
]

def get_groq_response(user_input):
    chat_history.append({"role": "user", "content": user_input})
    chat_completion = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=chat_history,
        max_tokens=100,
        temperature=1.0
    )
    response = chat_completion.choices[0].message.content
    response = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', response)
    chat_history.append({"role": "assistant", "content": response})
    return response


# ----------------- AUTHENTICATION -----------------
def signup_view(request):
    if request.method == "POST":
        username = request.POST.get("username")
        email = request.POST.get("email")
        password = request.POST.get("password")
        location = request.POST.get("location")

        if User.objects.filter(username=username).exists():
            return render(request, "signup.html", {"error": "Username already exists"})

        user = User.objects.create(
            username=username,
            email=email,
            password=make_password(password)
        )

        # Convert coordinates to place name
        place_name = location
        if location:
            try:
                lat, lon = location.split(",")
                url = f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lon}&format=json"
                response = requests.get(url, headers={"User-Agent": "DjangoApp"})
                if response.status_code == 200:
                    data = response.json()
                    place_name = data.get("display_name", location)
            except Exception:
                pass

        Profile.objects.create(user=user, location=place_name)
        login(request, user)
        return redirect("home")
    return render(request, "signup.html")


class LoginView(View):
    def get(self, request):
        return render(request, "login.html")

    def post(self, request):
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect("home")
        else:
            return render(request, "login.html", {"error": "Invalid username or password."})


def LogoutView(request):
    logout(request)
    return redirect("login")


# ----------------- CHATBOT -----------------
class ChatbotView(View):
    def get(self, request):
        if not request.user.is_authenticated:
            return redirect("login")
        return render(request, "chatbot.html", {"username": request.user.username})

    def post(self, request):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "User not authenticated."})

        try:
            body = json.loads(request.body)
            user_input = body.get("userInput")
        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON format."})

        if not user_input:
            return JsonResponse({"error": "No user input provided."})

        try:
            bot_response = get_groq_response(user_input)
            return JsonResponse({"response": bot_response, "history": chat_history})
        except Exception as e:
            return JsonResponse({"error": f"Failed to get GROQ response: {str(e)}"})


# ----------------- HOME -----------------
@method_decorator(login_required, name='dispatch')
class HomeView(View):
    def get(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return render(request, "home.html", {"location": profile.location})


# ----------------- PUSH NOTIFICATIONS -----------------
from django.views.decorators.csrf import csrf_exempt
from .tasks import send_push_to_all

@csrf_exempt
@login_required
def save_subscription(request):
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            if request.user.is_authenticated:
                user = request.user
            else:
                user = User.objects.filter(is_superuser=True).first()
                if not user:
                    return JsonResponse({"status": "error", "message": "No user to assign subscription"}, status=400)

            token = data.get("endpoint").split("/")[-1]
            PushSubscription.objects.update_or_create(
                user=user,
                defaults={
                    "subscription_json": data,
                    "token": token
                }
            )
            print(f"[DEBUG] Saved subscription for {user.username}: {token}")
            return JsonResponse({"status": "ok"})
        except Exception as e:
            print(f"[ERROR] Failed to save subscription: {e}")
            return JsonResponse({"status": "error", "message": str(e)}, status=500)
    return JsonResponse({"status": "error", "message": "Invalid request method"}, status=405)


@login_required
@csrf_exempt
def send_push_to_self(request):
    try:
        result = send_push_to_all(title="Test Push", body="Hello from Django!")
        return JsonResponse({"message": result})
    except Exception as e:
        print("Error sending push:", e)
        return JsonResponse({"message": str(e)}, status=500)


# ----------------- AI SKIN TYPE DETECTION -----------------
from transformers import AutoProcessor, AutoModelForImageClassification
from PIL import Image
import torch

# Load Hugging Face model once globally
processor = AutoProcessor.from_pretrained("dima806/skin_types_image_detection")
model = AutoModelForImageClassification.from_pretrained("dima806/skin_types_image_detection")

def analyze_skin_type(image_file):
    """
    Uses Hugging Face model 'dima806/skin_types_image_detection' to classify skin type
    (dry, normal, oily) from an uploaded image.
    """
    try:
        image = Image.open(image_file).convert("RGB")
        inputs = processor(images=image, return_tensors="pt")

        with torch.no_grad():
            outputs = model(**inputs)
            logits = outputs.logits
            predicted_id = logits.argmax(-1).item()
            label = model.config.id2label[predicted_id].lower()

        # Map detected label directly to Profile model's SKIN_TYPES
        mapping = {
            "dry": "dry",
            "normal": "normal",
            "oily": "oily"
        }

        detected = mapping.get(label, "normal")
        print(f"[DEBUG] AI Detected Skin Type: {detected}")
        return detected

    except Exception as e:
        print("[ERROR] Skin type detection failed:", e)
        return "normal"


# ----------------- PROFILE UPDATE VIEW -----------------
@method_decorator(login_required, name='dispatch')
class UpdateSkinProfileView(View):
    def get(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return render(request, "update_skin_profile.html", {"profile": profile})

    def post(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        skin_condition = request.POST.get("skin_condition")
        additional_info = request.POST.get("additional_info")
        image_file = request.FILES.get("skin_image")

        detected_type = analyze_skin_type(image_file) if image_file else profile.skin_type

        profile.skin_type = detected_type
        profile.skin_condition = skin_condition
        profile.additional_info = additional_info
        profile.save()

        return render(request, "update_skin_profile.html", {
            "profile": profile,
            "message": f"Profile updated successfully! Detected skin type: {detected_type.capitalize()}."
        })


#-----display profile details------#


@method_decorator(login_required, name='dispatch')
class ProfileDetailView(View):
    def get(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return render(request, "profile_detail.html", {"profile": profile})
    
    
    
    
    
def doctor_signup_view(request):
    if request.method == "POST":
        username = request.POST.get("username")
        email = request.POST.get("email")
        password = request.POST.get("password")
        doctor_id = request.POST.get("doctor_id")

        if not doctor_id:
            return render(request, "doctor_signup.html", {"error": "Doctor ID is required."})

        if User.objects.filter(username=username).exists():
            return render(request, "doctor_signup.html", {"error": "Username already exists."})

        user = User.objects.create(
            username=username,
            email=email,
            password=make_password(password)
        )

        Profile.objects.create(user=user, is_doctor=True, doctor_id=doctor_id)
        login(request, user)
        return redirect("doctor_home")

    return render(request, "doctor_signup.html")


class DoctorLoginView(View):
    def get(self, request):
        return render(request, "doctor_login.html")

    def post(self, request):
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)
        if user and hasattr(user, 'profile') and user.profile.is_doctor:
            login(request, user)
            return redirect("doctor_home")
        else:
            return render(request, "doctor_login.html", {"error": "Invalid credentials or not a doctor."})

@method_decorator(login_required, name='dispatch')
class DoctorHomeView(View):
    def get(self, request):
        if not request.user.profile.is_doctor:
            return redirect("home")  # prevent normal users from accessing
        return render(request, "doctor_home.html", {"username": request.user.username})


# ----------------- MAP SEARCH VIEW -----------------
import urllib.parse
@method_decorator(login_required, name='dispatch')
class MapSearchView(View):
    template_name = "map_search.html"

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        """
        Searches for nearby places using Photon + Overpass API (OpenStreetMap).
        Photon gives base matches; Overpass enriches with phone/website/opening_hours.
        Now with fallback servers & error handling.
        """
        try:
            body = json.loads(request.body)
            lat = body.get("lat")
            lon = body.get("lon")
            query = body.get("query", "hospital").strip().lower()

            if not lat or not lon:
                return JsonResponse({"error": "Missing coordinates."}, status=400)

            # ---------- PHOTON SEARCH ----------
            photon_url = "https://photon.komoot.io/api/"
            params = {"q": query, "lat": lat, "lon": lon, "limit": 15, "lang": "en"}

            photon_resp = requests.get(photon_url, params=params, timeout=10)
            photon_data = photon_resp.json()
            photon_results = []
            for f in photon_data.get("features", []):
                props = f.get("properties", {})
                geom = f.get("geometry", {})
                coords = geom.get("coordinates", [None, None])
                lon_p, lat_p = coords
                name = props.get("name") or props.get("osm_value") or query.title()
                photon_results.append({"name": name, "lat": lat_p, "lon": lon_p})

            # ---------- OVERPASS ENRICHMENT ----------
            around_distance = 3000
            overpass_servers = [
                "https://overpass-api.de/api/interpreter",
                "https://lz4.overpass-api.de/api/interpreter",
                "https://overpass.kumi.systems/api/interpreter",
                "https://overpass.openstreetmap.fr/api/interpreter",
            ]
            overpass_query = f"""
            [out:json];
            (
              node["name"]["amenity"~"{query}"](around:{around_distance},{lat},{lon});
              node["amenity"="{query}"](around:{around_distance},{lat},{lon});
              way["amenity"~"{query}"](around:{around_distance},{lat},{lon});
              relation["amenity"~"{query}"](around:{around_distance},{lat},{lon});
            );
            out center tags;
            """

            overpass_data = None
            for server in overpass_servers:
                try:
                    print(f"[DEBUG] Trying Overpass server: {server}")
                    r = requests.get(server, params={"data": overpass_query}, timeout=15)
                    if r.status_code == 200:
                        try:
                            overpass_data = r.json()
                            print(f"[DEBUG] Overpass success from {server}")
                            break
                        except ValueError:
                            print(f"[WARNING] Invalid JSON from {server}, trying next...")
                            continue
                    else:
                        print(f"[WARNING] Overpass returned {r.status_code} from {server}")
                except Exception as ex:
                    print(f"[WARNING] Overpass failed: {ex}")
                    continue

            if not overpass_data:
                print("[WARNING] All Overpass servers failed. Falling back to Photon only.")
                return JsonResponse({"results": photon_results})

            enriched = []
            seen = set()
            for e in overpass_data.get("elements", []):
                tags = e.get("tags", {})
                name = tags.get("name", "Unknown")
                phone = tags.get("phone") or tags.get("contact:phone")
                website = tags.get("website") or tags.get("contact:website")
                hours = tags.get("opening_hours")
                lat_e = e.get("lat") or e.get("center", {}).get("lat")
                lon_e = e.get("lon") or e.get("center", {}).get("lon")

                if not lat_e or not lon_e:
                    continue

                key = (round(lat_e, 4), round(lon_e, 4))
                if key in seen:
                    continue
                seen.add(key)

                enriched.append({
                    "name": name,
                    "lat": lat_e,
                    "lon": lon_e,
                    "phone": phone or "N/A",
                    "website": website or "N/A",
                    "hours": hours or "N/A"
                })

            if not enriched:
                enriched = photon_results

            print(f"[DEBUG] Returning {len(enriched)} enriched results for '{query}'")
            return JsonResponse({"results": enriched})

        except Exception as e:
            print("[ERROR] MapSearchView (Photon+Overpass) failed:", e)
            return JsonResponse({"error": str(e)}, status=500)
        
        
        



# ----------------- LIST DOCTORS VIEW -----------------

@login_required
def doctor_list_view(request):
    doctors = Profile.objects.filter(
        is_doctor=True,
        is_doctor_approved=True
    ).select_related("user")

    return render(request, "doctor_list.html", {
        "doctors": doctors
    })


# ----------------- DOCTOR INBOX -----------------
@login_required
def doctor_inbox_view(request):

    if not request.user.profile.is_doctor:
        return redirect("home")

    # Import ChatMessage from wherever you put it
    from core.models import ChatMessage

    # Find users who messaged this doctor
    messages = ChatMessage.objects.filter(receiver=request.user)

    senders = User.objects.filter(
        id__in=messages.values_list("sender", flat=True)
    ).distinct()

    return render(request, "doctor_inbox.html", {"senders": senders})






# ----------------- REAL-TIME CHAT HELPERS -----------------

def canonical_room_name(user_a_id: int, user_b_id: int) -> str:
    """
    Generate a stable room name for any pair of users.
    Example: user 3 & user 10  →  room_3_10
    """
    a, b = sorted([int(user_a_id), int(user_b_id)])
    return f"room_{a}_{b}"


# ----------------- CHAT ROOM VIEW -----------------
from django.views import View
from django.shortcuts import get_object_or_404
from django.http import HttpResponseForbidden

@method_decorator(login_required, name='dispatch')
class ChatRoomView(View):
    """
    Renders a **one-to-one real-time chat window**
    Users: doctor ↔ patient
    URL: /chat/<other_user_id>/
    """
    template_name = "chat_room.html"

    def get(self, request, other_user_id):

        from core.models import Profile  # Ensure profile accessible

        other_user = get_object_or_404(User, id=other_user_id)

        # Prevent chatting with yourself
        if other_user.id == request.user.id:
            return HttpResponseForbidden("You cannot chat with yourself.")

      
        # Only allow Doctor to Normal User chats
        user_is_doc = hasattr(request.user, "profile") and request.user.profile.is_doctor
        other_is_doc = hasattr(other_user, "profile") and other_user.profile.is_doctor

        if user_is_doc and other_is_doc:
            return HttpResponseForbidden("Doctors cannot chat with other doctors.")

        if not user_is_doc and not other_is_doc:
            return HttpResponseForbidden("Users cannot chat with other users.")

        # Generate the stable room name
        room_name = canonical_room_name(request.user.id, other_user.id)

        return render(request, self.template_name, {
            "room_name": room_name,
            "other_user": other_user,
        })



# ----------------- DOCTOR INBOX (SEE ALL RECEIVED MESSAGES) -----------------
@login_required
def doctor_inbox_view(request):

    if not request.user.profile.is_doctor:
        return redirect("home")

    from core.models import ChatMessage

    # All messages received by this doctor
    received_messages = ChatMessage.objects.filter(
        receiver=request.user
    ).select_related("sender").order_by("-timestamp")

    # Group by sender (show only last message per user)
    conversations = {}
    for msg in received_messages:
        sender = msg.sender

        if sender.id not in conversations:
            conversations[sender.id] = {
                "sender": sender,
                "last_message": msg.message,   #  FIXED FIELD NAME
                "last_time": msg.timestamp,
            }

    return render(request, "doctor_inbox.html", {
        "conversations": conversations.values()
    })



@login_required
def user_inbox_view(request):
    """
    Shows recent conversations between USER and dOCTORS
    
    """

    # Normal users only
    if request.user.profile.is_doctor:
        return redirect("doctor_home")

    from core.models import ChatMessage

    # Get all messages involving this user
    messages = ChatMessage.objects.filter(
    Q(sender=request.user) | Q(receiver=request.user)
)


    conversations = {}

    for msg in messages:
        # Identify the doctor in this conversation
        if msg.sender != request.user and msg.sender.profile.is_doctor:
            doctor = msg.sender
        elif msg.receiver != request.user and msg.receiver and msg.receiver.profile.is_doctor:
            doctor = msg.receiver
        else:
            continue  # skip non-doctor chats

        if doctor.id not in conversations:
            conversations[doctor.id] = {
                "doctor": doctor,
                "last_message": msg.message,
                "last_time": msg.timestamp,
            }

    return render(request, "user_inbox.html", {
        "conversations": conversations.values()
    })




# ----------------- ADMIN AUTH -----------------
class AdminLoginView(View):
    def get(self, request):
        return render(request, "admin_login.html")

    def post(self, request):
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)

        if user and user.is_staff:
            login(request, user)
            return redirect("admin_dashboard")

        return render(request, "admin_login.html", {
            "error": "Invalid credentials or not an admin."
        })

def admin_logout(request):
    logout(request)
    return redirect("admin_login")



# ----------------- ADMIN DASHBOARD -----------------
from django.db.models import Q

@method_decorator(login_required, name="dispatch")
class AdminDashboardView(View):
    def get(self, request):
        if not request.user.is_staff:
            return redirect("admin_login")

        query = request.GET.get("q", "").strip()

        doctors_qs = Profile.objects.filter(is_doctor=True).select_related("user")

        if query:
            doctors_qs = doctors_qs.filter(
                Q(user__username__icontains=query) |
                Q(doctor_id__icontains=query)
            )

        context = {
            "total_users": User.objects.filter(is_staff=False).count(),
            "total_doctors": Profile.objects.filter(is_doctor=True).count(),
            "approved_doctors_count": Profile.objects.filter(
                is_doctor=True, is_doctor_approved=True
            ).count(),
            "all_doctors": doctors_qs,
            "search_query": query,
        }

        return render(request, "admin_dashboard.html", context)




@login_required
def approve_doctor(request, profile_id):
    if not request.user.is_staff:
        return redirect("admin_login")

    profile = Profile.objects.get(id=profile_id)
    profile.is_doctor_approved = True
    profile.save()

    return redirect("admin_dashboard")


@login_required
def reject_doctor(request, profile_id):
    if not request.user.is_staff:
        return redirect("admin_login")

    profile = Profile.objects.get(id=profile_id)
    profile.is_doctor = False
    profile.is_doctor_approved = False
    profile.doctor_id = None
    profile.save()

    return redirect("admin_dashboard")



@login_required
def delete_doctor(request, profile_id):
    if not request.user.is_staff:
        return redirect("admin_login")

    profile = Profile.objects.get(id=profile_id)
    profile.user.delete()  # deletes user & profile (cascade)

    return redirect("admin_dashboard")

from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.shortcuts import get_object_or_404
import json

from django.contrib.auth.models import User
from .utils import generate_agora_token
from .views import canonical_room_name   # adjust import if needed

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
import json

from .utils import generate_agora_token
from .views import canonical_room_name


@csrf_exempt
@login_required
def start_video_call_web(request):
    data = json.loads(request.body)
    doctor_id = data["doctor_id"]

    channel = canonical_room_name(request.user.id, doctor_id)
    uid = request.user.id  # 👈 UNIQUE PER USER

    token = generate_agora_token(channel, uid)

    return JsonResponse({
        "agora_app_id": settings.AGORA_APP_ID,
        "channel_name": channel,
        "agora_token": token,
        "uid": uid
    })


from .models import DoctorAccessPayment
from django.utils import timezone

@method_decorator(login_required, name="dispatch")
class AdminPaymentsView(View):
    def get(self, request):
        if not request.user.is_staff:
            return redirect("admin_login")

        payments = DoctorAccessPayment.objects.select_related("user").order_by("-paid_at")

        return render(request, "admin_payments.html", {
            "payments": payments,
            "now": timezone.now(),
        })


@method_decorator(login_required, name="dispatch")
class AdminRefundsView(View):
    def get(self, request):
        if not request.user.is_staff:
            return redirect("admin_login")

        refunds = RefundRequest.objects.select_related(
            "user", "payment"
        ).order_by("-created_at")

        return render(request, "admin_refunds.html", {
            "refunds": refunds
        })


@login_required
def approve_refund(request, refund_id):
    if not request.user.is_staff:
        return redirect("admin_login")

    refund = get_object_or_404(RefundRequest, id=refund_id)

    if refund.status != "pending":
        return redirect("admin_refunds")

    # Change status
    refund.status = "approved"
    refund.save()

    # 🔥 Remove doctor access payment
    if refund.payment:
        refund.payment.delete()

    return redirect("admin_refunds")

@login_required
def reject_refund(request, refund_id):
    if not request.user.is_staff:
        return redirect("admin_login")

    refund = get_object_or_404(RefundRequest, id=refund_id)

    if refund.status != "pending":
        return redirect("admin_refunds")

    refund.status = "rejected"
    refund.save()

    return redirect("admin_refunds")
