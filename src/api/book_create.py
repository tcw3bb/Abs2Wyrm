"""API endpoints for book create approval workflow."""

import asyncio
import html
import logging
from datetime import datetime
from typing import Annotated, Any, cast

from fastapi import (
    APIRouter,
    Depends,
    Form,
    HTTPException,
    Path,
    Query,
    Request,
    status,
)
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.audiobookshelf.client import AudiobookshelfClient
from src.auth.dependencies import get_current_user
from src.bookwyrm.client import BookWyrmClient
from src.config import get_settings
from src.database.models import BookCreateRequest, BookMapping, User
from src.database.session import AsyncSessionLocal
from src.middleware.rate_limit import limiter
from src.services.book_create_requests import BookCreateRequestService
from src.utils.alerting import AlertLevel, get_alerter
from src.utils.ssrf_protection import SSRFProtectionError, validate_url

logger = logging.getLogger(__name__)


class BookCreateRequestBody(BaseModel):
    """Request body for creating a pending book create request."""

    abs_library_item_id: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=500)
    author: str | None = Field(default=None, max_length=255)
    isbn: str | None = Field(default=None, max_length=32)
    asin: str | None = Field(default=None, max_length=32)
    cover_url: str | None = Field(default=None, max_length=2048)
    risk_reason: str | None = Field(default=None, max_length=1000)

    @field_validator("cover_url")
    @classmethod
    def validate_cover_url(cls, v: str | None) -> str | None:
        """Validate cover URL against SSRF attacks."""
        if v is not None:
            try:
                validate_url(v)
            except SSRFProtectionError as e:
                raise ValueError(f"Invalid cover URL: {e}") from e
        return v


class BookCreateRequestResponse(BaseModel):
    """Response payload for create request endpoint."""

    request_id: int
    status: str
    expires_at: str
    approve_url: str
    reject_url: str
    deduped: bool


class ActionResultResponse(BaseModel):
    """Response payload for approve/reject actions."""

    success: bool
    message: str
    request_id: int
    new_status: str
    bookwyrm_book_id: str | None = None


router = APIRouter(tags=["book-create"])
user_router = APIRouter(prefix="/api/users/{user_id}", tags=["book-create"])
action_router = APIRouter(prefix="/api/book-create", tags=["book-create"])
_execution_tasks: set[asyncio.Task[None]] = set()


async def _get_api_db_session() -> Any:
    """Provide DB session dependency for this router."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


def _build_confirmation_html(request_id: int, action: str, token: str) -> str:
    escaped_token = html.escape(token, quote=True)
    escaped_request_id = html.escape(str(request_id))
    escaped_action = html.escape(action)
    action_title = action.capitalize()
    button_class = "reject" if action == "reject" else "approve"
    escaped_button_class = html.escape(button_class)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{action_title} Book Create Request</title>
  <style>
    body {{ font-family: sans-serif; margin: 2rem auto; max-width: 720px; padding: 0 1rem; }}
    .card {{ border: 1px solid #ddd; border-radius: 8px; padding: 1rem 1.25rem; }}
    .btn {{ border: none; color: white; padding: 0.75rem 1.25rem; border-radius: 6px; cursor: pointer; font-size: 1rem; }}
    .btn.approve {{ background: #006e1b; }}
    .btn.reject {{ background: #b3261e; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{action_title} request #{escaped_request_id}</h1>
    <p>This will <strong>{escaped_action}</strong> this BookWyrm create-book request.</p>
    <form method="post">
      <input type="hidden" name="token" value="{escaped_token}">
      <button class="btn {escaped_button_class}" type="submit">{action_title}</button>
    </form>
  </div>
</body>
</html>"""


def _require_workflow_settings() -> tuple[str, str]:
    settings = get_settings()
    if not settings.enable_book_create or settings.book_create_approval_mode != "ntfy":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Book create approval workflow is disabled",
        )
    public_base_url = settings.public_base_url
    secret = settings.book_create_approval_secret
    if not public_base_url or not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Book create approval workflow is not fully configured",
        )
    return public_base_url, secret


async def _get_request_or_404(
    session: AsyncSession,
    request_id: int,
) -> BookCreateRequest:
    result = await session.execute(
        select(BookCreateRequest).where(BookCreateRequest.id == request_id)
    )
    request_obj = result.scalar_one_or_none()
    if request_obj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book create request not found",
        )
    return cast(BookCreateRequest, request_obj)


@user_router.post(
    "/book-create-requests",
    response_model=BookCreateRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_book_create_request(
    user_id: Annotated[int, Path(gt=0, le=2147483647)],
    payload: BookCreateRequestBody,
    session: Annotated[AsyncSession, Depends(_get_api_db_session)],
    current_user: User = Depends(get_current_user),
) -> BookCreateRequestResponse:
    """Create a pending request and emit ntfy approval links."""
    if cast(int, current_user.id) != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only create own book requests",
        )

    public_base_url, secret = _require_workflow_settings()

    service = BookCreateRequestService(session)
    result = await service.create_pending_request(
        user_id=user_id,
        abs_library_item_id=payload.abs_library_item_id,
        payload_json={
            "title": payload.title,
            "author": payload.author,
            "isbn": payload.isbn,
            "asin": payload.asin,
            "cover_url": payload.cover_url,
        },
        risk_reason=payload.risk_reason,
        secret_key=secret,
        ttl_minutes=get_settings().book_create_approval_ttl_minutes,
    )

    deduped = result.approve_token == ""
    approve_url = ""
    reject_url = ""

    if not deduped:
        links = service.build_action_links(
            request_id=cast(int, result.request.id),
            approve_token=result.approve_token,
            reject_token=result.reject_token,
            public_base_url=public_base_url,
        )
        approve_url = links.approve_url
        reject_url = links.reject_url

        try:
            alerter = get_alerter()
            await alerter.send_alert(
                title="Book Create Approval Needed",
                message=(
                    f"Request #{result.request.id}\n"
                    f"User: {user_id}\n"
                    f"Title: {payload.title}\n"
                    f"Author: {payload.author or 'Unknown'}\n"
                    f"ISBN: {payload.isbn or 'N/A'}\n"
                    f"Cover: {payload.cover_url or 'N/A'}\n"
                    f"Approve: {approve_url}\n"
                    f"Reject: {reject_url}"
                ),
                level=AlertLevel.WARNING,
                tags=["bookwyrm", "approval"],
                alert_key=f"book_create_request_{result.request.id}",
            )
        except Exception as exc:
            logger.warning("Failed to send book create alert: %s", exc)

    expires_at = cast(datetime | None, result.request.token_expires_at)
    return BookCreateRequestResponse(
        request_id=cast(int, result.request.id),
        status=cast(str, result.request.status),
        expires_at=expires_at.isoformat() if expires_at else "",
        approve_url=approve_url,
        reject_url=reject_url,
        deduped=deduped,
    )


@action_router.get("/approve/{request_id}", response_class=HTMLResponse)
async def get_approve_confirmation(
    request_id: Annotated[int, Path(gt=0, le=2147483647)],
    token: Annotated[str, Query(min_length=1)],
) -> HTMLResponse:
    """Render a confirmation page before approval POST."""
    return HTMLResponse(_build_confirmation_html(request_id, "approve", token))


@action_router.get("/reject/{request_id}", response_class=HTMLResponse)
async def get_reject_confirmation(
    request_id: Annotated[int, Path(gt=0, le=2147483647)],
    token: Annotated[str, Query(min_length=1)],
) -> HTMLResponse:
    """Render a confirmation page before rejection POST."""
    return HTMLResponse(_build_confirmation_html(request_id, "reject", token))


async def _process_action(
    request_id: int,
    action: str,
    token_query: str | None,
    token_form: str | None,
    session: AsyncSession,
) -> ActionResultResponse:
    _, secret = _require_workflow_settings()
    token = token_form or token_query
    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing action token",
        )

    request_obj = await _get_request_or_404(session, request_id)
    service = BookCreateRequestService(session)

    if action == "approve":
        success = await service.approve_request(request_obj, token, secret)
        target_status = BookCreateRequestService.APPROVED
    else:
        success = await service.reject_request(request_obj, token, secret)
        target_status = BookCreateRequestService.REJECTED

    if success and action == "approve":
        _schedule_request_execution(request_id)

    await session.commit()

    if not success:
        current_status = cast(str, request_obj.status)
        if current_status in {
            BookCreateRequestService.APPROVED,
            BookCreateRequestService.REJECTED,
            BookCreateRequestService.EXECUTED,
        }:
            detail = "Request already processed"
        elif current_status == BookCreateRequestService.EXPIRED:
            detail = "Request token expired"
        else:
            detail = "Invalid token for this action"
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)

    return ActionResultResponse(
        success=True,
        message=(
            "Request approved; execution queued"
            if action == "approve"
            else "Request rejected successfully"
        ),
        request_id=request_id,
        new_status=target_status,
        bookwyrm_book_id=None,
    )


def _schedule_request_execution(request_id: int) -> None:
    """Schedule approved request execution in background."""
    task = asyncio.create_task(_execute_approved_request(request_id))
    _execution_tasks.add(task)
    task.add_done_callback(_execution_tasks.discard)


async def _execute_approved_request(
    request_id: int,
    session: AsyncSession | None = None,
) -> None:
    """Execute approved book-create request asynchronously."""
    settings = get_settings()
    if session is None:
        async with AsyncSessionLocal() as managed_session:
            await _execute_approved_request(
                request_id=request_id, session=managed_session
            )
        return

    service = BookCreateRequestService(session)
    request_obj = await _get_request_or_404(session, request_id)
    request_status = cast(str, request_obj.status)
    if request_status not in {
        BookCreateRequestService.APPROVED,
        BookCreateRequestService.EXECUTING,
    }:
        logger.info(
            "Skipping execution for request %s with status %s",
            request_id,
            request_status,
        )
        return

    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    executed_today = await service.count_executed_since(
        user_id=cast(int, request_obj.user_id),
        since=today_start,
    )
    if executed_today >= settings.book_create_max_per_day:
        await service.mark_failed(
            request_obj,
            (
                "Daily create-book limit exceeded "
                f"({settings.book_create_max_per_day})"
            ),
        )
        await session.commit()
        return

    payload = cast(dict[str, Any] | None, request_obj.payload_json) or {}
    title = cast(str | None, payload.get("title"))
    author = cast(str | None, payload.get("author"))
    isbn = cast(str | None, payload.get("isbn"))
    asin = cast(str | None, payload.get("asin"))
    cover_url = cast(str | None, payload.get("cover_url"))
    start_date = cast(str | None, payload.get("start_date"))
    abs_library_item_id = cast(str | None, request_obj.abs_library_item_id)

    if not title or not author:
        await service.mark_failed(
            request_obj,
            "Missing required title/author in request payload",
        )
        await session.commit()
        return

    user = await session.get(User, cast(int, request_obj.user_id))
    if user is None:
        await service.mark_failed(request_obj, "User not found for execution")
        await session.commit()
        return

    client = BookWyrmClient.from_user(
        user=user,
        bookwyrm_domain=settings.bookwyrm_domain,
        base_url=settings.bookwyrm_base_url,
    )

    cover_image_bytes: bytes | None = None
    cover_image_filename: str | None = None
    cover_image_content_type: str | None = None
    if abs_library_item_id:
        abs_client = AudiobookshelfClient.from_user(user=user, abs_url=settings.abs_url)
        try:
            cover_result = await abs_client.get_cover_image(abs_library_item_id)
            if cover_result is not None:
                (
                    cover_image_bytes,
                    cover_image_content_type,
                    cover_image_filename,
                ) = cover_result
        except Exception as cover_exc:
            logger.warning(
                "Failed to fetch ABS cover for request %s: %s",
                request_obj.id,
                cover_exc,
            )
        finally:
            await abs_client.disconnect()

    try:
        await client.session.initialize()
        await service.mark_executing(request_obj)
        await session.commit()

        created_book_id = await client.create_book_from_metadata(
            title=title,
            author=author,
            isbn=isbn,
            asin=asin,
            cover_url=cover_url,
            cover_image_bytes=cover_image_bytes,
            cover_image_filename=cover_image_filename,
            cover_image_content_type=cover_image_content_type,
        )

        try:
            await client.add_to_shelf(
                book_id=created_book_id, shelf_name="reading", start_date=start_date
            )
        except Exception as shelf_exc:
            logger.warning(
                "Book created but add_to_shelf failed for request %s: %s",
                request_obj.id,
                shelf_exc,
            )

        existing_mapping_result = await session.execute(
            select(BookMapping).where(
                BookMapping.user_id == cast(int, request_obj.user_id),
                BookMapping.abs_library_item_id
                == cast(str, request_obj.abs_library_item_id),
            )
        )
        existing_mapping = existing_mapping_result.scalar_one_or_none()
        if existing_mapping is None:
            session.add(
                BookMapping(
                    user_id=cast(int, request_obj.user_id),
                    abs_library_item_id=cast(str, request_obj.abs_library_item_id),
                    bookwyrm_book_id=str(created_book_id),
                    confidence_score=1.0,
                    is_manual=True,
                )
            )

        await service.mark_executed(request_obj, str(created_book_id))
        await session.commit()
    except Exception as exc:
        await service.mark_failed(request_obj, str(exc))
        await session.commit()
        logger.error(
            "Background create-book execution failed for request %s: %s",
            request_id,
            exc,
        )
    finally:
        await client.session.close()


@action_router.post("/approve/{request_id}", response_model=ActionResultResponse)
@limiter.limit("10/minute")  # Prevent token brute-forcing
async def approve_request(
    request_id: Annotated[int, Path(gt=0, le=2147483647)],
    request: Request,  # Required by limiter
    session: Annotated[AsyncSession, Depends(_get_api_db_session)],
    token_query: Annotated[str | None, Query(alias="token")] = None,
    token_form: Annotated[str | None, Form(alias="token")] = None,
) -> ActionResultResponse:
    """Approve a pending book create request."""
    return await _process_action(
        request_id=request_id,
        action="approve",
        token_query=token_query,
        token_form=token_form,
        session=session,
    )


@action_router.post("/reject/{request_id}", response_model=ActionResultResponse)
@limiter.limit("10/minute")  # Prevent token brute-forcing
async def reject_request(
    request_id: Annotated[int, Path(gt=0, le=2147483647)],
    request: Request,  # Required by limiter
    session: Annotated[AsyncSession, Depends(_get_api_db_session)],
    token_query: Annotated[str | None, Query(alias="token")] = None,
    token_form: Annotated[str | None, Form(alias="token")] = None,
) -> ActionResultResponse:
    """Reject a pending book create request."""
    return await _process_action(
        request_id=request_id,
        action="reject",
        token_query=token_query,
        token_form=token_form,
        session=session,
    )


router.include_router(user_router)
router.include_router(action_router)
