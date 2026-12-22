from typing import Annotated, Literal

from pydantic import AfterValidator, AliasChoices, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128  # bounds hashing cost per request


def _check_password_strength(password: str) -> str:
    if not any(char.isalpha() for char in password) or not any(char.isdigit() for char in password):
        raise ValueError("Password must contain at least one letter and one digit")
    return password


NormalizedEmail = Annotated[EmailStr, AfterValidator(str.lower)]
PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
# Account handle: stored lower-case so "Alice" and "alice" can't both register.
AccountUsername = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=30, pattern=r"^[A-Za-z0-9._-]+$"),
    AfterValidator(str.lower),
]
NewPassword = Annotated[
    str,
    Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH),
    AfterValidator(_check_password_strength),
]


class UserRegister(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: PersonName
    last_name: PersonName
    email: NormalizedEmail
    username: AccountUsername
    password: NewPassword
    # From POST /auth/register/verify-code: proves the email was verified with a one-time code.
    verification_token: Annotated[str, Field(min_length=1, max_length=2048)]


class UserLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The account's email or username (a username can't contain "@", so the two never collide). Lower-cased like
    # both are stored. "email" is still accepted as the key for older clients.
    identifier: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=254),
        AfterValidator(str.lower),
        Field(validation_alias=AliasChoices("identifier", "email")),
    ]
    # Only bounded here; strength rules apply at registration, not at login.
    password: Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Lifetime of the access token in seconds")


OtpCode = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{6}$")]


class EmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail


class SignupCodeRequest(EmailRequest):
    first_name: PersonName | None = None  # only used to greet the person in the email


class EmailCodeVerify(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail
    code: OtpCode


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail
    # From POST /auth/password/verify-code: proves the reset code was entered correctly.
    reset_token: str = Field(min_length=1, max_length=2048)
    new_password: NewPassword


class CodeSent(BaseModel):
    detail: str
    expires_in: int = Field(description="Seconds until the code expires")
    resend_after: int = Field(description="Seconds before another code can be requested")


class EmailVerified(BaseModel):
    verification_token: str
    expires_in: int = Field(description="Seconds the token stays valid for completing sign-up")


class Message(BaseModel):
    detail: str


CurrentPassword = Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]


class UserUpdate(BaseModel):
    """Profile edit. Omitted fields stay unchanged; the email is changed elsewhere (it needs verifying)."""

    model_config = ConfigDict(extra="forbid")

    first_name: PersonName | None = None
    last_name: PersonName | None = None
    username: AccountUsername | None = None


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: CurrentPassword
    new_password: NewPassword


class AccountDelete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: CurrentPassword  # re-entered, so an unattended signed-in browser can't delete the account


class EmailChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_email: NormalizedEmail


class EmailChangeConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_email: NormalizedEmail
    code: OtpCode


class UsernameAvailability(BaseModel):
    username: str = Field(description="The username as it would be stored (lower case)")
    available: bool
