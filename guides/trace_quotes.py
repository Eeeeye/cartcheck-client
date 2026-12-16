"""Exercise the public quote checker against fixtures, with no network or payment."""
import json

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from cartcheck_client import inspect_quote
from test_client import b64, offer


def check(tracer, status, body, header):
    """Return whether this sample represents an offer the client recognizes."""
    with tracer.start_as_current_span(
        "quote.check", record_exception=False, set_status_on_exception=False
    ) as span:
        if status != 402:
            outcome = "unexpected_status"
        else:
            try:
                inspect_quote(body, header)
            except (ValueError, KeyError):
                outcome = "invalid_quote"
            except Exception:
                # Preserve the caller's exception without exporting its message.
                span.set_attribute("error.type", "checker_failure")
                span.set_status(StatusCode.ERROR)
                raise
            else:
                outcome = "accepted"

        span.set_attribute("quote.outcome", outcome)
        if outcome != "accepted":
            span.set_attribute("error.type", outcome)
            span.set_status(StatusCode.ERROR)
        return outcome == "accepted"


def examples():
    body = json.dumps(offer()).encode()
    changed = offer()
    changed["accepts"][0]["amount"] = "999"
    yield 402, body, b64(body)
    yield 402, body, b64(json.dumps(changed).encode())
    yield 503, b"", None


def main():
    sink = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(sink))
    tracer = provider.get_tracer("cartcheck.quote_demo")
    try:
        for status, body, header in examples():
            check(tracer, status, body, header)
            span = sink.get_finished_spans()[-1]
            print(status, span.attributes["quote.outcome"], span.status.status_code.name)
    finally:
        provider.shutdown()


if __name__ == "__main__":
    main()
