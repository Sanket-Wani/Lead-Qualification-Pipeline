import hashlib
import hmac

from app.core.config import settings


def verify_webhook_signature(payload_bytes: bytes, signature_header: str | None) -> bool:
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    provided_digest = signature_header.removeprefix("sha256=").strip()
    if not provided_digest:
        return False

    expected_digest = hmac.new(
        key=settings.WEBHOOK_SECRET.encode("utf-8"),
        msg=payload_bytes,
        digestmod=hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(f"sha256={expected_digest}", f"sha256={provided_digest}")
