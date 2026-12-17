"""Deployment settings. Public installations fail closed on mixed demo configuration."""
import os
import re
from urllib.parse import urlsplit


def public():
    return os.getenv("DEPLOYMENT", "local") == "public"


def registration_open():
    return os.getenv("REGISTRATION_MODE", "closed" if public() else "open") == "open"


def sandbox_enabled():
    return not public() and os.getenv("BILLING_MODE", "sandbox") == "sandbox"


def validate():
    if os.getenv("DEPLOYMENT", "local") not in ("local", "public"):
        raise RuntimeError("DEPLOYMENT 只能是 local 或 public")
    if os.getenv("REGISTRATION_MODE", "closed") not in ("closed", "open"):
        raise RuntimeError("REGISTRATION_MODE 只能是 open 或 closed")
    if os.getenv("BILLING_MODE", "disabled") not in ("sandbox", "disabled"):
        raise RuntimeError("BILLING_MODE 只能是 sandbox 或 disabled")
    origin = os.getenv("APP_ORIGIN", "")
    if origin:
        url = urlsplit(origin)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password
                or url.path or url.query or url.fragment or origin != f"{url.scheme}://{url.netloc}"
                or not re.fullmatch(r"[a-zA-Z0-9.:\[\]-]+", url.netloc) or url.port == 0):
            raise RuntimeError("APP_ORIGIN 格式示例为 https://example.com，末尾不加 /")
    if public():
        if not origin.startswith("https://"):
            raise RuntimeError("公开部署必须指定 HTTPS APP_ORIGIN")
        if os.getenv("BILLING_MODE", "disabled") != "disabled" or os.getenv("SANDBOX_WEBHOOK_SECRET"):
            raise RuntimeError("公开部署必须关闭支付沙盒并移除测试回调密钥")
