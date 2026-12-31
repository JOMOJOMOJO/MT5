"""R23-A. Artificial decimal quotes only. Integer constructor arguments in cents."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Case:
    d: int
    bid: str
    ask: str
    wave: str
    extra: str = "10"
    stop: int = 20
    freeze: int = 0
    point: str = "0.01"
    tick: str = "0.01"
    digits: int = 2
    origin: str = "synthetic-exact"


def cents(n):
    return f"{n // 100}.{n % 100:02d}"


def make(d, wave, spread, gap=3):
    bid = wave + d * gap - (spread if d < 0 else 0)
    return Case(d, cents(bid), cents(bid + spread), cents(wave))


def cases():
    for d in (1, -1):
        for w in (1500, 102399, 102400, 102401, 204799, 204800, 204801,
                  409599, 409600, 409601, 817700):
            for spread in (0, 1, 8, 61, 1000):
                yield "saved", make(d, w, spread)
        for w in ((31, 819197) if d == 1 else (819170, 4)):
            yield "saved", make(d, w, 0)
        yield "saved", make(d, 819200 if d == 1 else 1, 0, 0)
        for stop, freeze in ((20, 0), (0, 20), (20, 20), (0, 0)):
            for extra in ("9.99", "10.01", "9.5", "10.5"):
                yield "control", replace(make(d, 409600, 8), stop=stop,
                                         freeze=freeze, extra=extra)
    for changes in (
        {"origin": "unknown"}, {"digits": 3}, {"tick": "0.005"},
        {"point": "0"}, {"ask": "NaN"}, {"wave": "Infinity"},
        {"ask": "2048.110001"}, {"wave": "2047.99999"},
        {"bid": "2048.12"}, {"ask": "1e400"}, {"wave": "0.01"},
        {"ask": "8192.01"}, {"stop": -1}, {"extra": "NaN"},
        {"ask": "2058.04"}, {"d": 0},
    ):
        yield "invalid", replace(make(1, 204800, 8), **changes)
