"""Rational absolute error envelopes over D, independently of sampled quotes."""
from fractions import Fraction as Q


def proof():
    bounds = {}
    p = Q(1, 100)
    eps = Q(1, 10**9)
    n = 819200

    def rn(name, magnitude, inherited, k):
        # |exact operation on rounded arguments| <= magnitude + inherited.
        # For a normal value below 2**k, half spacing <= 2**(k-54).
        # All k here also dominate the subnormal absolute rounding error.
        limit = Q(2)**k
        if not (0 <= magnitude and 0 <= inherited and magnitude + inherited < limit):
            raise ArithmeticError(name)
        local = Q(2)**(k - 54)
        total = inherited + local
        bounds[name] = dict(k=k, exact_max=str(magnitude), propagated=str(inherited),
                            local=str(local), bound=str(total), approx=float(total))
        return total

    a = rn("input_price", 8192, 0, 14)
    t = rn("point_or_tick", p, 0, -6)
    if t >= p:
        raise ArithmeticError("nonpositive divisor bound")

    def quotient_error(e, maximum_ratio):
        return (e + maximum_ratio * t) / (p - t)

    sub = rn("ask_minus_bid", 10, 2*a, 4)
    spread = rn("spread_points", 1000, quotient_error(sub, 1000), 10)
    added = rn("spread_plus_extra", 1010, spread, 10)
    product = rn("point_product", 1010*p, (p+t)*added + 1010*t, 4)
    minimum = rn("min_distance", 20*p, 20*t, 0)
    pad = rn("pad", 1030*p, product + minimum, 4)
    raw = rn("raw_sl", 8192, a + pad, 14)
    v = rn("tick_units", n, quotient_error(raw, n), 20)
    f = rn("epsilon_literal", eps, 0, -29)
    e = rn("directed_argument", n + eps, v + f, 20)
    # The integer result is exact if both inequalities hold. Only then
    # can the multiplication and normalization bounds below be used.
    oriented = e < eps and e + eps < 1
    if oriented:
        price = rn("tick_product", 8192, n*t, 14)
        oriented = price < p/2 and a < p/2
    return {"status": "PASS" if oriented else "BLOCK", "bounds": bounds,
            "direction_margin_ticks": str(eps - e)}
