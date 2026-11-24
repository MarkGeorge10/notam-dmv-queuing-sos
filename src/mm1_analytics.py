"""M/M/1/GD/inf/inf steady-state formulas - Winston, Operations Research: Applications and
Algorithms, Ch. 20, Sec. 20.4 (pp. 1071-1076). Units: lambda and mu in customers/hour.

  rho = lambda / mu                         traffic intensity
  p0  = 1 - rho                             Eq. (24)
  pj  = rho^j (1 - rho)                     Eq. (25)
  L   = rho / (1 - rho) = lambda/(mu-lambda) Eq. (26)
  Lq  = rho^2 / (1 - rho)                   Eq. (27)
  Ls  = rho                                 (Sec. 20.4, "Derivation of Ls")
  W   = 1 / (mu - lambda)                   Eq. (31) via Little, L = lambda W  (28)
  Wq  = lambda / (mu (mu - lambda))         Eq. (32) via Lq = lambda Wq       (29)
If rho >= 1 no steady state exists (text after Eq. 25); no finite values are reported.

Also provided:
  allen_cunneen_g_g_1 - Sec. 20.14 G/G/m approximation specialised to m = 1:
        Wq(G/G/1) ~= Wq(M/M/1) * (ca2 + cs2) / 2   (exact when ca2 = cs2 = 1)
  fluid_clearance_hours - deterministic backlog clearance Q0/(mu_after - lambda_after);
        NOT an M/M/1 result, used only for the post-restoration transient.
"""
from __future__ import annotations

import math


def mm1_metrics(lam: float, mu: float) -> dict:
    if lam is None or mu is None or not math.isfinite(lam) or not math.isfinite(mu):
        raise ValueError("lambda and mu must be finite numbers")
    if lam < 0:
        raise ValueError("lambda must be >= 0")
    if mu <= 0:
        # zero-capacity interval: the server is suspended; no steady state is defined
        return {"lambda": lam, "mu": mu, "rho": math.inf if lam > 0 else math.nan, "stable": False,
                "regime": "zero_capacity", "p0": None, "L": None, "Lq": None, "Ls": None,
                "W_min": None, "Wq_min": None}
    rho = lam / mu
    if rho >= 1:
        return {"lambda": lam, "mu": mu, "rho": rho, "stable": False, "regime": "unstable_rho>=1",
                "p0": None, "L": None, "Lq": None, "Ls": None, "W_min": None, "Wq_min": None,
                "net_growth_per_hr": lam - mu}
    return {"lambda": lam, "mu": mu, "rho": rho, "stable": True, "regime": "steady_state",
            "p0": 1 - rho, "L": rho / (1 - rho), "Lq": rho ** 2 / (1 - rho), "Ls": rho,
            "W_min": 60.0 / (mu - lam), "Wq_min": 60.0 * lam / (mu * (mu - lam))}


def p_n(n: int, rho: float) -> float:
    """Eq. (25): steady-state probability of n customers present."""
    if not 0 <= rho < 1:
        raise ValueError("requires 0 <= rho < 1")
    return rho ** n * (1 - rho)


def allen_cunneen_g_g_1(lam: float, mu: float, ca2: float, cs2: float) -> float | None:
    """Sec. 20.14 approximation of Wq (minutes) for a single server."""
    m = mm1_metrics(lam, mu)
    if not m["stable"]:
        return None
    return m["Wq_min"] * (ca2 + cs2) / 2.0


def fluid_clearance_hours(q0: float, lam_after: float, mu_after: float) -> float:
    if q0 <= 0:
        return 0.0
    if mu_after <= lam_after:
        return math.inf
    return q0 / (mu_after - lam_after)


if __name__ == "__main__":
    # Winston Example 3 (drive-in bank): lambda = 10/h, mu = 15/h
    m = mm1_metrics(10, 15)
    print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()})
    print("expected: p0 = 1/3, Lq = 4/3, L = 2, W = 12 min")
