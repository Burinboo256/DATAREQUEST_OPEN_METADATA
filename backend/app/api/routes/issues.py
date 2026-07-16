from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentUser, require_permission, require_same_origin
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.auth import AuthUser
from app.schemas.issues import (
    IssueAssigneeView,
    IssueAttachmentCreate,
    IssueAttachmentView,
    IssueCreate,
    IssueListResponse,
    IssueResolve,
    IssueUpdate,
    IssueView,
    MetadataProposalCreate,
    MetadataProposalListResponse,
    MetadataProposalView,
)
from app.services.attachments import (
    AttachmentNotFoundError,
    AttachmentValidationError,
    attachment_file,
    create_issue_attachment,
    list_issue_attachments,
)
from app.services.authorization import ISSUE_MANAGE, ISSUE_REPORT
from app.services.issues import (
    IssueConflictError,
    IssueNotFoundError,
    IssueValidationError,
    create_issue,
    create_metadata_proposal,
    issue_detail,
    list_issue_assignees,
    list_issues,
    list_metadata_proposals,
    resolve_issue,
    update_issue,
)
from app.services.workflow import ActionContext

router = APIRouter(tags=["issues"])
IssueReporter = Annotated[AuthUser, Depends(require_permission(ISSUE_REPORT))]
IssueManager = Annotated[AuthUser, Depends(require_permission(ISSUE_MANAGE))]


def _context(request: Request) -> ActionContext:
    return ActionContext(
        correlation_id=request.state.correlation_id,
        idempotency_key=request.headers.get("Idempotency-Key"),
        source_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, IssueNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    if isinstance(exc, IssueConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.post("/issues", response_model=IssueView, status_code=status.HTTP_201_CREATED)
def post_issue(
    payload: IssueCreate,
    request: Request,
    user: IssueReporter,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> IssueView:
    try:
        return create_issue(database, payload, user, _context(request))
    except (IssueNotFoundError, IssueConflictError, IssueValidationError) as exc:
        database.rollback()
        raise _error(exc) from exc


@router.get("/issues", response_model=IssueListResponse)
def get_issues(
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    issue_status: Annotated[str | None, Query(alias="status", max_length=40)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> IssueListResponse:
    if ISSUE_REPORT not in user.permissions and ISSUE_MANAGE not in user.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    return list_issues(database, user, issue_status, page, page_size)


@router.get("/issues/assignees", response_model=list[IssueAssigneeView])
def get_issue_assignees(
    _user: IssueManager,
    database: Annotated[Session, Depends(get_db)],
) -> list[IssueAssigneeView]:
    return list_issue_assignees(database)


@router.get("/issues/{issue_id}", response_model=IssueView)
def get_issue(
    issue_id: UUID,
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
) -> IssueView:
    if ISSUE_REPORT not in user.permissions and ISSUE_MANAGE not in user.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    try:
        return issue_detail(database, issue_id, user)
    except IssueNotFoundError as exc:
        raise _error(exc) from exc


@router.patch("/issues/{issue_id}", response_model=IssueView)
def patch_issue(
    issue_id: UUID,
    payload: IssueUpdate,
    request: Request,
    user: IssueManager,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> IssueView:
    try:
        return update_issue(database, issue_id, payload, user, _context(request))
    except (IssueNotFoundError, IssueConflictError, IssueValidationError) as exc:
        database.rollback()
        raise _error(exc) from exc


@router.post("/issues/{issue_id}/resolve", response_model=IssueView)
def post_resolve_issue(
    issue_id: UUID,
    payload: IssueResolve,
    request: Request,
    user: IssueManager,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> IssueView:
    try:
        return resolve_issue(database, issue_id, payload, user, _context(request))
    except (IssueNotFoundError, IssueConflictError, IssueValidationError) as exc:
        database.rollback()
        raise _error(exc) from exc


@router.post(
    "/issues/{issue_id}/metadata-proposals",
    response_model=MetadataProposalView,
    status_code=status.HTTP_201_CREATED,
)
def post_metadata_proposal(
    issue_id: UUID,
    payload: MetadataProposalCreate,
    request: Request,
    user: IssueManager,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> MetadataProposalView:
    try:
        return create_metadata_proposal(database, issue_id, payload, user, _context(request))
    except (IssueNotFoundError, IssueConflictError, IssueValidationError) as exc:
        database.rollback()
        raise _error(exc) from exc


@router.get("/metadata-proposals", response_model=MetadataProposalListResponse)
def get_metadata_proposals(
    _user: IssueManager,
    database: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> MetadataProposalListResponse:
    return list_metadata_proposals(database, page, page_size)


@router.post(
    "/issues/{issue_id}/attachments",
    response_model=IssueAttachmentView,
    status_code=status.HTTP_201_CREATED,
)
def post_issue_attachment(
    issue_id: UUID,
    payload: IssueAttachmentCreate,
    request: Request,
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> IssueAttachmentView:
    try:
        return create_issue_attachment(
            database, issue_id, payload, user, settings, _context(request)
        )
    except AttachmentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found"
        ) from exc
    except AttachmentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get("/issues/{issue_id}/attachments", response_model=list[IssueAttachmentView])
def get_issue_attachments(
    issue_id: UUID,
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[IssueAttachmentView]:
    try:
        return list_issue_attachments(database, issue_id, user, settings)
    except AttachmentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found"
        ) from exc


@router.get("/attachments/{attachment_id}/download", response_class=FileResponse)
def download_issue_attachment(
    attachment_id: UUID,
    expires: int,
    signature: str,
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FileResponse:
    try:
        path, attachment = attachment_file(
            database, attachment_id, expires, signature, user, settings
        )
    except AttachmentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found"
        ) from exc
    return FileResponse(path, media_type=attachment.mime_type, filename=attachment.filename)
