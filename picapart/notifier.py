from __future__ import annotations

import json
import typing
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path

if typing.TYPE_CHECKING:
    from .tracker import SearchResult


class Notifier(ABC):
    @abstractmethod
    def notify(self, result: SearchResult) -> None:
        ...


class StdoutNotifier(Notifier):
    def notify(self, result: SearchResult) -> None:
        if result.vehicles:
            print(f"\n[{result.timestamp.isoformat()}] Found {len(result.vehicles)} vehicle(s):")
            for v in result.vehicles:
                print(f"  {v.year} {v.model} - {v.color} ({v.store}) Stock#{v.stock}")
        elif result.parts:
            print(f"\n[{result.timestamp.isoformat()}] Part data: {len(result.parts)} options")
        else:
            print(f"\n[{result.timestamp.isoformat()}] No results")


class FileNotifier(Notifier):
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def notify(self, result: SearchResult) -> None:
        data = {
            "timestamp": result.timestamp.isoformat(),
            "query": {
                "makes": result.query.makes,
                "models": result.query.models,
                "years": result.query.years,
                "part_name": result.query.part_name,
            },
            "vehicles": [
                {
                    "year": v.year,
                    "model": v.model,
                    "row": v.row,
                    "store": v.store,
                    "color": v.color,
                    "stock": v.stock,
                    "vin": v.vin,
                    "set_date": v.set_date,
                }
                for v in result.vehicles
            ],
            "part_count": len(result.parts),
        }
        with self.path.open("a") as f:
            f.write(json.dumps(data) + "\n")


class MultiNotifier(Notifier):
    def __init__(self, notifiers: list[Notifier]):
        self.notifiers = notifiers

    def notify(self, result: SearchResult) -> None:
        for n in self.notifiers:
            n.notify(result)


class DesktopNotifier(Notifier):
    def __init__(self, title_prefix: str = "Pic-A-Part Alert"):
        self.title_prefix = title_prefix

    def notify(self, result: SearchResult) -> None:
        import subprocess
        if not result.vehicles:
            return
        
        title = f"{self.title_prefix}: {len(result.vehicles)} New Vehicle(s) Found!"
        body_lines = [
            f"{v.year} {v.model} ({v.color}) - Row {v.row} @ {v.store}"
            for v in result.vehicles[:5]
        ]
        if len(result.vehicles) > 5:
            body_lines.append(f"...and {len(result.vehicles) - 5} more.")
        
        body = "\n".join(body_lines)
        
        try:
            subprocess.run(["notify-send", title, body], check=False, stderr=subprocess.DEVNULL)
        except Exception:
            pass


class EmailNotifier(Notifier):
    """Sends alerts over SMTP. Password may be empty for an unauthenticated relay."""

    def __init__(
        self,
        smtp_server: str,
        smtp_port: int,
        sender_email: str,
        recipient_emails: list[str],
        sender_password: str = "",
        use_tls: bool = True,
        title_prefix: str = "Pic-A-Part Alert",
    ):
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.sender_email = sender_email
        self.sender_password = sender_password
        self.recipient_emails = recipient_emails
        self.title_prefix = title_prefix
        self.use_tls = use_tls

    @classmethod
    def from_env(cls) -> "EmailNotifier | None":
        """Build from PICAPART_SMTP_HOST / _PORT / _USER / _PASSWORD / _TLS / PICAPART_EMAIL_TO."""
        import os

        host = os.environ.get("PICAPART_SMTP_HOST")
        to = os.environ.get("PICAPART_EMAIL_TO")
        if not host or not to:
            return None
        return cls(
            smtp_server=host,
            smtp_port=int(os.environ.get("PICAPART_SMTP_PORT", 587)),
            sender_email=os.environ.get("PICAPART_SMTP_USER", "picapart@localhost"),
            sender_password=os.environ.get("PICAPART_SMTP_PASSWORD", ""),
            recipient_emails=[e.strip() for e in to.split(",") if e.strip()],
            use_tls=os.environ.get("PICAPART_SMTP_TLS", "1") != "0",
        )

    def notify(self, result: SearchResult) -> None:
        import smtplib
        from email.message import EmailMessage

        if not result.vehicles:
            return

        title = f"{self.title_prefix}: {len(result.vehicles)} New Vehicle(s) Found!"
        body_lines = [
            f"{v.year} {v.model} ({v.color}) - Row {v.row} @ {v.store} - Stock#{v.stock}"
            for v in result.vehicles[:25]
        ]
        if len(result.vehicles) > 25:
            body_lines.append(f"...and {len(result.vehicles) - 25} more.")

        msg = EmailMessage()
        msg["Subject"] = title
        msg["From"] = self.sender_email
        msg["To"] = ", ".join(self.recipient_emails)
        msg.set_content("\n".join(body_lines))

        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=30) as server:
                if self.use_tls:
                    server.starttls()
                if self.sender_password:
                    server.login(self.sender_email, self.sender_password)
                server.send_message(msg)
            print(f"Email sent to: {', '.join(self.recipient_emails)}")
        except (smtplib.SMTPException, OSError) as e:
            print(f"Email error: {e}")

