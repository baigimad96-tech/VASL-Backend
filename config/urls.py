from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from catalog.views import (
    BranchViewSet,
    BusinessView,
    CategoryViewSet,
    EnquiryViewSet,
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
    path("api/", include(router.urls)),
    path("api/auth/", include("catalog.auth_urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
