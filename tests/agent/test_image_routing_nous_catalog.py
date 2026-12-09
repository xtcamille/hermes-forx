"""Nous image input follows the owning profile and the active Portal catalog."""

import io
import json

from agent.image_routing import _lookup_supports_vision, decide_image_input_mode
from hermes_constants import reset_hermes_home_override, set_hermes_home_override


def test_portal_modalities_preserve_reasoning_and_endpoint_scope(tmp_path, monkeypatch):
    import agent.models_dev as models_dev
    import hermes_cli.models as models
    import hermes_cli.models_reasoning_caps as caps

    monkeypatch.setattr(models_dev, "get_model_capabilities", lambda *a, **kw: None)
    monkeypatch.setattr(caps, "_CATALOG_URL_BY_HOME", {})
    endpoint = {"url": "https://portal-a.test/v1/models"}
    monkeypatch.setattr(caps, "nous_catalog_url", lambda: endpoint["url"])
    seen = []

    def open_catalog(request, *, timeout):
        seen.append(request.full_url)
        accepts_image = "portal-a" in request.full_url
        payload = {"data": [
            {"id": "vendor/shared", "supported_parameters": ["reasoning", "tools"],
             "architecture": {"input_modalities": ["text", "image"] if accepts_image else ["text"]}},
            {"id": "vendor/image-only", "architecture": {"input_modalities": ["text", "image"]}},
        ]}
        return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(models, "_urlopen_model_catalog_request", open_catalog)
    home = tmp_path / "first"
    home.mkdir()
    token = set_hermes_home_override(home)
    try:
        assert decide_image_input_mode("nous", "vendor/shared", {}) == "native"
        assert caps.nous_model_reasoning_capabilities("vendor/image-only") is None
        assert caps.nous_model_reasoning_capabilities("vendor/shared")["supports_reasoning"]
        assert _lookup_supports_vision("nous", "vendor/missing", {}) is None
        assert _lookup_supports_vision(
            "nous", "vendor/shared", {"model": {"base_url": "https://proxy.test/v1"}}) is None
        endpoint["url"] = "https://portal-b.test/v1/models"
        assert decide_image_input_mode("nous", "vendor/shared", {}) == "text"
        endpoint["url"] = "https://portal-a.test/v1/models"
        assert decide_image_input_mode("nous", "vendor/shared", {}) == "native"
        assert seen == [
            "https://portal-a.test/v1/models", "https://portal-b.test/v1/models",
        ]
    finally:
        reset_hermes_home_override(token)


def test_nous_modalities_do_not_cross_profiles_or_override_explicit_mode(tmp_path, monkeypatch):
    import agent.models_dev as models_dev
    import hermes_cli.models as models
    import hermes_cli.models_reasoning_caps as caps

    monkeypatch.setattr(models_dev, "get_model_capabilities", lambda *a, **kw: None)
    monkeypatch.setattr(caps, "_CATALOG_URL_BY_HOME", {})
    endpoint = {"url": "https://portal-a.test/v1/models"}
    monkeypatch.setattr(caps, "nous_catalog_url", lambda: endpoint["url"])

    def open_catalog(request, *, timeout):
        image = "portal-a" in request.full_url
        return io.BytesIO(json.dumps({"data": [
            {"id": "vendor/shared", "architecture": {"input_modalities": ["text", "image"] if image else ["text"]}}
        ]}).encode())

    monkeypatch.setattr(models, "_urlopen_model_catalog_request", open_catalog)
    homes = [tmp_path / name for name in ("first", "second")]
    for home in homes:
        home.mkdir()
    for home, url, expected in (
        (homes[0], "https://portal-a.test/v1/models", "native"),
        (homes[1], "https://portal-b.test/v1/models", "text"),
        (homes[0], "https://portal-a.test/v1/models", "native"),
    ):
        endpoint["url"] = url
        token = set_hermes_home_override(home)
        try:
            assert decide_image_input_mode("nous", "vendor/shared", {}) == expected
            assert decide_image_input_mode(
                "nous", "vendor/shared", {"agent": {"image_input_mode": "text"}}) == "text"
            assert decide_image_input_mode(
                "custom", "vendor/shared", {"agent": {"image_input_mode": "native"}}) == "native"
        finally:
            reset_hermes_home_override(token)
