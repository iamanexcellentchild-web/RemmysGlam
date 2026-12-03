from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

User = get_user_model()


class EmailOrUsernameBackend(ModelBackend):
    """Log in with a username or an email address (email is matched case-insensitively)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = (username or kwargs.get(User.USERNAME_FIELD) or "").strip()
        if not identifier or password is None:
            return None

        user = User._default_manager.filter(username=identifier).first()
        if user is None and "@" in identifier:
            # Two accounts sharing an email (possible for admin-made accounts) can't be
            # told apart, so they must use their username instead.
            matches = list(User._default_manager.filter(email__iexact=identifier)[:2])
            user = matches[0] if len(matches) == 1 else None

        if user is None:
            User().set_password(password)  # same work as a real check, so timing doesn't reveal which accounts exist
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
