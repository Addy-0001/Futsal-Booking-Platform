"""SMS delivery backends.

The rest of the codebase only ever calls `get_backend().send(...)`, so swapping
provider is one setting and never a code change.
"""

from django.conf import settings
from django.utils.module_loading import import_string


def get_backend():
    path = getattr(
        settings, "SMS_BACKEND", "apps.notifications.backends.console.ConsoleBackend"
    )
    return import_string(path)()
