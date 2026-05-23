from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model
from django.db.models import Q
from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache

UserModel = get_user_model()


class EmailOrUsernameBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(UserModel.USERNAME_FIELD)
        user = None
        if username:
            user = UserModel.objects.filter(Q(username__iexact=username) | Q(email__iexact=username)).first()
        if user and user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None


class LoginForm(AuthenticationForm):
    remember_me = forms.BooleanField(required=False, initial=False, label="Remember me")

    def clean(self):
        username = self.data.get("username") or self.data.get("email")
        lock_key = f"lock_user_{(username or '').lower()}"
        locked = cache.get(lock_key)
        if locked:
            raise forms.ValidationError("Account temporarily locked due to too many failed attempts. Try again later.")
        return super().clean()
