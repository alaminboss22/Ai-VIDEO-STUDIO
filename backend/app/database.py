from collections.abc import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from app.settings import settings
class Base(DeclarativeBase): pass
kwargs={"pool_pre_ping":True}
if settings.database_url.startswith("sqlite"): kwargs["connect_args"]={"check_same_thread":False}
engine=create_engine(settings.database_url,**kwargs)
SessionLocal=sessionmaker(bind=engine,autoflush=False,expire_on_commit=False)
def get_db() -> Generator[Session,None,None]:
    db=SessionLocal()
    try: yield db
    finally: db.close()
