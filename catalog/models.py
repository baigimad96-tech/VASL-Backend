from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("A superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("A superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    def __str__(self):
        return self.email


class Business(models.Model):
    name = models.CharField(max_length=200)
    tagline = models.CharField(max_length=255, blank=True)
    type = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    whatsapp = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    alt_address = models.CharField(max_length=255, blank=True)
    landmark = models.CharField(max_length=255, blank=True)
    opening_hours = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    maps_url = models.URLField(blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    review_count = models.PositiveIntegerField(default=0)
    instagram = models.URLField(blank=True)
    facebook = models.URLField(blank=True)

    def __str__(self):
        return self.name


class Branch(models.Model):
    id = models.CharField(max_length=80, primary_key=True)
    business = models.ForeignKey(Business, related_name="branches", on_delete=models.CASCADE)
    name = models.CharField(max_length=160)
    address = models.CharField(max_length=255)
    maps_url = models.URLField(blank=True)
    opening_time = models.TimeField(null=True, blank=True)
    closing_time = models.TimeField(null=True, blank=True)
    closed_days = models.JSONField(default=list, blank=True, null=True)

    def __str__(self):
        return self.name


class Slide(models.Model):
    id = models.CharField(max_length=80, primary_key=True)
    image = models.ImageField(upload_to="slides/")
    alt = models.CharField(max_length=255, blank=True)
    eyebrow = models.CharField(max_length=255, blank=True)
    title_line1 = models.CharField(max_length=160, blank=True)
    title_line2 = models.CharField(max_length=160, blank=True)
    copy = models.TextField(blank=True)
    cta_label = models.CharField(max_length=120, blank=True)
    cta_to = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return self.id


class Category(models.Model):
    id = models.CharField(max_length=80, primary_key=True)
    name = models.CharField(max_length=120)
    image = models.ImageField(upload_to="categories/")
    blurb = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    id = models.CharField(max_length=80, primary_key=True)
    name = models.CharField(max_length=180)
    category = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="products/")

    def __str__(self):
        return self.name


class Enquiry(models.Model):
    user = models.ForeignKey(
        "catalog.User",
        related_name="enquiries",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=100)
    email = models.EmailField(max_length=254)
    phone = models.CharField(max_length=30, blank=True)
    message = models.CharField(max_length=2000)
    created_at = models.DateTimeField(default=timezone.now)
    admin_read_at = models.DateTimeField(null=True, blank=True)
    user_read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.email})"


class EnquiryMessage(models.Model):
    enquiry = models.ForeignKey(Enquiry, related_name="replies", on_delete=models.CASCADE)
    sender = models.ForeignKey(
        "catalog.User",
        related_name="sent_enquiry_messages",
        on_delete=models.SET_NULL,
        null=True,
    )
    content = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Reply to enquiry {self.enquiry_id}"


class FCMDeviceToken(models.Model):
    user = models.ForeignKey(
        "catalog.User",
        related_name="fcm_device_tokens",
        on_delete=models.CASCADE,
    )
    token = models.CharField(max_length=512, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"FCM token for user {self.user_id}"


class Review(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    user = models.ForeignKey(
        "catalog.User",
        related_name="reviews",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=150)
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    title = models.CharField(max_length=120, blank=True)
    comment = models.TextField(max_length=3000)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="review_rating_between_1_and_5",
            )
        ]

    def __str__(self):
        return f"{self.name} - {self.rating}/5"
