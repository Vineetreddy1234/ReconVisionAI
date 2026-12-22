"""Outgoing email over SMTP (stdlib smtplib). No third-party email service."""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import get_settings
from app.services.errors import ServiceUnavailableError

logger = logging.getLogger(__name__)


def send_email(
    to: str, subject: str, body: str, html: str | None = None, images: dict[str, bytes] | None = None
) -> None:
    """Send an email, or raise ServiceUnavailableError. Never logs the body when SMTP is configured.

    ``body`` is the plain-text version; ``html`` an optional HTML alternative whose ``cid:<name>`` images
    are given as ``images`` (PNG bytes by content id) and travel inside the message.
    """
    settings = get_settings()
    if not settings.smtp_host:
        if settings.environment in ("development", "test"):
            # Lets sign-up and password reset be tried locally without an SMTP account.
            logger.warning("SMTP_HOST is not set; email NOT sent. To: %s | %s\n%s", to, subject, body)
            return
        raise ServiceUnavailableError("Email delivery is not configured")

    message = EmailMessage()
    message["From"] = settings.smtp_from or settings.smtp_username
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    if html is not None:
        message.add_alternative(html, subtype="html")
        html_part = message.get_payload()[-1]
        for cid, png in (images or {}).items():
            html_part.add_related(png, "image", "png", cid=f"<{cid}>", filename=f"{cid}.png")

    context = ssl.create_default_context()
    try:
        if settings.smtp_security == "ssl":
            server: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds, context=context
            )
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds)
        with server:
            if settings.smtp_security == "starttls":
                server.starttls(context=context)
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        logger.error("email_send_failed error=%s", exc.__class__.__name__)  # no address: keep personal data out of logs
        raise ServiceUnavailableError("Could not send the email. Please try again later.") from None
