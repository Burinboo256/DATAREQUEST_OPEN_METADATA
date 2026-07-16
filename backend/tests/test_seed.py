from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models import (
    AuditEvent,
    DataIssue,
    DataRequest,
    Notification,
    User,
    UserRoleAssignment,
)
from app.seed import seed


def test_seed_creates_required_synthetic_record_counts() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        assert seed(session) is True
        assert session.scalar(select(func.count()).select_from(User)) == 12
        assert session.scalar(select(func.count()).select_from(UserRoleAssignment)) == 12
        assert session.scalar(select(func.count()).select_from(DataRequest)) == 15
        assert session.scalar(select(func.count()).select_from(DataIssue)) == 6
        assert session.scalar(select(func.count()).select_from(Notification)) == 10
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 100
        assert seed(session) is False
