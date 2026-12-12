"""Small cache-based fixed-window rate limiter."""
from django.core.cache import cache


def client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "0.0.0.0")


def is_rate_limited(key: str, limit: int, window: int, increment: bool = True) -> bool:
    cache_key = f"rl:{key}"
    count = cache.get(cache_key, 0)
    if count >= limit:
        return True
    if increment:
        if count == 0:
            cache.set(cache_key, 1, window)
        else:
            try:
                cache.incr(cache_key)
            except ValueError:
                cache.set(cache_key, 1, window)
    return False


def reset(key: str) -> None:
    cache.delete(f"rl:{key}")
