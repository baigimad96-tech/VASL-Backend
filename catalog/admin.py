from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    Branch,
    Business,
    Category,
    Enquiry,
    EnquiryMessage,
    Product,
    Review,
    Slide,
    User,
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    ordering = ("email",)
    list_display = ("email", "first_name", "last_name", "is_staff")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),
    )
    search_fields = ("email",)


@admin.register(Enquiry)
class EnquiryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "email", "phone", "created_at")
    readonly_fields = (
        "user", "name", "email", "phone", "message", "created_at",
        "admin_read_at", "user_read_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register((Business, Branch, Slide, Category, Product, EnquiryMessage, Review))
