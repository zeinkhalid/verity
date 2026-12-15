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
        subject = f"Welcome to verity, {first_name} — you're signed in"
        eyebrow = "Welcome to verity"
        headline = f"Study from your actual readings, {esc_first}."
        intro = (
            "Your account is live and you have successfully signed in to <strong>verity</strong>. "
            "Upload your lecture slides, PDFs, audio/video recordings, or YouTube links — every answer, "
            "practice quiz, and flashcard stays grounded in your exact sources."
        )
    else:
        subject = f"Sign-in confirmed — verity ({time_str})"
        eyebrow = "Sign-in confirmed"
        headline = f"You're signed in, {esc_first}."
        intro = (
            f"You have successfully logged in to <strong>verity</strong> using <strong>{esc_method}</strong> "
            f"({esc_email}). Your notebooks, readings, quizzes, and spaced-repetition flashcards are ready right where you left them."
        )

    plain_text = (
        f"verity — Editorial Study & Writing Workspace\n\n"
        f"{'Welcome to verity' if is_new_user else 'Sign-in confirmed'}\n"
        f"Hi {first_name},\n\n"
        f"You have successfully signed in to verity via {auth_method} on {date_str} at {time_str}.\n"
        f"Open your workspace: {app_url.rstrip('/')}\n\n"
        f"What you can do inside verity:\n"
        f"- Ask Notes with exact character-offset source citations & conflict flags\n"
        f"- Practice Exam Quizzes (5/10/15Q), Weak-Spot Drills & Feynman Explain-It-Back grading\n"
        f"- 3D Spaced-Repetition Flashcards (SM-2) with 1-click Anki .csv export\n"
        f"- Honest Writing Studio style check & natural voice polisher\n\n"
        f"P.S. This is a personal project built by Zein Khalid. Because it is an evolving AI study tool, "
        f"it can still make mistakes or be wrong — always double-check critical exam facts against your "
        f"original readings. Zein Khalid is always open to honest feedback and constructive criticism; "
        f"feel free to reply directly to this email anytime!\n"
    )

    # DocuSign-inspired crisp editorial HTML email (100% inline CSS + tables for Gmail/Apple Mail/Outlook)
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(subject)}</title>
</head>
<body style="margin:0;padding:0;background-color:#FAF9F6;color:#1E221A;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;-webkit-font-smoothing:antialiased;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#FAF9F6;padding:28px 14px;">
    <tr>
      <td align="center">
        <!-- Main Editorial Container -->
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;background-color:#FFFFFF;border:1px solid #E4E1D8;border-radius:10px;overflow:hidden;">

          <!-- Top Wordmark Header (matching DocuSign editorial top bar) -->
          <tr>
            <td style="padding:22px 32px 18px 32px;background-color:#FFFFFF;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td align="left" style="vertical-align:middle;">
                    <span style="font-size:24px;line-height:1;color:#1E221A;letter-spacing:-0.03em;">
                      <em style="font-family:Georgia,'Times New Roman',serif;font-style:italic;font-weight:400;">ve</em><span style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;font-weight:700;">rity</span>
                    </span>
                  </td>
                  <td align="right" style="vertical-align:middle;font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:#8F9389;font-weight:600;">
                    Study Workspace
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Full-Bleed Forest-Sage Editorial Hero Banner (CSS gradient — renders crisply even with blocked images) -->
          <tr>
            <td style="padding:0 32px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-radius:8px;overflow:hidden;background-color:#243328;background-image:linear-gradient(135deg,#1E221A 0%,#2E4536 48%,#4A5D4E 100%);">
                <tr>
                  <td style="padding:40px 28px;text-align:left;">
                    <div style="font-size:11px;letter-spacing:0.14em;text-transform:uppercase;color:#C8D7CC;font-weight:600;margin-bottom:10px;">
                      Evidence-First Study Intelligence
                    </div>
                    <div style="font-family:Georgia,'Times New Roman',serif;font-size:32px;line-height:1.15;color:#FAF9F6;font-weight:400;letter-spacing:-0.02em;">
                      Every answer linked to your <em style="font-style:italic;color:#DCE8DF;">exact</em> readings.
                    </div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Main Headline + CTA + Timestamp Split Row (DocuSign layout) -->
          <tr>
            <td style="padding:30px 32px 24px 32px;">
              <div style="font-size:12px;font-weight:600;letter-spacing:0.06em;text-transform:uppercase;color:#4A5D4E;margin-bottom:8px;">
                {eyebrow}
              </div>
              <h1 style="margin:0 0 22px 0;font-size:28px;line-height:1.2;font-weight:700;letter-spacing:-0.025em;color:#1E221A;">
                {headline}
              </h1>

              <!-- 2-Column CTA + Date/Method Row -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td align="left" style="vertical-align:middle;padding-right:16px;">
                    <a href="{esc_url}" target="_blank" rel="noopener noreferrer" style="display:inline-block;background-color:#1E221A;color:#FAF9F6;text-decoration:none;font-size:14px;font-weight:600;padding:12px 24px;border-radius:6px;">
                      Open Workspace
                    </a>
                  </td>
                  <td align="left" style="vertical-align:middle;font-size:12.5px;line-height:1.5;color:#5C6056;">
                    <div style="font-weight:600;color:#1E221A;">{date_str}</div>
                    <div>{time_str} &middot; {esc_method}</div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- 1px Warm Stone Divider -->
          <tr>
            <td style="padding:0 32px;">
              <div style="height:1px;background-color:#E4E1D8;line-height:1px;font-size:1px;">&nbsp;</div>
            </td>
          </tr>

          <!-- Body Copy & Highlights -->
          <tr>
            <td style="padding:24px 32px 20px 32px;font-size:14.5px;line-height:1.65;color:#2E322A;">
              <p style="margin:0 0 16px 0;">
                {intro}
              </p>

              <p style="margin:0 0 10px 0;font-weight:600;color:#1E221A;">
                Inside your workspace:
              </p>
              <ul style="margin:0 0 20px 0;padding-left:20px;color:#3E4239;">
                <li style="margin-bottom:7px;"><strong>Ask Notes</strong> — multi-turn answers linked to exact passages, flagging when two readings disagree.</li>
                <li style="margin-bottom:7px;"><strong>Practice Quiz &amp; Feynman Mode</strong> — 5/10/15Q exam drills, weak-spot review, and from-memory recall grading.</li>
                <li style="margin-bottom:7px;"><strong>SM-2 Spaced-Repetition Flashcards</strong> — 3D flip cards with Anki <code>.csv</code> export.</li>
                <li style="margin-bottom:0;"><strong>Writing Studio</strong> — transparent style metrics and natural voice polisher.</li>
              </ul>

              <!-- Personal Project P.S. Callout Card -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#F3F1EC;border-left:3px solid #4A5D4E;border-radius:0 6px 6px 0;margin:22px 0;">
                <tr>
                  <td style="padding:16px 18px;font-size:13.5px;line-height:1.6;color:#454940;">
                    <strong style="color:#1E221A;">P.S.</strong> This is a personal project built by <strong style="color:#1E221A;">Zein Khalid</strong>. Because it&rsquo;s an evolving AI study workspace, it can still make mistakes or get things wrong &mdash; please always double-check critical exam facts against your original readings. <strong style="color:#1E221A;">Zein Khalid is always open to honest feedback and constructive criticism</strong> &mdash; just reply to this email anytime with bugs, critiques, or ideas!
                  </td>
                </tr>
              </table>

              <p style="margin:0 0 22px 0;color:#5C6056;">
                Good luck on your readings and exams!
              </p>

              <!-- Bottom Centered Primary CTA (DocuSign symmetry) -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td align="center" style="padding:4px 0 8px 0;">
                    <a href="{esc_url}" target="_blank" rel="noopener noreferrer" style="display:inline-block;background-color:#1E221A;color:#FAF9F6;text-decoration:none;font-size:14px;font-weight:600;padding:12px 28px;border-radius:6px;">
                      Continue Studying &rarr;
                    </a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Minimal Editorial Footer -->
          <tr>
            <td style="padding:16px 32px 22px 32px;background-color:#FAF9F6;border-top:1px solid #E4E1D8;font-size:11.5px;line-height:1.5;color:#8F9389;text-align:center;">
              Sent to {esc_email} because you signed in to <strong>verity</strong>.<br />
              Built with care by Zein Khalid &middot; If this wasn&rsquo;t you, you can safely ignore this message.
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
