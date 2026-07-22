"""SendGridClient (Section 9). A single-point integration — unlike the 5
redundant news adapters, a missing key hard-fails at startup when
MOCK_MODE=false rather than silently degrading to mock.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.config import get_settings, load_api_key

OUTBOX_DIR = Path(__file__).resolve().parents[2] / "outbox"


class SendGridClient:
    def __init__(self) -> None:
        self._settings = get_settings()
        if not self._settings.mock_mode and not load_api_key("sendgrid_api_key"):
            raise RuntimeError(
                "SENDGRID_API_KEY is required when MOCK_MODE=false — single-point "
                "integrations hard-fail at startup rather than silently mock (Section 9)."
            )

    async def send_email(self, *, to: str, subject: str, html: str) -> None:
        if self._settings.mock_mode or not load_api_key("sendgrid_api_key"):
            self._write_to_outbox(to=to, html=html)
            return
        await self._send_live(to=to, subject=subject, html=html)

    def _write_to_outbox(self, *, to: str, html: str) -> None:
        """Section 9: mock mode logs the fully-rendered digest HTML to
        outbox/ instead of sending, so digest generation is fully testable
        without a real account."""
        OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        safe_to = to.replace("@", "_at_").replace(".", "_")
        path = OUTBOX_DIR / f"{timestamp}__{safe_to}.html"
        path.write_text(html, encoding="utf-8")

    async def _send_live(self, *, to: str, subject: str, html: str) -> None:
        """Real SendGrid v3 Mail Send API call — Section 0.4's one-env-var
        swap. Unverified against a live account (Section 16: no real API
        keys exist yet)."""
        import httpx

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={"Authorization": f"Bearer {load_api_key("sendgrid_api_key")}"},
                json={
                    "personalizations": [{"to": [{"email": to}]}],
                    "from": {"email": self._settings.sendgrid_from_address},
                    "subject": subject,
                    "content": [{"type": "text/html", "value": html}],
                },
            )
            resp.raise_for_status()
