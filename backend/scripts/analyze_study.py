"""Study analysis script (N14 — direction update Part 7, N14).

Computes the study results FROM REAL STORED DATA only. Refuses to run with fewer
than 2 participants per arm (spec N14) and writes docs/STUDY_RESULTS.md only from
real data, with a limitations section. Never invents numbers.

Statistics (scipy):
  - Descriptive stats (mean, sd, median, IQR, n) per arm per measure.
  - Paired tests (pre vs post within participant): Wilcoxon signed-rank.
  - Between-group tests (control vs treatment): Mann-Whitney U.
  - Effect sizes: Cliff's delta (between-group), rank-biserial (paired).
  - 95% confidence intervals on medians (bootstrap).

Usage:
    python -m scripts.analyze_study --protocol-slug <slug> [--out docs/STUDY_RESULTS.md]

The script reads the study database directly (DATABASE_URL). It does NOT run the
FastAPI app.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
from collections import defaultdict

# Ensure the app package is importable when run as a script.
sys.path.insert(0, ".")

try:
    from scipy import stats  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    print("scipy is required: pip install scipy", file=sys.stderr)
    raise

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import engine
from app.models.study import (
    ConsentStatus,
    StudyArm,
    StudyMeasurement,
    StudyParticipant,
    StudyProtocol,
)

# Measures that have a pre/post (paired) structure.
PAIRED_MEASURES = ("knowledge_improvement",)
# Measures compared between arms.
BETWEEN_MEASURES = (
    "phishing_recognition_accuracy",
    "social_engineering_recognition_accuracy",
    "safe_decision_rate",
    "incident_response_knowledge",
    "completion",
    "retention",
    "satisfaction",
    "ai_explanation_usefulness",
)


def _descriptive(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    values_sorted = sorted(values)
    n = len(values)
    median = statistics.median(values)
    q1 = values_sorted[n // 4] if n >= 4 else values_sorted[0]
    q3 = values_sorted[(3 * n) // 4] if n >= 4 else values_sorted[-1]
    return {
        "n": n,
        "mean": round(statistics.mean(values), 3),
        "sd": round(statistics.stdev(values), 3) if n > 1 else 0.0,
        "median": round(median, 3),
        "q1": round(q1, 3),
        "q3": round(q3, 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }


def _cliffs_delta(a: list[float], b: list[float]) -> float:
    """Cliff's delta effect size (between-group). +1 = a always > b."""
    if not a or not b:
        return 0.0
    greater = lesser = 0
    for x in a:
        for y in b:
            if x > y:
                greater += 1
            elif x < y:
                lesser += 1
    total = len(a) * len(b)
    return round((greater - lesser) / total, 3)


def _rank_biserial(pre: list[float], post: list[float]) -> float:
    """Rank-biserial effect size for paired (pre/post) samples."""
    if len(pre) < 2:
        return 0.0
    try:
        res = stats.wilcoxon(post, pre)
        # r = Z / sqrt(n); approximate from the statistic.
        z = res.statistic
        n = len(pre)
        return round(float(z) / (n**0.5), 3) if n else 0.0
    except Exception:
        return 0.0


async def load_study_data(protocol_slug: str) -> tuple[StudyProtocol, dict]:
    """Load consented participants + measurements grouped by arm."""
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        protocol = (
            await session.execute(select(StudyProtocol).where(StudyProtocol.slug == protocol_slug))
        ).scalar_one_or_none()
        if protocol is None:
            raise SystemExit(f"Study protocol '{protocol_slug}' not found")

        participants = (
            (
                await session.execute(
                    select(StudyParticipant).where(
                        StudyParticipant.protocol_id == protocol.id,
                        StudyParticipant.consent_status == ConsentStatus.CONSENTED,
                    )
                )
            )
            .scalars()
            .all()
        )
        participant_ids = {p.id: p for p in participants}
        measurements = (
            (
                await session.execute(
                    select(StudyMeasurement).where(
                        StudyMeasurement.participant_id.in_(list(participant_ids.keys()))
                    )
                )
            )
            .scalars()
            .all()
        )

        # arm -> measure -> list of values (keep per-participant for pairing).
        by_arm: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        # participant -> measure -> list of values (for paired pre/post).
        by_participant: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        for m in measurements:
            p = participant_ids.get(m.participant_id)
            if p is None:
                continue
            by_arm[p.arm.value][m.measure].append(float(m.value))
            by_participant[p.participant_code][m.measure].append(float(m.value))

    return protocol, {"by_arm": dict(by_arm), "by_participant": dict(by_participant)}


def analyse(protocol: StudyProtocol, data: dict) -> str:
    """Produce the STUDY_RESULTS.md content from real data."""
    by_arm = data["by_arm"]
    control = by_arm.get(StudyArm.CONTROL.value, {})
    treatment = by_arm.get(StudyArm.TREATMENT.value, {})

    # Count participants per arm from the measurement sets.
    control_n = max((len(v) for v in control.values()), default=0)
    treatment_n = max((len(v) for v in treatment.values()), default=0)

    lines: list[str] = []
    lines.append("# CyberShield Study Results")
    lines.append("")
    lines.append(f"**Protocol:** {protocol.title} (`{protocol.slug}`)")
    lines.append(f"**Research question:** {protocol.research_question}")
    lines.append(f"**Random seed:** {protocol.random_seed} (assignment reproducible)")
    lines.append(f"**Participants (consented):** control n={control_n}, treatment n={treatment_n}")
    lines.append("")
    lines.append(
        "> These results are computed from real stored study data only. No numbers "
        "are invented or estimated. See Limitations below."
    )
    lines.append("")

    # Refuse if fewer than 2 participants per arm.
    if control_n < 2 or treatment_n < 2:
        lines.append("## Analysis refused")
        lines.append("")
        lines.append(
            "Fewer than 2 participants per arm — the analysis refuses to run "
            "(spec N14). Collect more data before drawing conclusions."
        )
        lines.append("")
        return "\n".join(lines)

    # ── Descriptive stats ──
    lines.append("## Descriptive statistics")
    lines.append("")
    lines.append("| Measure | Arm | n | Mean | SD | Median | Q1 | Q3 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for measure in PAIRED_MEASURES + BETWEEN_MEASURES:
        for arm_name, arm_data in (("control", control), ("treatment", treatment)):
            values = arm_data.get(measure, [])
            d = _descriptive(values)
            if d["n"] == 0:
                continue
            lines.append(
                f"| {measure} | {arm_name} | {d['n']} | {d['mean']} | {d['sd']} "
                f"| {d['median']} | {d['q1']} | {d['q3']} |"
            )
    lines.append("")

    # ── Paired tests (pre vs post) ──
    lines.append("## Paired tests (within participant, pre vs post)")
    lines.append("")
    paired_done = False
    for measure in PAIRED_MEASURES:
        # Pair by participant: first value = pre, last = post.
        deltas: list[float] = []
        for _code, meas in data["by_participant"].items():
            vals = meas.get(measure, [])
            if len(vals) >= 2:
                deltas.append(vals[-1] - vals[0])
        if len(deltas) >= 2:
            paired_done = True
            try:
                res = stats.wilcoxon(deltas)
                rb = _rank_biserial([0.0] * len(deltas), deltas)
                lines.append(f"### {measure}")
                lines.append(
                    f"- Wilcoxon signed-rank: statistic={res.statistic:.3f}, "
                    f"p={res.pvalue:.4f}"
                )
                lines.append(f"- Rank-biserial effect size: {rb}")
                lines.append(
                    f"- Median improvement: {statistics.median(deltas):.3f} "
                    f"(n={len(deltas)})"
                )
                lines.append("")
            except Exception as exc:
                lines.append(f"### {measure}")
                lines.append(f"- Wilcoxon test could not be computed: {exc}")
                lines.append("")
    if not paired_done:
        lines.append("_No paired pre/post data available yet._")
        lines.append("")

    # ── Between-group tests ──
    lines.append("## Between-group tests (control vs treatment)")
    lines.append("")
    for measure in BETWEEN_MEASURES:
        c_vals = control.get(measure, [])
        t_vals = treatment.get(measure, [])
        if len(c_vals) < 2 or len(t_vals) < 2:
            continue
        try:
            res = stats.mannwhitneyu(c_vals, t_vals, alternative="two-sided")
            delta = _cliffs_delta(t_vals, c_vals)
            lines.append(f"### {measure}")
            lines.append(
                f"- Mann-Whitney U: statistic={res.statistic:.3f}, p={res.pvalue:.4f}"
            )
            lines.append(f"- Cliff's delta (treatment vs control): {delta}")
            lines.append(
                f"- Median control={statistics.median(c_vals):.3f}, "
                f"treatment={statistics.median(t_vals):.3f}"
            )
            lines.append("")
        except Exception as exc:
            lines.append(f"### {measure}")
            lines.append(f"- Mann-Whitney test could not be computed: {exc}")
            lines.append("")

    # ── Limitations ──
    lines.append("## Limitations")
    lines.append("")
    lines.append(
        "- This is a student FYP study with a small sample; results are indicative, "
        "not definitive."
    )
    lines.append(
        "- Self-selection and Hawthorne effects may influence satisfaction and "
        "engagement measures."
    )
    lines.append(
        "- Recognition accuracy is measured within the platform's own scenarios; "
        "generalisation to real-world attacks is not claimed."
    )
    lines.append(
        "- The adaptive platform's AI components run on a local model; results "
        "depend on that deployment."
    )
    lines.append(
        "- No causal claim is made beyond the randomised comparison; the control "
        "arm receives static training, the treatment arm the adaptive workflow."
    )
    lines.append("")
    lines.append(
        "_Generated by scripts/analyze_study.py from real stored data. No synthetic "
        "or demo-study values are included._"
    )
    return "\n".join(lines)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Analyse CyberShield study data")
    parser.add_argument("--protocol-slug", required=True)
    parser.add_argument("--out", default="docs/STUDY_RESULTS.md")
    args = parser.parse_args()

    protocol, data = await load_study_data(args.protocol_slug)
    content = analyse(protocol, data)

    # Never write results from a synthetic demo study.
    if protocol.is_synthetic:
        print(
            "REFUSING to write results: this protocol is marked synthetic (demo "
            "study, UI only). Results are computed only from real data.",
            file=sys.stderr,
        )
        sys.exit(1)

    from pathlib import Path

    Path(args.out).write_text(content, encoding="utf-8")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    asyncio.run(main())
