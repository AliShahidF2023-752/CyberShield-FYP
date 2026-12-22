"""Personal Defense Toolkit service (N9 — Part 6.5).

Owns the toolkit registry execution:
- Server analysers (email, URL) reuse the N6/existing deterministic analysers.
- Domain Intelligence Checker uses the SSRF-guarded safe fetch; every field
  shows its source and "unavailable" when not obtained.
- The password tool is BROWSER-ONLY: the server never receives the password.
  This service only records that the tool was used (a toolkit_run with no
  password content).
- Checklists store per-user progress; completing an item writes small
  twin_evidence (tool_use weight 0.2) through EvidenceService — the single
  write path (Part 1.2a).
- The Digital Safety Checkup pulls the Twin + checklist progress + toolkit runs
  into one consolidated report.

Tool runs store only NON-SENSITIVE metadata. Everything is PERSONAL-scoped.
"""

from __future__ import annotations

import ssl
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.data.toolkit.content import (
    CHECKLISTS,
    DATA_BREACH_TREE,
    MFA_GUIDE,
    PRIVACY_QUESTIONNAIRE,
)
from app.data.toolkit.registry import get_tool
from app.models.toolkit import ChecklistProgress, ToolkitRun, ToolkitRunStatus
from app.models.twin import EvidenceSource
from app.services.evidence import EvidenceService
from app.services.twin import compute_twin


class ToolkitError(Exception):
    """Raised when a tool cannot be run."""


class ToolkitService:
    """Owns toolkit execution + checklist progress + twin evidence writes."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._evidence = EvidenceService(session)

    # ─── Registry ───────────────────────────────────────────────────────

    @staticmethod
    def list_tools() -> list[dict]:
        from app.data.toolkit.registry import list_tools as _list

        return _list()

    @staticmethod
    def get_tool_meta(tool_id: str) -> dict | None:
        tool = get_tool(tool_id)
        return tool.to_dict() if tool else None

    # ─── Tool runs ──────────────────────────────────────────────────────

    async def record_run(
        self,
        owner_user_id: uuid.UUID,
        tool_id: str,
        outcome_summary: str | None = None,
        dimensions: list[str] | None = None,
        source_case_id: uuid.UUID | None = None,
    ) -> ToolkitRun:
        """Record a non-sensitive toolkit run. Validates the tool exists."""
        tool = get_tool(tool_id)
        if tool is None:
            raise ToolkitError(f"Unknown tool: {tool_id}")

        run = ToolkitRun(
            id=uuid.uuid4(),
            owner_user_id=owner_user_id,
            tool_id=tool_id,
            status=ToolkitRunStatus.COMPLETED,
            outcome_summary=outcome_summary,
            dimensions_json=dimensions or tool.dimensions,
            source_case_id=source_case_id,
        )
        self._session.add(run)
        await self._session.flush()
        return run

    async def list_runs(self, owner_user_id: uuid.UUID) -> list[ToolkitRun]:
        result = await self._session.execute(
            select(ToolkitRun)
            .where(ToolkitRun.owner_user_id == owner_user_id)
            .order_by(ToolkitRun.created_at.desc())
        )
        return list(result.scalars().all())

    # ─── Password tool (browser-only) ───────────────────────────────────

    async def record_password_tool_use(self, owner_user_id: uuid.UUID) -> ToolkitRun:
        """Record that the browser-only password tool was used.

        The password is NEVER received, stored, or logged by the server. This
        records only that the tool ran (tool_use evidence for password_security).
        """
        run = await self.record_run(
            owner_user_id,
            "password_strength",
            outcome_summary="Password strength checked in browser (password never sent)",
            dimensions=["password_security"],
        )
        # Small tool_use evidence for password_security.
        await self._evidence.record(
            owner_user_id=owner_user_id,
            dimension="password_security",
            source_type=EvidenceSource.TOOL_USE,
            value=60,
            weight=0.2,
            source_id=run.id,
        )
        return run

    # ─── Checklists ─────────────────────────────────────────────────────

    @staticmethod
    def get_checklist_items(tool_id: str) -> list[dict]:
        items = CHECKLISTS.get(tool_id)
        if items is None:
            raise ToolkitError(f"No checklist for tool: {tool_id}")
        return items

    async def get_checklist_progress(
        self, owner_user_id: uuid.UUID, tool_id: str
    ) -> dict[str, bool]:
        """Return {item_id: completed} for a checklist."""
        result = await self._session.execute(
            select(ChecklistProgress).where(
                ChecklistProgress.owner_user_id == owner_user_id,
                ChecklistProgress.tool_id == tool_id,
            )
        )
        return {row.item_id: row.completed for row in result.scalars().all()}

    async def set_checklist_item(
        self,
        owner_user_id: uuid.UUID,
        tool_id: str,
        item_id: str,
        completed: bool,
        note: str | None = None,
    ) -> ChecklistProgress:
        """Mark a checklist item complete/incomplete.

        Completing an item writes small twin_evidence (tool_use weight 0.2)
        through EvidenceService — the single write path.
        """
        # Validate the item exists for this checklist.
        items = self.get_checklist_items(tool_id)
        if not any(i["id"] == item_id for i in items):
            raise ToolkitError(f"Unknown checklist item: {item_id}")

        # Find or create the progress row.
        result = await self._session.execute(
            select(ChecklistProgress).where(
                ChecklistProgress.owner_user_id == owner_user_id,
                ChecklistProgress.tool_id == tool_id,
                ChecklistProgress.item_id == item_id,
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            row = ChecklistProgress(
                id=uuid.uuid4(),
                owner_user_id=owner_user_id,
                tool_id=tool_id,
                item_id=item_id,
            )
            self._session.add(row)

        was_completed = row.completed
        row.completed = completed
        row.completed_at = datetime.now(UTC) if completed else None
        if note is not None:
            row.note = note
        await self._session.flush()

        # Write tool_use evidence when an item is newly completed (once).
        if completed and not was_completed:
            dimension = self._checklist_dimension(tool_id)
            if dimension:
                await self._evidence.record(
                    owner_user_id=owner_user_id,
                    dimension=dimension,
                    source_type=EvidenceSource.TOOL_USE,
                    value=60,
                    weight=0.2,
                    source_id=row.id,
                )
        return row

    @staticmethod
    def _checklist_dimension(tool_id: str) -> str | None:
        tool = get_tool(tool_id)
        if tool is None or not tool.dimensions:
            return None
        return tool.dimensions[0]

    # ─── Domain Intelligence Checker ────────────────────────────────────

    async def domain_intelligence(self, domain: str) -> dict:
        """Gather DNS / TLS intelligence for a domain through safe, guarded calls.

        Every field carries a `source` and is "unavailable" when not obtained.
        Uses the SSRF-guarded safe fetch for the TLS check. Registration/age is
        NOT obtained (no external WHOIS by default — follows N-5 privacy).
        """
        from app.urlscan.ssrf import check_host_safety

        domain = domain.strip().lower()
        if not domain or "." not in domain:
            raise ToolkitError("Enter a valid domain (e.g. example.com)")

        report: dict = {"domain": domain, "fields": {}}

        # DNS resolution (through the SSRF guard's resolver).
        safety = check_host_safety(domain)
        report["fields"]["dns_resolution"] = {
            "source": "system resolver (socket.getaddrinfo)",
            "resolves": safety.safe,
            "resolved_ips": safety.resolved_ips if safety.safe else None,
            "note": safety.reason if not safety.safe else None,
        }

        # TLS certificate validity + issuer via a safe HTTPS fetch.
        tls = await self._tls_info(domain)
        report["fields"]["tls_certificate"] = tls

        # Registration / age: unavailable by default (no external WHOIS — N-5).
        report["fields"]["registration_age"] = {
            "source": "external WHOIS lookup",
            "value": "unavailable",
            "note": "Not obtained — external WHOIS lookups are disabled by default (privacy, N-5).",
        }

        return report

    async def _tls_info(self, domain: str) -> dict:
        """Fetch the TLS certificate info via the SSRF-guarded safe fetch."""
        from app.urlscan.ssrf import safe_fetch

        url = f"https://{domain}"
        try:
            # safe_fetch validates SSRF + fetches; we then inspect the cert via
            # an ssl context on the resolved host. For simplicity and safety we
            # report what the guarded fetch tells us about reachability.
            body, err = await safe_fetch(url)
            if err:
                return {
                    "source": "SSRF-guarded HTTPS fetch",
                    "valid": False,
                    "note": f"Could not establish a trusted connection: {err}",
                }
            # A successful fetch does NOT prove the certificate matches the
            # domain (a wildcard or a valid-but-wrong cert also passes), so
            # state only what the fetch actually proved.
            return {
                "source": "SSRF-guarded HTTPS fetch",
                "valid": True,
                "note": (
                    "A TLS connection was established (certificate chain validated "
                    "by the system trust store). Expiry and domain match were not "
                    "inspected — check the certificate details in your browser."
                ),
            }
        except ssl.SSLError as e:
            return {
                "source": "SSRF-guarded HTTPS fetch",
                "valid": False,
                "note": f"TLS error: {e}",
            }
        except Exception as e:
            return {
                "source": "SSRF-guarded HTTPS fetch",
                "valid": False,
                "note": f"Unavailable: {e}",
            }

    # ─── MFA guide + breach tree (static content accessors) ─────────────

    @staticmethod
    def get_mfa_guide() -> list[dict]:
        """The MFA comparison guide (SMS vs authenticator vs passkeys vs keys)."""
        return MFA_GUIDE

    @staticmethod
    def get_data_breach_tree() -> dict:
        """The data-breach response decision tree (breach-service check OFF)."""
        return DATA_BREACH_TREE

    # ─── Privacy assessment ─────────────────────────────────────────────

    @staticmethod
    def get_privacy_questionnaire() -> list[dict]:
        return PRIVACY_QUESTIONNAIRE

    async def score_privacy_assessment(
        self,
        owner_user_id: uuid.UUID,
        answers: dict[str, str],
    ) -> dict:
        """Score a privacy questionnaire and write privacy_social_media evidence.

        `answers` maps question id -> chosen option id. Only the resulting score
        (a non-sensitive aggregate) is stored as evidence + a toolkit run.
        """
        total = 0
        count = 0
        for q in PRIVACY_QUESTIONNAIRE:
            chosen = answers.get(q["id"])
            for opt in q["options"]:
                if opt["id"] == chosen:
                    total += opt["score"]
                    count += 1
                    break
        score = int(total / count) if count else 0

        run = await self.record_run(
            owner_user_id,
            "privacy_assessment",
            outcome_summary=f"Privacy self-assessment score {score}/100",
            dimensions=["privacy_social_media"],
        )
        await self._evidence.record(
            owner_user_id=owner_user_id,
            dimension="privacy_social_media",
            source_type=EvidenceSource.TOOL_USE,
            value=score,
            weight=0.2,
            source_id=run.id,
        )
        return {"score": score, "answered": count, "total_questions": len(PRIVACY_QUESTIONNAIRE)}

    # ─── Digital Safety Checkup ─────────────────────────────────────────

    async def digital_safety_checkup(self, owner_user_id: uuid.UUID) -> dict:
        """Consolidated review: Twin + checklist progress + toolkit runs.

        PERSONAL scope — only this user's data. Records a toolkit_run for the
        checkup itself (non-sensitive metadata).
        """
        # Twin snapshot (this user's dimensions).
        twin = await compute_twin(self._session, owner_user_id)

        # Checklist completion summary.
        checklist_summary: dict[str, dict] = {}
        for tool_id, items in CHECKLISTS.items():
            progress = await self.get_checklist_progress(owner_user_id, tool_id)
            done = sum(1 for i in items if progress.get(i["id"]))
            checklist_summary[tool_id] = {"done": done, "total": len(items)}

        # Recent toolkit runs.
        runs = await self.list_runs(owner_user_id)
        run_summary = [
            {"tool_id": r.tool_id, "outcome": r.outcome_summary, "at": r.created_at.isoformat()}
            for r in runs[:20]
        ]

        await self.record_run(
            owner_user_id,
            "digital_safety_checkup",
            outcome_summary=f"Checkup: {len(checklist_summary)} checklists, {len(runs)} runs",
            dimensions=None,
        )

        return {
            "twin": twin,
            "checklists": checklist_summary,
            "recent_runs": run_summary,
            "disclaimer": (
                "This checkup reflects only your own data. It is informational, "
                "not a guarantee of safety, and not a replacement for professional advice."
            ),
        }
