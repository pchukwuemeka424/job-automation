"""FastAPI dependencies — no login; uses a single local default user."""

from typing import Annotated

from fastapi import Depends

from app.models.autopilot import AutopilotSettings
from app.models.preferences import JobPreferences
from app.models.user import User

DEFAULT_USER_EMAIL = "local@careeros.app"
DEFAULT_USER_NAME = "Local User"


async def get_or_create_default_user() -> User:
    user = await User.find_one(User.email == DEFAULT_USER_EMAIL)
    if user is None:
        user = User(
            email=DEFAULT_USER_EMAIL,
            password_hash="no-login",
            full_name=DEFAULT_USER_NAME,
            is_active=True,
        )
        await user.insert()
        await JobPreferences(user_id=str(user.id)).insert()
        await AutopilotSettings(user_id=str(user.id)).insert()
    elif not user.is_active:
        user.is_active = True
        await user.save()
    return user


async def get_current_user() -> User:
    return await get_or_create_default_user()


CurrentUser = Annotated[User, Depends(get_current_user)]
