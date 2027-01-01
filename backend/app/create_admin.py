"""Creates the first administrator, or resets their password: python -m app.create_admin

The website offers the same on its first visit when DEMO_MODE is off. This is for people who prefer the command line.
"""

import getpass

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select

from .audit import audit
from .db import upgrade_database, write_session
from .fields import Email, NewPassword
from .models import User
from .security import hash_password
from .seed import sync_roles
from .setup import create_administrator


def main() -> None:
    try:
        email = TypeAdapter(Email).validate_python(input("Email: "))
        password = TypeAdapter(NewPassword).validate_python(getpass.getpass("Password (at least 12 characters): "))
    except ValidationError as error:
        raise SystemExit(error.errors()[0]["msg"]) from None
    if password != getpass.getpass("Password again: "):
        raise SystemExit("The passwords do not match")
    upgrade_database()
    with write_session() as session:
        sync_roles(session)
        user = session.scalar(select(User).where(User.email == email))
        if user:
            if user.role != "admin" or user.is_demo:
                raise SystemExit("This account is not an administrator, or it is a demo account")
            user.password_hash, user.active = hash_password(password), True
            user.session_version += 1
            audit(session, None, "auth.create_admin", email, label="Command line", entity=user)
        else:
            name = input("Full name: ").strip()[:100] or "Administrator"
            create_administrator(session, email, password, name, input("Organization: ").strip()[:100] or "Command Centre")
        session.commit()
    print(f"Administrator {email} is ready")


if __name__ == "__main__":
    main()
