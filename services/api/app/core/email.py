"""
Email service — async SMTP sending via asyncio.to_thread (no executor needed).
No additional dependencies required (uses stdlib smtplib).
"""
import asyncio
import logging
import smtplib
from html import escape
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from app.core import i18n
from app.core.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Core send
# ---------------------------------------------------------------------------

def _send_smtp(to: str, subject: str, html: str) -> None:
    """Blocking SMTP deliver — always called via executor."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to
    msg.attach(MIMEText(html, "html", "utf-8"))

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
        if settings.SMTP_TLS:
            smtp.starttls()
        if settings.SMTP_USER:
            smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD or "")
        smtp.sendmail(settings.SMTP_FROM, [to], msg.as_string())


async def send_email(to: str, subject: str, html: str) -> None:
    """Send an HTML email. Logs and swallows errors so auth flows are never blocked."""
    if not settings.SMTP_ENABLED:
        logger.info("[EMAIL DISABLED] To=%s | Subject=%s", to, subject)
        return
    try:
        await asyncio.to_thread(_send_smtp, to, subject, html)
        logger.info("Email sent: To=%s | Subject=%s", to, subject)
    except Exception as exc:
        logger.error("Failed to send email to %s: %s | SMTP=%s:%s", to, exc, settings.SMTP_HOST, settings.SMTP_PORT)


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

_BASE = """<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{subject}</title>
  <style>
    body {{ margin:0; padding:0; background:#F5F2EE; font-family:'Helvetica Neue',Arial,sans-serif; }}
    .wrapper {{ max-width:560px; margin:40px auto; background:#ffffff; border-radius:8px; overflow:hidden; border:1px solid #E5E0D8; }}
    .header {{ background:#C96442; padding:32px 40px; }}
    .header h1 {{ margin:0; color:#ffffff; font-size:22px; font-weight:700; letter-spacing:-0.3px; }}
    .body {{ padding:36px 40px; color:#2D2926; }}
    .body p {{ margin:0 0 18px; font-size:15px; line-height:1.6; color:#4A4540; }}
    .btn {{ display:inline-block; margin:8px 0 24px; padding:14px 28px; background:#C96442; color:#ffffff !important; text-decoration:none; border-radius:6px; font-size:15px; font-weight:600; }}
    .divider {{ border:none; border-top:1px solid #E5E0D8; margin:24px 0; }}
    .small {{ font-size:13px; color:#8A7F78; line-height:1.5; }}
    .footer {{ padding:20px 40px; background:#FAF8F5; border-top:1px solid #E5E0D8; font-size:12px; color:#8A7F78; text-align:center; }}
  </style>
</head>
<body>
  <div class="wrapper">
    <div class="header"><h1>CADVisor</h1></div>
    <div class="body">{content}</div>
    <div class="footer">{footer}</div>
  </div>
</body>
</html>"""

_LINK = '<a href="{link}" style="color:#C96442;">{link}</a>'

# Every email in every language. {link}, {email}, {org}, {inviter} and {role}
# are filled in already escaped; the sentences themselves are ours.
_TEXT = {
    "en": {
        "footer": "This email was sent by CADVisor. If you did not request this, you can safely ignore it.",
        "paste": "If the button above doesn't work, paste this link into your browser:",
        "verify": {
            "subject": "Verify your email — CADVisor",
            "lead": "Welcome to <strong>CADVisor</strong>! Please verify your email address to get started.",
            "button": "Verify email address",
            "note": "This link expires in <strong>24 hours</strong>. If you did not create an account, no action is needed.",
        },
        "reset": {
            "subject": "Reset your password — CADVisor",
            "lead": "We received a request to reset the password for your CADVisor account (<strong>{email}</strong>).",
            "button": "Reset password",
            "note": "This link expires in <strong>1 hour</strong>. If you did not request a password reset, you can safely "
                    "ignore this email — your password will not change.",
        },
        "changed": {
            "subject": "Your password was changed — CADVisor",
            "lead": "The password for your CADVisor account (<strong>{email}</strong>) was successfully changed.",
            "fine": "If you made this change, no further action is needed.",
            "note": "<strong>Did not make this change?</strong> Your account may be compromised. Please "
                    '<a href="{link}" style="color:#C96442;">reset your password immediately</a> and contact support.',
        },
        "invitation": {
            "subject": "You have been invited to {org} on CADVisor",
            "lead": "<strong>{inviter}</strong> invited you to join <strong>{org}</strong> on CADVisor as <strong>{role}</strong>.",
            "button": "Accept invitation",
            "note": "This invitation expires in <strong>7 days</strong>. If you were not expecting it, you can safely ignore this email.",
        },
        "roles": {"owner": "owner", "admin": "admin", "reviewer": "reviewer", "submitter": "submitter", "viewer": "viewer"},
    },
    "ro": {
        "footer": "Acest e-mail a fost trimis de CADVisor. Dacă nu tu ai făcut cererea, îl poți ignora.",
        "paste": "Dacă butonul de mai sus nu funcționează, copiază această adresă în browser:",
        "verify": {
            "subject": "Confirmă adresa de e-mail — CADVisor",
            "lead": "Bine ai venit în <strong>CADVisor</strong>! Confirmă adresa de e-mail ca să poți începe.",
            "button": "Confirmă adresa de e-mail",
            "note": "Linkul expiră în <strong>24 de ore</strong>. Dacă nu ai creat un cont, nu trebuie să faci nimic.",
        },
        "reset": {
            "subject": "Resetează parola — CADVisor",
            "lead": "Am primit o cerere de resetare a parolei pentru contul tău CADVisor (<strong>{email}</strong>).",
            "button": "Resetează parola",
            "note": "Linkul expiră într-o <strong>oră</strong>. Dacă nu ai cerut resetarea parolei, poți ignora acest "
                    "e-mail — parola rămâne neschimbată.",
        },
        "changed": {
            "subject": "Parola ta a fost schimbată — CADVisor",
            "lead": "Parola contului tău CADVisor (<strong>{email}</strong>) a fost schimbată.",
            "fine": "Dacă tu ai făcut schimbarea, nu trebuie să faci nimic.",
            "note": "<strong>Nu tu ai făcut schimbarea?</strong> Este posibil ca altcineva să aibă acces la cont. "
                    '<a href="{link}" style="color:#C96442;">Resetează parola imediat</a> și contactează-ne.',
        },
        "invitation": {
            "subject": "Ai fost invitat în {org} pe CADVisor",
            "lead": "<strong>{inviter}</strong> te-a invitat în <strong>{org}</strong> pe CADVisor, cu rolul de <strong>{role}</strong>.",
            "button": "Acceptă invitația",
            "note": "Invitația expiră în <strong>7 zile</strong>. Dacă nu o așteptai, poți ignora acest e-mail.",
        },
        "roles": {"owner": "proprietar", "admin": "administrator", "reviewer": "verificator", "submitter": "proiectant",
                  "viewer": "cititor"},
    },
}


def _text(language: Optional[str]) -> dict:
    return _TEXT[i18n.normalise(language)]


def _render(subject: str, content: str, language: Optional[str] = None) -> str:
    return _BASE.format(subject=subject, content=content, lang=i18n.normalise(language),
                        footer=_text(language)["footer"])


def _with_button(text: dict, part: dict, link: str, **values) -> str:
    return f"""
      <p>{part["lead"].format(**values)}</p>
      <a href="{link}" class="btn">{part["button"]}</a>
      <hr class="divider" />
      <p class="small">{part["note"]}</p>
      <p class="small">{text["paste"]}<br />{_LINK.format(link=link)}</p>
    """


# ---------------------------------------------------------------------------
# Auth emails
# ---------------------------------------------------------------------------
# `language` is the recipient's: the one they chose, else their organization's.

async def send_verification_email(email: str, token: str, language: Optional[str] = None) -> None:
    link = f"{settings.FRONTEND_URL}/auth/verify-email?token={token}"
    text = _text(language)
    subject = text["verify"]["subject"]
    await send_email(email, subject, _render(subject, _with_button(text, text["verify"], link), language))


async def send_password_reset_email(email: str, token: str, language: Optional[str] = None) -> None:
    link = f"{settings.FRONTEND_URL}/auth/reset-password?token={token}"
    text = _text(language)
    subject = text["reset"]["subject"]
    content = _with_button(text, text["reset"], link, email=escape(email))
    await send_email(email, subject, _render(subject, content, language))


async def send_password_changed_email(email: str, language: Optional[str] = None) -> None:
    part = _text(language)["changed"]
    subject = part["subject"]
    content = f"""
      <p>{part["lead"].format(email=escape(email))}</p>
      <p>{part["fine"]}</p>
      <hr class="divider" />
      <p class="small">{part["note"].format(link=f"{settings.FRONTEND_URL}/auth/forgot-password")}</p>
    """
    await send_email(email, subject, _render(subject, content, language))


# ---------------------------------------------------------------------------
# Team emails
# ---------------------------------------------------------------------------

async def send_invitation_email(email: str, token: str, org_name: str, inviter_name: str, role: str,
                                language: Optional[str] = None) -> None:
    """In the organization's language: the person invited has not chosen one yet."""
    link = f"{settings.FRONTEND_URL}/auth/accept-invite?token={token}"
    text = _text(language)
    part = text["invitation"]
    subject = part["subject"].format(org=org_name)
    # Organization and inviter names are user-supplied: escape them for HTML
    content = _with_button(text, part, link, org=escape(org_name), inviter=escape(inviter_name),
                           role=escape(text["roles"].get(role, role)))
    await send_email(email, subject, _render(escape(subject), content, language))
