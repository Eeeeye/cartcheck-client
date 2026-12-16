# Two HTTP 402 responses, one usable quote

*CartCheck field guide · Python 3.12 · OpenTelemetry traces*

A client asks for a quote. The server returns HTTP 402 and describes its offer in a JSON body and a header. The next request also returns 402. This time the header quotes a different amount from the body.

A chart grouped by HTTP status puts the two requests in the same bucket. The first result is useful to the caller. The second must be rejected. How can an operator tell them apart without saving the raw quotes in a trace?

We'll use the public CartCheck parser and three synthetic responses. By the end you'll have an exported span for each decision, a test that checks its contents, and a way to tell a bad offer from a failure inside the checker. The example has no payment step.

## Run the investigation locally

From the root of [cartcheck-client](https://github.com/Eeeeye/cartcheck-client), use CPython 3.12 with `venv` and pip. The first three commands below prepare the optional environment in a POSIX shell. Skip them if you're already using the environment from the [join metrics guide](join-metrics.md).

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r guides/requirements.txt
python -m guides.trace_quotes
```

Only the package installation needs network access. Each output line shows the input HTTP status followed by the decision and span status read from the in-memory exporter.

```text
402 accepted UNSET
402 invalid_quote ERROR
503 unexpected_status ERROR
```

Here, `accepted` means the client recognizes the quoted terms. It says nothing about a customer agreeing to buy, a transfer clearing or a file arriving.

## Find the decision in the client

Open [cartcheck_client.py](../cartcheck_client.py) and look at `quote()`. Python's urllib raises `HTTPError` for a 402. That exception still gives the client access to the response. On this route the code reads the body and the `Payment-Required` header, then hands both to `inspect_quote()`.

The checker compares the decoded header with the body. It also compares the offer against known terms, including the resource and amount. Two copies of the same unexpected offer still fail that second check.

We can exercise that boundary offline. The first fixture builds both representations from one object. The second changes one field in a fresh copy and keeps the original body.

```python
body = json.dumps(offer()).encode()
changed = offer()
changed["accepts"][0]["amount"] = "999"
yield 402, body, b64(body)
yield 402, body, b64(json.dumps(changed).encode())
yield 503, b"", None
```

This is the body of `examples()` in the [complete script](trace_quotes.py). The [existing test fixtures](../test_client.py) supply `offer` and `b64`. The last response has no usable quote. We can reject it without running the JSON parser.

## Put the span around the decision

Keep the transport trace if you already have one. Generic HTTP client instrumentation normally treats 4xx responses as errors. The [HTTP span conventions](https://opentelemetry.io/docs/specs/semconv/http/http-spans/#status) also explain how additional request context can change interpretation.

Our offline exercise makes no HTTP requests, so it creates a single `INTERNAL` span named `quote.check` per fixture. This span measures the local validation step. Its duration cannot tell you how long the server took.

| Situation | `quote.outcome` | `error.type` | Span status |
| --- | --- | --- | --- |
| Parser returns the expected offer | `accepted` | absent | `UNSET` |
| Known rejection from the parser | `invalid_quote` | `invalid_quote` | `ERROR` |
| The response is not a 402 | `unexpected_status` | `unexpected_status` | `ERROR` |
| Unexpected exception interrupts validation | absent | `checker_failure` | `ERROR` |

For success, leaving the default status alone is sufficient. For a known rejection, the code sets a bounded error category. The same span name works for every order and every offer.

```python
span.set_attribute("quote.outcome", outcome)
if outcome != "accepted":
    span.set_attribute("error.type", outcome)
    span.set_status(StatusCode.ERROR)
return outcome == "accepted"
```

A useful dashboard can count completed checks grouped by `quote.outcome`. Separately count `error.type=checker_failure`, since those checks never reached a decision. A dashboard that requires `quote.outcome` on every row will hide precisely the cases where the checker itself broke.

## Keep exception text out of this span

A validation error can include a fragment of the original input. Omitting the body from span attributes still leaves another path for that fragment to escape. A span context manager can record an exception event or derive a status description from an unhandled exception.

The wrapper takes explicit control over both behaviors.

```python
with tracer.start_as_current_span(
    "quote.check", record_exception=False, set_status_on_exception=False
) as span:
    ...
```

It handles `ValueError` and `KeyError` as known rejections from this checker. Other exceptions get a fixed error type and propagate to the caller. If the parser evolves, revisit that boundary. In particular, an unexpected input shape that raises `TypeError` goes to the failure path. The wrapper makes no attempt to silently fix the offer.

This choice protects only the span we create. A calling web framework, automatic HTTP instrumentation or a separate logger may capture its own copy. Review those paths before using production traffic.

## Test the exported evidence

```sh
python -m unittest guides.checks.QuoteChecks
```

The [tests](checks.py) attach a `SimpleSpanProcessor` to an `InMemorySpanExporter`. Every ended span is available immediately for inspection. One test places a distinctive marker in the body, header and exception message. It runs both the rejection path and the unexpected-exception path, checks the serialized spans for the marker, and confirms the original exception still reaches the caller.

Try changing `record_exception=False` to `True` in a disposable checkout and running the test again. The unexpected exception now leaves an event. That failing test tells you more about what was recorded than a successful console run ever could.

When an alert fires, start with the outcome. For `unexpected_status`, check service availability and routing. For `invalid_quote`, reproduce with a known fixture and compare the two representations and the configured terms. For `checker_failure`, inspect the parser change that interrupted validation. Each path has a different first diagnostic even when two requests have exactly the same HTTP status.

See the [Python instrumentation guide](https://opentelemetry.io/docs/languages/python/instrumentation/) for the provider setup and the [Python tracing API](https://opentelemetry-python.readthedocs.io/en/latest/api/trace.html) for the context manager options.
