"""Transactional email via SMTP (stdlib smtplib)."""

from __future__ import annotations

import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)


def _email_enabled() -> bool:
    return os.getenv("EMAIL_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}


def _smtp_settings() -> dict[str, str | int | bool]:
    return {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": int(os.getenv("SMTP_PORT", "587")),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", "").strip(),
        "from_email": os.getenv("SMTP_FROM_EMAIL", os.getenv("SMTP_USER", "")).strip(),
        "from_name": os.getenv("SMTP_FROM_NAME", "VeriShield Insurance").strip(),
        "use_tls": os.getenv("SMTP_USE_TLS", "true").strip().lower() in {"1", "true", "yes", "on"},
    }


def _is_configured() -> bool:
    settings = _smtp_settings()
    return bool(settings["host"] and settings["user"] and settings["password"] and settings["from_email"])


def send_email(to_email: str, subject: str, body_text: str, body_html: str | None = None) -> bool:
    """Send an email. Returns True on success. Never raises — logs errors instead."""
    if not _email_enabled():
        logger.info("Email skipped (EMAIL_ENABLED is off): %s", subject)
        return False

    if not _is_configured():
        logger.warning("Email skipped (SMTP not configured): %s", subject)
        return False

    to_email = to_email.strip().lower()
    if not to_email:
        logger.warning("Email skipped (empty recipient): %s", subject)
        return False

    settings = _smtp_settings()
    from_email = str(settings["from_email"])
    from_name = str(settings["from_name"])

    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = f"{from_name} <{from_email}>"
    message["To"] = to_email
    message.attach(MIMEText(body_text, "plain", "utf-8"))
    if body_html:
        message.attach(MIMEText(body_html, "html", "utf-8"))

    try:
        with smtplib.SMTP(str(settings["host"]), int(settings["port"]), timeout=30) as server:
            if settings["use_tls"]:
                server.starttls()
            server.login(str(settings["user"]), str(settings["password"]))
            server.sendmail(from_email, [to_email], message.as_string())
        logger.info("Email sent to %s: %s", to_email, subject)
        return True
    except Exception as error:
        logger.exception("Failed to send email to %s (%s): %s", to_email, subject, error)
        return False


def notify_registration(name: str, email: str) -> bool:
    subject = "Welcome to VeriShield Insurance"
    text = (
        f"Hello {name},\n\n"
        "Your customer portal account has been created successfully.\n\n"
        "You can now log in to apply for insurance, upload documents, and submit claims.\n\n"
        "Thank you for choosing VeriShield Insurance Group.\n"
    )
    html = (
        f"<p>Hello <strong>{name}</strong>,</p>"
        "<p>Your customer portal account has been created successfully.</p>"
        "<p>You can now log in to apply for insurance, upload documents, and submit claims.</p>"
        "<p>Thank you for choosing <strong>VeriShield Insurance Group</strong>.</p>"
    )
    return send_email(email, subject, text, html)


def notify_application_submitted(name: str, email: str, application_id: int, product_type: str) -> bool:
    subject = f"Application #{application_id} received — {product_type}"
    text = (
        f"Hello {name},\n\n"
        f"We have received your insurance application (reference #{application_id}).\n"
        f"Product: {product_type}\n\n"
        "Our team will review your documents and contact you if anything else is needed. "
        "You will receive another email when a final decision is made.\n\n"
        "VeriShield Insurance Group\n"
    )
    html = (
        f"<p>Hello <strong>{name}</strong>,</p>"
        f"<p>We have received your insurance application <strong>#{application_id}</strong>.</p>"
        f"<p><strong>Product:</strong> {product_type}</p>"
        "<p>Our team will review your documents and contact you if anything else is needed. "
        "You will receive another email when a final decision is made.</p>"
        "<p>VeriShield Insurance Group</p>"
    )
    return send_email(email, subject, text, html)


def notify_claim_submitted(
    name: str,
    email: str,
    claim_id: int,
    claim_type: str,
    incident_date: str,
) -> bool:
    subject = f"Claim #{claim_id} submitted — {claim_type}"
    text = (
        f"Hello {name},\n\n"
        f"We have received your claim (reference #{claim_id}).\n"
        f"Type: {claim_type}\n"
        f"Incident date: {incident_date}\n\n"
        "Our claims team will review your submission and supporting documents. "
        "You will receive another email when your claim is approved.\n\n"
        "VeriShield Insurance Group\n"
    )
    html = (
        f"<p>Hello <strong>{name}</strong>,</p>"
        f"<p>We have received your claim <strong>#{claim_id}</strong>.</p>"
        f"<p><strong>Type:</strong> {claim_type}<br><strong>Incident date:</strong> {incident_date}</p>"
        "<p>Our claims team will review your submission. "
        "You will receive another email when your claim is approved.</p>"
        "<p>VeriShield Insurance Group</p>"
    )
    return send_email(email, subject, text, html)


def notify_application_approved(
    name: str,
    email: str,
    application_id: int,
    product_type: str,
    admin_notes: str = "",
) -> bool:
    subject = f"Application #{application_id} approved — {product_type}"
    notes_block = f"\n\nNotes from our team:\n{admin_notes}\n" if admin_notes.strip() else ""
    notes_html = f"<p><strong>Notes from our team:</strong><br>{admin_notes}</p>" if admin_notes.strip() else ""
    text = (
        f"Hello {name},\n\n"
        f"Good news — your insurance application #{application_id} ({product_type}) has been approved.\n"
        f"{notes_block}\n"
        "Thank you for trusting VeriShield Insurance Group.\n"
    )
    html = (
        f"<p>Hello <strong>{name}</strong>,</p>"
        f"<p>Good news — your insurance application <strong>#{application_id}</strong> "
        f"({product_type}) has been <strong>approved</strong>.</p>"
        f"{notes_html}"
        "<p>Thank you for trusting VeriShield Insurance Group.</p>"
    )
    return send_email(email, subject, text, html)


def notify_claim_approved(
    name: str,
    email: str,
    claim_id: int,
    claim_type: str,
    admin_notes: str = "",
) -> bool:
    subject = f"Claim #{claim_id} approved — {claim_type}"
    notes_block = f"\n\nNotes from our team:\n{admin_notes}\n" if admin_notes.strip() else ""
    notes_html = f"<p><strong>Notes from our team:</strong><br>{admin_notes}</p>" if admin_notes.strip() else ""
    text = (
        f"Hello {name},\n\n"
        f"Your claim #{claim_id} ({claim_type}) has been approved.\n"
        f"{notes_block}\n"
        "VeriShield Insurance Group\n"
    )
    html = (
        f"<p>Hello <strong>{name}</strong>,</p>"
        f"<p>Your claim <strong>#{claim_id}</strong> ({claim_type}) has been <strong>approved</strong>.</p>"
        f"{notes_html}"
        "<p>VeriShield Insurance Group</p>"
    )
    return send_email(email, subject, text, html)


def notify_application_rejected(
    name: str,
    email: str,
    application_id: int,
    product_type: str,
    admin_notes: str = "",
) -> bool:
    subject = f"Application #{application_id} update — {product_type}"
    notes_block = f"\n\nNotes from our team:\n{admin_notes}\n" if admin_notes.strip() else ""
    notes_html = f"<p><strong>Notes from our team:</strong><br>{admin_notes}</p>" if admin_notes.strip() else ""
    text = (
        f"Hello {name},\n\n"
        f"Your insurance application #{application_id} ({product_type}) has been rejected.\n"
        f"{notes_block}\n"
        "If you need help, please contact support or submit a new application with updated details.\n\n"
        "VeriShield Insurance Group\n"
    )
    html = (
        f"<p>Hello <strong>{name}</strong>,</p>"
        f"<p>Your insurance application <strong>#{application_id}</strong> "
        f"({product_type}) has been <strong>rejected</strong>.</p>"
        f"{notes_html}"
        "<p>If you need help, please contact support or submit a new application with updated details.</p>"
        "<p>VeriShield Insurance Group</p>"
    )
    return send_email(email, subject, text, html)


def notify_claim_rejected(
    name: str,
    email: str,
    claim_id: int,
    claim_type: str,
    admin_notes: str = "",
) -> bool:
    subject = f"Claim #{claim_id} update — {claim_type}"
    notes_block = f"\n\nNotes from our team:\n{admin_notes}\n" if admin_notes.strip() else ""
    notes_html = f"<p><strong>Notes from our team:</strong><br>{admin_notes}</p>" if admin_notes.strip() else ""
    text = (
        f"Hello {name},\n\n"
        f"Your claim #{claim_id} ({claim_type}) has been rejected.\n"
        f"{notes_block}\n"
        "If you need help, please contact support for next steps.\n\n"
        "VeriShield Insurance Group\n"
    )
    html = (
        f"<p>Hello <strong>{name}</strong>,</p>"
        f"<p>Your claim <strong>#{claim_id}</strong> ({claim_type}) has been <strong>rejected</strong>.</p>"
        f"{notes_html}"
        "<p>If you need help, please contact support for next steps.</p>"
        "<p>VeriShield Insurance Group</p>"
    )
    return send_email(email, subject, text, html)
