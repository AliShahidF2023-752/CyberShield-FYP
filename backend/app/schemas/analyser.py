"""Shared output schema for all analysers (email, SMS, URL).

Spec Part 6.2: {verdict, confidence, indicators, missing_evidence,
verify_safely, recommended_actions, limitations, analyzer_version}.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class VerdictClass(StrEnum):
    """Four-level verdict (spec 6.2). Never 'Safe' — 'no strong indicators'."""

    LIKELY_MALICIOUS = "likely_malicious"
    SUSPICIOUS = "suspicious"
    NO_STRONG_INDICATORS = "no_strong_indicators"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class ConfidenceLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class IndicatorBasis(StrEnum):
    """verified = deterministic check proved it; assumed = model inference."""

    VERIFIED = "verified"
    ASSUMED = "assumed"


class Indicator(BaseModel):
    """One finding/indicator in an analyser result."""

    id: str = Field(..., description="Stable identifier, e.g. 'header_mismatch_1'")
    description: str = Field(..., description="Plain-language description")
    snippet: str | None = Field(default=None, description="Relevant text snippet")
    weight: float = Field(default=1.0, description="Risk weight (higher = more suspicious)")
    basis: IndicatorBasis = Field(default=IndicatorBasis.VERIFIED)


class AnalyserResult(BaseModel):
    """Unified output schema for all analysers (spec Part 6.2)."""

    verdict: VerdictClass = Field(..., description="Four-level verdict")
    confidence: ConfidenceLevel = Field(..., description="Confidence in the verdict")
    indicators: list[Indicator] = Field(
        default_factory=list, description="Verified/assumed indicators"
    )
    missing_evidence: list[str] = Field(
        default_factory=list, description="What could not be checked"
    )
    verify_safely: list[str] = Field(
        default_factory=list,
        description="How to verify through official channels (never ask for credentials)",
    )
    recommended_actions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    analyzer_version: str = Field(..., description="Analyser version stamp")
    extra: dict[str, Any] = Field(
        default_factory=dict, description="Analyzer-specific metadata"
    )
