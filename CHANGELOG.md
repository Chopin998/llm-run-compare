# Changelog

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
