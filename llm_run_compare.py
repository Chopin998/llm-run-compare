"""Compare offline model evaluations, matching only identical synthetic case IDs."""
from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Callable
import json
import math
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

FIELDS = {"case_id", "score", "latency_ms"}
CASE_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,79}")


@dataclass(frozen=True)
class Run:
    score: float
    latency_ms: float


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    obj: dict = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def number(value: object, minimum: float, maximum: float, label: str) -> float:
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise ValueError(f"{label} must be a finite number in [{minimum}, {maximum}]")
    return float(value)


def parse_run(row: dict) -> Run:
    return Run(
        number(row["score"], 0, 1, "score"),
        number(row["latency_ms"], 0, 86_400_000, "latency_ms"),
    )


def parse_group(row: dict) -> str:
    group = row["group"]
    if not isinstance(group, str) or not CASE_PATTERN.fullmatch(group):
        raise ValueError("group must be an opaque label of 1–80 allowed characters")
    return group


def load_rows(path: Path, fields: set[str], parse: Callable) -> dict:
    records = {}
    # Windows JSONL exports may have a UTF-8 BOM at byte zero.
    with path.open(encoding="utf-8-sig") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line, object_pairs_hook=unique_object)
                if not isinstance(row, dict) or set(row) != fields:
                    raise ValueError(f"expected exactly {', '.join(sorted(fields))}")
                case_id = row["case_id"]
                if not isinstance(case_id, str) or not CASE_PATTERN.fullmatch(case_id):
                    raise ValueError("case_id must be an opaque identifier of 1–80 allowed characters")
                if case_id in records:
                    raise ValueError("case_id is repeated")
                records[case_id] = parse(row)
            except (ValueError, RecursionError) as exc:
                # Do not print original input or echo potentially sensitive values.
                reason = "invalid JSON" if isinstance(exc, (json.JSONDecodeError, RecursionError)) else str(exc)
                raise ValueError(f"{path}:{line_number}: {reason}") from None
    return records


def load(path: Path) -> dict[str, Run]:
    return load_rows(path, FIELDS, parse_run)


def load_groups(path: Path) -> dict[str, str]:
    return load_rows(path, {"case_id", "group"}, parse_group)


def p95(values: list[float]) -> float:
    """Nearest-rank p95. Caller must supply at least one observation."""
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def compare(baseline: dict[str, Run], candidate: dict[str, Run]) -> dict:
    common = sorted(baseline.keys() & candidate.keys())
    result: dict = {
        "paired": len(common),
        "baseline_only": sorted(baseline.keys() - candidate.keys()),
        "candidate_only": sorted(candidate.keys() - baseline.keys()),
        "score": None,
        "latency_ms": None,
        "tradeoff": None,
    }
    if not common:
        return result
    old = [baseline[key] for key in common]
    new = [candidate[key] for key in common]
    score_deltas = [b.score - a.score for a, b in zip(old, new)]
    latency_deltas = [b.latency_ms - a.latency_ms for a, b in zip(old, new)]
    base_p95 = p95([x.latency_ms for x in old])
    candidate_p95 = p95([x.latency_ms for x in new])
    eps = 1e-12
    result.update(
        score={
            "baseline_mean": statistics.mean(x.score for x in old),
            "candidate_mean": statistics.mean(x.score for x in new),
            "mean_delta": statistics.mean(score_deltas),
            "wins": sum(d > eps for d in score_deltas),
            "ties": sum(abs(d) <= eps for d in score_deltas),
            "losses": sum(d < -eps for d in score_deltas),
        },
        latency_ms={
            "baseline_p95": base_p95,
            "candidate_p95": candidate_p95,
            "p95_delta": candidate_p95 - base_p95,
            "median_paired_delta": statistics.median(latency_deltas),
        },
        tradeoff={
            "quality_up_latency_up": sum(s > eps and l > 0 for s, l in zip(score_deltas, latency_deltas)),
            "quality_down_latency_down": sum(s < -eps and l < 0 for s, l in zip(score_deltas, latency_deltas)),
            "quality_up_latency_down": sum(s > eps and l < 0 for s, l in zip(score_deltas, latency_deltas)),
            "quality_down_latency_up": sum(s < -eps and l > 0 for s, l in zip(score_deltas, latency_deltas)),
        },
    )
    return result


def compare_groups(
    baseline: dict[str, Run], candidate: dict[str, Run], groups: dict[str, str]
) -> dict:
    grouped_baseline: dict[str, dict[str, Run]] = defaultdict(dict)
    grouped_candidate: dict[str, dict[str, Run]] = defaultdict(dict)
    # Single pass through the observed IDs, so many groups do not multiply work.
    for case_id, group in groups.items():
        if case_id in baseline:
            grouped_baseline[group][case_id] = baseline[case_id]
        if case_id in candidate:
            grouped_candidate[group][case_id] = candidate[case_id]
    observed = baseline.keys() | candidate.keys()
    return {
        "summaries": {
            group: compare(grouped_baseline.get(group, {}), grouped_candidate.get(group, {}))
            for group in sorted(grouped_baseline.keys() | grouped_candidate.keys())
        },
        "unmapped_ids": sorted(observed - groups.keys()),
        "unused_mapping_ids": sorted(groups.keys() - observed),
    }


def format_report(result: dict) -> str:
    lines = [
        f"Paired cases: {result['paired']}",
        f"Baseline only ({len(result['baseline_only'])}): {', '.join(result['baseline_only']) or 'none'}",
        f"Candidate only ({len(result['candidate_only'])}): {', '.join(result['candidate_only']) or 'none'}",
    ]
    if result["paired"]:
        s, lat, trade = result["score"], result["latency_ms"], result["tradeoff"]
        lines += [
            f"Quality mean: {s['baseline_mean']:.4f} → {s['candidate_mean']:.4f} ({s['mean_delta']:+.4f}); "
            f"wins/ties/losses = {s['wins']}/{s['ties']}/{s['losses']}",
            f"P95 latency: {lat['baseline_p95']:.1f} → {lat['candidate_p95']:.1f} ms ({lat['p95_delta']:+.1f} ms); "
            f"median paired Δ {lat['median_paired_delta']:+.1f} ms",
            "Paired quality/latency directions (cases with neither metric tied):",
            f"  better/faster {trade['quality_up_latency_down']}; worse/slower {trade['quality_down_latency_up']}; "
            f"better/slower {trade['quality_up_latency_up']}; worse/faster {trade['quality_down_latency_down']}",
        ]
    if "groups" in result:
        grouping = result["groups"]
        lines.append("Groups:")
        for group, summary in grouping["summaries"].items():
            line = (
                f"  {group}: {summary['paired']} paired; "
                f"{len(summary['baseline_only'])} baseline-only, {len(summary['candidate_only'])} candidate-only"
            )
            if summary["paired"]:
                line += (f"; quality Δ {summary['score']['mean_delta']:+.4f}; "
                         f"p95 Δ {summary['latency_ms']['p95_delta']:+.1f} ms")
            lines.append(line)
        for field, name in (("unmapped_ids", "Unmapped run IDs"), ("unused_mapping_ids", "Unused map IDs")):
            ids = grouping[field]
            lines.append(f"  {name} ({len(ids)}): {', '.join(ids) or 'none'}")
    if result["violations"]:
        lines += ["Gate: FAIL", *[f"  - {item}" for item in result["violations"]]]
    else:
        lines.append("Gate: PASS")
    return "\n".join(lines)


def threshold(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError:
        parsed = -1
    if not math.isfinite(parsed) or parsed < 0:
        raise argparse.ArgumentTypeError("must be a finite nonnegative number")
    return parsed


def positive_integer(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError:
        parsed = 0
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--min-paired", type=positive_integer, metavar="N", help="fail below this shared fixture count")
    parser.add_argument("--strict-coverage", action="store_true", help="fail if either input has unmatched cases")
    parser.add_argument("--max-score-drop", type=threshold, metavar="FRACTION", help="fail above this mean drop on a 0–1 scale")
    parser.add_argument("--max-p95-increase-ms", type=threshold, metavar="MS", help="fail above this increase in paired-run p95")
    parser.add_argument("--groups", type=Path, metavar="JSONL", help="compare grouped fixtures using a separate case_id-to-group map")
    parser.add_argument("--min-group-paired", type=positive_integer, metavar="N", help="fail if any observed group has fewer than N pairs or any run ID lacks a group")
    parser.add_argument("--json", action="store_true", help="emit structured JSON")
    args = parser.parse_args(argv)
    if args.min_group_paired is not None and args.groups is None:
        parser.error("--min-group-paired requires --groups")
    try:
        baseline, candidate = load(args.baseline), load(args.candidate)
        result = compare(baseline, candidate)
        if args.groups is not None:
            result["groups"] = compare_groups(baseline, candidate, load_groups(args.groups))
    except (OSError, ValueError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    violations = []
    if not result["paired"]:
        violations.append("no shared case IDs; metrics are not comparable")
    if args.min_paired is not None and result["paired"] < args.min_paired:
        violations.append(f"paired fixture count below {args.min_paired}")
    if args.strict_coverage and (result["baseline_only"] or result["candidate_only"]):
        violations.append("fixture coverage differs")
    if result["paired"]:
        score_tol = args.max_score_drop
        latency_tol = args.max_p95_increase_ms
        if score_tol is not None and -result["score"]["mean_delta"] > score_tol + 1e-12:
            violations.append(f"mean quality drop exceeded {score_tol:g}")
        if latency_tol is not None and result["latency_ms"]["p95_delta"] > latency_tol + 1e-9:
            violations.append(f"p95 latency increase exceeded {latency_tol:g} ms")
    if args.min_group_paired is not None:
        grouping = result["groups"]
        if grouping["unmapped_ids"]:
            violations.append("group map is missing observed fixture IDs")
        for group, summary in grouping["summaries"].items():
            if summary["paired"] < args.min_group_paired:
                violations.append(f"group {group}: paired fixture count below {args.min_group_paired}")
    result["violations"] = violations
    print(json.dumps(result, indent=2, allow_nan=False) if args.json else format_report(result))
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
