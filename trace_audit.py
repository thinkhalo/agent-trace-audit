"""Audit an ordered JSON Lines stream of tool attempts. Never replay operations."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys


@dataclass
class Attempt:
    key: str
    tool: str
    line: int
    result: str = "pending"


def audit(lines):
    """Return deterministic findings, never copying input fields into diagnostics."""
    attempts = {}
    unresolved = {}
    first_commit = {}
    findings = []
    invalid = False

    def issue(code, line, related=None):
        item = {"code": code, "line": line}
        if related is not None:
            item["related_line"] = related
        findings.append(item)

    def unique_fields(pairs):
        item = {}
        for field, value in pairs:
            if field in item:
                raise ValueError
            item[field] = value
        return item

    for number, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        try:
            event = json.loads(raw, object_pairs_hook=unique_fields,
                               parse_constant=lambda _: None)
            if not isinstance(event, dict):
                raise ValueError
            kind = event["event"]
            if kind not in ("start", "commit", "abort", "unknown"):
                raise ValueError
            required = {"event", "attempt"}
            if kind == "start":
                required.update(("tool", "key"))
            if set(event) != required or any(
                not isinstance(v, str) or not v.strip() or v != v.strip()
                for v in event.values()
            ):
                raise ValueError
        except (ValueError, KeyError, RecursionError):
            invalid = True
            issue("invalid_event", number)
            continue

        ident = event["attempt"]
        if kind == "start":
            if ident in attempts:
                issue("reused_attempt", number, attempts[ident].line)
                continue
            a = Attempt(event["key"], event["tool"], number)
            scope = (a.tool, a.key)
            prior = unresolved.setdefault(scope, {})
            if scope in first_commit:
                issue("retry_after_commit", number, first_commit[scope])
            elif prior:
                issue("unresolved_retry", number, next(iter(prior.values())))
            prior[ident] = number
            attempts[ident] = a
            continue

        a = attempts.get(ident)
        if a is None:
            issue("orphan_result", number)
        elif a.result != "pending":
            issue("multiple_results", number, a.line)
        else:
            a.result = kind
            scope = (a.tool, a.key)
            if kind != "unknown":
                unresolved[scope].pop(ident)
            if kind == "commit":
                if scope in first_commit:
                    issue("duplicate_commit", number, first_commit[scope])
                else:
                    first_commit[scope] = number

    for a in attempts.values():
        if a.result in ("pending", "unknown"):
            issue("missing_result" if a.result == "pending" else "uncertain_result", a.line)
    return {"attempts": len(attempts), "committed_keys": len(first_commit),
            "findings": findings, "exit_code": 2 if invalid else int(bool(findings))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="JSONL file or - for stdin")
    parser.add_argument("--json", action="store_true", help="emit a machine-readable report")
    args = parser.parse_args(argv)
    try:
        if args.path == "-":
            result = audit(sys.stdin)
        else:
            with Path(args.path).open(encoding="utf-8-sig") as src:
                result = audit(src)
    except (OSError, UnicodeError):
        print("Could not read trace as UTF-8.", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['attempts']} attempts | {result['committed_keys']} committed keys"
              f" | {len(result['findings'])} findings")
        for item in result["findings"]:
            ref = f" (see line {item['related_line']})" if "related_line" in item else ""
            print(f"line {item['line']}: {item['code']}{ref}")
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
