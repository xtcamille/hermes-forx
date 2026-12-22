"""Top-level dashboard route shell for the New API provider's auth endpoints.

``hermes_cli.web_server_dashboard`` mounts ``dashboard/plugin_api.py`` for top-level bundled
plugins without requiring ``plugins.enabled``, whereas ``plugins/model-providers/*`` is not scanned
by dashboard discovery. Keeping this thin shell lets the New API desktop statusbar item reach
``/api/plugins/forx-newapi-auth/auth/*`` out of the box with zero core edits.
"""
from __future__ import annotations


def register(ctx) -> None:
    """No-op: backend logic lives in ``plugins/model-providers/newapi`` and ``dashboard/plugin_api.py``."""
    return None
