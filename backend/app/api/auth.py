from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, DbSession
from app.core.security import EMAIL_VERIFICATION_TTL, create_access_token
from app.schemas.auth import (
    AccountUsername,
    AccountDelete,
    CodeSent,
    EmailChangeConfirm,
    EmailChangeRequest,
    EmailCodeVerify,
    EmailRequest,
    EmailVerified,
    Message,
    PasswordChange,
    PasswordReset,
    SignupCodeRequest,
    Token,
    UserLogin,
    UserRegister,
    UsernameAvailability,
    UserUpdate,
)
from app.schemas.user import UserResponse
from app.core.rate_limit import RateLimitExceeded, client_ip, enforce, login_failures, per_ip
from app.services import audit_service, auth_service, otp_service
from app.services.errors import AuthenticationError

router = APIRouter(prefix="/auth", tags=["Auth"])

CODE_SENT = CodeSent(
    detail="A verification code has been sent to your email",
    expires_in=otp_service.CODE_TTL_SECONDS,
    resend_after=otp_service.RESEND_AFTER_SECONDS,
)
RESET_CODE_SENT = CODE_SENT.model_copy(update={"detail": "A reset code has been sent to your email"})


@router.post("/register/send-code", response_model=CodeSent, status_code=status.HTTP_202_ACCEPTED, dependencies=[per_ip("signup-code")])
def send_registration_code(data: SignupCodeRequest, db: DbSession) -> CodeSent:
    """Sign-up step 1: email a 6-digit code. `409` if the email is registered, `429` if asked again too soon."""
    auth_service.send_registration_code(db, data.email, data.first_name)
    return CODE_SENT


@router.post("/register/verify-code", response_model=EmailVerified, dependencies=[per_ip("signup-verify")])
def verify_registration_code(data: EmailCodeVerify) -> EmailVerified:
    """Sign-up step 2: exchange the emailed code for a verification token. `400` if wrong or expired."""
    token = auth_service.verify_registration_code(data.email, data.code)
    return EmailVerified(verification_token=token, expires_in=int(EMAIL_VERIFICATION_TTL.total_seconds()))


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED, dependencies=[per_ip("signup")])
def register(data: UserRegister, db: DbSession, request: Request) -> UserResponse:
    """Sign-up step 3: create the account for a verified email. Returns the public profile (never the hash)."""
    user = auth_service.register_user(db, data)
    audit_service.note(request, user_id=user.id, resource_id=user.id)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=Token)
def login(data: UserLogin, db: DbSession, request: Request) -> Token:
    """Exchange email or username + password for a bearer access token.

    Brute-force protection: after LOGIN_MAX_FAILURES_PER_ACCOUNT failures for one account, or
    LOGIN_MAX_FAILURES_PER_IP from one address, within LOGIN_FAILURE_WINDOW_SECONDS, further attempts get
    `429` (with Retry-After) until the oldest failure ages out. Applies to unknown accounts too, so it reveals
    nothing about which accounts exist. A successful sign-in clears the account's counter."""
    settings = get_settings()
    window = settings.login_failure_window_seconds
    # One counter per account whichever name it was given by (email or username); unknown names count on their own.
    account = auth_service.find_login_user(db, data.identifier)
    account_key = f"account:{account.id}" if account else f"name:{data.identifier}"
    keys = ((account_key, settings.login_max_failures_per_account), (f"ip:{client_ip(request)}", settings.login_max_failures_per_ip))
    wait = max(login_failures.retry_after(key, limit, window) for key, limit in keys)
    if wait:
        audit_service.note(request, reason="rate_limited")
        raise RateLimitExceeded(f"Too many failed sign-in attempts. Please try again in {wait} seconds.", wait)
    try:
        user = auth_service.authenticate_user(db, data)
    except AuthenticationError:
        for key, _ in keys:
            login_failures.hit(key)
        raise
    login_failures.clear(keys[0][0])
    audit_service.note(request, user_id=user.id, resource_id=user.id)
    expires_in = get_settings().access_token_expire_minutes * 60
    return Token(access_token=create_access_token(user.id), expires_in=expires_in)


@router.post("/password/forgot", response_model=CodeSent, status_code=status.HTTP_202_ACCEPTED, dependencies=[per_ip("password-forgot")])
def forgot_password(data: EmailRequest, db: DbSession) -> CodeSent:
    """Reset step 1: email a 6-digit code. `404` if no account uses this email (sign-up already reveals that),
    `429` if asked again too soon, `503` if the email could not be sent."""
    auth_service.send_password_reset_code(db, data.email)
    return RESET_CODE_SENT


@router.post("/password/verify-code", response_model=EmailVerified, dependencies=[per_ip("password-verify")])
def verify_password_reset_code(data: EmailCodeVerify) -> EmailVerified:
    """Reset step 2: exchange the emailed code for a reset token. `400` if wrong or expired."""
    token = auth_service.verify_password_reset_code(data.email, data.code)
    return EmailVerified(verification_token=token, expires_in=int(EMAIL_VERIFICATION_TTL.total_seconds()))


@router.post("/password/reset", response_model=Message, dependencies=[per_ip("password-reset")])
def reset_password(data: PasswordReset, db: DbSession) -> Message:
    """Reset step 3: set the new password with the token from step 2. `400` if the token expired."""
    auth_service.reset_password(db, data)
    return Message(detail="Your password has been reset. You can now sign in.")


@router.get("/me", response_model=UserResponse)
def read_current_user(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)


@router.patch("/me", response_model=UserResponse)
def update_current_user(data: UserUpdate, user: CurrentUser, db: DbSession) -> UserResponse:
    """Edit first name, last name and/or username. `409` if the username is taken."""
    return UserResponse.model_validate(auth_service.update_profile(db, user, data))


@router.post("/me/password", response_model=Message)
def change_password(data: PasswordChange, user: CurrentUser, db: DbSession) -> Message:
    """Change the password. `400` (not 401, so the session survives a typo) if the current one is wrong."""
    auth_service.change_password(db, user, data)
    return Message(detail="Your password has been changed.")


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_current_user(data: AccountDelete, user: CurrentUser, db: DbSession) -> Response:
    """Permanently delete the account and all of its investigations, results and stored images."""
    auth_service.delete_account(db, user, data)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/email/send-code", response_model=CodeSent, status_code=status.HTTP_202_ACCEPTED)
def send_email_change_code(data: EmailChangeRequest, user: CurrentUser, db: DbSession) -> CodeSent:
    """Change email, step 1: email a code to the NEW address.

    `400` same address, `409` address taken, `429` asked again too soon."""
    auth_service.request_email_change(db, user, data)
    return CODE_SENT


@router.post("/me/email", response_model=UserResponse)
def confirm_email_change(data: EmailChangeConfirm, user: CurrentUser, db: DbSession) -> UserResponse:
    """Change email, step 2: the code from the new address switches the account to it. `400` if wrong/expired."""
    return UserResponse.model_validate(auth_service.confirm_email_change(db, user, data))


# Checked while the person types (debounced), so it gets its own, larger allowance than sign-up itself.
USERNAME_CHECKS_PER_IP = 120
USERNAME_CHECK_WINDOW_SECONDS = 600


def _limit_username_checks(request: Request) -> None:
    enforce("username-check", client_ip(request), USERNAME_CHECKS_PER_IP, USERNAME_CHECK_WINDOW_SECONDS, "Too many requests.")


@router.get("/username-available", response_model=UsernameAvailability, dependencies=[Depends(_limit_username_checks)])
def username_available(username: Annotated[AccountUsername, Query()], db: DbSession) -> UsernameAvailability:
    """Whether a username can be used (sign-up and profile edit check it while typing). `422` if it breaks
    the username rules. Saving still re-checks, so two people picking the same name at once can't both win."""
    return UsernameAvailability(username=username, available=auth_service.username_available(db, username))
