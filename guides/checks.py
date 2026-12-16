"""Run with python -m unittest guides.checks in the optional guides environment."""
import itertools
import json
import unittest
from unittest.mock import patch

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind, StatusCode

from . import join_metrics as join
from . import trace_quotes as quotes


class QuoteChecks(unittest.TestCase):
    def setUp(self):
        self.sink = InMemorySpanExporter()
        provider = TracerProvider()
        self.addCleanup(provider.shutdown)
        provider.add_span_processor(SimpleSpanProcessor(self.sink))
        self.tracer = provider.get_tracer("test")

    def test_same_status_two_results(self):
        with patch("cartcheck_client.build_opener", side_effect=AssertionError("network")):
            results = [quotes.check(self.tracer, *case) for case in quotes.examples()]
        self.assertEqual(results, [True, False, False])
        spans = self.sink.get_finished_spans()
        self.assertEqual(len(spans), 3)
        for span in spans:
            self.assertEqual(span.name, "quote.check")
            self.assertEqual(span.kind, SpanKind.INTERNAL)
        self.assertEqual(spans[0].attributes, {"quote.outcome": "accepted"})
        self.assertEqual(spans[0].status.status_code, StatusCode.UNSET)
        for span, reason in zip(spans[1:], ["invalid_quote", "unexpected_status"]):
            self.assertEqual(span.status.status_code, StatusCode.ERROR)
            self.assertEqual(span.attributes, {"quote.outcome": reason, "error.type": reason})

    def test_header_body_and_error_text_do_not_become_telemetry(self):
        canary = "private-order-4567"
        body = json.dumps({"order": canary}).encode()
        with patch.object(quotes, "inspect_quote", side_effect=ValueError(canary)):
            self.assertFalse(quotes.check(self.tracer, 402, body, canary))
        with patch.object(quotes, "inspect_quote", side_effect=RuntimeError(canary)):
            with self.assertRaisesRegex(RuntimeError, canary):
                quotes.check(self.tracer, 402, body, canary)
        spans = self.sink.get_finished_spans()
        self.assertEqual(len(spans), 2)
        self.assertEqual(spans[-1].attributes, {"error.type": "checker_failure"})
        for span in spans:
            self.assertNotIn(canary, span.to_json())
            self.assertFalse(span.events)
            self.assertEqual(span.status.status_code, StatusCode.ERROR)

    def test_malformed_inputs_and_no_attempt_to_parse_a_service_error(self):
        _, body, header = next(quotes.examples())
        for raw, field in ((body, None), (body, "!!!"), (b"{", header)):
            self.assertFalse(quotes.check(self.tracer, 402, raw, field))
        with patch.object(quotes, "inspect_quote") as checker:
            self.assertFalse(quotes.check(self.tracer, 503, body, header))
            checker.assert_not_called()


GROUPS = "orders.join.groups"
PAIRS = ("orders.join.pairs", "all")


class JoinChecks(unittest.TestCase):
    def setUp(self):
        self.reader = InMemoryMetricReader()
        provider = MeterProvider(metric_readers=[self.reader])
        self.addCleanup(provider.shutdown)
        self.counters = join.instruments(provider.get_meter("test"))

    def test_one_match_can_look_like_six(self):
        control = join.run(list("ABCDEF"), list("ABCDEF"))
        split = join.run(list("AABCDE"), list("AAAFGH"))
        self.assertEqual(control, {PAIRS: 6, (GROUPS, "one_to_one"): 6})
        self.assertEqual(split, {
            PAIRS: 6, (GROUPS, "left_only"): 4, (GROUPS, "right_only"): 3,
            (GROUPS, "many_to_many"): 1,
        })

    def test_keys_are_strings_and_can_repeat_on_either_side(self):
        data = join.run(["07", "7", "7"], ["7", "07", "07"])
        self.assertEqual(data, {PAIRS: 4, (GROUPS, "many_to_one"): 1,
                                (GROUPS, "one_to_many"): 1})

    def test_empty_and_disjoint(self):
        self.assertEqual(join.run([], []), {PAIRS: 0})
        self.assertEqual(join.run(["X"], ["Y"]), {
            PAIRS: 0, (GROUPS, "left_only"): 1, (GROUPS, "right_only"): 1,
        })

    def test_reject_bad_input_before_emitting_any_measurement(self):
        for invalid in ("", " ", "x ", " y", 123, None):
            with self.assertRaises(ValueError):
                join.emit(["one"], ["two", invalid], *self.counters)
        self.assertEqual(join.snapshot(self.reader), {})

    def test_attribute_count_stays_small_as_input_grows(self):
        keys = [f"private-order-{i}" for i in range(10_000)]
        join.emit(keys, keys, *self.counters)
        self.assertEqual(join.snapshot(self.reader), {PAIRS: 10_000, (GROUPS, "one_to_one"): 10_000})
        data = self.reader.get_metrics_data()
        self.assertNotIn("private-order-", data.to_json())
        self.assertEqual(sum(len(m.data.data_points) for r in data.resource_metrics
                             for s in r.scope_metrics for m in s.metrics), 2)

    def test_two_runs_accumulate(self):
        for _ in range(2):
            join.emit(["A", "A"], ["A", "A", "A"], *self.counters)
        self.assertEqual(join.snapshot(self.reader), {PAIRS: 12, (GROUPS, "many_to_many"): 2})

    def test_against_direct_join_on_every_small_pair(self):
        choices = [xs for n in range(4) for xs in itertools.product("AB", repeat=n)]
        for left, right in itertools.product(choices, repeat=2):
            data = join.run(left, right)
            expected_pairs = sum(a == b for a in left for b in right)
            self.assertEqual(data[PAIRS], expected_pairs)
            self.assertEqual(sum(v for k, v in data.items() if k != PAIRS),
                             len(set(left) | set(right)))
