import json
from pathlib import Path
import unittest
from trace_audit import audit


def start(attempt, key="1", tool="write"):
    return dict(event="start", attempt=attempt, key=key, tool=tool)


def end(attempt, event="commit"):
    return dict(event=event, attempt=attempt)


def codes(*events):
    return [x["code"] for x in audit(map(json.dumps, events))["findings"]]


class AuditTests(unittest.TestCase):
    def test_safe_retry(self):
        self.assertEqual(codes(start("a"), end("a", "abort"), start("b"), end("b")), [])

    def test_timeout(self):
        self.assertEqual(codes(start("a"), end("a", "unknown"), start("b"), end("b")),
                         ["unresolved_retry", "uncertain_result"])

    def test_overlapping(self):
        self.assertEqual(codes(start("a"), start("b"), end("b"), end("a")),
                         ["unresolved_retry", "duplicate_commit"])

    def test_duplicate(self):
        self.assertEqual(codes(start("a"), end("a"), start("b"), end("b")),
                         ["retry_after_commit", "duplicate_commit"])

    def test_tool_scope(self):
        self.assertEqual(codes(start("a"), start("b", tool="other"), end("b"), end("a")), [])

    def test_results(self):
        self.assertEqual(codes(end("a"), start("b"), end("b"), end("b")),
                         ["orphan_result", "multiple_results"])

    def test_dropped_attempt(self):
        self.assertEqual(codes(start("a"), start("a")), ["reused_attempt", "missing_result"])

    def test_bad_input_private(self):
        result = audit(['{"event":"start","attempt":"private"}', 'bad', 'null',
                        '{"event":"start","event":"abort","attempt":"z"}',
                        '{"event":"commit","attempt":"x","payload":"private"}'])
        self.assertEqual(result["exit_code"], 2)
        self.assertNotIn("private", str(result))
        self.assertEqual(len(result["findings"]), 5)

    def test_examples(self):
        for name, status in [("clean", 0), ("ambiguous", 1)]:
            path = Path(__file__).parent / "examples" / (name + ".jsonl")
            self.assertEqual(audit(path.read_text().splitlines())["exit_code"], status)

    def test_older_unknown_survives_later_abort(self):
        self.assertEqual(codes(start("a"), end("a", "unknown"), start("b"),
                               end("b", "abort"), start("c"), end("c")),
                         ["unresolved_retry", "unresolved_retry", "uncertain_result"])
