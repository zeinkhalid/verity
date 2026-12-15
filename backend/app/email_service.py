"""Editorial transactional email notifications for VERITY sign-ins.

Supports three zero-bloat providers (checked in priority order):
1. Brevo Transactional Email API (HTTPS 443 — never blocked on Render, 300 free emails/day to any recipient)
2. Resend HTTP API (HTTPS 443)
3. Gmail / Standard SMTP (SSL 465 or STARTTLS 587 with App Password)

Always runs in a FastAPI BackgroundTask so sign-in latency is unaffected and
email transport errors never block authentication.
"""

from __future__ import annotations

import html
import logging
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Callable

import httpx

from app.config import Settings, settings as default_settings

logger = logging.getLogger(__name__)

# Type alias for injectable email sender in tests
LoginEmailSender = Callable[[str, str, str, bool], bool]

_MANILA_TZ = timezone(timedelta(hours=8))


def detect_email_provider(config: Settings = default_settings) -> str:
    """Return active email provider name: 'brevo' | 'resend' | 'smtp' | 'disabled'."""
    if config.brevo_api_key.strip() and config.email_from.strip():
        return "brevo"
    if config.resend_api_key.strip() and config.email_from.strip():
        return "resend"
    if config.smtp_user.strip() and config.smtp_app_password.strip():
        return "smtp"
    return "disabled"


def build_login_email_content(
    *,
    user_name: str,
    user_email: str,
    auth_method: str = "Google Sign-In",
    is_new_user: bool = False,
    app_url: str = "https://verity-alpha-wheat.vercel.app",
    timestamp: datetime | None = None,
) -> tuple[str, str, str]:
    """Build (subject, plain_text, editorial_html) for a VERITY sign-in notification."""
    ts = (timestamp or datetime.now(_MANILA_TZ)).astimezone(_MANILA_TZ)
    date_str = ts.strftime("%A, %B %d, %Y")
    time_str = ts.strftime("%I:%M %p PHT").lstrip("0")

    clean_name = user_name.strip() or user_email.split("@")[0]
    first_name = clean_name.split()[0]
    esc_first = html.escape(first_name)
    esc_email = html.escape(user_email)
    esc_method = html.escape(auth_method)
    esc_url = html.escape(app_url.rstrip("/"))

    if is_new_user:
        subject = "verity sign-in confirmation"
        eyebrow = "Account Ready"
        headline_dark = "Welcome to"
        headline_sage = f"verity, {esc_first}."
        intro = (
            f"You're signed in via <strong>{esc_method}</strong> ({esc_email}). "
            "Upload your slides, PDFs, or lectures — every answer, quiz, and flashcard stays linked to your exact sources."
        )
    else:
        subject = "verity sign-in confirmation"
        eyebrow = "Sign-In Confirmed"
        headline_dark = "You're signed"
        headline_sage = f"in, {esc_first}."
        intro = (
            f"Signed in via <strong>{esc_method}</strong> ({esc_email}). "
            "Your readings, quizzes, and spaced-repetition flashcards are waiting right where you left them."
        )

    hero_img_url = f"{esc_url}/email-hero.jpg"

    plain_text = (
        f"verity — Sign-in confirmation\n\n"
        f"Hi {first_name},\n\n"
        f"You have successfully signed in to verity via {auth_method}.\n"
        f"Account: {user_email}\n"
        f"Time: {date_str} at {time_str}\n"
        f"Workspace: {app_url.rstrip('/')}\n\n"
        f"P.S. This is a personal project built by Zein Khalid. Because it is an AI study workspace, "
        f"it can still make mistakes or get things wrong — please double-check important exam facts "
        f"against your original readings. Zein Khalid is always open to honest feedback and "
        f"constructive criticism; feel free to reply directly to this email anytime.\n"
    )

    # Editorial two-card layout: top misty alpine hero photograph + pure white rounded editorial card
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(subject)}</title>
</head>
<body style="margin:0;padding:0;background-color:#F3F1EC;color:#1E221A;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;-webkit-font-smoothing:antialiased;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#F3F1EC;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;">

          <!-- 1. TOP FLOATING EDITORIAL HERO PHOTOGRAPH CARD -->
          <tr>
            <td style="padding-bottom:14px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-radius:16px;overflow:hidden;background-color:#26342A;">
                <tr>
                  <td style="padding:0;line-height:0;font-size:0;">
                    <a href="{esc_url}" target="_blank" rel="noopener noreferrer" style="display:block;text-decoration:none;">
                      <img src="{hero_img_url}" alt="verity — Editorial Study Workspace" width="560" style="display:block;width:100%;max-width:560px;height:auto;border:0;border-radius:16px;" />
                    </a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- 2. BOTTOM FLOATING PURE WHITE EDITORIAL CARD -->
          <tr>
            <td>
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#FFFFFF;border:1px solid #E6E3DA;border-radius:20px;overflow:hidden;">
                <tr>
                  <td style="padding:34px 32px 30px 32px;">

                    <!-- Wordmark + Quiet Status Pill -->
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:22px;">
                      <tr>
                        <td align="left" style="vertical-align:middle;">
                          <span style="font-size:26px;line-height:1;color:#4A5D4E;letter-spacing:-0.03em;">
                            <em style="font-family:Georgia,'Times New Roman',serif;font-style:italic;font-weight:400;">ve</em><span style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;font-weight:700;">rity</span>
                          </span>
                        </td>
                        <td align="right" style="vertical-align:middle;">
                          <span style="display:inline-block;background-color:#E8EDE9;color:#4A5D4E;font-size:11px;font-weight:600;letter-spacing:0.05em;text-transform:uppercase;padding:5px 11px;border-radius:999px;">
                            {eyebrow}
                          </span>
                        </td>
                      </tr>
                    </table>

                    <!-- Giant Two-Tone Tight-Tracked Editorial Headline -->
                    <h1 style="margin:0 0 14px 0;font-size:38px;line-height:1.06;font-weight:700;letter-spacing:-0.035em;color:#1E221A;">
                      {headline_dark}<br />
                      <span style="color:#4A5D4E;">{headline_sage}</span>
                    </h1>

                    <!-- Editorial Subtitle -->
                    <p style="margin:0 0 24px 0;font-size:14.5px;line-height:1.6;color:#5C6056;max-width:440px;">
                      {intro}
                    </p>

                    <!-- Single Clean CTA + Sign-In Timestamp -->
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:28px;">
                      <tr>
                        <td align="left" style="vertical-align:middle;padding-right:16px;">
                          <a href="{esc_url}" target="_blank" rel="noopener noreferrer" style="display:inline-block;background-color:#1E221A;color:#FAF9F6;text-decoration:none;font-size:13.5px;font-weight:600;padding:12px 24px;border-radius:999px;">
                            Open Workspace &rarr;
                          </a>
                        </td>
                        <td align="right" style="vertical-align:middle;font-size:11.5px;line-height:1.45;color:#8F9389;">
                          <div style="color:#5C6056;font-weight:600;">{date_str}</div>
                          <div>{time_str}</div>
                        </td>
                      </tr>
                    </table>

                    <!-- 3 Rounded Soft-Linen Mini Pillars (matching reference 3-pill footer row) -->
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:24px;">
                      <tr>
                        <td width="32%" style="background-color:#F5F4F0;border-radius:12px;padding:13px 14px;vertical-align:top;">
                          <div style="font-size:10.5px;color:#8F9389;font-weight:600;letter-spacing:0.04em;margin-bottom:4px;">01 &middot; SOURCES</div>
                          <div style="font-size:13px;color:#1E221A;font-weight:700;">Ask &amp; Verify</div>
                        </td>
                        <td width="2%">&nbsp;</td>
                        <td width="32%" style="background-color:#F5F4F0;border-radius:12px;padding:13px 14px;vertical-align:top;">
                          <div style="font-size:10.5px;color:#8F9389;font-weight:600;letter-spacing:0.04em;margin-bottom:4px;">02 &middot; RECALL</div>
                          <div style="font-size:13px;color:#1E221A;font-weight:700;">Quiz &amp; Feynman</div>
                        </td>
                        <td width="2%">&nbsp;</td>
                        <td width="32%" style="background-color:#F5F4F0;border-radius:12px;padding:13px 14px;vertical-align:top;">
                          <div style="font-size:10.5px;color:#8F9389;font-weight:600;letter-spacing:0.04em;margin-bottom:4px;">03 &middot; RETAIN</div>
                          <div style="font-size:13px;color:#1E221A;font-weight:700;">SM-2 Cards</div>
                        </td>
                      </tr>
                    </table>

                    <!-- Personal Project P.S. Note -->
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#F5F4F0;border-left:3px solid #4A5D4E;border-radius:0 10px 10px 0;">
                      <tr>
                        <td style="padding:14px 16px;font-size:12.5px;line-height:1.6;color:#4C5047;">
                          <strong style="color:#1E221A;">P.S.</strong> This is a personal project built by <strong style="color:#1E221A;">Zein Khalid</strong>. Because it&rsquo;s an evolving AI study tool, it can still make mistakes or get things wrong &mdash; please double-check critical exam facts against your original readings. <strong style="color:#1E221A;">Zein Khalid is always open to honest feedback and constructive criticism</strong> &mdash; simply reply to this email anytime!
                        </td>
                      </tr>
                    </table>

                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Quiet Minimal Footer -->
          <tr>
            <td align="center" style="padding:16px 12px 4px 12px;font-size:11px;line-height:1.5;color:#8F9389;">
              Sent to {esc_email} &middot; Built by Zein Khalid &middot; If this wasn&rsquo;t you, you can safely ignore this email.
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    return subject, plain_text, html_body


def send_login_notification_email(
    *,
    to_email: str,
    user_name: str,
    auth_method: str = "Google Sign-In",
    is_new_user: bool = False,
    config: Settings = default_settings,
) -> bool:
    """Send the styled VERITY sign-in email via Brevo, Resend, or Gmail SMTP.

    Returns True if delivered, False if email sending is unconfigured or failed.
    Never raises — safe to call inside FastAPI BackgroundTasks.
    """
    provider = detect_email_provider(config)
    if provider == "disabled":
        logger.debug("Email notifications disabled (no Brevo/Resend/SMTP credentials set).")
        return False

    subject, plain_text, html_body = build_login_email_content(
        user_name=user_name,
        user_email=to_email,
        auth_method=auth_method,
        is_new_user=is_new_user,
        app_url=config.app_url,
    )

    from_email = config.email_from.strip() or config.smtp_user.strip()
    from_name = config.email_from_name.strip() or "verity by Zein Khalid"
    reply_to = config.email_reply_to.strip() or from_email

    try:
        if provider == "brevo":
            resp = httpx.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "api-key": config.brevo_api_key.strip(),
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json={
                    "sender": {"name": from_name, "email": from_email},
                    "to": [{"email": to_email, "name": user_name}],
                    "replyTo": {"email": reply_to, "name": "Zein Khalid"},
                    "subject": subject,
                    "htmlContent": html_body,
                    "textContent": plain_text,
                },
                timeout=12.0,
            )
            if resp.status_code >= 400:
                logger.warning(
                    "Brevo email failed (HTTP %s): %s",
                    resp.status_code,
                    resp.text[:240],
                )
                return False
            logger.info("Sent VERITY sign-in email via Brevo to %s", to_email)
            return True

        if provider == "resend":
            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {config.resend_api_key.strip()}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": f"{from_name} <{from_email}>",
                    "to": [to_email],
                    "reply_to": reply_to,
                    "subject": subject,
                    "html": html_body,
                    "text": plain_text,
                },
                timeout=12.0,
            )
            if resp.status_code >= 400:
                logger.warning(
                    "Resend email failed (HTTP %s): %s",
                    resp.status_code,
                    resp.text[:240],
                )
                return False
            logger.info("Sent VERITY sign-in email via Resend to %s", to_email)
            return True

        # Gmail / Standard SMTP (SSL 465 or STARTTLS 587)
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = f"{from_name} <{from_email}>"
        msg["To"] = to_email
        msg["Reply-To"] = reply_to
        msg.set_content(plain_text)
        msg.add_alternative(html_body, subtype="html")

        host = config.smtp_host.strip() or "smtp.gmail.com"
        port = int(config.smtp_port or 465)
        user = config.smtp_user.strip()
        password = config.smtp_app_password.strip().replace(" ", "")

        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=12.0) as server:
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=12.0) as server:
                server.starttls()
                server.login(user, password)
                server.send_message(msg)

        logger.info("Sent VERITY sign-in email via SMTP (%s) to %s", host, to_email)
        return True
    except Exception as exc:
        logger.warning(
            "Sign-in email notification failed (%s) for %s: %s",
            provider,
            to_email,
            exc,
        )
        return False
