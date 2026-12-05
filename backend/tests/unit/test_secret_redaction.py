import httpx

from app.adapters.news.base import describe_fetch_error
from app.security.redact import redact_secrets
from app.services.input_sanitizer import InputSanitizer


def test_redacts_the_providers_key_parameter_names():
    for name in ("api-key", "apikey", "access_key", "api_key"):
        out = redact_secrets(f"https://x.example/s?q=a&{name}=SECRETVALUE&z=1")
        assert "SECRETVALUE" not in out
        assert f"{name}=REDACTED" in out


def test_audit_sanitizer_redacts_before_truncating():
    # The key starts just before the 512-character cut. Truncating first
    # would leave a readable prefix of it.
    details = "x" * 500 + "?api-key=SECRETVALUE123"
    out = InputSanitizer.sanitize_for_audit(details)
    assert "SECR" not in out
    assert len(out) <= 512


def test_http_error_text_leaks_the_url_but_the_description_does_not():
    req = httpx.Request("GET", "https://content.guardianapis.com/search?api-key=SECRETVALUE")
    resp = httpx.Response(401, request=req)
    try:
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        assert "SECRETVALUE" in str(exc)            # proves the problem is real
        assert "SECRETVALUE" not in describe_fetch_error(exc)
        assert describe_fetch_error(exc) == "HTTP 401"


def test_non_http_errors_log_only_the_class_name():
    assert describe_fetch_error(httpx.ConnectTimeout("slow")) == "ConnectTimeout"