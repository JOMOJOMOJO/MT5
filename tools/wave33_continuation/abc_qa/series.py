"""Six fixed artificial paths. No history or platform dependencies."""
from typing import NamedTuple

BASE = 300
HEAD = (120, 140, 160, 140, 120, 100, 115, 130, 140, 110, 85, 60, 80, 100, 120, 152)
BODY = (170, 200, 176, 152, 130, 145, 136, 149, 155)
TAIL = (150, 165, 180, 195, 210, 200, 190, 180, 205, 230, 260, 240, 220, 170)
PATHS = {
    "B_only": HEAD + BODY + (135, 112, 90, 110, 132) + TAIL,
    "no_B": HEAD + BODY + (147, 141, 132, 138, 144) + TAIL,
    "A_only": HEAD + (165, 175, 165, 155, 145, 170, 195, 220, 195, 172,
                      152, 161, 155, 166, 138),
}
HIGH = (2, 8, 17, 24, 34, 40)
LOW = (5, 11, 20, 27, 37)


class Bar(NamedTuple):
    tf: int
    t: int
    at: int
    o: float
    h: float
    l: float
    c: float

    def edge(self, d):
        return self.h if d == 1 else self.l


class Seed(NamedTuple):
    d: int
    origin_time: int
    origin: float
    bar: int
    seen: int


def minutes(name, d):
    prev = 110
    highs, lows = HIGH, LOW
    if name == "A_only":
        highs, lows = (2, 8, 17, 23, 27), (5, 11, 20, 26, 28)
    for i, end in enumerate(PATHS[name]):
        for m in range(5):
            t = BASE + 300*i + 60*m
            # Fixed decimal tenths. Mirror about 200 for the opposite direction.
            a, b = [round(200 + d*(prev-200+(end-prev)*j/5), 1) for j in (m, m+1)]
            top, bottom = max(a, b), min(a, b)
            if m == 4:
                top += int(i in (highs if d == 1 else lows))
                bottom -= int(i in (lows if d == 1 else highs))
            yield Bar(60, t, t+60, a, top, bottom, b)
        prev = end
