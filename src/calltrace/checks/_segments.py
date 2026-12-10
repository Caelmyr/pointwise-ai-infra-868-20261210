"""Repeatable partition operations and nearest-rank timing."""
from itertools import islice
from math import ceil
from random import Random
from time import perf_counter_ns
from tracemalloc import get_traced_memory, start, stop

from .contracts import Measurement


def blocks(items, size):
    iterator = iter(items)
    while value := tuple(islice(iterator, size)):
        yield value


def variant(items, rng, maximum, reorder):
    if reorder:
        items = list(items)
        rng.shuffle(items)
    return blocks(items, rng.randint(1, maximum))


def percentile_ms(timings, fraction):
    if not timings:
        return 0.0
    timings = sorted(timings)
    return round(timings[ceil(len(timings) * fraction) - 1] / 1_000_000, 6)


def measure(engine, segments):
    intervals = []
    items = 0

    def timed():
        nonlocal items
        for segment in segments:
            started = perf_counter_ns()
            items += len(segment)
            yield segment
            intervals.append(perf_counter_ns() - started)

    start()
    began = perf_counter_ns()
    try:
        value = engine(timed())
        _, peak = get_traced_memory()
    finally:
        stop()
    elapsed = perf_counter_ns() - began
    measure = Measurement(items, len(intervals), round(items * 1_000_000_000 / max(elapsed, 1), 2),
                          percentile_ms(intervals, 0.95), peak)
    return value, measure
