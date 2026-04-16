from django.urls import path, include
from django.shortcuts import redirect
from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static


# ---------- DOCTOR VIEWS ----------
from core.views import (
    doctor_signup_view,
    DoctorLoginView,
    DoctorHomeView,
)

# ---------- API VIEWS ----------
from core.api_views import (
    SignupAPI,
    LoginAPI,
    LogoutAPI,
    ChatbotAPI,
    HomeAPI,
    SaveSubscriptionAPI,
    SendPushAPI,
    UpdateProfileAPI,
    ProfileDetailAPI,
    DoctorListAPI,
    ChatHistoryAPI,
    UserInboxAPI,
    SendMessageAPI,
    DailySkincareRoutineAPI,
    DailyDietPlanSuggestionAPI,
    DummyDoctorPaymentAPI,
    StartVideoCallAPI,
    map_search_api,
    RequestRefundAPI,
    
)

# ---------- USER VIEWS ----------
from core.views import (
    signup_view,
    LoginView,
    LogoutView,
    HomeView,
    ChatbotView,
    ProfileDetailView,
    UpdateSkinProfileView,
    save_subscription,
    send_push_to_self,
    MapSearchView,
    doctor_list_view,
    ChatRoomView,
    doctor_inbox_view,
    user_inbox_view,
     AdminLoginView,
    AdminDashboardView,
    admin_logout,
    approve_doctor,
    reject_doctor,
    delete_doctor,
    start_video_call_web,
    AdminPaymentsView,
    AdminRefundsView,
    approve_refund,
    reject_refund
)


urlpatterns = [
    path('', lambda request: redirect('api_home')),
    # path('django-admin/', admin.site.urls),

    # ---------- AUTH ----------
    path('signup/', signup_view, name='signup'),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView, name='logout'),

    path('api/signup/', SignupAPI.as_view(), name='api_signup'),
    path('api/login/', LoginAPI.as_view(), name='api_login'),
    path('api/logout/', LogoutAPI.as_view(), name='api_logout'),

    # ---------- HOME & CHATBOT ----------
    path('home/', HomeView.as_view(), name='home'),
    path('chat/', ChatbotView.as_view(), name='chatbot'),
    
    #---------------ADMIN----------------------
    path("admin-login/", AdminLoginView.as_view(), name="admin_login"),
    path("admin-dashboard/", AdminDashboardView.as_view(), name="admin_dashboard"),
    path("admin-logout/", admin_logout, name="admin_logout"),
    path("admin/approve-doctor/<int:profile_id>/", approve_doctor, name="approve_doctor"),
    path("admin/reject-doctor/<int:profile_id>/", reject_doctor, name="reject_doctor"),
    path("admin/delete-doctor/<int:profile_id>/", delete_doctor, name="delete_doctor"),
    path("admin/payments/", AdminPaymentsView.as_view(), name="admin_payments"),
    path("admin/refunds/", AdminRefundsView.as_view(), name="admin_refunds"),
path("admin/refund/approve/<int:refund_id>/", approve_refund, name="approve_refund"),
path("admin/refund/reject/<int:refund_id>/", reject_refund, name="reject_refund"),


    path('api/home/', HomeAPI.as_view(), name='api_home'),
    path('api/chat/', ChatbotAPI.as_view(), name='api_chat'),
    path("api/map-search/", map_search_api, name="map_search_api"),
    
    #--------Chat------------------------
    path("api/doctors/", DoctorListAPI.as_view()),
    path("api/chat/inbox/", UserInboxAPI.as_view()),
    path("api/chat/<int:doctor_id>/", ChatHistoryAPI.as_view()),
    path("api/chat/send/", SendMessageAPI.as_view()),
    path("api/pay/",DummyDoctorPaymentAPI.as_view(),name="dummy-doctor-payment"),
    path("api/start-video-call/",StartVideoCallAPI.as_view(), name="start_video_call_api"),
    path("api/request-refund/", RequestRefundAPI.as_view(), name="request_refund"),



    # ---------- PROFILE ----------
    path('profile/', ProfileDetailView.as_view(), name='profile'),
    path('profile/update/', UpdateSkinProfileView.as_view(), name='profile_update'),

    path('api/profile/', ProfileDetailAPI.as_view(), name='api_profile_detail'),
    path('api/profile/update/', UpdateProfileAPI.as_view(), name='api_profile_update'),
     path("api/daily-skincare/", DailySkincareRoutineAPI.as_view()),
     path("api/daily-diet-plan/", DailyDietPlanSuggestionAPI.as_view(), name="api_daily_diet_plan"),

    # ---------- PUSH ----------
    path('save-subscription/', save_subscription, name='save_subscription'),
    path('send-push-to-self/', send_push_to_self, name='send_push'),

    path('api/save-subscription/', SaveSubscriptionAPI.as_view(), name='api_save_subscription'),
    path('api/send-push-to-self/', SendPushAPI.as_view(), name='api_send_push_to_self'),

    # ---------- DOCTOR ----------
    path('doctor/signup/', doctor_signup_view, name='doctor_signup'),
    path('doctor/login/', DoctorLoginView.as_view(), name='doctor_login'),
    path('doctor/home/', DoctorHomeView.as_view(), name='doctor_home'),
    path("doctors/", doctor_list_view, name="doctor_list"),
 

    # ---------- MAP ----------
    path('map-search/', MapSearchView.as_view(), name='map_search'),


     path("chat/<int:other_user_id>/", ChatRoomView.as_view(), name="chat_room"),
     path("start-video-call/", start_video_call_web, name="start_video_call_web"),

     
     path("doctor/inbox/", doctor_inbox_view, name="doctor_inbox"),
     path("my-chats/", user_inbox_view, name="user_inbox"),


]+ static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
