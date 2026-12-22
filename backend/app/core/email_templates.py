"""The one-time-code email: a branded HTML message plus a plain-text alternative.

The logo (a white circle with the mark inside) travels inside the email as a cid: image, so it shows
without any hosting and in clients that block remote images.
"""

import html
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

LOGO_CID = "reconvision-logo"
LOGO_PNG = (Path(__file__).resolve().parent.parent / "assets" / "email-logo.png").read_bytes()
APP = "ReconVision AI"

# The app's own colours (the same palette as the sign-in screen and sidebar).
INK = "#020617"  # near-black navy: header, code
TEXT = "#0f172a"
MUTED = "#475569"
SOFT = "#94a3b8"
LINE = "#e2e8f0"
PAGE = "#f1f5f9"
PANEL = "#f8fafc"

STRONG_APP = f'<strong style="color:{TEXT};">{APP}</strong>'


@dataclass(frozen=True)
class CodeEmailCopy:
    subject: str
    code_name: str  # for the plain-text version
    title: str
    subtitle: str
    intro_html: str  # trusted copy; may contain the bold app name
    ignore_text: str


SIGNUP = CodeEmailCopy(
    subject=f"Verify your email address for {APP}",
    code_name="verification",
    title="Verify Your Email",
    subtitle=f"Welcome to {APP}",
    intro_html=f"Thank you for signing up with {STRONG_APP}. To ensure the security of your account, "
    "please verify your email address by entering the code below.",
    ignore_text=f"If you didn't attempt to sign up for {APP}, you can safely disregard this email. "
    "Your email address may have been entered by mistake.",
)
PASSWORD_RESET = CodeEmailCopy(
    subject=f"Reset your {APP} password",
    code_name="password reset",
    title="Reset Your Password",
    subtitle=f"{APP} account recovery",
    intro_html=f"We received a request to reset the password of your {STRONG_APP} account. "
    "Enter the code below to choose a new password.",
    ignore_text="If you didn't ask to reset your password, you can safely ignore this email. "
    "Your password will not change.",
)
EMAIL_CHANGE = CodeEmailCopy(
    subject=f"Confirm your new {APP} email",
    code_name="email confirmation",
    title="Confirm Your New Email",
    subtitle=f"{APP} account security",
    intro_html=f"We received a request to change the email of your {STRONG_APP} account to this address. "
    "Enter the code below to confirm it.",
    ignore_text="If you didn't ask to change your email, you can safely ignore this message. Nothing will change.",
)


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    text: str
    html: str


def render_code_email(copy: CodeEmailCopy, code: str, minutes: int, name: str | None) -> RenderedEmail:
    """`name` comes from the user, so it is HTML-escaped; the copy itself is trusted."""
    hello = f"Hello {html.escape(name)}," if name else "Hello,"
    year = datetime.now(UTC).year
    text = (
        f"{'Hello ' + name if name else 'Hello'},\n\n"
        f"Your {APP} {copy.code_name} code is {code}.\n"
        f"It is valid for {minutes} minutes. {copy.ignore_text}\n\n"
        f"Best regards,\nThe {APP} Team\n"
    )
    body = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{copy.title}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
               background-color: {PAGE}; margin: 0; padding: 0; -webkit-font-smoothing: antialiased; }}
        .wrapper {{ width: 100%; table-layout: fixed; background-color: {PAGE}; padding-bottom: 40px; }}
        .container {{ max-width: 600px; margin: 0 auto; background-color: #ffffff; border-radius: 12px;
                     box-shadow: 0 4px 20px rgba(2, 6, 23, 0.10); overflow: hidden; margin-top: 40px; }}
        .header {{ background-color: {INK}; padding: 30px 40px; color: white; }}
        .header-table {{ width: 100%; border-collapse: collapse; }}
        .logo-cell {{ width: 60px; vertical-align: middle; }}
        .header-text-cell {{ text-align: center; vertical-align: middle; padding-right: 60px; }}
        .header-text h1 {{ margin: 0; font-size: 26px; color: white; font-weight: 700; letter-spacing: -0.5px; line-height: 1.2; }}
        .header-text p {{ margin: 4px 0 0; font-size: 16px; color: rgba(255, 255, 255, 0.85); }}
        .content {{ padding: 40px; }}
        .content p {{ font-size: 16px; line-height: 24px; color: {MUTED}; margin-bottom: 24px; }}
        .otp-container {{ background-color: {PANEL}; border: 1px solid {LINE}; border-radius: 12px; padding: 30px;
                         text-align: center; margin: 30px 0; }}
        .otp-label {{ font-size: 12px; text-transform: uppercase; letter-spacing: 1px; color: {SOFT}; font-weight: 600; margin-bottom: 12px; }}
        .otp-code {{ font-family: 'SF Mono', 'Fira Code', Consolas, monospace; font-size: 42px; font-weight: 800; color: {INK};
                    letter-spacing: 12px; margin: 0; }}
        .footer {{ padding: 30px 40px; background-color: #fcfcfd; border-top: 1px solid {PAGE}; text-align: center; }}
        .footer p {{ font-size: 13px; color: {SOFT}; margin: 0 0 10px; line-height: 20px; }}
        .warning-badge {{ display: inline-block; background-color: #fef3c7; color: #92400e; padding: 6px 12px; border-radius: 6px;
                         font-size: 13px; font-weight: 500; margin-bottom: 20px; }}
        /* Phones: tighter padding so the title stays on one or two lines. */
        @media (max-width: 480px) {{
            .container {{ margin-top: 16px; }}
            .header, .content, .footer {{ padding-left: 20px !important; padding-right: 20px !important; }}
            .header-text-cell {{ padding-right: 0 !important; padding-left: 12px; }}
            .header-text h1 {{ font-size: 22px; }}
            .otp-code {{ font-size: 34px; letter-spacing: 8px; }}
        }}
    </style>
</head>
<body>
    <div class="wrapper">
        <div class="container">
            <div class="header">
                <table class="header-table" role="presentation">
                    <tr>
                        <td class="logo-cell"><img src="cid:{LOGO_CID}" alt="{APP}" width="60" height="60" style="display:block;border-radius:50%;max-width:60px;max-height:60px;"></td>
                        <td class="header-text-cell">
                            <div class="header-text">
                                <h1>{copy.title}</h1>
                                <p>{copy.subtitle}</p>
                            </div>
                        </td>
                    </tr>
                </table>
            </div>
            <div class="content">
                <p>{hello}</p>
                <p>{copy.intro_html}</p>

                <div class="otp-container">
                    <div class="otp-label">Your Verification Code</div>
                    <div class="otp-code">{html.escape(code)}</div>
                </div>

                <div class="warning-badge">Valid for {minutes} minutes</div>

                <p><strong style="color:{TEXT};">Why am I receiving this?</strong><br>
                This verification step helps us confirm that you own this email address and protects your account from unauthorized access.</p>

                <p><strong style="color:{TEXT};">Didn't request this code?</strong><br>
                {copy.ignore_text}</p>

                <p>Best regards,<br>
                <strong style="color:{TEXT};">The {APP} Team</strong></p>
            </div>
            <div class="footer">
                <p>&copy; {year} {APP}. All rights reserved.</p>
                <p>This is an automated system message. Please do not reply to this email.</p>
            </div>
        </div>
    </div>
</body>
</html>
"""
    return RenderedEmail(subject=copy.subject, text=text, html=body)
