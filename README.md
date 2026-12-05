# LLM Run Compare

Compare two model-evaluation runs offline. It joins records by fixture ID
before computing metrics, so adding or retiring easy fixtures cannot quietly
inflate the quality comparison. No dependencies, keys, model calls, or network
access. Python 3.10+.

```sh
python llm_run_compare.py examples/baseline.jsonl examples/candidate.jsonl
python llm_run_compare.py examples/baseline.jsonl examples/candidate.jsonl \
  --strict-coverage --min-paired 3 --max-score-drop 0.02 --max-p95-increase-ms 100 --json
python -m unittest discover -s tests -v
```

The first example reports available metrics. The second deliberately fails
because the two synthetic fixture sets differ and the paired p95 increase
exceeds 100 ms. Exit codes: 0 (report generated and configured gates pass),
1 (gate fails or no paired cases), 2 (invalid input or command arguments).

## Input contract

Supply two UTF-8 JSONL files, with one object per non-blank line.
For example: `{"case_id":"fixture-013","score":0.8,"latency_ms":302}`.

- `case_id`: a unique opaque ID per file, using letters, digits, and optionally
  `_.:-` after the first character (maximum 80 characters).
- `score`: number from 0 to 1, higher is better. Use the same grading rubric in
  both files, before running this tool.
- `latency_ms`: elapsed milliseconds from 0 to 86,400,000; compare the same
  latency definition and comparable run conditions.

Use synthetic fixtures or non-sensitive opaque IDs. Do not place raw prompts,
responses, users' names, or customer identifiers in the files. Report output
lists unmatched IDs; persist the JSON only where those IDs can safely be shared.

## How to read the numbers

All quality and latency metrics use the intersection. Coverage is reported
separately. Use `--min-paired` to reject undersized intersections. Quality uses the mean score delta plus win/tie/loss counts; latency
uses nearest-rank p95 on each side and the median of per-fixture latency
differences. These are distinct summaries. The four trade-off counts exclude
pairs with either metric tied. Small samples produce noisy descriptive values;
this is a regression gate, not a significance test.

## 中文速览

按同一题目 ID 配对比较两次模型评测，输出质量均分、胜平负、P95 延时、
逐题延时差中位数及快慢与质量之间的取舍。缺失或新增题目单独列出；可在
CI 中设定质量降幅和延时涨幅阈值。示例数据是虚构的，不需要联网或 API Key。

## Maintenance

See [CHANGELOG.md](CHANGELOG.md) for shipped changes and
[MAINTENANCE.md](MAINTENANCE.md) for checks and the next improvements.
