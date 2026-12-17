
from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve
from rest_framework.routers import DefaultRouter

from catalog.views import (
    BranchViewSet,
    BusinessView,
    CategoryViewSet,
    EnquiryViewSet,
    FCMDeviceTokenView,
    ProductViewSet,
    ReviewViewSet,
    SlideViewSet,
)

router = DefaultRouter(trailing_slash=False)

router.register("slides", SlideViewSet)
router.register("categories", CategoryViewSet)
router.register("products", ProductViewSet)
router.register("branches", BranchViewSet)
router.register("enquiries", EnquiryViewSet)
router.register("reviews", ReviewViewSet)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/business", BusinessView.as_view(), name="business"),
    path("api/notifications/device-token", FCMDeviceTokenView.as_view(), name="fcm_device_token"),
    path("api/", include(router.urls)),
    path("api/auth/", include("catalog.auth_urls")),
]

# Serve media files
urlpatterns += [
    re_path(
        r"^media/(?P<path>.*)$",
        serve,
        {"document_root": settings.MEDIA_ROOT},
    ),
]
