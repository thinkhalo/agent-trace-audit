# Agent Trace Audit

A ticket creation request times out. The agent tries again and gets a success response. **How many tickets were actually created?**

A timeout leaves the first outcome unknown. This small Python CLI finds retries that need reconciliation, duplicate reported commits, and unfinished work in an ordered event log. It reads local files or stdin and never calls a tool or replays a request.

## Try it in 30 seconds

Use Python 3.10+ with the standard library. Run from the repository root.

```sh
python trace_audit.py examples/clean.jsonl
python trace_audit.py examples/ambiguous.jsonl
```

The second command deliberately exits with status 1.

```text
2 attempts | 1 committed keys | 2 findings
line 3: unresolved_retry (see line 1)
line 1: uncertain_result
```

Look up the original operation in the receiving system before retrying. A reported duplicate commit can also represent two receipts for a single idempotent operation. Only the receiving system can settle that distinction.

## Event contract

Supply a single execution history in recorded order, one UTF-8 JSON object per line. Use opaque identifiers. The exact fields are shown below.

```jsonl
{"event":"start","tool":"create_ticket","key":"demo-8","attempt":"a"}
{"event":"abort","attempt":"a"}
{"event":"start","tool":"create_ticket","key":"demo-8","attempt":"b"}
{"event":"commit","attempt":"b"}
```

- Reuse the same **tool + key** for retries of one logical operation. Give every attempt a unique ID across the stream.
- End each attempt once. Use **commit** for confirmed success, **abort** only for confirmed absence of an effect, and **unknown** for an ambiguous outcome. A missing end is flagged separately.
- All fields are nonempty strings without surrounding whitespace. Unexpected fields, duplicate JSON keys and malformed rows invalidate the input. Blank lines are ignored but count toward line numbers.
- Keep prompts, arguments, credentials and responses out of the trace. Findings contain codes and line references only.

## Automation and limits

```sh
python trace_audit.py --json - < examples/clean.jsonl
python -m unittest -v
```

Exit codes are **0** for no findings, **1** for review, and **2** for input errors. Findings from malformed streams are partial. The tool reads line by line, retaining attempts and findings in memory. It cannot infer missing starts, match operations that change keys, or prove that an external write occurred. An empty stream has zero findings.

The examples use synthetic data. The tests cover interleaved operations, uncertain retries, duplicate results, and malformed input.
