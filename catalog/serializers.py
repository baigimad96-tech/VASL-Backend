from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import (
    Branch,
    Business,
    Category,
    Enquiry,
    EnquiryMessage,
    Product,
    Review,
    Slide,
)

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "name", "is_staff")
        read_only_fields = fields

    def get_name(self, user):
        return user.get_full_name() or user.email


class SignupSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    name = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ("email", "password", "password_confirm", "name")

    def validate(self, attrs):
        if attrs["password"] != attrs.pop("password_confirm"):
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        return attrs

    def create(self, validated_data):
        name = validated_data.pop("name", "").strip()
        first_name, _, last_name = name.partition(" ")
        return User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            first_name=first_name,
            last_name=last_name,
        )


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class BranchSerializer(serializers.ModelSerializer):
    DAY_ORDER = (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )

    mapsUrl = serializers.URLField(source="maps_url", required=False, allow_blank=True)
    openingTime = serializers.TimeField(
        source="opening_time",
        required=False,
        allow_null=True,
    )
    closingTime = serializers.TimeField(
        source="closing_time",
        required=False,
        allow_null=True,
    )
    closedDays = serializers.ListField(
        source="closed_days",
        child=serializers.ChoiceField(choices=DAY_ORDER),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Branch
        fields = (
            "id",
            "name",
            "address",
            "mapsUrl",
            "openingTime",
            "closingTime",
            "closedDays",
        )

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            mutable_data = data.copy()
        elif isinstance(data, dict):
            mutable_data = dict(data)
        else:
            mutable_data = data

        if isinstance(mutable_data, dict):
            for field_name in ("openingTime", "closingTime"):
                if mutable_data.get(field_name) == "":
                    mutable_data[field_name] = None
            if mutable_data.get("closedDays") is None and "closedDays" in mutable_data:
                mutable_data["closedDays"] = []
        return super().to_internal_value(mutable_data)

    def validate_closedDays(self, value):
        if not value:
            return []
        selected = {day.lower() for day in value}
        return [day for day in self.DAY_ORDER if day in selected]

    def validate(self, attrs):
        opening_time = attrs.get(
            "opening_time",
            getattr(self.instance, "opening_time", None),
        )
        closing_time = attrs.get(
            "closing_time",
            getattr(self.instance, "closing_time", None),
        )
        if (opening_time is None) != (closing_time is None):
            raise serializers.ValidationError(
                {"openingTime": "Provide both opening and closing times."}
            )
        return attrs

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation["closedDays"] = representation["closedDays"] or []
        return representation


class BusinessSerializer(serializers.ModelSerializer):
    altAddress = serializers.CharField(source="alt_address", required=False, allow_blank=True)
    openingHours = serializers.CharField(source="opening_hours", required=False, allow_blank=True)
    mapsUrl = serializers.URLField(source="maps_url", required=False, allow_blank=True)
    reviewCount = serializers.IntegerField(source="review_count", required=False)
    branches = BranchSerializer(many=True, read_only=True)

    class Meta:
        model = Business
        fields = (
            "id", "name", "tagline", "type", "phone", "whatsapp", "email",
            "address", "altAddress", "landmark", "openingHours", "latitude",
            "longitude", "mapsUrl", "rating", "reviewCount", "instagram",
            "facebook", "branches",
        )
        read_only_fields = ("id", "branches")


class SlideSerializer(serializers.ModelSerializer):
    titleLine1 = serializers.CharField(source="title_line1", required=False, allow_blank=True)
    titleLine2 = serializers.CharField(source="title_line2", required=False, allow_blank=True)
    ctaLabel = serializers.CharField(source="cta_label", required=False, allow_blank=True)
    ctaTo = serializers.CharField(source="cta_to", required=False, allow_blank=True)

    class Meta:
        model = Slide
        fields = ("id", "image", "alt", "eyebrow", "titleLine1", "titleLine2", "copy", "ctaLabel", "ctaTo")


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "image", "blurb")


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ("id", "name", "category", "description", "image")


class EnquirySerializer(serializers.ModelSerializer):
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)
    hasUnread = serializers.SerializerMethodField()

    class Meta:
        model = Enquiry
        fields = ("id", "name", "email", "phone", "message", "createdAt", "hasUnread")
        read_only_fields = ("id", "createdAt", "hasUnread")

    def get_hasUnread(self, enquiry):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        if request.user.is_staff:
            return enquiry.admin_read_at is None
        return enquiry.user_read_at is None


class EnquiryMessageSerializer(serializers.ModelSerializer):
    senderName = serializers.SerializerMethodField()
    senderIsStaff = serializers.SerializerMethodField()
    message = serializers.CharField(source="content")
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = EnquiryMessage
        fields = ("id", "senderName", "senderIsStaff", "message", "createdAt")
        read_only_fields = fields

    def get_senderName(self, message):
        if message.sender is None:
            return "VASL team"
        if message.sender.is_staff:
            return "VASL team"
        return message.sender.get_full_name() or message.sender.email

    def get_senderIsStaff(self, message):
        return bool(message.sender and message.sender.is_staff)


class EnquiryMessageCreateSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=2000, trim_whitespace=True)


class FCMDeviceTokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=512, trim_whitespace=True)


class ReviewSerializer(serializers.ModelSerializer):
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)
    updatedAt = serializers.DateTimeField(source="updated_at", read_only=True)

    class Meta:
        model = Review
        fields = (
            "id", "name", "rating", "title", "comment",
            "status", "createdAt", "updatedAt",
        )
        read_only_fields = ("id", "name", "createdAt", "updatedAt")

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if not request or not request.user.is_staff:
            fields["status"].read_only = True
        return fields
