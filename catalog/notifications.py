import json
import logging

from django.conf import settings
from firebase_admin import credentials, get_app, initialize_app, messaging
from firebase_admin.exceptions import FirebaseError

from .models import FCMDeviceToken

logger = logging.getLogger(__name__)
FIREBASE_APP_NAME = "vasl-fcm"


def _get_firebase_app():
    try:
        return get_app(FIREBASE_APP_NAME)
    except ValueError:
        pass

    service_account_json = settings.FIREBASE_SERVICE_ACCOUNT_JSON
    if not service_account_json:
        logger.warning("FCM is not configured; push notification delivery was skipped.")
        return None

    try:
        service_account = json.loads(service_account_json)
        credential = credentials.Certificate(service_account)
        return initialize_app(credential, name=FIREBASE_APP_NAME)
    except (json.JSONDecodeError, ValueError, FirebaseError):
        logger.exception("Could not initialize Firebase Admin for push notifications.")
        return None


def send_push_to_users(user_ids, *, title, body, url):
    tokens = list(
        FCMDeviceToken.objects.filter(user_id__in=set(user_ids)).values_list("token", flat=True)
    )
    if not tokens:
        return

    app = _get_firebase_app()
    if app is None:
        return

    for token in tokens:
        message = messaging.Message(
            data={"title": title, "body": body, "url": url},
            token=token,
            webpush=messaging.WebpushConfig(headers={"TTL": "300"}),
        )
        try:
            messaging.send(message, app=app)
        except messaging.UnregisteredError:
            FCMDeviceToken.objects.filter(token=token).delete()
            logger.info("Removed an expired FCM registration token.")
        except FirebaseError:
            logger.exception("Firebase failed to deliver a push notification.")
