"""
Book create request service for approval workflow.

Handles creation, approval, rejection, and execution of book create requests.
"""

import hashlib
import warnings
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast

warnings.filterwarnings("ignore", category=DeprecationWarning, module="datetime")

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import BookCreateRequest
from src.utils.approval_tokens import (
    ActionType,
    generate_token,
    hash_token,
    verify_token,
)

if TYPE_CHECKING:
    from src.utils.approval_tokens import ApprovalTokenData


class BookCreateRequestService:
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    EXECUTING = "executing"
    EXECUTED = "executed"
    FAILED = "failed"

    _active_statuses = (PENDING, APPROVED, EXECUTING)

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _compute_idempotency_key(user_id: int, abs_library_item_id: str) -> str:
        raw = f"{user_id}:{abs_library_item_id}"
        return hashlib.sha256(raw.encode()).hexdigest()

    async def create_pending_request(
        self,
        user_id: int,
        abs_library_item_id: str,
        payload_json: dict,
        risk_reason: str | None,
        secret_key: str,
        ttl_minutes: int = 15,
    ) -> "CreateRequestResult":
        idempotency_key = self._compute_idempotency_key(user_id, abs_library_item_id)
        now = datetime.utcnow()

        stmt = select(BookCreateRequest).where(
            BookCreateRequest.idempotency_key == idempotency_key,
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing_status = cast(str, existing.status)
            existing_expires_at = cast(datetime | None, existing.token_expires_at)
            if (
                existing_status in self._active_statuses
                and existing_expires_at is not None
                and existing_expires_at > now
            ):
                return CreateRequestResult(
                    request=existing, approve_token="", reject_token=""
                )

            request = existing
            cast(Any, request).status = self.PENDING
            cast(Any, request).payload_json = payload_json
            cast(Any, request).risk_reason = risk_reason
            cast(Any, request).token_used_at = None
            cast(Any, request).approved_at = None
            cast(Any, request).rejected_at = None
            cast(Any, request).executed_at = None
            cast(Any, request).bookwyrm_book_id = None
            cast(Any, request).error_message = None
            await self.session.flush()
        else:
            request = BookCreateRequest(
                user_id=user_id,
                abs_library_item_id=abs_library_item_id,
                status=self.PENDING,
                payload_json=payload_json,
                risk_reason=risk_reason,
                idempotency_key=idempotency_key,
            )
            self.session.add(request)
            await self.session.flush()

        request_id = cast(int, request.id)
        approve_token, token_expiry = generate_token(
            request_id=request_id,
            user_id=user_id,
            action="approve",
            secret_key=secret_key,
            expiry_minutes=ttl_minutes,
        )
        reject_token, _ = generate_token(
            request_id=request_id,
            user_id=user_id,
            action="reject",
            secret_key=secret_key,
            expiry_minutes=ttl_minutes,
        )
        cast(Any, request).token_hash = hash_token(approve_token)
        cast(Any, request).token_expires_at = token_expiry

        await self.session.flush()
        await self.session.refresh(request)

        return CreateRequestResult(
            request=request,
            approve_token=approve_token,
            reject_token=reject_token,
        )

    @staticmethod
    def build_action_links(
        request_id: int,
        approve_token: str,
        reject_token: str,
        public_base_url: str,
    ) -> "ActionLinks":
        base_url = public_base_url.rstrip("/")
        approve_url = (
            f"{base_url}/api/book-create/approve/{request_id}?token={approve_token}"
        )
        reject_url = (
            f"{base_url}/api/book-create/reject/{request_id}?token={reject_token}"
        )
        return ActionLinks(approve_url=approve_url, reject_url=reject_url)

    def verify_action_token(
        self,
        request_obj: BookCreateRequest,
        token: str,
        action: ActionType,
        secret_key: str,
    ) -> "ApprovalTokenData | None":
        token_data = verify_token(
            token=token,
            expected_request_id=cast(int, request_obj.id),
            expected_user_id=cast(int, request_obj.user_id),
            expected_action=action,
            secret_key=secret_key,
        )
        if token_data is None:
            return None

        token_hash_value = cast(str | None, cast(Any, request_obj).token_hash)
        if action == "approve" and token_hash_value:
            if token_hash_value != hash_token(token):
                return None

        return token_data

    async def approve_request(
        self,
        request_obj: BookCreateRequest,
        token: str,
        secret_key: str,
    ) -> bool:
        token_data = self.verify_action_token(request_obj, token, "approve", secret_key)
        if not token_data:
            return False

        if request_obj.token_used_at is not None:
            return False

        now = datetime.utcnow()
        expires_at = cast(datetime | None, request_obj.token_expires_at)
        if expires_at and now > expires_at:
            cast(Any, request_obj).status = self.EXPIRED
            await self.session.flush()
            return False

        cast(Any, request_obj).status = self.APPROVED
        cast(Any, request_obj).approved_at = now
        cast(Any, request_obj).token_used_at = now
        await self.session.flush()
        return True

    async def reject_request(
        self,
        request_obj: BookCreateRequest,
        token: str,
        secret_key: str,
    ) -> bool:
        token_data = self.verify_action_token(request_obj, token, "reject", secret_key)
        if not token_data:
            return False

        if request_obj.token_used_at is not None:
            return False

        now = datetime.utcnow()
        expires_at = cast(datetime | None, request_obj.token_expires_at)
        if expires_at and now > expires_at:
            cast(Any, request_obj).status = self.EXPIRED
            await self.session.flush()
            return False

        cast(Any, request_obj).status = self.REJECTED
        cast(Any, request_obj).rejected_at = now
        cast(Any, request_obj).token_used_at = now
        await self.session.flush()
        return True

    async def mark_executing(self, request_obj: BookCreateRequest) -> None:
        cast(Any, request_obj).status = self.EXECUTING
        await self.session.flush()

    async def mark_executed(
        self, request_obj: BookCreateRequest, bookwyrm_book_id: str
    ) -> None:
        cast(Any, request_obj).status = self.EXECUTED
        cast(Any, request_obj).executed_at = datetime.utcnow()
        cast(Any, request_obj).bookwyrm_book_id = bookwyrm_book_id
        await self.session.flush()

    async def mark_failed(
        self, request_obj: BookCreateRequest, error_message: str
    ) -> None:
        cast(Any, request_obj).status = self.FAILED
        cast(Any, request_obj).error_message = error_message
        await self.session.flush()

    async def expire_stale_requests(self, now: datetime | None = None) -> int:
        if now is None:
            now = datetime.utcnow()

        stmt = select(BookCreateRequest).where(
            BookCreateRequest.status.in_((self.PENDING, self.APPROVED)),
            BookCreateRequest.token_expires_at < now,
        )
        result = await self.session.execute(stmt)
        stale_requests = result.scalars().all()

        count = 0
        for request in stale_requests:
            cast(Any, request).status = self.EXPIRED
            count += 1

        if count > 0:
            await self.session.flush()

        return count

    async def count_executed_since(self, user_id: int, since: datetime) -> int:
        """Count executed requests for a user since a timestamp."""
        stmt = select(BookCreateRequest).where(
            BookCreateRequest.user_id == user_id,
            BookCreateRequest.status == self.EXECUTED,
            BookCreateRequest.executed_at >= since,
        )
        result = await self.session.execute(stmt)
        rows = result.scalars().all()
        return len(rows)


@dataclass
class CreateRequestResult:
    request: BookCreateRequest
    approve_token: str
    reject_token: str


@dataclass
class ActionLinks:
    approve_url: str
    reject_url: str
