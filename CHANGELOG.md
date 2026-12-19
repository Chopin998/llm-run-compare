# Changelog

## Unreleased

- Fixed imports of UTF-8 JSONL files with a leading BOM, including both run
  inputs and group maps exported by Windows tools.

- Added a separate group map and per-group paired metrics, leaving the overall
  report unchanged. Explicitly report unmapped fixtures and unused map entries.
- Added an optional minimum paired count per group, with a mapping completeness
  check to prevent undersized categories passing unnoticed.

## 0.1.1 (2026-12-05)

- Added `--min-paired` to reject comparisons with too few common fixtures,
  including tested boundary behavior.
- Added a read-only GitHub Actions test matrix.

## 0.1.0 (2026-12-05)

- Added a dependency-free CLI for paired model run comparison.
- Added strict JSONL schemas, unmatched fixture reporting, quality and latency
  metrics, explicit regression gates, and JSON/console output.
- Added synthetic examples and automated tests covering matching, malformed
  records, nearest-rank p95, and CI failure modes.
