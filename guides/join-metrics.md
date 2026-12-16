# Why a six-row join can hide seven unmatched IDs

*CartCheck field guide · Python 3.12 · OpenTelemetry metrics*

Six item rows come in. Six shipment rows come in. The inner join returns six rows. The check on row counts passes, yet the report covers just one order.

Here is a small export that produces exactly that result. Each letter represents one order ID. Both sources use the same store and reporting period. Row position has no meaning.

| Source | Order IDs | Rows |
| --- | --- | ---: |
| Items | `A A B C D E` | 6 |
| Shipments | `A A A F G H` | 6 |

There are two items for A and three shipments for A. Joining on order ID creates six possible pairs for A. The exports say nothing about which shipment carried which item. B through E have no shipment match, and F through H have no item match. All seven IDs disappear from the joined table.

We'll catch this before the join by emitting two OpenTelemetry counters. Then we'll check that ten thousand distinct IDs produce just two data points in the one-to-one case.

## Reproduce the misleading result

Start in a checkout of [cartcheck-client](https://github.com/Eeeeye/cartcheck-client). You'll need CPython 3.12 with `venv` and pip. These commands use a POSIX shell and an optional environment. Downloading the dependencies needs internet access. The exercises use synthetic data and an in-memory reader.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r guides/requirements.txt
python -m guides.join_metrics
```

The first experiment joins `ABCDEF` to `ABCDEF`. The second uses the split order above. The program prints measurements collected from the SDK.

```text
control
  orders.join.groups one_to_one 6
  orders.join.pairs all 6
split
  orders.join.groups left_only 4
  orders.join.groups many_to_many 1
  orders.join.groups right_only 3
  orders.join.pairs all 6
```

The last number in both experiments is six. The break becomes obvious one line above it. In the split export, three keys occur only on the right. Look two lines higher and there are four more on the left.

## Count at the right level

Take a single key. Let `a` be its frequency in the item export and `b` its frequency in the shipment export. Each left row matches each right row with that key, giving `a × b` pairs. An unmatched key contributes zero pairs, which is why counting only pairs loses information.

| Key | Item rows | Shipment rows | Pairs | Group measurement |
| --- | ---: | ---: | ---: | --- |
| A | 2 | 3 | 6 | one `many_to_many` |
| B, C, D, E | 1 each | 0 | 0 | four `left_only` |
| F, G, H | 0 | 1 each | 0 | three `right_only` |

The sum of group counts is eight, the size of the union. Seven groups are unmatched. The remaining group accounts for **every row** of the inner join.

The [runnable example](join_metrics.py) builds two frequency maps with `collections.Counter`. The loop below walks the union of their keys. Reading a missing key from a Counter yields zero.

```python
by_shape = Counter()
rows = 0
for key in left.keys() | right.keys():
    a, b = left[key], right[key]
    by_shape[relationship(a, b)] += 1
    rows += a * b
```

Keep IDs as strings. The example treats `07` and `7` as distinct and rejects blank IDs and outer whitespace. Agree on those rules with the source owner before using them on live exports. Once a spreadsheet has converted `07` to `7`, the counter cannot recover the original text.

This method uses space proportional to the number of distinct keys. Such a map can still be too large for a worker. For data already in a database, group each table by the agreed key first and combine the counts there. The important saving is avoiding the expanded result. A single key with 50,000 rows on one side and 100,000 on the other would generate five billion pairs. Here it takes one multiplication.

## Give the operator six possible labels

We need to distinguish missing keys, repeated keys on either side, and repeats on both sides. A small vocabulary makes the dashboard stable as new orders arrive.

```python
def relationship(left, right):
    if not left:
        return "right_only"
    if not right:
        return "left_only"
    a = "one" if left == 1 else "many"
    b = "one" if right == 1 else "many"
    return f"{a}_to_{b}"
```

The group counter records one observation per distinct ID per run, aggregated by relationship. The pair counter records the predicted number of output rows with no attributes.

```python
for shape, total in by_shape.items():
    groups.add(total, {"join.shape": shape})
pairs.add(rows)
```

`all` in the printed output is a display fallback for the unlabelled counter. The SDK never receives an order ID as a label. With one resource and one instrumentation scope, this code can emit up to six group series and one pair series. Extra resource attributes, dimensions or processes can multiply that count in a deployed system.

The two examples use separate meter providers so each reading starts at zero. A worker that stays alive should reuse its instruments. If it processes the split example twice, cumulative counters show twelve pairs and two many-to-many groups. That measures work performed across runs. For a count of unique orders over a day, deduplicate the business records upstream.

## Verify the measurement and choose a response

```sh
python -m unittest guides.checks.JoinChecks
```

The [tests](checks.py) independently enumerate every pair of small lists of length zero through three over the alphabet `A, B`. That's 225 combinations. Each predicted pair count must match a direct nested loop. A separate test collects 10,000 one-to-one matches and checks the SDK's serialized output for a marker embedded in every synthetic ID. It also counts the actual data points.

For a one-to-one reconciliation, stop before posting totals if the current batch contains a many-to-many group. For an item-to-shipment comparison, that group can be legitimate. Ask for a shipment-line allocation key if you need to trace individual items. If your question is simply which orders shipped, compare the distinct IDs. Those two questions need different reports.

For the underlying collection behavior see the [Python SDK metric reader](https://opentelemetry-python.readthedocs.io/en/latest/sdk/metrics.html) and [OpenTelemetry metric cardinality limits](https://opentelemetry.io/docs/specs/otel/metrics/sdk/#cardinality-limits).
