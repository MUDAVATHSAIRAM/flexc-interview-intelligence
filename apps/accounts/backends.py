from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailBackend(ModelBackend):
    """Authenticate with case-insensitive employee email."""

    def authenticate(self, request, username=None, password=None, email=None, **kwargs):
        UserModel = get_user_model()
        login = (email or username or "").strip().lower()
        if not login or not password:
            return None
        try:
            user = UserModel.objects.get(email__iexact=login)
        except UserModel.DoesNotExist:
            UserModel().set_password(password)  # equalise timing
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
