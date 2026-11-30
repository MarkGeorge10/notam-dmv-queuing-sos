# PD-3 Results Explained

**Project:** NOTAM outage of January 11, 2023 and the DMV air transit SoS (DCA, IAD, BWI, Potomac TRACON)
**Team:** Group 3 — Mark Fahim, Madeline Haas, Yuehai Yue (SYST 733)
**Companion to:** `PD-3_SoS_Modeling_Simulation_Analysis.docx`
**Code and tables:** https://github.com/MarkGeorge10/notam-dmv-queuing-sos

This file explains every result in the PD-3 document: what each number means, where it comes from, how to read each figure, and how much to trust it. It is written so any team member can present or defend the results.

---

## 0. How to read the labels

Every number belongs to one of these classes:

| Label | Meaning | Example |
|---|---|---|
| **observed** | Counted directly in a public dataset | 84 flights cancelled at DCA (BTS) |
| **derived** | Calculated from observed data with a simple rule | Passengers on a flight = T-100 route average |
| **model** | Output of our simulation | Recovery time of 9.25 h in scenario S1 |
| **published** | Taken from an official source | A4A cost of $100.80 per block minute |
| **assumption** | Our choice, tested with a range | 60 minutes to check in again at a new airport |

Key terms:

- **B(t), backlog:** flights that should have left by time t but have not left the gate.
- **μ, capacity:** departures per hour an airport can handle. Taken from normal days: DCA 42, IAD 27, BWI 28.
- **ρ = λ/μ, utilization:** how busy the "server" is. Close to 1 means fragile.
- **TR, recovery time:** hours after the restart until the rolling 60-minute mean departure delay is back within 15 minutes of normal and stays there. This is the PD-2 definition.
- **R, resilience loss:** ∫(1 − P(t)) dt, the hours of lost service. P(t) is the share of scheduled flights actually completed.
- **S1 / S2 / national:**
  - **S1:** all three DMV airports stop.
  - **S2:** one airport stops.
  - **National pause:** the whole U.S. stops, like January 11.
- **MTT:** minimum turn time between an aircraft's arrival and its next departure.

---

## 1. What we built (the model in four steps)

![Model architecture](../outputs/figures/fig7_model_architecture.png)

| Step | What it does | Main data | Main output |
|---|---|---|---|
| 1. Queue benchmark | Treats each airport as one M/M/1 server (Winston Ch. 20) | BTS on-time | Expected queue, waiting time; predicted recovery 1–4 h |
| 2. Aircraft-rotation replay | Links every departure to the inbound flight of the same tail number | BTS tail numbers | Recovery 13–15 h, close to observed |
| 3. Tail-chain scenario simulator | Replays a normal day (Jan 18) and injects stops (S1, S2, national) and design changes (H5) | BTS for 679 tails, 3,065 legs | Delay, TR, R and spread per scenario |
| 4. Passenger and cost layer | Rebooking/switching model; TSA, Metro and taxi signals; cost by party | T-100, TSA FOIA, WMATA, DC taxi, A4A, DOT | H3 and H4 tests |

**Why this order (Solberg chart):**

- The problem is **dynamic**: time matters, because the backlog builds and then drains.
- It is **random at the flight level** but runs on a fixed schedule.
- So we started at the cheapest dynamic method, the analytical queue, and only moved to simulation when the queue failed.

The queue does fail. It predicts 1–4 hours of recovery against 11–15 hours observed, and that failure is what justifies the network simulation.

---

## 2. Validation — can we trust the model?

| Check | Model | Observed | Verdict |
|---|---|---|---|
| Normal day mean departure delay (simulator, no stop) | 6.6 min | 6.1 min | Good |
| Minimum turn time: fastest 10% / 25% of turns forced short by a late inbound (BTS, 220 turns) | MTT = 30 min | 27 / 32 min | Supports MTT = 30 |
| Little's law L = λW on 18 airport-days | gap 0.0% | — | Backlog rebuilt correctly |
| Recovery after restart, DCA (rotation replay, MTT 30) | 13.3 h | 14.1 h | Good |
| Recovery after restart, BWI | 14.8 h | 15.1 h | Good |
| Recovery after restart, IAD | 1.0 h | 11.1 h | Poor: BTS misses many IAD carriers |
| National pause over the observed 06:00–09:00 departure gap, regional TR (rolling-delay rule, hours after 09:00, horizon 04:00) | 15.0 h | 15.5 h | Good |
| Same run, excess DMV delay | 44,764 min | 58,663 min | Under by about 24% |
| National pause 07:15 + 180 min (start used for H1/H5) | 14.75 h; 36,975 min | 15.5 h; 58,663 min | Under by about 37% |
| Official 105-min pause (07:15–09:00) | 3.5 h; 11,490 min | 15.5 h; 58,663 min | Does not reproduce the day |
| TSA parsed January national total | 59.06 M | 60.55 M published | Within 2.5% |

**Bottom line:** the model gets the **timing** right (15.0 h vs 15.5 h) and the **size** too small (−24%).

- **Timing is reliable.** Use the model to compare scenarios and to explain the long recovery.
- **Sizes are lower bounds.** Treat any absolute minutes or dollars from the model as at least that much.
- **Why the size is low.** Cancellations and crew limits are not in the simulator.
- **One rule for both sides.** Model and observed recovery are compared with the same rule: the rolling 60-minute mean departure delay back within 15 minutes of normal and staying there, counted from 09:00 and followed to 04:00 the next day. The backlog-clearance times (14.1 / 11.1 / 15.1 h) use a different rule and are only compared with the rotation replay, which uses that same backlog rule.
- **The stop window comes from the data.** BTS shows DMV departures near zero from about 06:00 to 09:00, so that window is the validation case. The official 105-minute pause gives only 3.5 h.

There are 21 automated tests in `tests/test_core.py`; all pass.

---

## 3. The January 11 event and the queue benchmark (Section 6.1)

### What happened (observed, BTS)

| | DCA | IAD | BWI |
|---|---|---|---|
| Flights scheduled | 418 | 114 | 244 |
| Cancelled (normal) | 84 (3.4) | 9 (0.4) | 22 (1.0) |
| Cancel rate | 20.1% | 7.9% | 9.0% |
| Mean delay of delayed flights (normal) | 114 min (34) | 85 min (44) | 134 min (21) |
| Peak backlog (normal) | 68 at 09:00 (7.4) | 31 at 08:51 (4.8) | 50 at 09:10 (8.6) |
| Back to normal | 23:04 | 20:04 | 00:08 next day |
| Hours after the 09:00 restart | 14.1 | 11.1 | 15.1 |

### What the queue predicts

![Observed vs queue](../outputs/figures/fig2_observed_vs_simulated.png)

**How to read it:**

- The **blue** line is the observed backlog.
- The **orange and green** lines are the time-varying queues, run 100 times; the bands show the 5–95% range.
- The **grey** strip is the FAA pause.

**What it shows:**

- **The peak is about right at IAD:** 25.9 modelled vs 31 observed.
- **The queues empty within 1–3.5 hours,** while the real backlog lasted all day. That gap is the central finding.
- **Why DCA is fragile:** its average ρ is 0.58, but ρ = 0.90 in its peak hour. Near ρ = 1 a short stop creates a big queue (Winston Eq. 25–28).

### Adding the aircraft coupling

![Network replay](../outputs/figures/fig6_network_replay.png)

The **green** line (M1) adds one rule: a flight cannot leave until its inbound aircraft has arrived, plus 30 minutes. With that single SoS link, the model reproduces the all-day recovery at DCA and BWI. The **orange** line (M0, schedule only) does not.

---

## 4. H2 — rotations carry the delay (supported)

![Late aircraft share](../outputs/figures/fig8_h2_late_aircraft_share.png)

**How to read it:** each bar is the share of delay minutes that airlines coded to BTS as "late-arriving aircraft".

| Airport | Comparison days | Jan 11 before noon | Jan 11 noon on |
|---|---|---|---|
| DCA | 37% | 39% | **74%** |
| IAD | 23% | 9% | **78%** |
| BWI | 35% | 51% | **83%** |

**What it means:**

- **In the morning**, delay was the ground stop itself, coded mostly as NAS (the national airspace system).
- **After noon**, almost all delay was aircraft arriving late from earlier legs.
- **The simulator agrees:** in the national pause, 88.5% of post-restart delay comes from inbound aircraft.

**Verdict: supported.** Three independent signals agree: airline delay codes, the rotation replay, and the scenario simulator.

---

## 5. H1 — shared vs local failure (partly supported)

![H1](../outputs/figures/fig9_h1_shared_vs_local.png)

**How to read it:**

- **Left panel:** extra departure delay at the three DMV airports. The black tick on the S1 bar is the sum of the three S2 bars.
- **Right panel:** how many other U.S. airports end up with more than 15 minutes of mean extra delay.

| Stop | S1 (all three) | S2 DCA | S2 IAD | S2 BWI | Sum of S2 |
|---|---|---|---|---|---|
| 60 min | 2,434 | 1,715 | 189 | 530 | 2,434 |
| 105 min | 10,370 | 6,975 | 1,384 | 2,011 | 10,370 |
| 180 min | 32,753 | 21,145 | 3,906 | 7,696 | 32,747 |
| 240 min | 56,700 | 35,792 | 6,799 | 14,106 | 56,697 |

Other measures at 180 minutes:

| Measure | S1 | S2 DCA |
|---|---|---|
| R | 2.70 h | 1.72 h |
| TR | 9.25 h | 8.75 h (IAD 2.0 h, BWI 2.75 h) |
| Other airports affected | 50 | 29 |

**What it means:**

- **The magnitude part holds.** S1 is worse than any single airport on every measure.
- **The mechanism part does not, at the observed PCT throughput.** PD-2 said S1 is worse *because all three restart through the shared PCT*. But S1 equals the sum of the three S2 runs, and raising PCT capacity by 25% changes nothing, so at 92 departures/h the PCT is not a bottleneck.
- **This is conditional.** 92/h is the highest combined rate seen on normal days, close to the sum of the airport rates (97/h). A capacity sweep shows S1 becomes superadditive once PCT can release fewer than about 80/h: +2,823 min at 80/h, +10,392 min at 70/h, +20,380 min at 60/h.
- **Robust to turn time and airport mix.** Additivity holds at MTT 20, 30 and 45, and for a DCA+IAD stop (25,060 vs 25,051 min).
- **What actually makes S1 bigger:** three airports are hit at once, and the delay spreads through aircraft to the rest of the country.

**Verdict: partly supported** (on magnitude, not on mechanism).

---

## 6. H5 — slack and metering vs capacity (supported for long stops)

![H5](../outputs/figures/fig10_h5_levers.png)

**How to read it:** each bar is TR, the hours until the region is back to normal after the restart. Grey is today's policy, green bars are network levers, orange bars are capacity levers.

| Lever (S1) | TR, 105-min stop | TR, 180-min stop | Delay spread to other airports, 180 min |
|---|---|---|---|
| Baseline policy | 3.0 | 9.25 | 27,468 min |
| Slack +15 min on every turn | 3.0 | 6.75 | 18,926 |
| Restart metering (flights with most remaining legs go first) | 3.0 | 9.0 | 26,071 |
| **Slack + metering** | 3.0 | **4.75** | 18,535 |
| DCA capacity +25% | **2.25** | 9.0 | — |
| PCT capacity +25% | 3.0 | 9.25 | 27,468 |

**What it means:**

- **Long stops (3 h or more, like January 11):** slack plus metering halves recovery time, while extra capacity at one airport or at PCT barely helps.
- **Short stops (105 min):** the picture flips. DCA capacity shortens TR the most, although slack still roughly halves the spread to other airports (5,733 to 3,177 min).
- **Why:** long stops create a network problem, where aircraft are out of position; short stops are a local queue problem.
- **Trade-off:** slack is not free. Every turn gets 15 minutes longer, so each aircraft flies fewer legs per day. That cost is for Phase 2.

**Verdict: supported for long stops, not for short ones.**

---

## 7. H3 — do passengers switch airports? (half supported)

H3 has two halves:

- **(a)** in S1/S3 (shared or national) failures, switching does not help and people wait;
- **(b)** in S2 (local) failures, switching is a main response.

January 11 was national, so the observed data test (a), and the model tests (b).

### 7a. Observed (TSA hourly checkpoint counts, all U.S. airports)

**Method.**

- **Control for national swings.** We compare each airport's *share* of national screening, which removes nationwide ups and downs.
- **Placebo check.** We rank January 11 against 17 ordinary weekdays (January 3–27, without MLK Day, and without January 13, when BWI checkpoint B reported zero).

**No switching away from DCA:**

| Measure | Value |
|---|---|
| DCA share of DMV screening, Jan 11 | 34.4% |
| Ordinary-day mean (SD) | 33.8% (2.7 points) |
| Passengers moved away from DCA, point estimate | about 0 (−426) |
| 95% upper bound | about 3,000 |
| Passengers displaced from DCA (cancelled flights) | about 4,300 |

Other signals are small: two diverted DCA arrivals, and 21 extra DC taxi trips to IAD.

**People waited instead:**

![TSA morning share](../outputs/figures/fig11_h3_tsa_morning_share.png)

**How to read it:** each grey dot is one ordinary weekday; the orange dot is January 11. Further left means fewer of the day's passengers came through security between 07:00 and 10:00.

| | Jan 11 | Ordinary range | Rank |
|---|---|---|---|
| DCA | 16.0% | 17.7–24.7% | lowest of 17 |
| BWI | 14.2% | 16.9–22.9% | lowest of 17 |
| IAD | 20.4% | 15.7–21.0% | normal |

- **About 1,000 screenings each at DCA and BWI** moved from the ground-stop window to later in the day.
- **IAD's morning is mostly long-haul flights**, so it did not change.
- **Other observed signs of waiting:** Reagan Metro station entries were −20% (z = −2.1) while the whole system was normal, and DC taxi drop-offs at DCA rose.

**Verdict for (a): supported.**

### 7b. Model: when would switching help?

**Method:**

- **Who is affected:** every DMV flight delayed more than 60 minutes in the simulator.
- **Question asked:** can its passengers drive to another DMV airport (45–70 min), check in again (60 min), and board a flight to the **same destination** with spare seats at least 30 minutes earlier?
- **Seats:** spare seats come from T-100 averages.
- **Cancellations:** the cancellation variant applies the real January 11 excess cancellation rates (DCA 19%, IAD 8%, BWI 9%).

![Switching model](../outputs/figures/fig12_h3_switching_model.png)

**How to read it:** bars show the share of **cancelled** passengers for whom switching saves time. Blue = rebook with the same airline; green = rebook with any airline.

| 180-min stop | All affected passengers, no cancellations (same / any) | Cancelled passengers, Jan 11 rates (same / any) |
|---|---|---|
| S1 shared | 0.6 / 3.2% | 14.7 / 37.6% |
| S1 national | 0.5 / 3.8% | 13.3 / 31.3% |
| S2 DCA | 0.2 / 1.8% | 11.2 / 32.8% |
| S2 IAD | 2.3 / 6.5% | 14.7 / 40.4% |
| S2 BWI | 0.0 / 1.0% | 26.2 / 48.0% |

**What it means:**

- **Delayed passengers should just wait.** Switching costs about 1¾–2 hours, which is as long as the typical delay; median delay in S2-DCA is 2.1 h. Only 2% of delayed DCA flights even had an earlier alternative, with unlimited seats. **Time, not seats, is the limit.**
- **Cancelled passengers sometimes gain.** Staying means waiting 7–10 hours, so switching helps a minority.
- **That share is about the same in S1 and S2.** S1 helps 3,354 people; the three S2 cases together help 3,385. A 3-hour stop ends long before the day does, so the other airports recover the same day.
- **S2 only clearly beats S1 for 8-hour outages:** 53–67% vs 42–43% of cancelled passengers (any airline).

**Verdict for (b): not supported.** Switching is a minority response in every scenario. What matters is cancellations and outage length, not whether the failure is local.

---

## 8. H4 — who bears the cost? (first half supported)

### How the estimate was improved

1. **Delay split by phase (observed, BTS).** Excess gate hold was 58,666 min. Taxi-out was normal (−216 min), and flights were 1,604 min *faster* in the air. Engines were off at the gate, so we do **not** charge fuel or maintenance for gate minutes:
   - **Low:** aircraft ownership + other = $13.97/min.
   - **High:** adds crew = $46.65/min.
   - **Full block cost** ($100.80/min, A4A 2023) applies only to taxi and air minutes.
2. **Official value of passenger time.** USDOT 2023 guidance: personal $45.30 and business $79.30 per hour (2021 $), weighted 59.6% / 40.4% and brought to 2023 $ with CPI-U. This gives **$66.4/h** central, with a range of $50.0–$82.2/h.
3. **Cancelled passengers' waiting time.** 7,164 displaced passengers × 7.1–9.4 h each, taken from the rebooking model (national 180-min case).
4. **Refunds are a transfer** from airline to passenger, not a loss to society, so they are shown separately.

![Cost incidence](../outputs/figures/fig13_h4_cost_incidence.png)

| Item | Low | Central | High |
|---|---|---|---|
| Airlines: gate hold, net of block time saved | $0.64 M | $1.59 M | $2.55 M |
| Passengers: delay on operated flights (91,384 passenger-hours) | $4.57 M | $6.07 M | $7.51 M |
| Passengers: waiting after cancellation | $2.54 M | $3.92 M | $5.52 M |
| Passengers: meals and lodging [assumption] | $0.15 M | $0.28 M | $0.46 M |
| FAA | $0 | $0 | $0 |
| **Total social cost** | **$7.9 M** | **$11.9 M** | **$16.0 M** |
| Refund transfer (upper bound) | $0 | $1.0 M | $2.0 M |

**Shares:** passengers 84–92%, airlines 8–16%, FAA 0%.

**Why the FAA pays nothing:**

- **It is a rule, not an estimate.** DOT's airline commitments on meals, hotels and rebooking apply only when the airline caused the disruption.
- **No mechanism exists** for the FAA to compensate airlines or passengers.

**Why the airline share is a lower bound:** reserve crews, crew reassignment and lost revenue on cancelled flights are not in public data.

### Did ground transport and hotels gain? (observed)

| | Jan 11 | Jan 12 |
|---|---|---|
| DC taxi net trips at DCA (drop-offs − pickups vs normal) | +11 (+259 / −248) | +169 (+386 / −217) |
| DC taxi drop-offs at IAD | +21 | +33 |
| Metro entries, Reagan National station | −712 | −225 |

- **Taxis broke even on the day:** extra trips to DCA were cancelled out by fewer pickups.
- **Metro lost riders** at Reagan.
- **Hotels could not be tested:** there are no public hotel data, and lodging stays an assumption of about 570 room-nights.

**Verdict:**

- **First half (who pays): supported**, now with sources.
- **Second half (landside gains): not supported** for taxis and Metro, and untested for hotels.

---

## 9. Total cost — how it changed from PD-2

| | PD-2 preliminary | PD-3 |
|---|---|---|
| Airlines | $3.7–5.9 M (full cost per block minute minus fuel, on all delay) | $0.6–2.6 M (gate hold has no fuel or maintenance) |
| Passengers' time | $3.7–4.9 M at $47/h, operated flights only | $7.1–13.0 M at $50–82/h, including cancelled passengers |
| Total | $7.4–10.9 M | **$7.9–16.0 M** |

The airline cost went **down**, because the delay happened at the gate with engines off. The passenger cost went **up**, because of the updated value of time and because cancelled passengers' waiting is now counted.

---

## 10. Emergent behavior (Section 7 of the document)

1. **The 11–15 hour recovery tail.** No single airport produces it; each airport alone recovers in 1–4 h. It appears only when aircraft link the flights across the national network. This is the main emergent behavior.
2. **Spread beyond the region.** A DMV stop sends delay to 50 airports (S1, 180 min) and 116 (national pause).
3. **Collective waiting.** Thousands of passengers each chose to delay security, which shows up as the lowest morning screening share of the month.
4. **Cost displacement.** The failure began at the FAA, but the cost landed on passengers. This comes from the liability rules that connect the constituents.
5. **Expected but absent: PCT coupling.** At the observed PCT throughput the airports add up linearly at the regional level; the coupling appears only below about 80 departures/h. This points the design effort at slack and metering instead of airspace capacity.

---

## 11. Independence (Section 5 of the document)

How each constituent keeps its independence in the model:

| Constituent | How independence is kept |
|---|---|
| Airports | Own μ, own queue; a stop at one does not touch the others |
| Airlines | Own tail chains; delay moves only along each aircraft's own rotation |
| FAA | The only regional controller; enters as the stop window (an input) |
| Passengers | Each decides individually (wait or switch); TSA counts show what they did |
| Coupling points | The PCT cap (regional) and the shared aircraft (national) |

**Test result:** S1 = S2(DCA) + S2(IAD) + S2(BWI), and PCT is not binding at 92 departures/h. So the three airports act as independent constituents at the observed PCT throughput. The dependence that matters is through the national aircraft network.

---

## 12. Revise & Refine (Section 8 of the document)

| Hypothesis | Revised wording |
|---|---|
| H1 | S1 is worse because three airports are hit at once; at the observed PCT throughput delay is additive and the amplifier is the national aircraft network (PCT would bind below about 80 departures/h) |
| H2 | No change |
| H3 | Switching matters only for cancelled passengers and long outages; waiting dominates for delays up to about 3 h |
| H4 | Costs fall on passengers first and airlines second, and none on the originating organization; landside operators see a redistribution of trips, not a gain |
| H5 | True for stops of 3 h or more; for short stops, single-airport capacity is better |

Next model steps:

- **Close the remaining 24% magnitude gap:** add airline cancellation decisions and crew limits (Part 117). Using the observed 06:00–09:00 window already reduced it from 37%.
- **Validate on a second event** without re-tuning, for example the January 2025 DCA closure.
- **Improve IAD coverage** by adding inbound links from carriers that do not report to BTS on-time data.
- **Phase 2 ABM:** TSA hourly counts are now a calibration target for passenger timing.
- **Obtain hotel and rideshare data** (STR, AirDNA, TNC trips) for Objective 4.

---

## 13. Files

| Result | Table (`outputs/tables/`) | Figure (`outputs/figures/`) | Script (`src/`) |
|---|---|---|---|
| Event vs baseline | `event_vs_baseline.csv`, `recovery_observed.csv` | fig1, fig2 | `reconstruct_backlog.py`, `simulate_queue.py` |
| M/M/1 measures | `mm1_performance.csv`, `littles_law_check.csv` | fig5 | `mm1_analytics.py`, `estimate_rates.py` |
| Rotation replay | `network_replay_event.csv` | fig6 | `aircraft_network.py` |
| H2 | `delay_cause_shares.csv`, `network_delay_decomposition.csv` | fig8 | `aircraft_network.py` |
| H1, H5 | `scenario_h1_h5.csv`, `scenario_setup.csv` | fig9, fig10 | `scenario_sim.py` |
| H3 observed | `h3_screening_timing.csv`, `h3_switching_bound.csv`, `h3_placebo_days.csv`, `tsa_validation.csv` | fig11 | `tsa_throughput.py`, `h3_switching.py` |
| H3 model | `h3_switching_model.csv` | fig12 | `h3_switching_model.py` |
| H4 | `h4_cost_incidence.csv`, `h4_cost_shares.csv`, `h4_delay_phases.csv`, `h4_ground_transport_change.csv` | fig13 | `h4_incidence.py` |
| Architecture | — | fig7 | `pd3_figures.py` |

To reproduce everything, run `python run_all.py` (about 2.5 minutes) and then `python src/pd3_figures.py`.
