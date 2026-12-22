"""Investigation inputs: username validation/normalization and owner-scoped input operations.

Usernames are untrusted data. They are only ever stored and compared through bound SQL parameters,
never interpolated into SQL, shell commands, URLs or HTML.
"""

import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.models import InputType, InvestigationInput, User
from app.services.errors import ConflictError, NotFoundError
from app.services.investigation_service import get_owned_investigation

USERNAME_MAX_LENGTH = 100
_USERNAME_CHARACTERS = re.compile(r"[A-Za-z0-9._-]+")


class InvalidUsernameError(ValueError):
    """Raised with a message that is safe to show to the user."""


def validate_username(raw: str) -> str:
    """Return the trimmed username, or raise InvalidUsernameError."""
    value = raw.strip()
    if not value:
        raise InvalidUsernameError("Username is required")
    if len(value) > USERNAME_MAX_LENGTH:
        raise InvalidUsernameError(f"Username must be at most {USERNAME_MAX_LENGTH} characters")
    if not _USERNAME_CHARACTERS.fullmatch(value):
        raise InvalidUsernameError("Username may only contain letters, digits, '.', '_' and '-'")
    if not any(char.isalnum() for char in value):
        # "." or ".." would become a path segment in profile URLs and change their meaning.
        raise InvalidUsernameError("Username must contain at least one letter or digit")
    return value


def normalize_username(raw: str) -> str:
    """Canonical form: trimmed, validated, lower-case (the platforms we target treat usernames
    case-insensitively). No other characters are changed."""
    return validate_username(raw).lower()


def create_username_input(db: Session, owner: User, investigation_id: int, username: str) -> InvestigationInput:
    investigation = get_owned_investigation(db, owner, investigation_id)
    new_input = InvestigationInput(
        investigation_id=investigation.id, input_type=InputType.USERNAME, input_value=normalize_username(username)
    )
    db.add(new_input)
    investigation.updated_at = utc_now()  # inputs are part of the investigation's content
    try:
        db.commit()
    except IntegrityError:  # uq_investigation_inputs_username: the same canonical username already exists
        db.rollback()
        raise ConflictError("This username has already been added to this investigation") from None
    return new_input


def list_inputs(db: Session, owner: User, investigation_id: int) -> list[InvestigationInput]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    return list(
        db.scalars(
            select(InvestigationInput)
            .where(InvestigationInput.investigation_id == investigation.id)
            .order_by(InvestigationInput.created_at, InvestigationInput.id)
        )
    )


def delete_input(db: Session, owner: User, investigation_id: int, input_id: int) -> None:
    investigation = get_owned_investigation(db, owner, investigation_id)
    target = db.scalar(
        select(InvestigationInput).where(
            InvestigationInput.id == input_id, InvestigationInput.investigation_id == investigation.id
        )
    )
    if target is None:
        raise NotFoundError("Input not found")
    db.delete(target)
    investigation.updated_at = utc_now()
    db.commit()
