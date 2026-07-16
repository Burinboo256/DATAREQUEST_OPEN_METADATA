import base64
import binascii
import hashlib
import hmac
import time
import uuid
from pathlib import Path
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.metrics import metrics
from app.models import DataIssue, RequestAttachment
from app.schemas.auth import AuthUser
from app.schemas.issues import IssueAttachmentCreate, IssueAttachmentView
from app.services.audit import record_audit
from app.services.authorization import ISSUE_MANAGE
from app.services.workflow import ActionContext

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "text/csv",
    "text/plain",
}


class AttachmentNotFoundError(Exception):
    pass


class AttachmentValidationError(Exception):
    pass


class MalwareScanner(Protocol):
    def scan(self, content: bytes) -> str: ...


class PlaceholderMalwareScanner:
    def scan(self, content: bytes) -> str:
        if not content:
            raise AttachmentValidationError("Attachment is empty")
        return "CLEAN"


class HttpMalwareScanner:
    """Backend-only adapter for an organization-managed scanning service."""

    def __init__(
        self,
        settings: Settings,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport

    def scan(self, content: bytes) -> str:
        if not content:
            raise AttachmentValidationError("Attachment is empty")
        if not self._settings.malware_scanner_url:
            raise AttachmentValidationError("Malware scanner is not configured")
        headers = {"Content-Type": "application/octet-stream", "Accept": "application/json"}
        token = self._settings.malware_scanner_token
        if token is not None and token.get_secret_value():
            headers["Authorization"] = f"Bearer {token.get_secret_value()}"
        attempts = self._settings.malware_scanner_max_attempts
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                with httpx.Client(
                    timeout=self._settings.malware_scanner_timeout_seconds,
                    transport=self._transport,
                ) as client:
                    response = client.post(
                        self._settings.malware_scanner_url,
                        content=content,
                        headers=headers,
                    )
                    response.raise_for_status()
                    payload: object = response.json()
                scan_status = payload.get("status") if isinstance(payload, dict) else None
                if scan_status not in {"CLEAN", "INFECTED", "ERROR"}:
                    raise AttachmentValidationError("Malware scanner returned an invalid response")
                if scan_status != "ERROR":
                    return str(scan_status)
                last_error = AttachmentValidationError("Malware scanner reported an error")
            except AttachmentValidationError:
                metrics.increment_failure("scanner")
                raise
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
            if attempt + 1 < attempts:
                time.sleep(self._settings.malware_scanner_retry_backoff_seconds * (attempt + 1))
        metrics.increment_failure("scanner")
        raise AttachmentValidationError("Malware scanner is unavailable") from last_error


def configured_scanner(settings: Settings) -> MalwareScanner:
    if settings.malware_scanner_mode == "http":
        return HttpMalwareScanner(settings)
    return PlaceholderMalwareScanner()


def create_issue_attachment(
    database: Session,
    issue_id: uuid.UUID,
    payload: IssueAttachmentCreate,
    user: AuthUser,
    settings: Settings,
    context: ActionContext,
    scanner: MalwareScanner | None = None,
) -> IssueAttachmentView:
    issue = _authorized_issue(database, issue_id, user)
    filename = _safe_filename(payload.filename)
    if payload.mime_type not in ALLOWED_MIME_TYPES:
        raise AttachmentValidationError("Attachment type is not allowed")
    try:
        content = base64.b64decode(payload.content_base64, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise AttachmentValidationError("Attachment content is not valid base64") from exc
    if len(content) > settings.attachment_max_bytes:
        raise AttachmentValidationError("Attachment exceeds the configured size limit")
    scan_status = (scanner or configured_scanner(settings)).scan(content)
    if scan_status != "CLEAN":
        metrics.increment_failure("attachment_scan")
        raise AttachmentValidationError("Attachment did not pass malware scanning")

    storage_key = f"{issue.id}/{uuid.uuid4().hex}"
    target = _storage_target(settings, storage_key)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    attachment = RequestAttachment(
        request_id=issue.request_id,
        issue_id=issue.id,
        uploaded_by_id=user.id,
        filename=filename,
        mime_type=payload.mime_type,
        storage_key=storage_key,
        size=len(content),
        scan_status=scan_status,
    )
    database.add(attachment)
    database.flush()
    record_audit(
        database,
        actor_id=user.id,
        action="ISSUE_ATTACHMENT_UPLOADED",
        entity_type="DATA_ISSUE",
        entity_id=str(issue.id),
        request_id=issue.request_id,
        correlation_id=context.correlation_id,
        previous={},
        new={"attachment_id": str(attachment.id), "size": attachment.size},
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    database.commit()
    return _view(attachment, settings)


def list_issue_attachments(
    database: Session, issue_id: uuid.UUID, user: AuthUser, settings: Settings
) -> list[IssueAttachmentView]:
    _authorized_issue(database, issue_id, user)
    records = database.scalars(
        select(RequestAttachment)
        .where(RequestAttachment.issue_id == issue_id)
        .order_by(RequestAttachment.created_at)
    )
    return [_view(record, settings) for record in records]


def attachment_file(
    database: Session,
    attachment_id: uuid.UUID,
    expires: int,
    signature: str,
    user: AuthUser,
    settings: Settings,
) -> tuple[Path, RequestAttachment]:
    attachment = database.get(RequestAttachment, attachment_id)
    if attachment is None or attachment.issue_id is None:
        raise AttachmentNotFoundError
    _authorized_issue(database, attachment.issue_id, user)
    if expires < int(time.time()) or not hmac.compare_digest(
        signature, _signature(attachment.id, expires, settings)
    ):
        raise AttachmentNotFoundError
    target = _storage_target(settings, attachment.storage_key)
    if not target.is_file():
        raise AttachmentNotFoundError
    return target, attachment


def _authorized_issue(database: Session, issue_id: uuid.UUID, user: AuthUser) -> DataIssue:
    issue = database.get(DataIssue, issue_id)
    if issue is None or (issue.reporter_id != user.id and ISSUE_MANAGE not in user.permissions):
        raise AttachmentNotFoundError
    return issue


def _safe_filename(filename: str) -> str:
    if Path(filename).name != filename or any(ord(character) < 32 for character in filename):
        raise AttachmentValidationError("Attachment filename is invalid")
    return filename


def _storage_target(settings: Settings, storage_key: str) -> Path:
    root = Path(settings.attachment_storage_path).resolve()
    target = (root / storage_key).resolve()
    if root not in target.parents:
        raise AttachmentValidationError("Attachment storage path is invalid")
    return target


def _signature(attachment_id: uuid.UUID, expires: int, settings: Settings) -> str:
    value = f"{attachment_id}:{expires}".encode()
    return hmac.new(
        settings.app_secret_key.get_secret_value().encode(), value, hashlib.sha256
    ).hexdigest()


def _view(record: RequestAttachment, settings: Settings) -> IssueAttachmentView:
    expires = int(time.time()) + settings.attachment_url_ttl_seconds
    signature = _signature(record.id, expires, settings)
    return IssueAttachmentView(
        id=record.id,
        filename=record.filename,
        mime_type=record.mime_type,
        size=record.size,
        scan_status=record.scan_status,
        download_url=f"/attachments/{record.id}/download?expires={expires}&signature={signature}",
        created_at=record.created_at,
    )
