from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .models import FCMDeviceToken


class ApiTests(APITestCase):
    def test_signup_returns_tokens_and_creates_non_staff_user(self):
        response = self.client.post(
            "/api/auth/signup",
            {
                "email": "designer@example.com",
                "name": "Test Designer",
                "password": "StrongPass!123",
                "password_confirm": "StrongPass!123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["access"])
        self.assertTrue(response.data["refresh"])
        self.assertFalse(response.data["user"].get("is_staff", False))

        login = self.client.post(
            "/api/auth/login",
            {"email": "designer@example.com", "password": "StrongPass!123"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        logout = self.client.post(
            "/api/auth/logout",
            {"refresh": login.data["refresh"]},
            format="json",
        )
        self.assertEqual(logout.status_code, status.HTTP_205_RESET_CONTENT)
        refresh = self.client.post(
            "/api/auth/refresh",
            {"refresh": login.data["refresh"]},
            format="json",
        )
        self.assertEqual(refresh.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_login_returns_staff_role(self):
        get_user_model().objects.create_superuser(
            email="admin@example.com",
            password="StrongPass!123",
        )

        response = self.client.post(
            "/api/auth/login",
            {"email": "admin@example.com", "password": "StrongPass!123"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["user"]["is_staff"])

    def test_user_enquiry_is_private_and_requires_login(self):
        user = get_user_model().objects.create_user(
            email="visitor@example.com",
            password="StrongPass!123",
        )
        self.client.force_authenticate(user=user)
        create = self.client.post(
            "/api/enquiries",
            {
                "name": "Visitor",
                "email": "visitor@example.com",
                "phone": "",
                "message": "Please contact me.",
            },
            format="json",
        )
        listing = self.client.get("/api/enquiries")

        self.assertEqual(create.status_code, status.HTTP_201_CREATED)
        self.assertIn("createdAt", create.data)
        self.assertEqual(len(listing.data), 1)
        self.client.force_authenticate(user=None)
        anonymous_list = self.client.get("/api/enquiries")
        self.assertEqual(anonymous_list.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_device_push_token_requires_authentication_and_can_be_removed(self):
        token = "test-fcm-registration-token"
        unauthenticated = self.client.post(
            "/api/notifications/device-token",
            {"token": token},
            format="json",
        )
        self.assertEqual(unauthenticated.status_code, status.HTTP_401_UNAUTHORIZED)

        user = get_user_model().objects.create_user(
            email="push-user@example.com",
            password="StrongPass!123",
        )
        self.client.force_authenticate(user=user)
        registered = self.client.post(
            "/api/notifications/device-token",
            {"token": token},
            format="json",
        )
        self.assertEqual(registered.status_code, status.HTTP_204_NO_CONTENT)
        self.assertTrue(FCMDeviceToken.objects.filter(user=user, token=token).exists())

        removed = self.client.delete(
            "/api/notifications/device-token",
            {"token": token},
            format="json",
        )
        self.assertEqual(removed.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(FCMDeviceToken.objects.filter(token=token).exists())

    @patch("catalog.views.send_push_to_users")
    def test_enquiry_and_reply_push_the_other_party(self, send_push):
        owner = get_user_model().objects.create_user(
            email="push-owner@example.com",
            password="StrongPass!123",
        )
        staff = get_user_model().objects.create_user(
            email="push-staff@example.com",
            password="StrongPass!123",
            is_staff=True,
        )
        self.client.force_authenticate(user=owner)
        with self.captureOnCommitCallbacks(execute=True):
            enquiry = self.client.post(
                "/api/enquiries",
                {
                    "name": "Owner",
                    "email": "push-owner@example.com",
                    "phone": "",
                    "message": "Question",
                },
                format="json",
            ).data
        self.assertEqual(send_push.call_args.args[0], [staff.pk])
        self.assertEqual(send_push.call_args.kwargs["title"], "New enquiry")

        send_push.reset_mock()
        self.client.force_authenticate(user=staff)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/api/enquiries/{enquiry['id']}/messages",
                {"message": "We can help with that."},
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(send_push.call_args.args[0], [owner.pk])
        self.assertEqual(send_push.call_args.kwargs["title"], "VASL replied to your enquiry")

    def test_owner_and_admin_can_exchange_enquiry_messages(self):
        owner = get_user_model().objects.create_user(
            email="owner@example.com",
            password="StrongPass!123",
        )
        staff = get_user_model().objects.create_user(
            email="staff@example.com",
            password="StrongPass!123",
            is_staff=True,
        )
        self.client.force_authenticate(user=owner)
        enquiry = self.client.post(
            "/api/enquiries",
            {
                "name": "Owner",
                "email": "owner@example.com",
                "phone": "123456",
                "message": "Question",
            },
            format="json",
        ).data

        self.client.force_authenticate(user=staff)
        edit = self.client.patch(
            f"/api/enquiries/{enquiry['id']}",
            {"message": "Changed original"},
            format="json",
        )
        self.assertEqual(edit.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        reply = self.client.post(
            f"/api/enquiries/{enquiry['id']}/messages",
            {"message": "We can help with that."},
            format="json",
        )
        self.assertEqual(reply.status_code, status.HTTP_201_CREATED)
        self.assertTrue(reply.data["senderIsStaff"])

        self.client.force_authenticate(user=owner)
        thread = self.client.get(f"/api/enquiries/{enquiry['id']}/messages")
        self.assertEqual(len(thread.data["messages"]), 2)
        self.assertEqual(thread.data["messages"][1]["message"], "We can help with that.")
        self.assertEqual(self.client.get("/api/enquiries/unread-count").data["count"], 1)

        self.client.post(
            f"/api/enquiries/{enquiry['id']}/mark-read",
            format="json",
        )
        self.client.post(
            f"/api/enquiries/{enquiry['id']}/messages",
            {"message": "Thank you, one more question."},
            format="json",
        )
        self.client.force_authenticate(user=staff)
        self.assertEqual(self.client.get("/api/enquiries/unread-count").data["count"], 1)

    def test_reviews_require_admin_approval_and_users_cannot_edit_or_delete(self):
        user = get_user_model().objects.create_user(
            email="reviewer@example.com",
            password="StrongPass!123",
        )
        self.client.force_authenticate(user=user)
        created = self.client.post(
            "/api/reviews",
            {"rating": 5, "title": "Great", "comment": "Excellent service."},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["status"], "pending")
        self.assertEqual(len(self.client.get("/api/reviews").data), 0)
        self.assertEqual(len(self.client.get("/api/reviews/mine").data), 1)

        edit = self.client.patch(
            f"/api/reviews/{created.data['id']}",
            {"comment": "Changed after submitting."},
            format="json",
        )
        delete = self.client.delete(f"/api/reviews/{created.data['id']}")
        self.assertEqual(edit.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(delete.status_code, status.HTTP_403_FORBIDDEN)

        staff = get_user_model().objects.create_user(
            email="review-admin@example.com",
            password="StrongPass!123",
            is_staff=True,
        )
        self.client.force_authenticate(user=staff)
        approved = self.client.patch(
            f"/api/reviews/{created.data['id']}",
            {"status": "approved"},
            format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        self.assertEqual(approved.data["status"], "approved")
        self.client.force_authenticate(user=None)
        self.assertEqual(len(self.client.get("/api/reviews").data), 1)

        self.client.force_authenticate(user=staff)
        rejected = self.client.patch(
            f"/api/reviews/{created.data['id']}",
            {"status": "rejected"},
            format="json",
        )
        self.assertEqual(rejected.status_code, status.HTTP_200_OK)
        self.client.force_authenticate(user=None)
        self.assertEqual(len(self.client.get("/api/reviews").data), 0)

    def test_regular_user_cannot_modify_catalogue(self):
        user = get_user_model().objects.create_user(
            email="member@example.com",
            password="StrongPass!123",
        )
        self.client.force_authenticate(user=user)

        response = self.client.post("/api/products", {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_create_catalogue_with_image_file(self):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            user = get_user_model().objects.create_user(
                email="editor@example.com",
                password="StrongPass!123",
                is_staff=True,
            )
            self.client.force_authenticate(user=user)
            image = SimpleUploadedFile(
                "slide.png",
                (
                    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
                    b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
                    b"\x00\x00\x00\x0cIDAT\x08\xd7c\xf8\xcf\xc0\x00\x00"
                    b"\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND"
                    b"\xaeB`\x82"
                ),
                content_type="image/png",
            )
            response = self.client.post(
                "/api/slides",
                {"id": "test-slide", "image": image, "alt": "Test"},
                format="multipart",
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(response.data["image"].endswith(".png"))
        self.assertNotIn("imageUrl", response.data)
