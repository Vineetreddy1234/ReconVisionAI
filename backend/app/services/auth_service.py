from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.email_templates import EMAIL_CHANGE, LOGO_CID, LOGO_PNG, PASSWORD_RESET, SIGNUP, render_code_email
from app.core.mailer import send_email
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_email_verification_token,
    decode_email_verification_token,
    hash_password,
    verify_password,
)
from app.cv.storage import get_image_storage
from app.models import Image, Investigation, User
from app.schemas.auth import (
    AccountDelete,
    EmailChangeConfirm,
    EmailChangeRequest,
    PasswordChange,
    PasswordReset,
    UserLogin,
    UserRegister,
    UserUpdate,
)
from app.services import otp_service
from app.services.errors import (
    AuthenticationError,
    ConflictError,
    InactiveUserError,
    NotFoundError,
    ServiceUnavailableError,
    VerificationError,
)
from app.services.otp_service import OtpPurpose

INVALID_CREDENTIALS = "Incorrect email, username or password"
INVALID_CODE = "Invalid or expired code"
EMAIL_TAKEN = "An account with this email already exists"
USERNAME_TAKEN = "This username is already taken"


EMAIL_COPY = {OtpPurpose.REGISTER: SIGNUP, OtpPurpose.PASSWORD_RESET: PASSWORD_RESET, OtpPurpose.EMAIL_CHANGE: EMAIL_CHANGE}


def _send_code(purpose: OtpPurpose, email: str, code: str, name: str | None, key: str | None = None) -> None:
    """Email ``code`` to ``email``. ``key`` is what the code is stored under, when that isn't the address."""
    mail = render_code_email(EMAIL_COPY[purpose], code, otp_service.CODE_TTL_SECONDS // 60, name)
    try:
        send_email(email, mail.subject, mail.text, html=mail.html, images={LOGO_CID: LOGO_PNG})
    except ServiceUnavailableError:
        otp_service.forget(purpose, key or email)  # undelivered: don't make the user wait to retry
        raise


def send_registration_code(db: Session, email: str, first_name: str | None = None) -> None:
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise ConflictError(EMAIL_TAKEN)
    _send_code(OtpPurpose.REGISTER, email, otp_service.issue_code(OtpPurpose.REGISTER, email), first_name)


def verify_registration_code(email: str, code: str) -> str:
    """Exchange a correct sign-up code for an email-verification token."""
    if not otp_service.verify_code(OtpPurpose.REGISTER, email, code):
        raise VerificationError(INVALID_CODE)
    return create_email_verification_token(email)


def register_user(db: Session, data: UserRegister) -> User:
    if decode_email_verification_token(data.verification_token) != data.email:
        raise VerificationError("Verify your email address with a code before creating the account")
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        first_name=data.first_name,
        last_name=data.last_name,
        display_name=f"{data.first_name} {data.last_name}",
        username=data.username,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # unique(email) or unique(username); also covers concurrent registrations
        db.rollback()
        if db.scalar(select(User.id).where(User.username == data.username)) is not None:
            raise ConflictError(USERNAME_TAKEN) from None
        raise ConflictError(EMAIL_TAKEN) from None
    return user


def find_login_user(db: Session, identifier: str) -> User | None:
    """The account an (already lower-cased) email or username refers to."""
    column = User.email if "@" in identifier else User.username
    return db.scalar(select(User).where(column == identifier))


def authenticate_user(db: Session, data: UserLogin) -> User:
    user = find_login_user(db, data.identifier)
    # Always run one hash verification so unknown accounts and wrong passwords look identical.
    password_ok = verify_password(data.password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    if user is None or not password_ok:
        raise AuthenticationError(INVALID_CREDENTIALS)
    if not user.is_active:
        raise InactiveUserError("Account is disabled")
    return user


NO_ACCOUNT = "No account found with this email"
RESET_TOKEN = "password_reset"


def send_password_reset_code(db: Session, email: str) -> None:
    """Reset step 1: email a code, only to an existing, active account (`404` otherwise)."""
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active:
        raise NotFoundError(NO_ACCOUNT)
    code = otp_service.issue_code(OtpPurpose.PASSWORD_RESET, email)
    _send_code(OtpPurpose.PASSWORD_RESET, email, code, user.first_name or user.display_name)


def verify_password_reset_code(email: str, code: str) -> str:
    """Reset step 2: exchange a correct code for a short-lived reset token (the code is used up)."""
    if not otp_service.verify_code(OtpPurpose.PASSWORD_RESET, email, code):
        raise VerificationError(INVALID_CODE)
    return create_email_verification_token(email, RESET_TOKEN)


def reset_password(db: Session, data: PasswordReset) -> None:
    """Reset step 3: the new password, with the token from step 2."""
    if decode_email_verification_token(data.reset_token, RESET_TOKEN) != data.email:
        raise VerificationError("Your reset session has expired. Request a new code.")
    user = db.scalar(select(User).where(User.email == data.email))
    if user is None or not user.is_active:
        raise NotFoundError(NO_ACCOUNT)
    user.password_hash = hash_password(data.new_password)
    db.commit()



def update_profile(db: Session, user: User, data: UserUpdate) -> User:
    changes = data.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(user, field, value)
    if ("first_name" in changes or "last_name" in changes) and user.first_name and user.last_name:
        user.display_name = f"{user.first_name} {user.last_name}"
    try:
        db.commit()
    except IntegrityError:  # unique(username)
        db.rollback()
        raise ConflictError(USERNAME_TAKEN) from None
    db.refresh(user)
    return user


def _check_password(user: User, password: str) -> None:
    # 400, not 401: a 401 means "signed out" to the clients, and a typo here must not end the session.
    if not verify_password(password, user.password_hash):
        raise VerificationError("Current password is incorrect")


def change_password(db: Session, user: User, data: PasswordChange) -> None:
    _check_password(user, data.current_password)
    if data.new_password == data.current_password:
        raise VerificationError("The new password must be different from the current one")
    user.password_hash = hash_password(data.new_password)
    db.commit()


def delete_account(db: Session, user: User, data: AccountDelete) -> None:
    """Delete the account with all of its investigations (their data rows cascade) and stored images."""
    _check_password(user, data.password)
    owned = select(Investigation.id).where(Investigation.owner_id == user.id)
    image_paths = list(db.scalars(select(Image.file_path).where(Image.investigation_id.in_(owned))))
    for investigation in db.scalars(select(Investigation).where(Investigation.owner_id == user.id)):
        db.delete(investigation)
    db.delete(user)
    db.commit()
    storage = get_image_storage()
    for path in image_paths:  # files go only once the rows are gone for good
        storage.delete(path)


def _email_change_key(user: User, new_email: str) -> str:
    # Bound to the account and the new address: a code can't be replayed for another user or address.
    return f"{user.id}:{new_email}"


def request_email_change(db: Session, user: User, data: EmailChangeRequest) -> None:
    """Email a confirmation code to the new address (the account keeps its old email until confirmed).
    No password: the code sent to the new address is the confirmation."""
    if data.new_email == user.email:
        raise VerificationError("That is already your email address")
    if db.scalar(select(User.id).where(User.email == data.new_email)) is not None:
        raise ConflictError(EMAIL_TAKEN)
    key = _email_change_key(user, data.new_email)
    code = otp_service.issue_code(OtpPurpose.EMAIL_CHANGE, key)
    _send_code(OtpPurpose.EMAIL_CHANGE, data.new_email, code, user.first_name or user.display_name, key=key)


def confirm_email_change(db: Session, user: User, data: EmailChangeConfirm) -> User:
    if not otp_service.verify_code(OtpPurpose.EMAIL_CHANGE, _email_change_key(user, data.new_email), data.code):
        raise VerificationError(INVALID_CODE)
    user.email = data.new_email
    try:
        db.commit()
    except IntegrityError:  # taken by someone else since the code was sent
        db.rollback()
        raise ConflictError(EMAIL_TAKEN) from None
    db.refresh(user)
    return user


def username_available(db: Session, username: str) -> bool:
    """`username` is already normalised (lower case) by the schema; the database check is case-insensitive."""
    return db.scalar(select(User.id).where(User.username == username)) is None
