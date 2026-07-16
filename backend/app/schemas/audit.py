from pydantic import BaseModel

from app.schemas.workflow import AuditEventView


class AuditListResponse(BaseModel):
    items: list[AuditEventView]
    total: int
    page: int
    page_size: int
