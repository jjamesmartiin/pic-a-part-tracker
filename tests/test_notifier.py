from unittest.mock import MagicMock, patch

from picapart.notifier import EmailNotifier
from picapart.tracker import SearchQuery, SearchResult, Vehicle


def _result():
    return SearchResult(
        query=SearchQuery(makes="Honda", models="Civic"),
        vehicles=[Vehicle(year="2019", model="Civic", color="Red", row="12", store="Anaheim", stock="12345", vin="1HG", set_date="01/02/2026")],
    )


def test_from_env_returns_none_when_unconfigured(monkeypatch):
    monkeypatch.delenv("PICAPART_SMTP_HOST", raising=False)
    monkeypatch.delenv("PICAPART_EMAIL_TO", raising=False)
    assert EmailNotifier.from_env() is None


def test_from_env_splits_recipients(monkeypatch):
    monkeypatch.setenv("PICAPART_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("PICAPART_EMAIL_TO", "a@x.com, b@x.com")
    n = EmailNotifier.from_env()
    assert n.recipient_emails == ["a@x.com", "b@x.com"]
    assert n.smtp_port == 587
    assert n.use_tls is True


def test_notify_sends_one_message_over_tls_without_auth():
    n = EmailNotifier("smtp.example.com", 587, "from@x.com", ["to@x.com"])
    with patch("smtplib.SMTP") as smtp:
        n.notify(_result())
    server = smtp.return_value.__enter__.return_value
    server.starttls.assert_called_once()
    server.login.assert_not_called()
    msg = server.send_message.call_args[0][0]
    assert "Civic" in msg.get_content()
    assert msg["To"] == "to@x.com"


def test_notify_skips_empty_results():
    n = EmailNotifier("smtp.example.com", 587, "from@x.com", ["to@x.com"])
    with patch("smtplib.SMTP") as smtp:
        n.notify(SearchResult(query=SearchQuery(), vehicles=[]))
    smtp.assert_not_called()
