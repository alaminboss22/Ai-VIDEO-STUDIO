import os
from sqlalchemy import select
from app.database import Base, SessionLocal, engine
from app.models import User
from app.security import hash_password

def main():
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "")
    name = os.environ.get("ADMIN_DISPLAY_NAME", "Studio Admin").strip()
    if not email or len(password) < 16:
        raise SystemExit("Set ADMIN_EMAIL and ADMIN_PASSWORD (minimum 16 characters).")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            user.role = "admin"
            user.password_hash = hash_password(password)
            user.display_name = name or "Studio Admin"
        else:
            db.add(User(email=email, password_hash=hash_password(password),
                        display_name=name or "Studio Admin", role="admin"))
        db.commit()
        print("Admin account created/updated. Keep credentials private.")
    finally:
        db.close()

if __name__ == "__main__":
    main()
