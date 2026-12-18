"""INSERT-only PostgreSQL AuditLogRepository without SQL RETURNING (REQ-015, AC-012)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from options_copilot.adapters.persistence.market_data_repo import to_jsonable
from options_copilot.adapters.persistence.tables import audit_log_table
from options_copilot.core.canonical.models import AuditEntry


class PostgresAuditLogRepository:
    """Append-only audit repository using client-generated UUIDs and NO RETURNING."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def append(self, entry: AuditEntry) -> UUID:
        # NEVER call .returning(): runtime roles hold INSERT without SELECT on system.audit_log.
        stmt = insert(audit_log_table).values(
            audit_id=entry.audit_id,
            timestamp_utc=entry.timestamp_utc,
            category=entry.category.value,
            tenant_id=entry.tenant_id,
            user_sub=entry.user_sub,
            correlation_id=entry.correlation_id,
            market_code=entry.market_code,
            profile_version=entry.profile_version,
            feature_version=entry.feature_version,
            agent_name=entry.agent_name,
            provider=entry.provider,
            model_id=entry.model_id,
            model_version=entry.model_version,
            provider_request_id=entry.provider_request_id,
            prompt_template_id=entry.prompt_template_id,
            prompt_version=entry.prompt_version,
            prompt_hash=entry.prompt_hash,
            rubric_version=entry.rubric_version,
            deterministic_input_ref=entry.deterministic_input_ref,
            output_hash=entry.output_hash,
            verdict=entry.verdict,
            triggered_rules=(
                list(entry.triggered_rules) if entry.triggered_rules is not None else None
            ),
            usage_tokens=to_jsonable(entry.usage_tokens)
            if entry.usage_tokens is not None
            else None,
            latency_ms=entry.latency_ms,
            status=entry.status,
            details=to_jsonable(entry.details),
        )
        await self._session.execute(stmt)
        return entry.audit_id
