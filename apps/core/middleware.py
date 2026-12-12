from django.utils import timezone


class LastActivityMiddleware:
    """Records the last activity of signed-in staff, throttled to once every 5 minutes."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            now = timezone.now()
            last = user.last_activity
            if last is None or (now - last).total_seconds() > 300:
                from django.contrib.auth import get_user_model
                get_user_model().objects.filter(pk=user.pk).update(last_activity=now)
        return response
