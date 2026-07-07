from __future__ import annotations


CONNECTOR_MANIFESTS = [
    {
        "connector_id": "manual",
        "display_name": "Manual Source",
        "category": "capture",
        "auth_methods": [],
        "capture_modes": ["manual"],
        "supports_deep_link": False,
        "supports_thread_context": False,
        "supports_sender_identity": False,
        "supports_attachments": False,
        "supports_polling": False,
        "supports_webhook_optional": False,
        "outputs": ["canonical_input", "work_item_draft"],
        "status": "enabled",
    },
    {
        "connector_id": "gmail",
        "display_name": "Gmail",
        "category": "mail",
        "auth_methods": ["oauth_localhost"],
        "capture_modes": ["polling"],
        "supports_deep_link": True,
        "supports_thread_context": True,
        "supports_sender_identity": True,
        "supports_attachments": True,
        "supports_polling": True,
        "supports_webhook_optional": True,
        "outputs": ["canonical_input", "work_item_draft"],
        "status": "placeholder",
    },
    {
        "connector_id": "google_calendar",
        "display_name": "Google Calendar",
        "category": "calendar",
        "auth_methods": ["oauth_localhost"],
        "capture_modes": ["polling"],
        "supports_deep_link": True,
        "supports_thread_context": False,
        "supports_sender_identity": True,
        "supports_attachments": False,
        "supports_polling": True,
        "supports_webhook_optional": True,
        "outputs": ["confirmed_work_item", "schedule_block"],
        "status": "placeholder",
    },
]


DEFAULT_CONNECTOR_INSTANCES = [
    {
        "id": "manual:local",
        "connector_id": "manual",
        "account_label": "Manual Source",
        "enabled": True,
        "polling_interval_min": None,
    },
    {
        "id": "gmail:personal",
        "connector_id": "gmail",
        "account_label": "Personal Gmail",
        "enabled": False,
        "polling_interval_min": 15,
    },
    {
        "id": "google_calendar:primary",
        "connector_id": "google_calendar",
        "account_label": "Primary Calendar",
        "enabled": False,
        "polling_interval_min": 15,
    },
]
