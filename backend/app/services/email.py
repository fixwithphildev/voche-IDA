"""
Sending emails.

The free server plan closes the mail ports, so there VOCHE hands its emails to Brevo over https
(BREVO_API_KEY). With SMTP_USER and SMTP_PASSWORD instead, it uses a mail server. With neither,
as in local development, nothing is sent.

Two kinds of addresses never get one: the sample accounts of db/seed.py, because some of those
belong to someone else, and on the test site everyone who is not in EMAIL_ONLY_TO, because people
try things there with invented addresses.
"""
import asyncio
import html
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import parseaddr
from typing import Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

BREVO = "https://api.brevo.com/v3/smtp/email"
SAMPLE_ACCOUNTS = {"admin@voche.com", "doctor@hospital.com", "patient@example.com", "patient2@example.com",
                   "patient3@example.com", "caregiver@example.com", "org_admin@pharma.com"}


class EmailError(Exception):
    """An email was not sent. The text says why, for the IT department."""


def on_test_site() -> bool:
    return "//preview." in settings.frontend_url


def text_block(text: str) -> str:
    """Plain text as paragraphs."""
    return "".join(f'<p style="margin:0 0 16px;font-size:16px;line-height:1.5;color:#3d4463;">{html.escape(p.strip())}</p>'
                   for p in text.split("\n\n") if p.strip())


def page(heading: str, body: str, link: Optional[str] = None, button: str = "Open VOCHE", below: str = "") -> str:
    """The look of every email. body and below are HTML, the rest is text."""
    action = (
        f'<p style="margin:24px 0 0;"><a href="{html.escape(link)}" style="display:inline-block;padding:12px 24px;background:#0066cc;'
        f'color:#ffffff;text-decoration:none;border-radius:8px;font-weight:600;">{html.escape(button)}</a></p>' if link else "")
    foot = f'<div style="margin-top:24px;padding-top:16px;border-top:1px solid #dfe5f1;font-size:13px;line-height:1.5;color:#5c6484;">{below}</div>' if below else ""
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>'
        '<body style="margin:0;padding:24px 12px;background:#f7f9fc;font-family:Arial,Helvetica,sans-serif;">'
        '<div style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #dfe5f1;border-radius:12px;padding:28px 24px;">'
        '<div style="color:#0066cc;font-weight:800;font-size:22px;letter-spacing:1px;margin-bottom:20px;">VOCHE</div>'
        f'<h1 style="margin:0 0 16px;color:#1f2340;font-size:20px;line-height:1.3;">{html.escape(heading)}</h1>'
        f"{body}{action}{foot}</div></body></html>")


class EmailService:
    @staticmethod
    def configured() -> bool:
        return bool(settings.brevo_api_key or (settings.smtp_user and settings.smtp_password))

    @staticmethod
    def why_not(address: str) -> Optional[str]:
        """Why VOCHE doesn't write to this address, or None if it does."""
        if not EmailService.configured():
            return "Emails are not set up yet: the server has no BREVO_API_KEY."
        if settings.brevo_api_key and not settings.email_from:
            return "Emails are not set up yet: the server has no EMAIL_FROM."
        if address.lower() in SAMPLE_ACCOUNTS:
            return "This is a sample account."
        only_to = {a.strip().lower() for a in settings.email_only_to.split(",") if a.strip()}
        if (only_to or on_test_site()) and address.lower() not in only_to:
            return "Only the addresses in EMAIL_ONLY_TO on the server get emails from here, and this one is not in it."
        return None

    @staticmethod
    async def send_message(to: str, subject: str, text: str, link: Optional[str] = None) -> bool:
        """Send a short plain email. Never raises: a failed email must not undo the action that triggered it."""
        try:
            return await EmailService.send(to, subject, page(subject, text_block(text), link), f"{text}\n\n{link}" if link else text)
        except EmailError:
            return False  # send has logged it

    @staticmethod
    async def send_password_reset(email: str, reset_token: str):
        link = f"{settings.frontend_url.rstrip('/')}/reset-password?token={reset_token}"
        text = ("We received a request to reset the password of your VOCHE account.\n\n"
                "Use this link to choose a new one. It works for 1 hour.")
        unasked = "Didn't you ask for this? Then you can ignore this email. Your password stays the same."
        return await EmailService.send(
            email, "Reset your password", page("Reset your password", text_block(text), link, "Choose a new password", unasked),
            f"{text}\n\n{link}\n\n{unasked}")

    @staticmethod
    async def send_trial_referral(email: str, doctor_name: str, trial_title: str, trial_id: str, has_account: bool):
        """Tell a patient their doctor referred them to a trial (or invite them to sign up first)."""
        site = settings.frontend_url.rstrip("/")
        link = f"{site}/trials/{trial_id}" if has_account else f"{site}/signup"
        action = "View the trial" if has_account else "Create a free account to view it"
        text = f"{doctor_name} has referred you to a clinical trial on VOCHE: {trial_title}."
        choice = "Joining a trial is always your choice. Please talk to your doctor before deciding."
        subject = "You have been referred to a clinical trial"
        return await EmailService.send(email, subject, page(subject, text_block(text), link, action, choice), f"{text}\n\n{action}: {link}\n\n{choice}")

    @staticmethod
    async def send_trial_alert(email: str, trial_title: str, trial_id: str, count: int = 1):
        """Instant trial alert: new or newly recruiting trials match one of the user's alerts. The title is of the first one."""
        link = f"{settings.frontend_url.rstrip('/')}/trials/{trial_id}"
        text = f"A clinical trial matching your alert is now open: {trial_title}."
        if count > 1:
            link = f"{settings.frontend_url.rstrip('/')}/trials"
            text = f"{count} clinical trials matching your alert are now open. One of them: {trial_title}."
        choice = "You can change or stop trial alerts in your VOCHE account settings."
        subject = "New trial matching your alert" if count == 1 else "New trials matching your alert"
        return await EmailService.send(email, subject, page(subject, text_block(text), link, "View the trial" if count == 1 else "View the trials", choice), f"{text}\n\n{link}\n\n{choice}")

    @staticmethod
    async def send(to: str, subject: str, html_content: str, text_content: str) -> bool:
        """Send one email, or raise EmailError. The log says to whom and about what, never what is in it."""
        reason = EmailService.why_not(to)
        if reason:
            logger.info(f"Email not sent to {to} ({subject}): {reason}")
            raise EmailError(reason)
        if on_test_site():
            subject = f"[Test site] {subject}"
        try:
            if settings.brevo_api_key:
                await EmailService._with_brevo(to, subject, html_content, text_content)
            else:
                await asyncio.to_thread(EmailService._with_smtp, to, subject, html_content, text_content)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Email to {to} failed ({subject}): {e}")
            raise e if isinstance(e, EmailError) else EmailError(f"The email could not be sent: {e or type(e).__name__}") from e
        logger.info(f"Email sent to {to} ({subject})")
        return True

    @staticmethod
    async def _with_brevo(to: str, subject: str, html_content: str, text_content: str) -> None:
        name, address = parseaddr(settings.email_from)
        async with httpx.AsyncClient(timeout=20) as client:
            res = await client.post(BREVO, headers={"api-key": settings.brevo_api_key, "accept": "application/json"}, json={
                "sender": {"name": name or "VOCHE", "email": address}, "to": [{"email": to}],
                "subject": subject, "htmlContent": html_content, "textContent": text_content})
        if res.status_code >= 300:
            try:
                said = res.json().get("message")
            except (ValueError, AttributeError):
                said = None
            raise EmailError(f"Brevo refused the email ({res.status_code}): {said or 'it gave no reason'}")

    @staticmethod
    def _with_smtp(to: str, subject: str, html_content: str, text_content: str) -> None:
        message = MIMEMultipart("alternative")
        message["Subject"] = subject
        message["From"] = settings.email_from or settings.smtp_user
        message["To"] = to
        message.attach(MIMEText(text_content, "plain"))
        message.attach(MIMEText(html_content, "html"))
        smtp_method = smtplib.SMTP_SSL if settings.smtp_port == 465 else smtplib.SMTP
        with smtp_method(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            if settings.smtp_port != 465:
                server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
