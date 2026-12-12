# EVALUATION.md — CyberShield Study Mode (N14)

This document describes the evaluation / study-mode design, its ethics, and the
threats to validity. It is the FYP research contribution (direction update, Part 7,
N14).

## Research question

> Can an adaptive, AI-assisted cybersecurity awareness platform improve phishing and
> social-engineering **recognition**, **avoidance** (safe decisions) and **response**
> (incident knowledge) compared with conventional static awareness training?

## Design

### Arms (randomised, blocked)

- **Control** — static, fixed-order lessons. No adaptivity, no Personal Cybersecurity
  Twin, no recommendations.
- **Treatment** — the full adaptive workflow (Twin-driven recommendations, adaptive
  scenario difficulty, Threat-to-Resilience journeys).

Assignment is **blocked randomisation** seeded by a stored `random_seed` on the study
protocol, so the assignment is reproducible. Each consented participant is assigned an
arm at consent time (withdrawals do not disturb the blocks).

### Instruments

| Instrument | When | What it measures |
|---|---|---|
| Pre-test (`study_pre`) | before any training | baseline recognition / knowledge |
| Post-test (`study_post`) | after the training block | recognition / knowledge |
| Repeat scenarios | during training | safe-decision rate, recognition accuracy |
| Delayed retention (`study_delayed`) | after a configurable gap (default 14 days) | retention |
| Parallel forms A / B | pre/post | reduces practice effects |
| Satisfaction + AI-explanation-usefulness survey | after | subjective measures |

Question forms A and B live in the question bank (`question_bank.form`); study attempts
carry the form used (`assessment_attempts.form`).

### Measures

Stored as `study_measurements` (participant, measure, value, instrument):

- `knowledge_improvement` (paired pre→post)
- `phishing_recognition_accuracy`
- `social_engineering_recognition_accuracy`
- `safe_decision_rate`
- `incident_response_knowledge`
- `completion`
- `retention`
- `satisfaction`
- `ai_explanation_usefulness`

## Analysis

`scripts/analyze_study.py` computes results **from real stored data only**:

- Descriptive statistics (n, mean, sd, median, IQR) per arm per measure.
- **Paired** tests (within participant, pre vs post): Wilcoxon signed-rank, with a
  rank-biserial effect size.
- **Between-group** tests (control vs treatment): Mann-Whitney U, with Cliff's delta.
- Writes `docs/STUDY_RESULTS.md` with a **Limitations** section.

### Guardrails (honesty)

- The script **refuses to run** with fewer than 2 participants per arm.
- The script **refuses to write results** for a protocol marked `is_synthetic` (the
  demo study is UI-only and excluded from any results file).
- No numbers are invented, estimated, or hardcoded. Every figure in
  `STUDY_RESULTS.md` is computed from rows in `study_measurements`.

## Ethics (N-10)

- **Informed consent** is required before participation. The consent text
  (`app/services/study_service.py: CONSENT_TEXT`) states the study is voluntary,
  describes both arms, and explains that data is pseudonymous.
- **Pseudonymous participant codes** (`STUDY-0001`, …). Participant records carry no
  direct identifiers; the anonymised export (`/study/protocols/{id}/export`) includes
  only the participant code, arm, block and measurement values — **never** the
  `owner_user_id` or any name/email.
- **Withdrawal** is supported (`consent_status = withdrawn`); withdrawn participants
  are excluded from the export and analysis.
- Results are computed only from real stored data (above).

## Threats to validity

1. **Small sample.** An FYP pilot will have a small n; results are indicative, not
   definitive. The analysis refuses to run below 2 per arm and labels everything as
   indicative.
2. **Self-selection / Hawthorne effect.** Participants who opt into a study may be
   more motivated; awareness of being studied can change behaviour (especially the
   satisfaction measure).
3. **Internal validity of "recognition".** Recognition is measured within the
   platform's own scenarios; generalisation to real-world attacks is not claimed.
4. **Implementation dependence.** The treatment arm's adaptivity depends on the local
   AI model and the Twin; a different deployment may behave differently.
5. **No blinding.** Participants know which arm they are in (the treatment is more
   interactive); this cannot be blinded in a platform study and may inflate treatment
   engagement effects.
6. **Retention gap.** The delayed test depends on participants returning within the
   configured window; non-returners reduce the retention sample.

## Synthetic demo study

`scripts/seed_study.py` seeds a clearly-labelled synthetic study
(`demo-synthetic-study`, `is_synthetic = true`) purely to exercise the UI. Its
measurements are fabricated and **must never** be presented as real findings. The
analysis script refuses to write results for it.

## Reproducing

```bash
# Seed the synthetic demo study (UI only):
python -m scripts.seed_study

# Analyse a REAL study (requires >= 2 participants per arm, non-synthetic):
python -m scripts.analyze_study --protocol-slug <slug> --out docs/STUDY_RESULTS.md
```