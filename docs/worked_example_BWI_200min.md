# Worked Example: a 200-minute Departure Stop at BWI Only

This example follows a single-airport experiment from the rules to the cost, step by step. Every number comes from the simulator engine (`simulator/engine.js`, 393/393 parity with `src/scenario_sim.py`). To reproduce it:

```bash
cd docs
node calc_bwi200.js 200
```

**Scenario.** Normal-day schedule (Wednesday, January 18, 2023). BWI stops departures from **S = 07:15 to E = 10:35 ET** (200 min). DCA, IAD and the rest of the U.S. operate normally. MTT = 30 min, no slack, no metering, baseline capacities.

> **Interpretation.** This is a counterfactual: it did not happen. The quantities are simulated and the unit costs are published values. Section 9 explains how far to trust the result.

---

## 1. Modelling components

| Component | Symbol | Value for BWI |
|---|---|---|
| Departure capacity | μ_BWI | 28 per hour → cap = ⌊28 × 15/60⌋ = **7 per 15-min slot** |
| Shared TRACON capacity | C_PCT | 92 per hour → **23 per slot** (shared with DCA and IAD) |
| Slot length | Δ | 15 min |
| Minimum turn time | MTT | 30 min |
| Stop window | [S, E) | [07:15, 10:35) |

The rules R1–R10 are in `docs/SIMULATOR_GUIDE.md` (Section 3) and in full in `docs/PD3_scenario_mathematics_S1_S2.md` (Section 2).

---

## Step 1. Prepare the data (R1–R3)

| Item | Value |
|---|---|
| Legs (all airports) | 3,065 |
| Aircraft | 679 |
| Legs linked to an earlier leg of the same aircraft | 2,303 |
| **BWI departures that day** | **239** |

For every leg, σ (scheduled turn), τ = min(30, σ) and own delay are computed.

## Step 2. No-stop run

All 3,065 legs are simulated with no stop. This stores Delayᵢ(no-stop), the baseline subtracted in R10.

## Step 3. Stop run

### 3a. Held flights (R5)

Every BWI departure that becomes ready between 07:15 and 10:35 is held:

- **B₀ = 43 flights**
- Total wait = **5,841 min**, an average of 5,841 / 43 ≈ **136 min** per held flight
- Quick check before simulating: about 12.9 departures per hour in the morning × 200/60 h ≈ **43**

### 3b. Queue drain (R6)

B_k = B_{k−1} + A_k − S_k, with S_k = min(B_{k−1} + A_k, 7)

| Slot (ET) | Waiting before | New ready (A) | Departed (S) | **Waiting after** | Departed, no-stop run | PCT total |
|---|---|---|---|---|---|---|
| 10:30* | 43 | 3 | 7 | 43 + 3 − 7 = **39** | 6 | 16 |
| 10:45 | 39 | 12 | 7 | **44** | 7 | 11 |
| 11:00 | 44 | 5 | 7 | **42** | 7 | 13 |
| 11:15 | 42 | 1 | 7 | **36** | 4 | 11 |
| 11:30 | 36 | 1 | 7 | **30** | 1 | 16 |
| 11:45 | 30 | 4 | 7 | **27** | 4 | 16 |
| 12:00 | 27 | 4 | 7 | **24** | 4 | 12 |
| 12:15 | 24 | 1 | 7 | **18** | 1 | 12 |
| 12:30 | 18 | 1 | 7 | **12** | 1 | 18 |
| 12:45 | 12 | 4 | 7 | **9** | 4 | 21 |
| 13:00 | 9 | 5 | 7 | **7** | 6 | 20 |
| 13:15 | 7 | 0 | 7 | **0** | 0 | 10 |

\* Flights are released at 10:35, so the first departure is Dep = max(10:35, 10:30) = 10:35.

Notes:
- The queue **grows** at 10:45, because 12 new flights become ready in that one slot. This is BWI's schedule peak.
- The last held flight leaves at 12:00 (FCFS), and the queue is empty by 13:30.

### 3c. TRACON check

The highest combined DMV count in any slot is **21 ≤ 23**. The shared TRACON is not binding; BWI's own capacity is.

## Step 4. Fluid (queueing) cross-check

λ̄ = (3 + 12 + 5 + 1 + 1 + 4 + 4 + 1 + 1 + 4 + 5 + 0) / 12 = 41/12 = **3.42 per slot**

T_clear = B₀ / (cap − λ̄) = 43 / (7 − 3.42) = **12.0 slots = 3.0 h** → 10:35 + 3:00 = **13:35**

The simulated queue clears at **13:30**, so the queueing approximation is off by 5 minutes.

## Step 5. One aircraft traced (rotation)

Tail **N7819A** (Southwest, WN):

| # | Leg | Sched | σ | Arr_prev + 30 | **Ready** | Dep | Delay | Cause |
|---|---|---|---|---|---|---|---|---|
| 0 | BNA→BWI | 05:15 | — | — | 05:15 | 05:15 | 0 | before the stop; arrives 06:55 |
| 1 | **BWI→MKE** | 08:55 | 110 | 07:25 | **08:55** | **11:15** | **140** | queue: held, then waited behind earlier flights |
| 2 | MKE→DEN | 11:35 | 35 | 13:17 + 30 | **13:47** | 13:47 | **132** | inbound |
| 3 | DEN→ICT | 15:10 | 50 | 16:21 + 30 | **16:51** | 16:51 | **101** | inbound |
| 4 | ICT→STL | 17:20 | 55 | 18:44 + 30 | **19:14** | 19:14 | **114** | inbound |
| 5 | STL→HOU | 19:40 | 65 | 20:25 + 30 | **20:55** | 20:55 | **75** | inbound |
| 6 | HOU→AUS | 22:45 | 50 | 23:02 + 30 | **23:32** | 23:32 | **47** | inbound |

Check with the propagation rule Delayᵢ = Delay_prev + air_prev − (σᵢ − 30):

| Step | Calculation | Result |
|---|---|---|
| 1 → 2 | 140 + (−3) − (35 − 30) | **132** ✓ |
| 2 → 3 | 132 + (−11) − (50 − 30) | **101** ✓ |
| 3 → 4 | 101 + 38 − (55 − 30) | **114** ✓ |
| 4 → 5 | 114 + (−4) − (65 − 30) | **75** ✓ |
| 5 → 6 | 75 + (−8) − (50 − 30) | **47** ✓ |

The aircraft never returns to BWI. Its delay travels through MKE, DEN, ICT, STL, HOU and AUS. At step 3 → 4 the delay grows, because DEN→ICT took 38 minutes longer than scheduled.

## Step 6. Totals (R10)

| Item | Minutes |
|---|---|
| Queue part, DMV departures | **8,210** |
| Inbound part, DMV departures | **1,037** |
| **Excess DMV delay** | 8,210 + 1,037 = **9,247** |
| of which at BWI | 9,052 |
| of which at DCA and IAD (aircraft returning from BWI) | 195 |
| **Excess delay outside the DMV** | **9,739** |
| Inbound share after restart | **41.5%** |

At BWI, more delay is exported outside the DMV (9,739 min) than stays inside it (9,247 min). The inbound share is only 41.5%, against 64.6% in the DCA-only case. BWI's mostly point-to-point rotations carry delay away and do not bring it back, while DCA's out-and-back rotations return it to DCA.

## Step 7. Metrics

### TR

| t (ET) | m(t) | m₀(t) | m − m₀ | ≤ 15? |
|---|---|---|---|---|
| 11:30 | 107.9 | 6.7 | 101.2 (peak) | no |
| 12:30 | 48.9 | 11.4 | 37.5 | no |
| 13:15 | 21.7 | 1.9 | 19.7 | no |
| **13:30** | 15.1 | 2.1 | **13.0** | yes, and stays yes to the horizon |

**TR = 13:30 − 10:35 = 2.92 h**

### R

| t (ET) | P(t) | 1 − P(t) |
|---|---|---|
| 07:15 | 0.977 | 0.023 |
| 08:15 | 0.714 | 0.286 |
| 09:15 | 0.687 | 0.313 |
| 10:15 | 0.791 | 0.209 |
| 10:45 to 13:30 | 1.000 | 0 |

26 grid points from 07:15 to 13:30, with Σ(1 − P) = 3.071. **R = 3.071 × 0.25 = 0.77 h**

P(t) stays near 0.7 during the stop, not 0, because P is regional and DCA and IAD keep flying. After 10:45, BWI releases 7 per slot, more than its schedule, so P(t) = 1.

### Spread

**9** non-DMV airports exceed a mean excess of 15 min:

| Airport | Excess (min) | Departures | Mean (min) |
|---|---|---|---|
| SLC | 313 | 11 | 28.5 |
| ICT | 223 | 3 | 74.3 |
| MHT | 206 | 9 | 22.9 |
| SRQ | 203 | 11 | 18.5 |
| MKE | 183 | 9 | 20.3 |
| MYR | 125 | 8 | 15.6 |

ICT and MKE lie on N7819A's path.

## Step 8. Cost

### 8a. No cancellations (pure simulation, DMV scope)

| Item | Quantity | Low | **Central** | High |
|---|---|---|---|---|
| Airlines: aircraft held at the gate | 9,247 aircraft-min × $13.97 / $30.31 / $46.65 | $0.13 M | **$0.28 M** | $0.43 M |
| Passengers: lost time | 17,346 passenger-hours × $50.0 / $66.4 / $82.2 | $0.87 M | **$1.15 M** | $1.43 M |
| FAA | — | $0 | **$0** | $0 |
| **Total** | | $1.00 M | **$1.43 M** | $1.86 M |

Shares (central): **passengers 80.4%, airlines 19.6%, FAA 0%.**

On average, 17,346 × 60 / 9,247 ≈ **113 passengers per aircraft-minute** of delay. Each aircraft-minute therefore costs passengers about 113/60 × $66.4 ≈ **$125**, against **$30** for the airline.

### 8b. With cancellations at the Jan 11 rate (assumption; BWI 8.6%)

N_cx = round(0.086 × 239) = **21 cancelled flights**, displacing **2,451 passengers**.

| Item | Central |
|---|---|
| Airlines (gate) | $0.18 M |
| Passengers: time on operated flights | $0.73 M |
| Passengers: rebooking wait (8.6–10.7 h) | $1.57 M |
| Passengers: meals and lodging | $0.10 M |
| **Total** | **$2.58 M** ($1.74–3.49 M) |
| Shares: passengers / airlines / FAA | 93% / 7% / 0% |
| Refund exposure (transfer, not in total) | $0–0.68 M |

### 8c. Adding the delay exported outside the DMV

About 9,739 aircraft-min outside the DMV add roughly 9,739 × $30.31 ≈ **$0.30 M** for airlines and 9,739 × 90 (median load) / 60 × $66.4 ≈ **$0.97 M** for passengers. That brings the no-cancellation total to about **$2.7 M**, close to half of it outside the DMV.

## Step 9. Interpretation, compared with a 180-minute BWI stop

| | BWI 180 min | **BWI 200 min** | Change |
|---|---|---|---|
| Stop length | 180 | 200 | +11% |
| Held flights | 35 | 43 | +23% |
| Excess DMV delay | 7,696 | 9,247 | +20% |
| TR | 2.75 h | 2.92 h | +6% |
| Central cost | $1.20 M | $1.43 M | +19% |

1. **Non-linear response.** An 11% longer stop produced about 20% more delay and cost, because the extra 20 minutes overlap BWI's 10:45 schedule peak.
2. **Locally, queueing explains BWI.** The fluid model predicted 13:35 and the simulation cleared at 13:30. TR ends at about the same time as the queue, so rotations did not extend recovery inside the DMV.
3. **Nationally, rotations matter.** Aircraft exported 9,739 delay-minutes to 9 other airports. Local recovery is fast, but the national cost is large. This is emergent System-of-Systems behaviour.
4. **Cost.** About $1.4 M ($1.0–1.9 M) without cancellations and about $2.6 M with them. Passengers bear 80–93% and the FAA bears none.
5. **Caution.** These are counterfactual estimates. On the validation run, the model reproduces who pays but understates the cost level by about a third (`docs/SIMULATOR_GUIDE.md`, Section 6.4).
