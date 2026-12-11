from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .serializers import LoginSerializer
from .views import CurrentUserView, LogoutView, SignupView

urlpatterns = [
    path("signup", SignupView.as_view(), name="signup"),
    path("login", TokenObtainPairView.as_view(serializer_class=LoginSerializer), name="login"),
    path("refresh", TokenRefreshView.as_view(), name="token_refresh"),
    path("logout", LogoutView.as_view(), name="logout"),
    path("me", CurrentUserView.as_view(), name="current_user"),
]
