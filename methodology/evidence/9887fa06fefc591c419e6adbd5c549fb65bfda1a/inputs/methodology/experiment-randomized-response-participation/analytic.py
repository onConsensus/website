"""Expected randomized-response estimate under group-dependent participation (#133).

Written from the model's definitions, without the simulator's code. Members of
group g respond independently with probability p_g. Given m1 and m2 respondents,
the debiased estimate (Y/m - f)/(1 - 2f) is unbiased for the respondents' true
rate (m1 pi1 + m2 pi2)/(m1 + m2), whatever the flip probability f. So

    E[estimate | m >= 1] = sum P(m1) P(m2) (m1 pi1 + m2 pi2)/(m1 + m2) / P(m >= 1)
                         = pi2 + (pi1 - pi2) R,   R = E[m1/m | m >= 1],

with m1 ~ Binomial(N1, p1) and m2 ~ Binomial(N2, p2) independent.

Two evaluations, both deterministic (protocol v1, oracle):
- exact: fractions.Fraction over every (m1, m2), used for the small stratum;
- decimal: the registered fallback for the large strata. Probabilities are the
  exact integer weights C(N, m) a^m (b - a)^(N - m) / b^N for p = a/b, rounded
  once to DECIMAL_PRECISION significant digits, inside a window of at least
  +/-12 standard deviations, accumulated per total m = m1 + m2 in decimal
  arithmetic at that fixed precision. The probability mass outside the window
  is computed exactly as a Fraction.
"""

from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from math import isqrt

WINDOW_SDS = 12
DECIMAL_PRECISION = 50


def window(size, p):
    """Integer window [lo, hi] covering mean +/- 12 sd, with sd rounded up to an integer."""
    mean = size * p
    variance = mean * (1 - p)
    sd = isqrt(-(-variance.numerator // variance.denominator)) + 1
    lo = max(0, mean.numerator // mean.denominator - WINDOW_SDS * sd)
    hi = min(size, -(-mean.numerator // mean.denominator) + WINDOW_SDS * sd)
    return lo, hi


def weights(size, p, lo, hi):
    """Integer weights C(N, m) a^m (b - a)^(N - m) for m in [lo, hi], and their total over all m, b^N."""
    a, b = p.numerator, p.denominator
    rest = b - a
    binomial = 1
    for m in range(lo):
        binomial = binomial * (size - m) // (m + 1)
    out = []
    for m in range(lo, hi + 1):
        out.append(binomial * a ** m * rest ** (size - m))
        binomial = binomial * (size - m) // (m + 1)
    return out, b ** size


def _check(response):
    values = tuple(Fraction(value) for value in response)
    for p in values:
        if not 0 < p <= 1:
            raise ValueError("response probabilities must lie in (0, 1]")
    return values


def respondent_share(sizes, response, exact=False):
    """R = E[m1/m | m >= 1] and the exact probability mass the evaluation leaves out.

    exact=True sums every (m1, m2) in Fractions (tail 0). Otherwise the windowed decimal evaluation.
    """
    n1, n2 = sizes
    p1, p2 = _check(response)
    if exact:
        (lo1, hi1), (lo2, hi2) = (0, n1), (0, n2)
    else:
        (lo1, hi1), (lo2, hi2) = window(n1, p1), window(n2, p2)
    w1, total1 = weights(n1, p1, lo1, hi1)
    w2, total2 = weights(n2, p2, lo2, hi2)
    tail = 1 - Fraction(sum(w1), total1) * Fraction(sum(w2), total2)
    if exact:
        mass, share = 0, Fraction(0)
        for i, a in enumerate(w1):
            for j, b in enumerate(w2):
                m = i + j
                if m:
                    mass += a * b
                    share += Fraction(i * a * b, m)
        return share / mass, tail
    with localcontext() as ctx:
        ctx.prec = DECIMAL_PRECISION
        ctx.rounding = ROUND_HALF_EVEN
        q1 = [Decimal(value) / Decimal(total1) for value in w1]
        q2 = [Decimal(value) / Decimal(total2) for value in w2]
        size = hi1 + hi2 + 1
        count = [Decimal(0)] * size
        first = [Decimal(0)] * size
        for i, a in enumerate(q1):
            m1 = lo1 + i
            for j, b in enumerate(q2):
                m = m1 + lo2 + j
                product = a * b
                count[m] += product
                first[m] += m1 * product
        mass = sum(count[1:], Decimal(0))
        share = sum((first[m] / m for m in range(1, size) if count[m]), Decimal(0))
        return share / mass, tail


def expectation(sizes, positives, response, exact=False):
    """E[estimate | m >= 1] = pi2 + (pi1 - pi2) R, in the arithmetic of respondent_share()."""
    (n1, n2), (t1, t2) = sizes, positives
    share, tail = respondent_share(sizes, response, exact)
    pi1, pi2 = Fraction(t1, n1), Fraction(t2, n2)
    if exact:
        return pi2 + (pi1 - pi2) * share, tail
    with localcontext() as ctx:
        ctx.prec = DECIMAL_PRECISION
        ctx.rounding = ROUND_HALF_EVEN
        to_decimal = lambda x: Decimal(x.numerator) / Decimal(x.denominator)
        return to_decimal(pi2) + to_decimal(pi1 - pi2) * share, tail


def cohort_rate(sizes, positives):
    return Fraction(sum(positives), sum(sizes))


def bias(sizes, positives, response, exact=False):
    value, tail = expectation(sizes, positives, response, exact)
    rate = cohort_rate(sizes, positives)
    if exact:
        return value - rate, tail
    with localcontext() as ctx:
        ctx.prec = DECIMAL_PRECISION
        ctx.rounding = ROUND_HALF_EVEN
        return value - Decimal(rate.numerator) / Decimal(rate.denominator), tail
