# Maintenance

Before release, run `python -m unittest discover -s tests -v` and run both
README examples. Confirm the deliberate failure keeps exit code 1. Keep the
samples synthetic and keep network access out of the CLI. Add a test for each
behavior change, and describe shipped changes in the changelog.

## Backlog

1. Add optional grouped summaries from a separate, synthetic-safe category map.
2. Add reproducible paired bootstrap intervals as an opt-in diagnostic, without
   calling small-sample intervals evidence of significance.
