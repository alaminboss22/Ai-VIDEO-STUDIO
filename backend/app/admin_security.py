from typing import Annotated
from fastapi import Depends, HTTPException
from app.dependencies import get_current_user
from app.models import User
AdminUser = Annotated[User, Depends(get_current_user)]
def require_admin(user: AdminUser) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user
