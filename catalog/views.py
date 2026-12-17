from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    Business,
    Branch,
    Category,
    Enquiry,
    EnquiryMessage,
    FCMDeviceToken,
    Product,
    Review,
    Slide,
)
from .permissions import EnquiryPermission, IsAdminOrReadOnly, ReviewPermission
from .serializers import (
    BranchSerializer,
    BusinessSerializer,
    CategorySerializer,
    EnquirySerializer,
    EnquiryMessageCreateSerializer,
    EnquiryMessageSerializer,
    FCMDeviceTokenSerializer,
    ProductSerializer,
    ReviewSerializer,
    SignupSerializer,
    SlideSerializer,
    UserSerializer,
)
from .notifications import send_push_to_users

User = get_user_model()


class FCMDeviceTokenView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = FCMDeviceTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        FCMDeviceToken.objects.update_or_create(
            token=serializer.validated_data["token"],
            defaults={"user": request.user},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request):
        serializer = FCMDeviceTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        FCMDeviceToken.objects.filter(
            token=serializer.validated_data["token"],
            user=request.user,
        ).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SignupView(generics.CreateAPIView):
    serializer_class = SignupSerializer
    permission_classes = [permissions.AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        tokens = RefreshToken.for_user(user)
        return Response(
            {
                "user": UserSerializer(user).data,
                "refresh": str(tokens),
                "access": str(tokens.access_token),
            },
            status=status.HTTP_201_CREATED,
        )


class LogoutView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response({"refresh": ["This field is required."]}, status=status.HTTP_400_BAD_REQUEST)
        try:
            RefreshToken(refresh_token).blacklist()
        except TokenError:
            return Response({"refresh": ["Invalid or expired refresh token."]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_205_RESET_CONTENT)


class CurrentUserView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class BusinessView(APIView):
    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.AllowAny()]
        return [permissions.IsAdminUser()]

    def get_object(self):
        return get_object_or_404(Business.objects.prefetch_related("branches"), pk=1)

    def get(self, request):
        return Response(BusinessSerializer(self.get_object(), context={"request": request}).data)

    def post(self, request):
        if Business.objects.exists():
            return Response({"detail": "Business details already exist; use PUT or PATCH."}, status=409)
        serializer = BusinessSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save(pk=1)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def put(self, request):
        return self._update(request, partial=False)

    def patch(self, request):
        return self._update(request, partial=True)

    def _update(self, request, partial):
        business = self.get_object()
        serializer = BusinessSerializer(
            business, data=request.data, partial=partial, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request):
        self.get_object().delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BranchViewSet(viewsets.ModelViewSet):
    queryset = Branch.objects.select_related("business").all()
    serializer_class = BranchSerializer
    lookup_field = "id"
    permission_classes = [IsAdminOrReadOnly]

    def perform_create(self, serializer):
        business = Business.objects.filter(pk=1).first()
        if business is None:
            raise serializers.ValidationError(
                {"business": "Create business details before adding a branch."}
            )
        serializer.save(business=business)


class SlideViewSet(viewsets.ModelViewSet):
    queryset = Slide.objects.all()
    serializer_class = SlideSerializer
    parser_classes = [JSONParser, FormParser, MultiPartParser]
    permission_classes = [IsAdminOrReadOnly]


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    parser_classes = [JSONParser, FormParser, MultiPartParser]
    permission_classes = [IsAdminOrReadOnly]


class ProductViewSet(viewsets.ModelViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    parser_classes = [JSONParser, FormParser, MultiPartParser]
    permission_classes = [IsAdminOrReadOnly]


class EnquiryViewSet(viewsets.ModelViewSet):
    queryset = Enquiry.objects.select_related("user").prefetch_related("replies__sender")
    serializer_class = EnquirySerializer
    permission_classes = [EnquiryPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(user=self.request.user)

    def perform_create(self, serializer):
        enquiry = serializer.save(user=self.request.user, user_read_at=timezone.now())
        staff_ids = list(
            User.objects.filter(is_staff=True)
            .exclude(pk=self.request.user.pk)
            .values_list("pk", flat=True)
        )
        transaction.on_commit(
            lambda: send_push_to_users(
                staff_ids,
                title="New enquiry",
                body="A new customer enquiry was received.",
                url="/enquiries",
            )
        )

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        if request.user.is_staff:
            count = Enquiry.objects.filter(admin_read_at__isnull=True).count()
        else:
            count = Enquiry.objects.filter(
                user=request.user,
                user_read_at__isnull=True,
            ).count()
        return Response({"count": count})

    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        enquiry = self.get_object()
        field = "admin_read_at" if request.user.is_staff else "user_read_at"
        setattr(enquiry, field, timezone.now())
        enquiry.save(update_fields=[field])
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get", "post"], url_path="messages")
    def messages(self, request, pk=None):
        enquiry = self.get_object()
        if request.method == "GET":
            initial_message = {
                "id": f"initial-{enquiry.pk}",
                "senderName": enquiry.name,
                "senderIsStaff": bool(enquiry.user and enquiry.user.is_staff),
                "message": enquiry.message,
                "createdAt": enquiry.created_at,
            }
            replies = EnquiryMessageSerializer(
                enquiry.replies.all(),
                many=True,
                context={"request": request},
            ).data
            return Response(
                {
                    "enquiry": self.get_serializer(enquiry).data,
                    "messages": [initial_message, *replies],
                }
            )

        serializer = EnquiryMessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        content = serializer.validated_data["message"]
        message = EnquiryMessage.objects.create(
            enquiry=enquiry,
            sender=request.user,
            content=content,
        )
        if request.user.is_staff:
            recipient_ids = [enquiry.user_id] if enquiry.user_id else []
            title = "VASL replied to your enquiry"
            body = "There is a new reply in your enquiry conversation."
        else:
            recipient_ids = list(
                User.objects.filter(is_staff=True)
                .exclude(pk=request.user.pk)
                .values_list("pk", flat=True)
            )
            title = "New enquiry reply"
            body = "A customer replied to an enquiry."
        transaction.on_commit(
            lambda: send_push_to_users(
                recipient_ids,
                title=title,
                body=body,
                url="/enquiries",
            )
        )
        if request.user.is_staff:
            enquiry.admin_read_at = timezone.now()
            enquiry.user_read_at = None
            enquiry.save(update_fields=["admin_read_at", "user_read_at"])
        else:
            enquiry.admin_read_at = None
            enquiry.user_read_at = timezone.now()
            enquiry.save(update_fields=["admin_read_at", "user_read_at"])
        return Response(
            EnquiryMessageSerializer(message, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class ReviewViewSet(viewsets.ModelViewSet):
    queryset = Review.objects.select_related("user").all()
    serializer_class = ReviewSerializer
    permission_classes = [ReviewPermission]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_staff:
            return queryset
        if user.is_authenticated:
            return queryset.filter(Q(status=Review.Status.APPROVED) | Q(user=user))
        return queryset.filter(status=Review.Status.APPROVED)

    def perform_create(self, serializer):
        user = self.request.user
        name = user.get_full_name() or "VASL customer"
        serializer.save(user=user, name=name[:150])

    @action(
        detail=False,
        methods=["get"],
        url_path="mine",
        permission_classes=[permissions.IsAuthenticated],
    )
    def mine(self, request):
        reviews = self.get_queryset().filter(user=request.user)
        return Response(self.get_serializer(reviews, many=True).data)
