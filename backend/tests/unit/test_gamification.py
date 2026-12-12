"""Gamification unit tests (N10 — pure logic, no DB)."""

from app.services.gamification_service import CertificateService


class TestVerificationCode:
    """The certificate verification code is a random 128-bit URL-safe string."""

    def test_code_length_and_charset(self):
        code = CertificateService._generate_verification_code()
        # 16 bytes -> 22+ URL-safe chars.
        assert len(code) >= 22
        # URL-safe base64url alphabet only.
        import string

        allowed = set(string.ascii_letters + string.digits + "-_")
        assert set(code) <= allowed

    def test_codes_are_unique(self):
        codes = {CertificateService._generate_verification_code() for _ in range(100)}
        assert len(codes) == 100


class TestPointConstants:
    """N-7 constants: daily cap + diminishing returns."""

    def test_daily_cap_exists(self):
        from app.services import gamification_service as gs

        assert gs.DAILY_POINT_CAP > 0
        assert 0 < gs.DIMINISHING_FACTOR < 1

    def test_point_reasons_are_mastery_only(self):
        """N-7: reasons reward learning/improvement, never speed/volume."""
        from app.models.gamification import PointReason

        reasons = {r.value for r in PointReason}
        assert "lesson_first_pass" in reasons
        assert "assessment_improvement" in reasons
        # No speed-based reason exists.
        assert not any("speed" in r or "fast" in r or "volume" in r for r in reasons)


class TestBadgeSeedData:
    """The seeded badge set satisfies the >= 12 requirement."""

    def test_at_least_12_badges(self):
        from scripts.seed_gamification import BADGES

        assert len(BADGES) >= 12
        keys = {b["key"] for b in BADGES}
        assert len(keys) == len(BADGES)  # unique keys
        # Required badge themes from the spec.
        assert "first_baseline" in keys
        assert "streak_7" in keys
        assert "category_mastery" in keys
        assert "first_journey" in keys
        assert "incident_drill" in keys

    def test_levels_have_increasing_thresholds(self):
        from scripts.seed_gamification import LEVELS

        thresholds = [lv["threshold_points"] for lv in LEVELS]
        assert thresholds == sorted(thresholds)
        assert thresholds[0] == 0  # level 1 starts at 0

    def test_challenges_have_criteria(self):
        from scripts.seed_gamification import CHALLENGES

        assert len(CHALLENGES) >= 3
        for c in CHALLENGES:
            assert "type" in c["criteria_json"]
            assert c["reward_points"] > 0
