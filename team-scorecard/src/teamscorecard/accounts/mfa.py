import base64
import hashlib

from allauth.mfa.adapter import DefaultMFAAdapter
from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .policy import has_role


def cipher():
    keys = settings.MFA_ENCRYPTION_KEYS
    if not keys:
        if settings.APP_ENV == "production":
            raise ImproperlyConfigured("MFA_ENCRYPTION_KEYS must be supplied in production.")
        keys = [
            base64.urlsafe_b64encode(
                hashlib.sha256((settings.SECRET_KEY + ":mfa-dev").encode()).digest()
            ).decode()
        ]
    return MultiFernet([Fernet(key.encode()) for key in keys])


class EncryptedMFAAdapter(DefaultMFAAdapter):
    def encrypt(self, text: str) -> str:
        return cipher().encrypt(text.encode()).decode()

    def decrypt(self, encrypted_text: str) -> str:
        return cipher().decrypt(encrypted_text.encode()).decode()

    def can_delete_authenticator(self, authenticator):
        if authenticator.type == "recovery_codes":
            return True
        minimum = 2 if has_role(authenticator.user, "ops_admin") else 1
        return authenticator.user.authenticator_set.filter(type__in=["totp", "webauthn"]).count() > minimum
