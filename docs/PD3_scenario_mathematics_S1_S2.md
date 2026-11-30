# Scenario Mathematics, Step by Step: S2-DCA, S2-IAD, S2-BWI and S1

**Project:** SYST 733 Group 3. January 11, 2023 NOTAM outage, DMV air transit SoS.
**Purpose:** show every rule and every intermediate number behind the H1 scenario results, so each result can be traced to an equation and a data source.

**Provenance of every number:**
- **Engine:** `engine.js`, which reproduces `src/scenario_sim.py` exactly (393/393 values in the parity test).
- **Calculation script:** `calc.js`.
- **Data:** BTS On-Time Performance, January 2023 (observed). Parameters are derived from the same data on five normal comparison days.
- **Time zone:** all clock times are Eastern Time (ET). The engine itself works in minutes after 00:00 UTC, with ET = UTC − 5 h.

---

## 1. Data used

The simulation replays a **normal Wednesday, January 18, 2023** (baseline schedule). It covers every aircraft that touched DCA, IAD or BWI that day, and every leg those aircraft flew anywhere in the U.S.

| Quantity | Value |
|---|---|
| Aircraft (tail numbers) | 679 |
| Flight legs (all airports) | 3,065 |
| Legs linked to an earlier leg of the same aircraft | 2,303 |
| First legs of the day (no predecessor) | 762 |
| DMV departures (DCA / IAD / BWI) | 765 (412 / 114 / 239) |

Each leg i carries these observed fields:
- tail number
- carrier
- origin and destination
- scheduled departure Schedᵢ
- scheduled block time blockᵢ
- observed block-time variation airᵢ = actual elapsed − scheduled elapsed
- observed departure delay ddᵢ

**Parameters** (derived from BTS on the comparison days Jan 9, 17, 18, 24, 26):

| Symbol | Meaning | Value | How it was obtained |
|---|---|---|---|
| μ_DCA, μ_IAD, μ_BWI | airport departure capacity | 42, 27, 28 per hour | highest number of departures in any rolling 60-min window |
| C_PCT | shared Potomac TRACON departure capacity | 92 per hour | highest *combined* DCA+IAD+BWI departures in any rolling 60-min window |
| Δ | slot length | 15 min | modelling choice |
| MTT | minimum turn time | 30 min | BTS: when a late inbound forced a short turn, p10 = 27 min and p25 = 32 min (220 turns) |
| s | schedule slack | 0 min | scenario lever (not used in S1/S2) |

**Slot capacities per 15 minutes.** The rule is "add a flight only if the count + 1 ≤ capacity·Δ/60", so the usable whole numbers are:

- DCA: 42·15/60 = 10.5 → **10 per slot**
- IAD: 27·15/60 = 6.75 → **6 per slot**
- BWI: 28·15/60 = 7.0 → **7 per slot**
- PCT: 92·15/60 = 23.0 → **23 per slot**

---

## 2. Model rules

**R1. Linking legs into aircraft rotations.** Legs are sorted by tail number, then by scheduled time. Leg i has a predecessor prev(i) = i−1 when all three conditions hold:
- tail(i−1) = tail(i)
- Dest(i−1) = Origin(i)
- the scheduled turn σᵢ = Schedᵢ − (Sched_{i−1} + block_{i−1}) lies in [0, 1440] min

**R2. Required turn time.**

  τᵢ = min(MTT, σᵢ)

If the airline scheduled a turn shorter than MTT, the model does not add delay beyond the schedule.

**R3. Own (non-propagated) delay**, taken from the observed baseline day:
- schedule buffer: ψᵢ = max(0, σᵢ − τᵢ)
- observed propagated part: πᵢ = max(0, dd⁺_{i−1} + air_{i−1} − ψᵢ)
- own delay: **ownᵢ = max(0, dd⁺ᵢ − πᵢ)**, where dd⁺ = max(dd, 0)

ownᵢ is the delay the flight would have had anyway (maintenance, boarding and so on), so it is kept in every run.

**R4. Readiness (core rule).**

  **Readyᵢ = max( Schedᵢ + ownᵢ , Arr_prev(i) + max(τᵢ − s, 0) )**

For a first leg of the day: Readyᵢ = Schedᵢ + ownᵢ.

**R5. Stop rule.** For each stopped airport a there is a window [S, E). A DMV departure at a with Readyᵢ ∈ [S, E) is **held**. At time E, all held flights are released **first-come-first-served** by Readyᵢ.

**R6. Slot rule (airport and shared TRACON).** For a DMV departure that is ready (or released) at time t:
- k = the first 15-min slot with k ≥ ⌊t/15⌋ that satisfies all three conditions:
  - n_a(k) + 1 ≤ cap_a
  - n_PCT(k) + 1 ≤ 23
  - the slot is not inside a stop window at airport a
- **Depᵢ = max(t, 15k)**

A departure from any non-DMV airport has no capacity limit: Depᵢ = Readyᵢ.

**R7. Arrival.**

  **Arrᵢ = Depᵢ + blockᵢ + airᵢ**

**R8. Delay and its parts.**
- **Delayᵢ = Depᵢ − Schedᵢ = ownᵢ + inboundᵢ + queueᵢ**
- inboundᵢ = max(0, Arr_prev + max(τᵢ − s, 0) − (Schedᵢ + ownᵢ)), which is the wait for the aircraft itself
- queueᵢ = Depᵢ − Readyᵢ, which is the wait for a slot or for the stop to end

**R9. Event processing (discrete-event simulation).**
1. Put every first leg into a priority queue keyed by (Readyᵢ, i).
2. Repeatedly take the earliest leg and apply R5 → R6 → R7.
3. Push its successor with its new Ready time (R4).
4. Release the held flights when the clock reaches E.

There is no random number anywhere, so the same inputs always give the same outputs (deterministic).

**R10. Excess delay.** Every scenario is paired with a **no-stop run** on the same schedule and parameters:

  **Excessᵢ = Delayᵢ(stop run) − Delayᵢ(no-stop run)**

Because ownᵢ is identical in both runs, it cancels. So Excessᵢ = Δinboundᵢ + Δqueueᵢ.

---

## 3. Metrics

| Metric | Definition |
|---|---|
| Excess DMV delay | Σ Excessᵢ over the 765 DMV departures |
| Queue part / inbound part | Σ Δqueueᵢ and Σ Δinboundᵢ over DMV departures (they add up to the excess) |
| Excess delay elsewhere | Σ max(0, Excessᵢ) over non-DMV departures |
| Affected airports | non-DMV airports whose mean max(0, Excessᵢ) over all their departures is > 15 min |
| Inbound share | Σ inbound ÷ Σ(inbound + queue), over DMV departures scheduled after the restart E |
| **TR** (recovery time) | Every 15 min, take the mean departure delay of DMV departures in the last 60 min, in the run and in the no-stop run: m(t) and m₀(t). TR = first t ≥ E after which **m(t) − m₀(t) ≤ 15 min for every later t up to 04:00**, reported as hours after E |
| **R** (resilience loss) | P(t) = min(1, departures in the last 60 min ÷ scheduled in the last 60 min). R = Σ (1 − P(t)) · 0.25 h over the 15-min grid points from S to S + TR |

**Common setup for all four scenarios:**
- **Stop:** S = 07:15 ET, E = 10:15 ET (180 min), on the January 18 schedule.
- **Other settings:** MTT = 30, no slack, no metering, baseline capacities.

---

## 4. Scenario S2-DCA: departures stopped at DCA only

**Step 1. No-stop run.** All 3,065 legs are simulated with R1–R9 and no stop. This gives Delayᵢ(no-stop) for every leg.

**Step 2. Flights held by the stop.** 91 DCA departures become ready between 07:15 and 10:15, so all 91 are held (R5). Their total wait from Ready to actual departure is **12,578 min**.

**Step 3. Release and queue drain (R6).** At 10:15 the 91 held flights compete with new flights becoming ready, under DCA's limit of 10 per slot:

| Slot (ET) | New ready | Departed | Cap | Still waiting after slot | Departed in no-stop run |
|---|---|---|---|---|---|
| 10:15 | 2 | 10 | 10 | 83 | 10 |
| 10:30 | 3 | 10 | 10 | 76 | 9 |
| 10:45 | 4 | 10 | 10 | 70 | 4 |
| 11:00 | 5 | 10 | 10 | 65 | 5 |
| 11:15 | 1 | 10 | 10 | 56 | 1 |
| 11:30 | 6 | 10 | 10 | 52 | 8 |
| 11:45 | 6 | 10 | 10 | 48 | 8 |
| 12:00 | 4 | 10 | 10 | 42 | 5 |
| 12:15 | 4 | 10 | 10 | 36 | 4 |
| 12:30 | 3 | 10 | 10 | 29 | 5 |
| 12:45 | 4 | 10 | 10 | 23 | 8 |
| 13:00 | 5 | 10 | 10 | 18 | 7 |
| 13:15 | 2 | 10 | 10 | 10 | 2 |
| 13:30 | 3 | 10 | 10 | 3 | 5 |

*Check:* 91 waiting at 10:15 + 2 new − 10 departed = 83.

*Fluid (queueing) cross-check:*
- new demand ≈ 3.7 flights per slot, service = 10 per slot
- clearing time ≈ 91 ÷ (10 − 3.7) ≈ 14.4 slots ≈ 3.6 h
- so the queue should be gone by about 13:50, which matches the table (3 left after the 13:30 slot)

The **queue alone clears in about 3.5 h**. Recovery takes longer because of Step 4.

**Step 4. One aircraft traced leg by leg (R4, R6, R7).** Tail **N702PS** (PSA Airlines, OH), simulated times:

| Leg | Sched | own | Arr_prev + τ | Ready = max(Sched + own, Arr_prev + τ) | Dep | block + air | Arr | Delay | Excess | Cause |
|---|---|---|---|---|---|---|---|---|---|---|
| DCA→BDL | 07:22 | 0 | 06:47 + 30 = 07:17 | max(07:22, 07:17) = **07:22** | **10:15** (held, first slot) | 83 + 5 | 11:43 | 173 | 173 | queue / stop (direct) |
| BDL→DCA | 09:19 | 0 | 11:43 + 30 = 12:13 | max(09:19, 12:13) = **12:13** | 12:13 (no cap at BDL) | 101 − 14 | 13:40 | 174 | 173 | inbound (secondary) |
| DCA→BDL | 11:44 | 0 | 13:40 + 30 = 14:10 | **14:10** | 14:10 (slot free) | 81 − 1 | 15:30 | 146 | 146 | inbound |
| BDL→DCA | 13:37 | 0 | 15:30 + 30 = 16:00 | **16:00** | 16:00 | 94 + 6 | 17:40 | 143 | 143 | inbound |
| DCA→HSV | 15:59 | 0 | 17:40 + 30 = 18:10 | **18:10** | 18:10 | 134 − 7 | 20:17 | 131 | 131 | inbound |
| HSV→DCA | 18:46 | 0 | 20:17 + 30 = 20:47 | **20:47** | 20:47 | 113 − 5 | 22:35 | 121 | 121 | inbound |
| DCA→RDU | 22:00 | 0 | 22:35 + 30 = 23:05 | **23:05** | 23:05 | 79 − 8 | 00:16 +1 | 65 | 65 | inbound |

**What the trace shows:**
- **One held departure keeps the aircraft late all day.** The flight held at 07:22 is still delaying the same aircraft at 22:00.
- **The delay shrinks only slowly.** It falls only where the schedule leaves more than 30 minutes on the ground (σ − τ = 4, 14, 2, 18, 3, 51 min), or where a flight runs faster than its scheduled block time (air = −14, −1, −7, −5, −8 min).
- **This is why recovery outlasts the queue.** The DCA queue is gone by about 13:45, but this aircraft is still bringing delay back into DCA at 20:47 and 23:05.

**Step 5. Totals (R10).**

| Item | Minutes |
|---|---|
| Queue part, DMV departures | 15,655 (12,578 from the 91 held flights + 3,077 from flights queued behind them after 10:15) |
| Inbound part, DMV departures | 5,490 |
| **Excess DMV delay** | **15,655 + 5,490 = 21,145** |
| Excess delay at other airports | 17,428 |
| Inbound share after restart | 0.646 |

**Step 6. TR.** Rolling 60-min mean DMV departure delay, run vs no-stop run:

| t (ET) | m(t) | m₀(t) | m − m₀ | ≤ 15? |
|---|---|---|---|---|
| 18:15 | 17.5 | 6.0 | 11.6 | yes |
| 18:30 | 16.9 | 5.9 | 10.9 | yes |
| 18:45 | 22.5 | 6.4 | **16.1** | **no** |
| **19:00** | 19.2 | 4.4 | 14.7 | yes, and stays yes to 04:00 |
| 19:15 | 16.4 | 3.0 | 13.3 | yes |

At 18:45 the excess goes back above 15, because late aircraft are still arriving. So the condition holds for good only from **19:00**: **TR = 19:00 − 10:15 = 8.75 h**.

**Step 7. R.**
- grid points from 07:15 to 19:00: 48
- Σ(1 − P) = 6.864
- **R = 6.864 × 0.25 = 1.72 h**

**Step 8. Spread.** **29** other airports have a mean excess above 15 min. The largest are:

| Airport | Excess (min) | Departures | Mean excess (min) |
|---|---|---|---|
| IND | 511 | 31 | 16.5 |
| MCI | 421 | 27 | 15.6 |
| BDL | 421 | 24 | 17.5 |
| PBI | 326 | 15 | 21.7 |
| JAX | 288 | 16 | 18.0 |
| HSV | 282 | 4 | 70.5 |

---

## 5. Scenario S2-IAD: departures stopped at IAD only

**Step 2. Held flights.** 29 IAD departures are held, with a total wait of 3,649 min.

**Step 3. Queue drain** (6 per slot):

| Slot | New ready | Departed | Still waiting |
|---|---|---|---|
| 10:15 | 2 | 6 | 25 |
| 10:30 | 0 | 6 | 19 |
| 10:45 | 0 | 6 | 13 |
| 11:00 | 1 | 6 | 8 |
| 11:15 | 3 | 6 | 5 |
| 11:30 | 1 | 6 | **0** |

*Check:* 29 + 2 − 6 = 25.

*Fluid check:* 29 ÷ (6 − 1.2) ≈ 6 slots = 1.5 h, which matches the queue clearing at 11:30–11:45.

IAD clears fast because its morning demand is small: 114 departures all day.

**Step 4. Aircraft N723YX** (Republic, YX):

| Leg | Sched | own | Arr_prev + τ | Ready | Dep | Arr | Delay | Excess |
|---|---|---|---|---|---|---|---|---|
| IAD→PIT | 08:46 | 0 | 07:25 + 30 = 07:55 | 08:46 (held) | 11:00 | 11:59 | 134 | 120 |
| PIT→IAD | 10:33 | 0 | 11:59 + 30 = 12:29 | 12:29 | 12:29 | 13:28 | 116 | 116 |
| IAD→IND | 12:35 | 0 | 13:28 + 30 = 13:58 | 13:58 | 13:58 | 15:46 | 83 | 83 |
| IND→EWR | 15:06 | 0 | 15:46 + 30 = 16:16 | 16:16 | 16:16 | 18:20 | 70 | 70 |
| EWR→PIT | 18:07 | 0 | 18:20 + 30 = 18:50 | 18:50 | 18:50 | 20:18 | 43 | 43 |

The first leg's excess (120) is less than its delay (134) because this leg was already 14 min late in the no-stop run (R10).

**Step 5. Totals.**
- queue part 3,677 + inbound part 229 = **3,906 min** excess DMV delay
- elsewhere: 2,520 min
- inbound share after restart: 0.769

**Step 6. TR.**

| t | m − m₀ |
|---|---|
| 11:30 | 39.2 |
| 11:45 | 29.3 |
| 12:00 | 16.0 |
| **12:15** | **4.6** (stays ≤ 15) |

**TR = 12:15 − 10:15 = 2.00 h**

**Step 7. R** = 1.936 × 0.25 = **0.48 h** (21 grid points).

**Step 8. Spread:** **3** affected airports (SBA, STT, HNL), each with only 1–3 DMV-linked departures.

---

## 6. Scenario S2-BWI: departures stopped at BWI only

**Step 2. Held flights.** 35 BWI departures are held, with a total wait of 4,622 min.

**Step 3. Queue drain** (7 per slot):

| Slot | New ready | Departed | Still waiting |
|---|---|---|---|
| 10:15 | 5 | 7 | 33 |
| 10:30 | 6 | 7 | 32 |
| 10:45 | 12 | 7 | **37** |
| 11:00 | 5 | 7 | 35 |
| 11:15 | 1 | 7 | 29 |
| 11:30 | 1 | 7 | 23 |
| 11:45 | 4 | 7 | 20 |
| 12:00 | 4 | 7 | 17 |
| 12:15 | 1 | 7 | 11 |
| 12:30 | 1 | 7 | 5 |
| 12:45 | 4 | 7 | 2 |
| 13:00 | 5 | 7 | 0 |

The queue grows at 10:45, when the normal BWI mid-morning bank of 12 new departures arrives on top of the held flights.

**Step 4. Aircraft N7819A** (Southwest, WN): the delay crosses the country without ever returning to the DMV.

| Leg | Sched | own | Arr_prev + τ | Ready | Dep | Arr | Delay | Excess |
|---|---|---|---|---|---|---|---|---|
| BWI→MKE | 08:55 | 0 | 06:55 + 30 = 07:25 | 08:55 (held) | 11:00 | 13:02 | 125 | 125 |
| MKE→DEN | 11:35 | 8 | 13:02 + 30 = 13:32 | max(11:43, 13:32) = 13:32 | 13:32 | 16:06 | 117 | 109 |
| DEN→ICT | 15:10 | 1 | 16:06 + 30 = 16:36 | 16:36 | 16:36 | 18:29 | 86 | 85 |
| ICT→STL | 17:20 | 0 | 18:29 + 30 = 18:59 | 18:59 | 18:59 | 20:10 | 99 | 85 |
| STL→HOU | 19:40 | 0 | 20:10 + 30 = 20:40 | 20:40 | 20:40 | 22:47 | 60 | 60 |
| HOU→AUS | 22:45 | 0 | 22:47 + 30 = 23:17 | 23:17 | 23:17 | 00:00 +1 | 32 | 32 |

On MKE→DEN, own = 8, so Sched + own = 11:43. The inbound (13:32) still binds, and excess = 117 − 8 = 109.

**Step 5. Totals.**
- queue part 6,945 + inbound part 751 = **7,696 min** excess DMV delay
- elsewhere: 7,520 min
- inbound share after restart: 0.388

**Step 6. TR.**

| t | m − m₀ |
|---|---|
| 12:15 | 31.4 |
| 12:30 | 25.6 |
| 12:45 | 20.3 |
| **13:00** | **14.5** (stays ≤ 15) |

**TR = 13:00 − 10:15 = 2.75 h**

**Step 7. R** = 2.668 × 0.25 = **0.67 h** (24 grid points).

**Step 8. Spread:** **8** affected airports. The largest are SLC (23.5 mean excess), ICT (64.3), MHT (19.6), SRQ (15.3), MKE (17.0) and SAV (15.1).

---

## 7. Scenario S1: DCA, IAD and BWI stopped together

**Step 2. Held flights.** 91 + 29 + 35 = **155** held, with a total wait of 12,578 + 3,649 + 4,622 = 20,849 min.

**Step 3. Does the shared TRACON add any waiting?** Departures per 15-min slot after the restart:

| Slot | DCA (cap 10) | IAD (cap 6) | BWI (cap 7) | Total (PCT cap 23) |
|---|---|---|---|---|
| 10:15 | 10 | 6 | 7 | **23** |
| 10:30 | 10 | 6 | 7 | **23** |
| 10:45 | 10 | 6 | 7 | **23** |
| 11:00 | 10 | 6 | 7 | **23** |
| 11:15 | 10 | 6 | 7 | **23** |
| 11:30 | 10 | 6 | 7 | **23** |
| 11:45 | 10 | 1 | 7 | 18 |
| 12:00 | 10 | 0 | 7 | 17 |
| 12:15 | 10 | 1 | 7 | 18 |
| 12:30 | 10 | 6 | 7 | **23** |

**What the table shows:**
- **The PCT is full in these slots, but it never decides anything.** It reaches 23, yet only when each airport is also at its own limit, because 10 + 6 + 7 = 23 = PCT cap. No flight is ever turned away by PCT that its airport would have accepted.
- **Each airport behaves exactly as in its own S2 run.** The per-airport slot tables in S1 are identical, slot by slot, to the S2-DCA, S2-IAD and S2-BWI tables above.
- **Raising PCT capacity by 25% (to 115/h) changes the departure time of 0 of the 3,065 legs.**

**Step 4. Aircraft trace.** The most cascading aircraft is again N702PS, with the identical times shown in §4 (DCA→BDL held to 10:15, then 173 → 146 → 143 → 131 → 121 → 65 min). This is consistent with Step 3: the stops at IAD and BWI do not change DCA's slots.

**Step 5. Totals and the additivity test (H1).**

| Item | S1 | S2-DCA + S2-IAD + S2-BWI |
|---|---|---|
| Queue part | 26,283 | 15,655 + 3,677 + 6,945 = 26,277 |
| Inbound part | 6,470 | 5,490 + 229 + 751 = 6,470 |
| **Excess DMV delay** | **32,753** | **21,145 + 3,906 + 7,696 = 32,747** |

- **Interaction term:** 32,753 − 32,747 = **+6 min**. That is 0.02% of the total.
- **Where the 6 minutes come from:** 6 evening IAD/BWI departures (for example IAD→AUS 17:22: 34 min in S1 vs 38 summed). In these slots the competing flights end up in a slightly different order when two airports' delays meet. It is not a capacity effect.
- Excess elsewhere: 27,468 min.
- Inbound share after restart: 0.559.

**Step 6. TR.**

| t | m(t) | m₀(t) | m − m₀ |
|---|---|---|---|
| 18:45 | 25.5 | 6.4 | 19.1 |
| 19:00 | 21.6 | 4.4 | 17.1 |
| 19:15 | 19.5 | 3.0 | 16.5 |
| **19:30** | 18.2 | 5.8 | **12.4** (stays ≤ 15) |

**TR = 19:30 − 10:15 = 9.25 h.**

S1's TR is longer than S2-DCA's (8.75 h) for a reason that is not additive. TR is a *threshold on the regional average*, so the extra late IAD and BWI aircraft keep the regional mean above 15 min for two more grid points. The delay minutes add up; the time until the average falls below a threshold does not have to.

**Step 7. R** = 10.793 × 0.25 = **2.70 h** (50 grid points). R is not additive for the same reason: P(t) is a regional ratio.

**Step 8. Spread:** **50** affected airports, against 29 + 3 + 8 = 40 in the three S2 runs. Spread is not additive because an airport can fall below 15 min mean excess in every single S2 run and still exceed it when the delays add up. The largest are IND (21.9), RDU (20.5), CHS (38.9), BDL (24.2), LAX (17.3) and MCI (16.9).

---

## 8. Summary

| Scenario | Held | Excess DMV delay | Queue part | Inbound part | Elsewhere | TR | R | Affected airports |
|---|---|---|---|---|---|---|---|---|
| S2-DCA | 91 | 21,145 | 15,655 | 5,490 | 17,428 | 8.75 h | 1.72 h | 29 |
| S2-IAD | 29 | 3,906 | 3,677 | 229 | 2,520 | 2.00 h | 0.48 h | 3 |
| S2-BWI | 35 | 7,696 | 6,945 | 751 | 7,520 | 2.75 h | 0.67 h | 8 |
| **S1** | **155** | **32,753** | 26,283 | 6,470 | 27,468 | **9.25 h** | **2.70 h** | **50** |
| Sum of S2 | 155 | 32,747 | 26,277 | 6,470 | 27,468 | — | — | — |

**H1, in one paragraph.**
- **Additive quantities:** the minutes of delay are additive (S1 = ΣS2 within 6 min), because the airport limits (10 + 6 + 7 per slot) bind before the shared TRACON (23 per slot) can.
- **Threshold and ratio measures are not additive:** TR, R and the number of affected airports are larger for S1 than for any single stop.
- **Verdict:** H1 is supported on magnitude. Its PD-2 mechanism, a shared-airspace bottleneck at restart, is not supported at C_PCT = 92/h. The Phase 0 sweep shows it would appear below about 80/h.

**Sources of error stated with the numbers:**
- no cancellations, no crew limits, no capacity at non-DMV airports, reporting carriers only
- the model's absolute delay totals are therefore lower bounds: about −24% against January 11 with the observed stop window
- comparisons between scenarios are more reliable than absolute totals, because these simplifications are identical in every paired run and largely cancel in the differences

**Reproduce:** `node calc.js` (writes `calc.json`). Or open the simulator: *Scenario comparison* → "Run S1–S4 set", then *Aircraft rotations* → find tail N702PS.
