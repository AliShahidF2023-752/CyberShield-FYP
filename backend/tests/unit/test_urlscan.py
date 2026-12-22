"""Unit tests for the M12 URL analyser (features, verdict, SSRF, crypto)."""

import base64

import pytest

from app.core.crypto import CryptoError, decrypt_url, encrypt_url, generate_key
from app.urlscan.features import Finding, extract_features, shannon_entropy
from app.urlscan.normalizer import UrlNormalisationError, normalize_url
from app.urlscan.ssrf import check_host_safety, is_private_ip
from app.urlscan.verdict import compute_verdict


class TestNormalizer:
    """US-34 AC2: URL normalisation + rejection rules."""

    def test_basic_normalization(self):
        url = normalize_url("HTTP://Example.COM/Path?Q=1#frag")
        assert url == "http://example.com/Path?Q=1"
        # Fragment stripped, scheme/host lowercased

    def test_rejects_non_http_scheme(self):
        with pytest.raises(UrlNormalisationError, match="not allowed"):
            normalize_url("ftp://example.com/file")

    def test_rejects_file_scheme(self):
        with pytest.raises(UrlNormalisationError, match="not allowed"):
            normalize_url("file:///etc/passwd")

    def test_rejects_oversized_url(self):
        long_url = "http://example.com/" + "a" * 2100
        with pytest.raises(UrlNormalisationError, match="exceeds"):
            normalize_url(long_url)

    def test_rejects_private_ip(self):
        with pytest.raises(UrlNormalisationError, match="Private"):
            normalize_url("http://192.168.1.1/admin")

    def test_rejects_loopback(self):
        with pytest.raises(UrlNormalisationError, match="loopback|Loopback|Private"):
            normalize_url("http://127.0.0.1/")

    def test_rejects_link_local(self):
        with pytest.raises(UrlNormalisationError):
            normalize_url("http://169.254.1.1/")

    def test_rejects_localhost_hostname(self):
        with pytest.raises(UrlNormalisationError, match="Private"):
            normalize_url("http://localhost/admin")

    def test_rejects_empty(self):
        with pytest.raises(UrlNormalisationError):
            normalize_url("")

    def test_rejects_non_decimal_ip_literals(self):
        """Hex/octal/short-form IPv4 literals resolve to loopback/private IPs."""
        for url in (
            "http://0x7f.0.0.1/",
            "http://2130706433/",
            "http://0177.0.0.1/",
            "http://127.1/",
            "http://0xa9fea9fe/",  # 169.254.169.254 (cloud metadata)
        ):
            with pytest.raises(UrlNormalisationError, match="Private"):
                normalize_url(url)

    def test_non_decimal_public_ip_canonicalised(self):
        assert normalize_url("http://0x08080808/") == "http://8.8.8.8/"

    def test_idna_punycode(self):
        # Unicode host → punycode
        url = normalize_url("http://münchen.de/")
        assert "xn--" in url or "münchen" in url.lower()


class TestFeatures:
    """Lexical feature extraction — one test per feature."""

    def test_length_feature(self):
        long_url = "http://example.com/" + "x" * 80
        findings = extract_features(long_url)
        features = {f.feature for f in findings}
        assert "url_length" in features

    def test_subdomain_depth_feature(self):
        url = "http://a.b.c.example.com/"
        findings = extract_features(url)
        features = {f.feature for f in findings}
        assert "subdomain_depth" in features

    def test_ip_as_host_feature(self):
        url = "http://93.184.216.34/path"
        findings = extract_features(url)
        features = {f.feature for f in findings}
        assert "ip_as_host" in features

    def test_at_sign_feature(self):
        url = "http://example.com@evil.com/"
        findings = extract_features(url)
        features = {f.feature for f in findings}
        assert "at_sign" in features

    def test_no_https_feature(self):
        url = "http://example.com/"
        findings = extract_features(url)
        features = {f.feature for f in findings}
        assert "no_https" in features

    def test_suspicious_keywords_feature(self):
        url = "http://example.com/login?verify=account"
        findings = extract_features(url)
        features = {f.feature for f in findings}
        assert "suspicious_keywords" in features

    def test_shortener_feature(self):
        url = "http://bit.ly/abc123"
        findings = extract_features(url)
        features = {f.feature for f in findings}
        assert "shortener" in features

    def test_clean_url_minimal_findings(self):
        url = "https://www.google.com/"
        findings = extract_features(url)
        # Clean URL should have very few or no findings
        assert len(findings) <= 1

    def test_shannon_entropy(self):
        assert shannon_entropy("aaaa") == 0.0
        assert shannon_entropy("ab") == 1.0
        assert shannon_entropy("") == 0.0


class TestVerdict:
    """Verdict boundaries + Unknown handling."""

    def test_no_findings_unknown(self):
        result = compute_verdict([])
        assert result.verdict == "Unknown"
        assert result.confidence == "Low"

    def test_safe_verdict(self):
        # Low-weight findings only
        findings = [Finding(feature="no_https", weight=5, detail="HTTP")]
        result = compute_verdict(findings)
        assert result.verdict == "Safe"

    def test_high_risk_verdict(self):
        findings = [
            Finding(feature="ip_as_host", weight=20, detail="IP"),
            Finding(feature="punycode", weight=15, detail="xn--"),
            Finding(feature="at_sign", weight=15, detail="@"),
            Finding(feature="suspicious_keywords", weight=20, detail="kw"),
        ]
        result = compute_verdict(findings)
        assert result.verdict in ("High Risk", "Malicious")
        assert result.score >= 60

    def test_allow_list_reduces_score(self):
        findings = [Finding(feature="no_https", weight=5, detail="HTTP")]
        result = compute_verdict(findings, reputation=("allow", "in list"))
        assert result.score == 0  # 5 - 50 clamped to 0

    def test_deny_list_increases_score(self):
        findings = [Finding(feature="no_https", weight=5, detail="HTTP")]
        result = compute_verdict(findings, reputation=("deny", "in list"))
        assert result.score == 45  # 5 + 40

    def test_confidence_high_with_many_findings(self):
        findings = [Finding(feature=f"f{i}", weight=5, detail="") for i in range(5)]
        result = compute_verdict(findings)
        assert result.confidence == "High"

    def test_recommendations_for_malicious(self):
        findings = [
            Finding(feature="ip_as_host", weight=20, detail="IP"),
            Finding(feature="punycode", weight=15, detail="xn--"),
            Finding(feature="at_sign", weight=15, detail="@"),
            Finding(feature="suspicious_keywords", weight=20, detail="kw"),
            Finding(feature="no_https", weight=5, detail="HTTP"),
        ]
        result = compute_verdict(findings)
        assert len(result.recommendations) > 0

    def test_limitations_when_safe_fetch_disabled(self):
        findings = [Finding(feature="no_https", weight=5, detail="HTTP")]
        result = compute_verdict(findings, safe_fetch_disabled=True)
        assert any("Safe-fetch disabled" in lim for lim in result.limitations)


class TestSSRF:
    """US-35 AC1-2: SSRF guard."""

    def test_private_ip_detected(self):
        assert is_private_ip("192.168.1.1") is True
        assert is_private_ip("10.0.0.1") is True
        assert is_private_ip("127.0.0.1") is True
        assert is_private_ip("169.254.1.1") is True
        assert is_private_ip("224.0.0.1") is True  # multicast

    def test_public_ip_ok(self):
        assert is_private_ip("8.8.8.8") is False
        assert is_private_ip("93.184.216.34") is False

    def test_unparseable_ip_treated_unsafe(self):
        assert is_private_ip("not an ip") is True

    def test_localhost_resolution_unsafe(self):
        # localhost resolves to 127.0.0.1 → unsafe
        result = check_host_safety("localhost")
        assert result.safe is False

    def test_public_host_safe(self):
        # example.com resolves to public IPs
        result = check_host_safety("example.com")
        # May be safe or fail on DNS in test env — accept either but
        # if safe, resolved_ips must be public
        if result.safe:
            assert result.resolved_ips is not None
            for ip in result.resolved_ips:
                assert not is_private_ip(ip)


class TestCrypto:
    """AES-256-GCM round-trip + wrong-key failure."""

    def test_round_trip(self, monkeypatch):
        key = generate_key()
        monkeypatch.setenv("URL_ENCRYPTION_KEY", key)

        plaintext = "http://example.com/secret?token=***"
        encrypted = encrypt_url(plaintext)
        decrypted = decrypt_url(encrypted)

        assert decrypted == plaintext

    def test_wrong_key_fails(self, monkeypatch):
        key1 = generate_key()
        monkeypatch.setenv("URL_ENCRYPTION_KEY", key1)
        encrypted = encrypt_url("http://example.com/")

        key2 = generate_key()
        monkeypatch.setenv("URL_ENCRYPTION_KEY", key2)

        with pytest.raises(CryptoError, match="Decryption failed"):
            decrypt_url(encrypted)

    def test_tampered_data_fails(self, monkeypatch):
        key = generate_key()
        monkeypatch.setenv("URL_ENCRYPTION_KEY", key)
        encrypted = bytearray(encrypt_url("http://example.com/"))
        encrypted[20] ^= 0xFF  # Flip a byte

        with pytest.raises(CryptoError):
            decrypt_url(bytes(encrypted))

    def test_missing_key_raises(self, monkeypatch):
        monkeypatch.delenv("URL_ENCRYPTION_KEY", raising=False)
        # Also neutralise the Settings singleton (loads .env via pydantic-settings)
        from app.core import config as config_mod

        monkeypatch.setattr(
            config_mod, "get_settings", lambda: type("S", (), {"url_encryption_key": ""})()
        )
        with pytest.raises(CryptoError, match="not set"):
            encrypt_url("http://example.com/")

    def test_short_key_raises(self, monkeypatch):
        short_key = base64.b64encode(b"tooshort").decode()
        monkeypatch.setenv("URL_ENCRYPTION_KEY", short_key)
        # Settings takes precedence; force it empty so the env var is used
        from app.core import config as config_mod

        monkeypatch.setattr(
            config_mod, "get_settings", lambda: type("S", (), {"url_encryption_key": ""})()
        )
        with pytest.raises(CryptoError, match="32 bytes"):
            encrypt_url("http://example.com/")
