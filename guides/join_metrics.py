"""Count the shape of a proposed inner join, without exporting any order IDs."""
from collections import Counter

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader


def relationship(left, right):
    if not left:
        return "right_only"
    if not right:
        return "left_only"
    a = "one" if left == 1 else "many"
    b = "one" if right == 1 else "many"
    return f"{a}_to_{b}"


def counts(ids):
    result = Counter()
    for key in ids:
        if not isinstance(key, str) or not key or key != key.strip():
            raise ValueError("Expected a nonempty text ID with no outer whitespace")
        result[key] += 1
    return result


def emit(left_ids, right_ids, groups, pairs):
    left, right = counts(left_ids), counts(right_ids)
    by_shape = Counter()
    rows = 0
    for key in left.keys() | right.keys():
        a, b = left[key], right[key]
        by_shape[relationship(a, b)] += 1
        rows += a * b

    for shape, total in by_shape.items():
        groups.add(total, {"join.shape": shape})
    pairs.add(rows)


def instruments(meter):
    return (
        meter.create_counter("orders.join.groups", unit="{group}"),
        meter.create_counter("orders.join.pairs", unit="{pair}"),
    )


def snapshot(reader):
    data = reader.get_metrics_data()
    if data is None:
        return {}
    return {
        (metric.name, point.attributes.get("join.shape", "all")): point.value
        for resource in data.resource_metrics
        for scope in resource.scope_metrics
        for metric in scope.metrics
        for point in metric.data.data_points
    }


def run(left, right):
    # Each independent experiment starts with new counters.
    reader = InMemoryMetricReader()
    provider = MeterProvider(metric_readers=[reader])
    try:
        counters = instruments(provider.get_meter("cartcheck.join_demo"))
        emit(left, right, *counters)
        return snapshot(reader)
    finally:
        provider.shutdown()


def main():
    for label, left, right in (
        ("control", "ABCDEF", "ABCDEF"),
        ("split", "AABCDE", "AAAFGH"),
    ):
        print(label)
        for (name, shape), value in sorted(run(list(left), list(right)).items()):
            print(f"  {name} {shape} {value}")


if __name__ == "__main__":
    main()
