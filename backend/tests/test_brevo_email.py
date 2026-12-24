import io
import json
import urllib.error

from app import email_service


def _configure(monkeypatch):
    monkeypatch.setenv("SMTP_EMAIL", "cr@example.com")
    monkeypatch.setenv("BREVO_API_KEY", "test-key")
    monkeypatch.setenv("SMTP_APP_PASSWORD", "")


def test_brevo_key_sends_over_https(monkeypatch):
    _configure(monkeypatch)
    sent = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(email_service.urllib.request, "urlopen", lambda req, timeout: sent.append(req) or Response())
    ok, error = email_service.send_verification_code_email("s@example.com", recipient_name="S", code="123456")

    assert (ok, error) == (True, "")
    body = json.loads(sent[0].data)
    assert body["to"] == [{"email": "s@example.com"}]
    assert body["sender"]["email"] == "cr@example.com"
    assert "123456" in body["textContent"]
    assert sent[0].get_header("Api-key") == "test-key"


def test_brevo_rejection_reports_reason(monkeypatch):
    _configure(monkeypatch)

    def reject(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"message":"Key not found"}'))

    monkeypatch.setattr(email_service.urllib.request, "urlopen", reject)
    ok, error = email_service.send_verification_code_email("s@example.com", recipient_name="S", code="123456")

    assert not ok
    assert "401" in error and "Key not found" in error
