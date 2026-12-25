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
        "assigned": {
            "subject": "Review requested: {submission}",
            "lead": "<strong>{by}</strong> asked you to review the findings of <strong>{submission}</strong> "
                    "(project {project}).",
            "button": "Open the submission",
            "note": "You are receiving this because you are a reviewer in {org} on CADVisor.",
        },
        "analysis": {
            "subject": "Analysis finished: {submission}",
            "lead": "The analysis of <strong>{submission}</strong> (project {project}) has finished with "
                    "<strong>{total}</strong> findings: {critical} critical, {warning} warnings, {info} for information.",
            "failed": "The analysis of <strong>{submission}</strong> (project {project}) did not complete.",
            "not_assessed": "{count} checks could not be assessed; the run page says why.",
            "button": "Open the results",
            "note": "Decision support only, not a certified review. Findings need a reviewer's decision.",
        },
        "discussion": {
            "subject_comment": "New comment: {submission}",
            "subject_question": "Information requested: {submission}",
            "lead_comment": "<strong>{by}</strong> commented on a finding of <strong>{submission}</strong> (project {project}).",
            "lead_question": "<strong>{by}</strong> needs more information on a finding of <strong>{submission}</strong> "
                             "(project {project}) before deciding on it.",
            "finding": "Finding",
            "button": "Open the finding",
            "note": "You are receiving this because you started the analysis, prepared the submission, review it or "
                    "wrote on this finding.",
        },
        "account_deleted": {
            "subject": "Your CADVisor account was deleted",
            "lead": "Your CADVisor account (<strong>{email}</strong>) was deleted, as you asked.",
            "fine": "Your name, address and password were removed and you were signed out everywhere. What you did "
                    "in your organizations stays in their records, without your name.",
            "note": "If you did not ask for this, reply to this message straight away.",
        },
        "org_deleted": {
            "subject": "{org} was deleted on CADVisor",
            "lead": "<strong>{by}</strong> deleted the organization <strong>{org}</strong> on CADVisor.",
            "when": "Nobody can sign in to it any more. Its projects, drawings and findings are kept until "
                    "<strong>{date}</strong> and are then removed for good.",
            "owner": "As an owner you can undo this until then: sign in with your email and password and choose "
                     "to restore the organization.",
            "member": "Only an owner of the organization can undo this, until that date.",
            "button": "Sign in",
        },
        "payment": {
            "subject": "A payment for {org} failed",
            "lead": "The payment for the <strong>{plan}</strong> plan of <strong>{org}</strong> on CADVisor did not go through.",
            "grace": "Nothing changes until <strong>{date}</strong>: the payment is tried again automatically, and you can "
                     "change the card in the meantime. After that date, new projects, submissions and analyses wait "
                     "until the payment is made. Everything already in the account stays where it is.",
            "button": "Update the payment method",
            "note": "You are receiving this because you manage billing for {org}.",
        },
        "outcome": {
            "subject_approved": "Review complete, approved: {submission}",
            "subject_changes_requested": "Review complete, changes needed: {submission}",
            "lead_approved": "<strong>{by}</strong> completed the review of <strong>{submission}</strong> (project {project}): "
                             "<strong>approved</strong>.",
            "lead_changes_requested": "<strong>{by}</strong> completed the review of <strong>{submission}</strong> "
                                      "(project {project}): <strong>changes are needed</strong>.",
            "counts": "Of {total} findings, {accepted} were confirmed, {rejected} dismissed and {needs_info} wait for information.",
            "button": "Open the review",
            "note": "The reviewer's decisions are closed until the review is reopened.",
        },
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
        "assigned": {
            "subject": "Verificare solicitată: {submission}",
            "lead": "<strong>{by}</strong> te-a rugat să verifici constatările documentației <strong>{submission}</strong> "
                    "(proiectul {project}).",
            "button": "Deschide documentația",
            "note": "Primești acest e-mail pentru că ești verificator în {org} pe CADVisor.",
        },
        "analysis": {
            "subject": "Analiză încheiată: {submission}",
            "lead": "Analiza documentației <strong>{submission}</strong> (proiectul {project}) s-a încheiat cu "
                    "<strong>{total}</strong> constatări: {critical} critice, {warning} avertismente, {info} informări.",
            "failed": "Analiza documentației <strong>{submission}</strong> (proiectul {project}) nu s-a încheiat.",
            "not_assessed": "{count} verificări nu au putut fi evaluate; pagina rulării explică de ce.",
            "button": "Deschide rezultatele",
            "note": "Doar sprijin pentru decizie, nu o verificare atestată. Constatările au nevoie de decizia unui verificator.",
        },
        "discussion": {
            "subject_comment": "Comentariu nou: {submission}",
            "subject_question": "Informații solicitate: {submission}",
            "lead_comment": "<strong>{by}</strong> a comentat la o constatare din documentația <strong>{submission}</strong> "
                            "(proiectul {project}).",
            "lead_question": "<strong>{by}</strong> are nevoie de mai multe informații la o constatare din documentația "
                             "<strong>{submission}</strong> (proiectul {project}) înainte de a decide.",
            "finding": "Constatarea",
            "button": "Deschide constatarea",
            "note": "Primești acest e-mail pentru că ai pornit analiza, ai pregătit documentația, o verifici sau ai scris "
                    "la această constatare.",
        },
        "account_deleted": {
            "subject": "Contul tău CADVisor a fost șters",
            "lead": "Contul tău CADVisor (<strong>{email}</strong>) a fost șters, așa cum ai cerut.",
            "fine": "Numele, adresa și parola ta au fost eliminate și ai fost deconectat de peste tot. Ce ai lucrat "
                    "în organizațiile tale rămâne în evidențele lor, fără numele tău.",
            "note": "Dacă nu tu ai cerut acest lucru, răspunde imediat la acest mesaj.",
        },
        "org_deleted": {
            "subject": "{org} a fost ștearsă de pe CADVisor",
            "lead": "<strong>{by}</strong> a șters organizația <strong>{org}</strong> de pe CADVisor.",
            "when": "Nimeni nu se mai poate autentifica în ea. Proiectele, planșele și constatările ei se păstrează "
                    "până la <strong>{date}</strong>, apoi sunt eliminate definitiv.",
            "owner": "Ca proprietar, poți anula ștergerea până atunci: autentifică-te cu e-mailul și parola și alege "
                     "restaurarea organizației.",
            "member": "Doar un proprietar al organizației poate anula ștergerea, până la acea dată.",
            "button": "Autentificare",
        },
        "payment": {
            "subject": "O plată pentru {org} nu a reușit",
            "lead": "Plata pentru planul <strong>{plan}</strong> al organizației <strong>{org}</strong> pe CADVisor nu a reușit.",
            "grace": "Nu se schimbă nimic până la <strong>{date}</strong>: plata se reîncearcă automat, iar între timp poți "
                     "schimba cardul. După această dată, proiectele, documentațiile și analizele noi așteaptă până la "
                     "efectuarea plății. Tot ce există deja în cont rămâne la locul lui.",
            "button": "Actualizează metoda de plată",
            "note": "Primești acest e-mail pentru că gestionezi abonamentul organizației {org}.",
        },
        "outcome": {
            "subject_approved": "Verificare încheiată, aprobat: {submission}",
            "subject_changes_requested": "Verificare încheiată, sunt necesare modificări: {submission}",
            "lead_approved": "<strong>{by}</strong> a încheiat verificarea documentației <strong>{submission}</strong> "
                             "(proiectul {project}): <strong>aprobat</strong>.",
            "lead_changes_requested": "<strong>{by}</strong> a încheiat verificarea documentației <strong>{submission}</strong> "
                                      "(proiectul {project}): <strong>sunt necesare modificări</strong>.",
            "counts": "Din {total} constatări, {accepted} au fost confirmate, {rejected} respinse, iar {needs_info} așteaptă informații.",
            "button": "Deschide verificarea",
            "note": "Deciziile verificatorului rămân închise până la redeschiderea verificării.",
        },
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


# ---------------------------------------------------------------------------
# Review emails
# ---------------------------------------------------------------------------
# In the recipient's language. Names of submissions, projects and people are user-supplied: escaped.

async def send_reviewer_assigned_email(email: str, link: str, submission: str, project: str, by: str, org: str,
                                       language: Optional[str] = None) -> None:
    text = _text(language)
    part = text["assigned"]
    subject = part["subject"].format(submission=submission)
    content = f"""
      <p>{part["lead"].format(by=escape(by), submission=escape(submission), project=escape(project))}</p>
      <a href="{link}" class="btn">{part["button"]}</a>
      <hr class="divider" />
      <p class="small">{part["note"].format(org=escape(org))}</p>
    """
    await send_email(email, subject, _render(escape(subject), content, language))


async def send_analysis_finished_email(email: str, link: str, submission: str, project: str, counts: Optional[dict],
                                       not_assessed: int = 0, language: Optional[str] = None) -> None:
    """`counts` is {"total", "critical", "warning", "info"}; None when the run failed."""
    text = _text(language)
    part = text["analysis"]
    subject = part["subject"].format(submission=submission)
    names = dict(submission=escape(submission), project=escape(project))
    lead = part["lead"].format(**names, **counts) if counts else part["failed"].format(**names)
    extra = f'<p>{part["not_assessed"].format(count=not_assessed)}</p>' if counts and not_assessed else ""
    content = f"""
      <p>{lead}</p>{extra}
      <a href="{link}" class="btn">{part["button"]}</a>
      <hr class="divider" />
      <p class="small">{part["note"]}</p>
    """
    await send_email(email, subject, _render(escape(subject), content, language))


_QUOTE = '<blockquote style="margin:12px 0;padding:8px 14px;border-left:4px solid #C96442;color:#444;">{text}</blockquote>'


async def send_finding_discussion_email(email: str, link: str, submission: str, project: str, by: str, finding: str,
                                        text_written: str, question: bool = False, language: Optional[str] = None) -> None:
    """Someone wrote on a finding: a comment, or a reviewer's request for information."""
    text = _text(language)
    part = text["discussion"]
    kind = "question" if question else "comment"
    subject = part[f"subject_{kind}"].format(submission=submission)
    lead = part[f"lead_{kind}"].format(by=escape(by), submission=escape(submission), project=escape(project))
    said = _QUOTE.format(text=escape(text_written).replace("\n", "<br />")) if text_written else ""
    content = f"""
      <p>{lead}</p>
      <p class="small">{part["finding"]}: <strong>{escape(finding)}</strong></p>{said}
      <a href="{link}" class="btn">{part["button"]}</a>
      <hr class="divider" />
      <p class="small">{part["note"]}</p>
    """
    await send_email(email, subject, _render(escape(subject), content, language))


async def send_review_completed_email(email: str, link: str, submission: str, project: str, by: str, outcome: str,
                                      counts: dict, note: Optional[str] = None, language: Optional[str] = None) -> None:
    """`outcome` is approved or changes_requested; `counts` has total, accepted, rejected, needs_info."""
    text = _text(language)
    part = text["outcome"]
    subject = part[f"subject_{outcome}"].format(submission=submission)
    lead = part[f"lead_{outcome}"].format(by=escape(by), submission=escape(submission), project=escape(project))
    said = _QUOTE.format(text=escape(note).replace("\n", "<br />")) if note else ""
    content = f"""
      <p>{lead}</p>
      <p>{part["counts"].format(**counts)}</p>{said}
      <a href="{link}" class="btn">{part["button"]}</a>
      <hr class="divider" />
      <p class="small">{part["note"]}</p>
    """
    await send_email(email, subject, _render(escape(subject), content, language))


async def send_payment_failed_email(email: str, link: str, org: str, plan: str, grace_until: str,
                                    language: Optional[str] = None) -> None:
    """`grace_until` is a date already written for the reader."""
    part = _text(language)["payment"]
    subject = part["subject"].format(org=org)
    content = f"""
      <p>{part["lead"].format(org=escape(org), plan=escape(plan))}</p>
      <p>{part["grace"].format(date=escape(grace_until))}</p>
      <a href="{link}" class="btn">{part["button"]}</a>
      <hr class="divider" />
      <p class="small">{part["note"].format(org=escape(org))}</p>
    """
    await send_email(email, subject, _render(escape(subject), content, language))


# ---------------------------------------------------------------------------
# Account lifecycle emails
# ---------------------------------------------------------------------------

async def send_account_deleted_email(email: str, language: Optional[str] = None) -> None:
    part = _text(language)["account_deleted"]
    subject = part["subject"]
    content = f"""
      <p>{part["lead"].format(email=escape(email))}</p>
      <p>{part["fine"]}</p>
      <hr class="divider" />
      <p class="small">{part["note"]}</p>
    """
    await send_email(email, subject, _render(subject, content, language))


async def send_organization_deleted_email(email: str, org: str, by: str, removed_on: str, owner: bool,
                                          language: Optional[str] = None) -> None:
    """`removed_on` is a date already written for the reader."""
    part = _text(language)["org_deleted"]
    subject = part["subject"].format(org=org)
    content = f"""
      <p>{part["lead"].format(by=escape(by), org=escape(org))}</p>
      <p>{part["when"].format(date=escape(removed_on))}</p>
      <p>{part["owner"] if owner else part["member"]}</p>
      {f'<a href="{settings.FRONTEND_URL}/auth/login" class="btn">{part["button"]}</a>' if owner else ""}
    """
    await send_email(email, subject, _render(escape(subject), content, language))
