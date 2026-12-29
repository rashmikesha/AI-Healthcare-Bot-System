from django.urls import path
from . import views

app_name = "triage"
urlpatterns = [
    path("", views.landing, name="home"),
    path("chat/", views.chat_page, name="chat"),
    path("find-care/", views.find_care, name="find_care"),
    path("levels/", views.safety, name="safety"),
    path("language/", views.set_language, name="set_language"),
    path("api/chat/", views.api_chat, name="api_chat"),
    path("api/facilities/", views.api_facilities, name="api_facilities"),
    path("evaluation/", views.evaluation, name="evaluation"),
    # Auth & History
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("history/", views.history_view, name="history"),
]