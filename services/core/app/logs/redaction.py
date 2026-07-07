from __future__ import annotations

from typing import Any


REDACT_KEYS = {"token", "access_token", "refresh_token", "password", "secret", "api_key"}


def redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        output: dict[str, Any] = {}
        for key, nested in value.items():
            if key.lower() in REDACT_KEYS:
                output[key] = "[REDACTED]"
            else:
                output[key] = redact_value(nested)
        return output
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, str):
        lowered = value.lower()
        if any(marker in lowered for marker in ("token", "secret", "password", "api_key")):
            return "[REDACTED]"
    return value
