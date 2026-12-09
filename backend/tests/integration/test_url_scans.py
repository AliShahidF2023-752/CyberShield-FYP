"""Integration tests for URL scan API + validation script (M12)."""

import csv
import sys
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.crypto import generate_key
from app.models.company import Company
from app.models.department import Department
from app.models.employee import Employee
from app.models.url_scan import URLScan
from app.models.user_account import UserAccount, UserRole
from app.services.url_scan import UrlScanService
from app.urlscan.normalizer import UrlNormalisationError

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


@pytest.fixture(autouse=True)
def crypto_key(monkeypatch):
    """Set a test encryption key for all tests."""
    monkeypatch.setenv("URL_ENCRYPTION_KEY", generate_key())


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def scan_setup(session: AsyncSession):
    """Company + user + employee for scan tests."""
    for model in (URLScan, UserAccount, Employee, Department, Company):
        await session.execute(model.__table__.delete())
    await session.commit()

    company = Company(
        name="Scan Test Org",
        slug="scan-test-org",
        country="PK",
        timezone="Asia/Karachi",
    )
    session.add(company)
    await session.flush()

    dept = Department(company_id=company.id, name="IT", active=True)
    session.add(dept)
    await session.flush()

    user = UserAccount(
        company_id=company.id,
        department_id=dept.id,
        role=UserRole.COMPANY_ADMIN,
        name="Scanner",
        email="scanner@scan.test",
        password_hash="x",
        active=True,
    )
    session.add(user)
    await session.commit()

    return {"company": company, "user": user, "session": session}


class TestUrlScanService:
    """Scan + encrypted storage + rate limit."""

    @pytest.mark.asyncio
    async def test_scan_stores_encrypted_url(self, session: AsyncSession, scan_setup):
        """Original URL stored encrypted, not plaintext (spec rule 6)."""
        service = UrlScanService(session)
        scan = await service.scan_and_store(
            raw_url="http://bit.ly/secret-phish",
            user_id=scan_setup["user"].id,
            company_id=scan_setup["company"].id,
        )
        await session.commit()

        # Encrypted field must NOT contain the plaintext URL
        assert "bit.ly" not in scan.original_url_encrypted
        assert "secret-phish" not in scan.original_url_encrypted
        # But normalized_url + hash are stored
        assert scan.url_hash is not None
        assert len(scan.url_hash) == 64  # SHA-256 hex

    @pytest.mark.asyncio
    async def test_scan_rejects_private_ip(self, session: AsyncSession, scan_setup):
        """Private IP URLs rejected (US-34 AC2)."""
        service = UrlScanService(session)

        with pytest.raises(UrlNormalisationError):
            await service.scan_and_store(
                raw_url="http://192.168.1.1/admin",
                user_id=scan_setup["user"].id,
                company_id=scan_setup["company"].id,
            )

    @pytest.mark.asyncio
    async def test_scan_verdict_shape(self, session: AsyncSession, scan_setup):
        """Verdict response has all required fields."""
        service = UrlScanService(session)
        scan = await service.scan_and_store(
            raw_url="http://example.com/login?verify=account",
            user_id=scan_setup["user"].id,
            company_id=scan_setup["company"].id,
        )
        await session.commit()

        assert scan.verdict is not None
        assert scan.risk_score >= 0
        assert scan.confidence is not None
        assert isinstance(scan.findings_json, list)
        assert isinstance(scan.recommendations_json, list)
        assert scan.scanner_version == "v1"

    @pytest.mark.asyncio
    async def test_rate_limit_20_per_hour(self, session: AsyncSession, scan_setup):
        """20 scans/hour rate limit enforced."""
        service = UrlScanService(session)

        # Scan 20 times (at the limit)
        for i in range(20):
            await service.scan_and_store(
                raw_url=f"http://example{i}.com/",
                user_id=scan_setup["user"].id,
                company_id=scan_setup["company"].id,
            )
        await session.commit()

        # 21st should be blocked
        allowed = await service.check_rate_limit(scan_setup["user"].id)
        assert allowed is False

    @pytest.mark.asyncio
    async def test_safe_fetch_disabled_no_open(self, session: AsyncSession, scan_setup):
        """URL is never opened by the analyser (US-35 AC3)."""
        service = UrlScanService(session)
        assert service.analyzer.safe_fetch_enabled is False

        # Scan a URL that would require network access
        scan = await service.scan_and_store(
            raw_url="http://this-domain-does-not-exist-xyz123.com/",
            user_id=scan_setup["user"].id,
            company_id=scan_setup["company"].id,
        )
        await session.commit()
        # Scan completed without any fetch — verdict from lexical only
        assert scan.verdict is not None


class TestValidationScript:
    """validate_urlscan.py — structure + honest computation."""

    def test_script_exists(self):
        script = Path(__file__).parent.parent.parent.parent / "scripts" / "validate_urlscan.py"
        assert script.exists()

    def test_script_no_hardcoded_numbers(self):
        """Script computes everything from input — no hardcoded metrics."""
        script = Path(__file__).parent.parent.parent.parent / "scripts" / "validate_urlscan.py"
        content = script.read_text()
        # No hardcoded precision/recall/F1 values
        assert "0.95" not in content
        assert "precision = 0." not in content
        assert "recall = 0." not in content

    def test_evaluate_all_phishing_fixture(self):
        """All-phishing fixture → recall_phishing = 1.0 (if all detected)."""
        import sys

        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "scripts"))
        from validate_urlscan import evaluate

        # Fixture: 10 phishing URLs, analyser correctly flags all
        dataset = [(f"http://phish{i}.com/", 0) for i in range(10)]
        verdicts = {f"http://phish{i}.com/": "Malicious" for i in range(10)}

        metrics = evaluate(dataset, verdicts)

        assert metrics["tn_phish"] == 10
        assert metrics["recall_phishing"] == 1.0
        assert metrics["unknown"] == 0

    def test_evaluate_all_legit_fixture(self):
        """All-legit fixture → correct TN/TP handling."""
        import sys

        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "scripts"))
        from validate_urlscan import evaluate

        dataset = [(f"http://legit{i}.com/", 1) for i in range(10)]
        verdicts = {f"http://legit{i}.com/": "Safe" for i in range(10)}

        metrics = evaluate(dataset, verdicts)

        assert metrics["tp_legit"] == 10
        assert metrics["recall_legit"] == 1.0

    def test_evaluate_unknown_separate(self):
        """Unknown verdicts counted separately, not in confusion matrix."""
        import sys

        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "scripts"))
        from validate_urlscan import evaluate

        dataset = [("http://a.com/", 1), ("http://b.com/", 0)]
        verdicts = {"http://a.com/": "Unknown", "http://b.com/": "Unknown"}

        metrics = evaluate(dataset, verdicts)

        assert metrics["unknown"] == 2
        assert metrics["tp_legit"] == 0
        assert metrics["tn_phish"] == 0

    def test_dedupe_works(self):
        import sys

        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "scripts"))
        from validate_urlscan import dedupe

        rows = [("http://a.com/", 1), ("http://a.com/", 1), ("http://b.com/", 0)]
        result = dedupe(rows)
        assert len(result) == 2

    def test_load_dataset_csv(self):
        """Load a tiny synthetic CSV fixture."""
        import sys

        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "scripts"))
        from validate_urlscan import load_dataset

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["url", "label"])
            writer.writerow(["http://phish.com/", "0"])
            writer.writerow(["http://legit.com/", "1"])
            tmp_path = f.name

        try:
            rows = load_dataset(Path(tmp_path))
            assert len(rows) == 2
            assert rows[0] == ("http://phish.com/", 0)
            assert rows[1] == ("http://legit.com/", 1)
        finally:
            Path(tmp_path).unlink()

    def test_script_exits_without_dataset(self):
        """Script exits with instructions when dataset absent — never fabricates."""
        import subprocess

        script = Path(__file__).parent.parent.parent.parent / "scripts" / "validate_urlscan.py"
        result = subprocess.run(
            [sys.executable, str(script), "/nonexistent/dataset.csv"],
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0
        assert "not found" in result.stderr.lower() or "ERROR" in result.stderr
