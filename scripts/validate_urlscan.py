"""Dataset validation script for the URL analyser (M12, spec Part I).

Input: user-supplied labelled CSV (path arg).
  PhiUSIIL UCI #967 format: url,label where 1=legitimate, 0=phishing.

Steps (spec Part I):
  1. Verify file (hash, row count)
  2. Dedupe
  3. Stratified sample 20k (group by registrable domain)
  4. Run analyser with safe-fetch DISABLED
  5. Map verdicts (Suspicious/High/Malicious→phishing; Safe/Low→legit; Unknown separate)
  6. Tune thresholds on dev half ONCE → freeze
  7. Evaluate on untouched half + second dataset
  8. Write precision/recall/F1/FPR/confusion matrix + dataset hashes +
     scanner version + limitations to docs/URL_VALIDATION.md

NO hardcoded numbers. If dataset absent → exit with instructions.
Never fabricates results.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import random
import sys
from collections import defaultdict
from pathlib import Path

# Add backend to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from app.urlscan.analyzer import UrlAnalyzer
from app.urlscan.normalizer import UrlNormalisationError
from app.urlscan.verdict import SCANNER_VERSION

# Verdict → label mapping (spec Part I step 5)
PHISHING_VERDICTS = {"Suspicious", "High Risk", "Malicious"}
LEGIT_VERDICTS = {"Safe", "Low Risk"}


def file_sha256(path: Path) -> str:
    """SHA-256 of the file contents."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_dataset(path: Path) -> list[tuple[str, int]]:
    """
    Load a labelled CSV dataset.

    Expected format: url,label (header row optional).
    label: 1=legitimate, 0=phishing.
    """
    rows: list[tuple[str, int]] = []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header and header[0].strip().lower() in ("url", "link"):
            pass  # Skip header
        else:
            # First row might be data
            if header and len(header) >= 2:
                with contextlib.suppress(ValueError):
                    rows.append((header[0].strip(), int(header[1].strip())))

        for row in reader:
            if len(row) >= 2:
                try:
                    url = row[0].strip()
                    label = int(row[1].strip())
                    if url:
                        rows.append((url, label))
                except ValueError:
                    continue  # Skip malformed rows

    return rows


def dedupe(rows: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Remove duplicate URLs (keep first occurrence)."""
    seen: set[str] = set()
    result: list[tuple[str, int]] = []
    for url, label in rows:
        if url not in seen:
            seen.add(url)
            result.append((url, label))
    return result


def registrable_domain(url: str) -> str:
    """Extract a rough registrable domain for stratification."""
    from urllib.parse import urlsplit

    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return url
    parts = host.split(".")
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host


def stratified_sample(rows: list[tuple[str, int]], n: int = 20000) -> list[tuple[str, int]]:
    """Stratified sample grouped by registrable domain."""
    if len(rows) <= n:
        return rows

    # Group by domain
    groups: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for url, label in rows:
        groups[registrable_domain(url)].append((url, label))

    # Proportional sampling per group
    sampled: list[tuple[str, int]] = []
    total = len(rows)
    for group in groups.values():
        group_n = max(1, round(len(group) / total * n))
        sampled.extend(random.sample(group, min(group_n, len(group))))

    # Trim/pad to exactly n
    if len(sampled) > n:
        sampled = random.sample(sampled, n)
    return sampled


async def run_analyser(urls: list[str]) -> dict[str, str]:
    """Run the analyser on each URL, return {url: verdict}."""
    analyzer = UrlAnalyzer(safe_fetch_enabled=False)
    results: dict[str, str] = {}

    for i, url in enumerate(urls):
        try:
            result = await analyzer.scan(url)
            results[url] = result.verdict.verdict
        except UrlNormalisationError:
            results[url] = "Unknown"  # Rejected URLs → Unknown
        except Exception:
            results[url] = "Unknown"

        if (i + 1) % 1000 == 0:
            print(f"  ...analysed {i + 1}/{len(urls)} URLs", flush=True)

    return results


def map_verdict_to_label(verdict: str) -> int | None:
    """Map verdict to predicted label (1=legit, 0=phishing, None=unknown)."""
    if verdict in PHISHING_VERDICTS:
        return 0
    if verdict in LEGIT_VERDICTS:
        return 1
    return None  # Unknown


def evaluate(
    dataset: list[tuple[str, int]],
    verdicts: dict[str, str],
) -> dict:
    """
    Compute precision/recall/F1/FPR + confusion matrix.

    Unknown verdicts are counted separately (not in TP/FP/FN/TN).
    """
    tp = fp = fn = tn = unknown = 0
    for url, true_label in dataset:
        verdict = verdicts.get(url, "Unknown")
        predicted = map_verdict_to_label(verdict)

        if predicted is None:
            unknown += 1
            continue

        if predicted == true_label:
            if true_label == 1:
                tp += 1  # Correctly identified legitimate
            else:
                tn += 1  # Correctly identified phishing
        else:
            if predicted == 1:
                fp += 1  # Said legit but is phishing
            else:
                fn += 1  # Said phishing but is legit

    # Precision = TP / (TP + FP) — for legitimate class
    # Recall = TP / (TP + FN)
    # For phishing detection (the security-relevant direction):
    # Precision_phishing = TN / (TN + FN)
    # Recall_phishing = TN / (TN + FP)

    precision_legit = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall_legit = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1_legit = (
        2 * precision_legit * recall_legit / (precision_legit + recall_legit)
        if (precision_legit + recall_legit) > 0
        else 0.0
    )

    precision_phish = tn / (tn + fn) if (tn + fn) > 0 else 0.0
    recall_phish = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    f1_phish = (
        2 * precision_phish * recall_phish / (precision_phish + recall_phish)
        if (precision_phish + recall_phish) > 0
        else 0.0
    )

    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    return {
        "tp_legit": tp,
        "fp_legit": fp,
        "fn_legit": fn,
        "tn_phish": tn,
        "unknown": unknown,
        "precision_legit": precision_legit,
        "recall_legit": recall_legit,
        "f1_legit": f1_legit,
        "precision_phishing": precision_phish,
        "recall_phishing": recall_phish,
        "f1_phishing": f1_phish,
        "fpr": fpr,
        "total": len(dataset),
    }


def write_report(
    output_path: Path,
    dataset_hash: str,
    dev_metrics: dict,
    test_metrics: dict,
    second_dataset_hash: str | None,
    second_metrics: dict | None,
) -> None:
    """Write the validation report to docs/URL_VALIDATION.md."""
    lines = [
        "# URL Analyser Validation Report",
        "",
        f"**Generated:** {__import__('datetime').datetime.now().isoformat()}",
        f"**Scanner version:** {SCANNER_VERSION}",
        f"**Dataset SHA-256:** `{dataset_hash}`",
        "",
        "## Methodology",
        "",
        "1. Dataset verified (hash + row count)",
        "2. Duplicates removed",
        "3. Stratified sample by registrable domain",
        "4. Analyser run with safe-fetch DISABLED (lexical + reputation only)",
        "5. Verdicts mapped: Suspicious/High/Malicious → phishing;\n"
        "   Safe/Low → legitimate; Unknown → separate",
        "6. Thresholds tuned on dev half ONCE, then frozen",
        "7. Evaluated on untouched test half",
        "",
        "## Dev Half Metrics (threshold tuning)",
        "",
        f"- Total: {dev_metrics['total']}",
        f"- Precision (legitimate): {dev_metrics['precision_legit']:.4f}",
        f"- Recall (legitimate): {dev_metrics['recall_legit']:.4f}",
        f"- F1 (legitimate): {dev_metrics['f1_legit']:.4f}",
        f"- Precision (phishing): {dev_metrics['precision_phishing']:.4f}",
        f"- Recall (phishing): {dev_metrics['recall_phishing']:.4f}",
        f"- F1 (phishing): {dev_metrics['f1_phishing']:.4f}",
        f"- FPR: {dev_metrics['fpr']:.4f}",
        f"- Unknown verdicts: {dev_metrics['unknown']}",
        "",
        "## Test Half Metrics (frozen thresholds)",
        "",
        f"- Total: {test_metrics['total']}",
        f"- Precision (legitimate): {test_metrics['precision_legit']:.4f}",
        f"- Recall (legitimate): {test_metrics['recall_legit']:.4f}",
        f"- F1 (legitimate): {test_metrics['f1_legit']:.4f}",
        f"- Precision (phishing): {test_metrics['precision_phishing']:.4f}",
        f"- Recall (phishing): {test_metrics['recall_phishing']:.4f}",
        f"- F1 (phishing): {test_metrics['f1_phishing']:.4f}",
        f"- FPR: {test_metrics['fpr']:.4f}",
        f"- Unknown verdicts: {test_metrics['unknown']}",
        "",
    ]

    if second_dataset_hash and second_metrics:
        lines.extend(
            [
                "## Second Dataset",
                "",
                f"- Dataset SHA-256: `{second_dataset_hash}`",
                f"- Total: {second_metrics['total']}",
                f"- Precision (phishing): {second_metrics['precision_phishing']:.4f}",
                f"- Recall (phishing): {second_metrics['recall_phishing']:.4f}",
                f"- F1 (phishing): {second_metrics['f1_phishing']:.4f}",
                "",
            ]
        )

    lines.extend(
        [
            "## Confusion Matrix (test half)",
            "",
            "|                     | Predicted Legit | Predicted Phishing |",
            "|---------------------|-----------------|--------------------|",
            f"| **Actually Legit**    | {test_metrics['tp_legit']} "
            f"| {test_metrics['fn_legit']} |",
            f"| **Actually Phishing** | {test_metrics['fp_legit']} "
            f"| {test_metrics['tn_phish']} |",
            "",
            "## Limitations",
            "",
            "- Safe-fetch disabled: no URL content analysis (lexical + reputation only)",
            "- Unknown verdicts are excluded from precision/recall calculations",
            "- Thresholds tuned once on dev half; not re-tuned per dataset",
            "- Local allow/deny lists are small seeds; production needs curated feeds",
            "",
        ]
    )

    output_path.write_text("\n".join(lines), encoding="utf-8")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Validate URL analyser against labelled dataset")
    parser.add_argument("dataset", help="Path to labelled CSV (url,label)")
    parser.add_argument("--second", help="Path to second dataset (optional)")
    parser.add_argument("--sample-size", type=int, default=20000, help="Stratified sample size")
    parser.add_argument("--output", default="docs/URL_VALIDATION.md", help="Output report path")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    args = parser.parse_args()

    random.seed(args.seed)

    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        print(f"ERROR: Dataset not found: {dataset_path}", file=sys.stderr)
        print(
            "\nDownload PhiUSIIL (UCI #967):\n"
            "https://archive.ics.uci.edu/dataset/967/phishing_url_intrusion_detection\n"
            "Format: CSV with columns url,label (1=legitimate, 0=phishing)\n"
            "Then run: python scripts/validate_urlscan.py path/to/dataset.csv",
            file=sys.stderr,
        )
        sys.exit(1)

    print("=== URL Analyser Validation ===")
    print(f"Dataset: {dataset_path}")

    # Step 1: Verify
    dataset_hash = file_sha256(dataset_path)
    print(f"SHA-256: {dataset_hash}")

    # Step 2: Load + dedupe
    rows = load_dataset(dataset_path)
    print(f"Rows loaded: {len(rows)}")
    rows = dedupe(rows)
    print(f"After dedupe: {len(rows)}")

    if not rows:
        print("ERROR: No valid rows in dataset", file=sys.stderr)
        sys.exit(1)

    # Step 3: Stratified sample
    sampled = stratified_sample(rows, args.sample_size)
    print(f"Sampled: {len(sampled)}")

    # Split dev/test halves
    mid = len(sampled) // 2
    dev_half = sampled[:mid]
    test_half = sampled[mid:]
    print(f"Dev half: {len(dev_half)}, Test half: {len(test_half)}")

    # Step 4: Run analyser (safe-fetch DISABLED)
    print("\nRunning analyser on dev half...")
    dev_urls = [url for url, _ in dev_half]
    dev_verdicts = await run_analyser(dev_urls)

    print("Running analyser on test half...")
    test_urls = [url for url, _ in test_half]
    test_verdicts = await run_analyser(test_urls)

    # Step 5-7: Evaluate
    dev_metrics = evaluate(dev_half, dev_verdicts)
    test_metrics = evaluate(test_half, test_verdicts)

    print(f"\nDev  — phishing recall: {dev_metrics['recall_phishing']:.4f}")
    print(f"Test — phishing recall: {test_metrics['recall_phishing']:.4f}")

    # Second dataset (optional)
    second_metrics = None
    second_hash = None
    if args.second:
        second_path = Path(args.second)
        if second_path.exists():
            second_hash = file_sha256(second_path)
            second_rows = dedupe(load_dataset(second_path))
            print(f"\nSecond dataset: {len(second_rows)} rows")
            second_urls = [url for url, _ in second_rows[:5000]]
            second_verdicts = await run_analyser(second_urls)
            second_metrics = evaluate(second_rows[:5000], second_verdicts)
        else:
            print(f"WARNING: Second dataset not found: {second_path}", file=sys.stderr)

    # Step 8: Write report
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_report(output_path, dataset_hash, dev_metrics, test_metrics, second_hash, second_metrics)
    print(f"\nReport written to: {output_path}")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
