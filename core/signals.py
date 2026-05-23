from django.contrib.auth.signals import user_login_failed, user_logged_in
from django.dispatch import receiver
from django.core.cache import cache

LOCK_THRESHOLD = 5
LOCK_MINUTES = 15


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request, **kwargs):
    username = (credentials.get("username") or "").lower()
    key = f"failcnt_{username}"
    cnt = cache.get(key, 0) + 1
    cache.set(key, cnt, 3600)
    if cnt >= LOCK_THRESHOLD:
        cache.set(f"lock_user_{username}", True, LOCK_MINUTES * 60)


@receiver(user_logged_in)
def on_login_success(sender, request, user, **kwargs):
    username = (user.username or "").lower()
    cache.delete(f"failcnt_{username}")
    cache.delete(f"lock_user_{username}")
