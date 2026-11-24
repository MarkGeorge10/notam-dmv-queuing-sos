# Flight Queues During the January 11, 2023 NOTAM Outage at DCA, IAD and BWI

**Methods and results: an M/M/1 analysis of BTS on-time data (Winston, Ch. 20)**

SYST 633/733 System of Systems project, PD-2 support material. Responsibility: "Look at BTS data with queuing theory."

---

## 1. Question and scope

How did the January 11, 2023 NOTAM outage affect departure queues, delays, cancellations and recovery at DCA, IAD and BWI? How far does a Chapter 20 M/M/1 model explain what happened?

This report covers the departure side of the three airports only. Road, transit and lodging effects are prepared as data schemas and assumption-based scenarios (Section 9). No observations exist for them yet.

Every number below is labelled with its data class:

- **[observed]** comes straight from BTS.
- **[derived]** is computed from BTS.
- **[model]** comes from a Chapter 20 formula.
- **[simulated]** comes from a Monte Carlo run.
- **[assumption]** is an input we chose.

## 2. Textbook basis

The textbook is Winston, *Operations Research: Applications and Algorithms*, Chapter 20 (Queuing Theory). Page numbers refer to the supplied PDF.

| Use in this project | Chapter 20 source |
|---|---|
| Arrival and service processes, Kendall notation, FCFS | Sec. 20.1 (p. 1052); Sec. 20.2 (p. 1053) |
| M/M/1/GD/∞/∞ steady state | Sec. 20.4 (pp. 1071–1076), Eqs. (20)–(32) |
| No steady state when ρ ≥ 1 | Sec. 20.4, text following Eq. (25) |
| Little's law, L = λW and Lq = λWq | Theorem 3, Eqs. (28)–(30) |
| Formula check against the book | Examples 3–4 and Table 5 (reproduced exactly in `tests/`) |
| Testing whether times are exponential (chi-square, df = k − r − 1) | Sec. 20.12 (pp. 1115–1116) |
| G/G/m (Allen–Cunneen) approximation | Sec. 20.14 (p. 1124) |
| Non-stationary λ(t), μ(t): transient difference equations | Sec. 20.16 (pp. 1131–1132) |
| Natural extensions | M/M/s, Sec. 20.6 (p. 1087); open queuing networks, Sec. 20.10 (p. 1104) |

The formulas used are:

- ρ = λ/μ
- p₀ = 1 − ρ (Eq. 24)
- L = ρ/(1−ρ) (Eq. 26)
- Lq = ρ²/(1−ρ) (Eq. 27)
- W = 1/(μ−λ) (Eq. 31)
- Wq = λ/(μ(μ−λ)) (Eq. 32)

λ and μ are in flights per hour. Times are reported in minutes.

## 3. Data

**Source.** BTS Reporting Carrier On-Time Performance, January 2023: the official PREZIP archive, 538,837 records nationwide. The file's SHA-256 hash is in `acquisition_log.csv`. All 26 fields we needed are present.

**Records kept.** All flights with DCA, IAD or BWI as origin or destination (45,508 records), of which 22,753 are DMV departures. A slim nationwide file is kept for later aircraft-rotation work.

**Cleaning.**

- **Departure times.**
  - Gate departure = scheduled time + `DepDelay`.
  - Wheels-off = gate departure + `TaxiOut`.
  - These handle the 2400 clock value and flights past midnight exactly.
  - Every rebuilt time matched the reported `DepTime` and `WheelsOff` clocks: 0 mismatches out of 22,753.
- **Record checks.** 0 duplicates. 24 departures have a missing tail number. 40 depart after midnight. Each is flagged rather than dropped.
- **Time zone.** All three airports are on Eastern time, so departure-side times share one zone.
- **Arrival times are not converted.** Arrival clocks are in the origin airport's local time, which differs from flight to flight. Inbound flights are kept for counts only.

**Coverage limit [observed].** BTS lists only reporting carriers. IAD shows about 114 departures a day, well below the airport's total traffic: many United Express partners do not report. IAD results describe the reporting-carrier stream, not the whole airport.

**Comparison days.** These were chosen by a fixed rule, not hand-picked:

- Monday through Thursday;
- not a holiday (Jan 2 and Jan 16 excluded);
- outside January 10–13;
- cancellation rate of 2% or less and mean delay of 10 minutes or less at every DMV airport.

The days selected were **January 9, 17, 18, 24 and 26**. The full screen is in `comparison_day_screen.csv`. Weather was not checked against outside records. The 2% and 10-minute thresholds act as a proxy for unusual weather.

**Event timeline [observed, announcement times only].** From the FAA statement:

- At 7:15 a.m. EST the FAA ordered a pause of domestic departures "until 9 a.m. Eastern."
- At 8:50 a.m. the FAA said "The ground stop has been lifted."

These are announcement times, not airport-specific restriction start and end times. The suspension window is therefore a parameter (base case 07:15–09:00) with a sensitivity grid.

## 4. Observed queues

The backlog is defined as

**B(t) = number of operated flights with scheduled time ≤ t < gate departure**

Each flight contributes only its own interval, so an early departure cannot offset another flight's lateness. Cancelled flights are excluded and reported separately. This **understates unmet demand**, because BTS does not record when cancellation decisions were made. B(t) is a **schedule backlog**, not an observed physical runway queue.

**Accounting check.** Little's law (Eq. 28) holds exactly on every airport-day: the time-average B(t) equals λ × the mean positive delay, with a relative gap of 0.000 (`littles_law_check.csv`). That confirms the backlog accounting.

**Table 1. Event day compared with the comparison-day mean [observed / derived]**

| | DCA | IAD | BWI |
|---|---|---|---|
| Scheduled departures | 418 (416) | 114 (116) | 244 (244) |
| Cancelled | **84 (3.4)** | 9 (0.4) | 22 (1.0) |
| Cancellation % | **20.1 (0.8)** | 7.9 (0.3) | 9.0 (0.4) |
| Mean positive delay, min | 114 (34) | 85 (44) | 134 (21) |
| 95th-percentile positive delay, min | 261 (121) | 233 (201) | 265 (77) |
| % of flights delayed ≥ 15 min | 71 (9) | 61 (8) | 83 (11) |
| Mean taxi-out, min | 21.2 (21.2) | 17.1 (18.6) | 13.3 (13.6) |
| Peak backlog, flights | **68 at 09:00** (7.4) | **31 at 08:51** (4.8) | **50 at 09:10** (8.6) |
| Backlog area, flight-hours | **500** (39) | 117 (15) | 441 (26) |
| Recovery, hours after 09:00 | **14.1** | **11.1** | **15.1** |

Values in parentheses are the comparison-day means.

**Recovery rule.** An airport counts as recovered at the first time after the peak and after 09:00 from which B(t) stays at or below the comparison-day mean + max(2 SD, 2 flights) for 60 minutes.

**Three findings follow.**

1. **The disruption hit the gate, not the runway.** Taxi-out time on January 11 was no longer than normal. The extra delay came while aircraft were held at the gate, which is consistent with a ground stop.
2. **Departures stopped before the FAA's first announcement.** At DCA and BWI the backlog started climbing around 06:00 (Figure 1), more than an hour before the 7:15 statement. In practice, departures from the DMV airports were held earlier than the announced pause.
3. **The peak came at restoration, but the long tail lasted 11–15 hours.**

## 5. The M/M/1 model and what it represents

| Queue element | In this project |
|---|---|
| Customer | One scheduled departure (reporting carrier) at one airport |
| Arrival | Its scheduled departure time. This is **scheduled demand**, not an observed random arrival to a physical queue. |
| Queue | Flights past their scheduled time that have not pushed back, i.e. B(t) |
| Service completion | Gate push-back |
| The single server | An **effective aggregate** departure process for the whole airport. It does not mean one runway, one controller or one resource. |

**Demand, λ [derived].** Scheduled departures per hour, cancellations included:

| | DCA | IAD | BWI |
|---|---|---|---|
| Average over 06:00–22:00 | 24.4 | 6.9 | 14.9 |
| Comparison-day peak hour | 38.0 | 24.8 | 26.0 |

IAD's peak is far above its average because United schedules departures in banks.

**Capacity, μ [derived, lower bound].** μ is identified **only from comparison days**. The event day was never used to fit it.

| Estimate | DCA | IAD | BWI |
|---|---|---|---|
| Maximum 60-minute gate departures (base case) | 42 | 27 | 28 |
| 95th percentile of clock-hour departures | 34 | 25 | 25 |

Observed throughput is limited by demand, so both estimates are lower bounds on true capacity. Sensitivity multipliers from ×0.8 to ×1.25 are in `mm1_performance.csv`. The BTS data alone cannot identify true capacity, so this remains an assumption.

**Table 2. Section 20.4 results, base-case μ [model]**

| Airport and window | λ | μ | ρ | L | Lq | W (min) | Wq (min) |
|---|---|---|---|---|---|---|---|
| DCA, baseline average | 24.4 | 42 | 0.58 | 1.39 | 0.81 | 3.4 | 2.0 |
| DCA, baseline peak hour | 38.0 | 42 | 0.90 | 9.50 | 8.60 | 15.0 | 13.6 |
| IAD, baseline average | 6.9 | 27 | 0.26 | 0.34 | 0.09 | 3.0 | 0.8 |
| IAD, baseline peak hour | 24.8 | 27 | 0.92 | 11.3 | 10.4 | 27.3 | 25.1 |
| BWI, baseline average | 14.9 | 28 | 0.53 | 1.14 | 0.61 | 4.6 | 2.4 |
| BWI, baseline peak hour | 26.0 | 28 | 0.93 | 13.0 | 12.1 | 30.0 | 27.9 |

**Notes on Table 2.**

- **Peak hours are unstable under the alternative μ.** With the 95th-percentile μ, the DCA and BWI peak hours have ρ ≥ 1. The code labels them unstable and reports no steady-state values.
- **The model's sensitivity matches the book.** Peak-hour waits are 5 to 30 times the daily-average waits. This is the same steep rise near ρ = 1 that the book shows in Table 5 (Figure 5).
- **Table 2 does not describe the outage itself.** The day-average λ on January 11 was about the same as on normal days; the schedule did not change. The outage was a **service suspension (μ = 0)**. Under the book's rule after Eq. (25), no steady state exists during the suspension. The stationary M/M/1 cannot describe the event; Section 7 handles it as a transient.
- **Compare with care.** W from the formula should not be compared directly with the average `DepDelay`. Departure delay also includes carrier, late-aircraft and other delays that the modelled queue does not contain (Section 8).

## 6. Testing the M/M/1 assumptions (Sec. 20.12)

**Table 3. Assumption diagnostics, comparison days [derived]**

| Test | DCA | IAD | BWI | Exponential/Poisson would give |
|---|---|---|---|---|
| Chi-square, scheduled interarrival times (df = 28, critical value 41.3) | 11,510 | 1,444 | 7,552 | below 41.3 |
| Squared coefficient of variation of interarrival times | 2.14 | 2.59 | 1.59 | 1 |
| Share of zero gaps (flights at the same minute) | 0.40 | 0.25 | 0.40 | about 0 |
| Dispersion of 15-minute counts within a day (10:00–16:00) | 4.0 | 4.5 | 2.1 | 1 |
| Dispersion of the same time slot across days | 0.16 | 0.23 | 0.06 | 1 |
| Lag-1 autocorrelation of 15-minute counts | −0.10 | 0.41 | 0.36 | 0 |
| Push-back gaps while queued, squared CV (service proxy) | 1.6 | 4.2 | 1.3 | 1 |

**What the diagnostics show.**

- **Exponential arrival times are rejected decisively at all three airports.** Schedules are written on round minutes and in banks.
- **Departures cluster within a day.** The within-day dispersion is above 1, so flights bunch together.
- **The same time slot barely varies from day to day.** The across-day dispersion is far below 1, because the timetable repeats. Demand is close to deterministic, not Poisson.

**What cannot be tested.** Real service times are not observed. Push-back gaps measure throughput, not independent service: they are shaped by aircraft availability, crews and gate readiness. They are reported as a proxy only.

**Allen–Cunneen adjustment (Sec. 20.14).** We plugged the measured interarrival variability into the Allen–Cunneen formula. It changes Wq by roughly +4% to +80% relative to plain M/M/1 at the same ρ, depending on the airport and on the assumed service variability (cs² = 0.5 or 1).

**Verdict.** M/M/1 is a **teaching benchmark and a rough local approximation** for one stable hour. It is not a validated operational model of these airports.

## 7. Simulation

Three models are kept strictly separate.

1. **Stationary M/M/1 check.** An exact Lindley recursion: 100 replications, 2,000 hours each after a 200-hour warm-up, at ρ = 0.5, 0.7, 0.8 and 0.9 with μ = 30 per hour.
   - Every simulated L, Lq, W, Wq and p₀ is within 1% of the Section 20.4 formula.
   - The formula value falls inside the 95% confidence interval in 19 of 20 cases (`sim_stationary_validation.csv`).
   - The time-stepped engine used for the disruption runs agrees within 1.5%.
2. **M(t)/M(t)/1, the transient model of Section 20.16.**
   - λ(t) is the event-day schedule in 15-minute steps. μ(t) = μ, set to 0 during the suspension window, and μ × surge for 3 hours after restoration.
   - It was solved two ways: 500 Monte Carlo replications with seed 20230111, and the book's difference equations for Pᵢ(t). The two agree (DCA peak E[N] = 34.2 vs 34.1).
   - **Suspension convention:** a flight in service when μ drops to 0 does not finish until service resumes (preempt-resume). Because service times are exponential, this is the same as restarting.
3. **Sched/M(t)/1**, labelled separately because it is **not M/M/1**. Arrivals are the actual scheduled departure times; service is exponential.

Nothing in the simulation was fitted to the event:

- μ comes from the comparison days.
- λ(t) comes from the January 11 timetable, which is outside demand, not an outcome.
- The suspension window comes from the FAA statement.

One caveat: the "operated" variant uses the knowledge of which flights were later cancelled. The "all-scheduled" variant avoids that.

**Table 4. Observed vs simulated, base case (pause 07:15–09:00, no surge) [simulated vs derived]**

| | Peak | Peak time | Area, flight-hours | Recovery, h after 09:00 | RMSE 05–24 h |
|---|---|---|---|---|---|
| DCA observed | 68 | 09:00 | 500 | 14.1 | — |
| DCA M(t)/M(t)/1, operated / all-scheduled | 34 / 55 | 09:00 | 70 / 163 | 1.8 / 3.7 | 27 / 21 |
| IAD observed | 31 | 08:51 | 117 | 11.1 | — |
| IAD M(t)/M(t)/1, operated / all-scheduled | 25 / 28 | 09:00 | 39 / 44 | 1.1 / 1.1 | 5.3 / 4.9 |
| BWI observed | 50 | 09:10 | 441 | 15.1 | — |
| BWI M(t)/M(t)/1, operated / all-scheduled | 27 / 33 | 09:00 | 58 / 77 | 1.6 / 2.4 | 23 / 21 |

Sched/M(t)/1 gives almost the same numbers (`observed_vs_simulated.csv`). The simulated recovery measure is per replication: the time until the run's queue stays within 2 flights of the simulated no-disruption mean for 60 minutes.

**Sensitivity [simulated].** The grid covered pause start 06:45–07:30, pause end 08:50–09:30, and post-restoration surge ×1.0–1.3, which is 48 scenarios per airport (`sim_scenarios.csv`).

| | DCA | IAD | BWI |
|---|---|---|---|
| Simulated peak, range over the grid | 26–54 | 22–31 | 19–38 |
| Simulated recovery, range over the grid (h) | 0.9–2.7 | 0.7–1.2 | 0.7–2.4 |
| Effect of a 15-minute earlier start on the DCA peak | about +6 flights | | |

**No scenario reaches the observed area or recovery.** The start of the window matters most, and the observed backlog build-up from 06:00 suggests the effective stop at DMV began before the FAA's announcement.

## 8. Why the queue models miss the long tail [derived]

The models get the **timing** right: the peak is at restoration in every model. They come close to the **peak size at IAD**. They underpredict the **area and recovery** by a factor of 3 to 8. The data show why: two M/M/1 assumptions fail after restoration.

1. **The server did not work at capacity while a queue existed** (Figure 4, `post_restoration_throughput.csv`).
   - Between 09:00 and 20:00, DCA had a backlog of 11–59 flights but pushed back only 13–32 flights an hour. That is 31–76% of μ.
   - BWI ran at 7–64% of μ with a backlog of 17–47. Between 11:00 and 12:00 it managed only 2 departures with 41 flights waiting.
   - M/M/1 assumes a busy server always works at rate μ.
2. **Customers were not independent.**
   - For flights scheduled from 12:00 onward on January 11, **74–83% of delay minutes were coded `LateAircraftDelay`**. The comparison-day figure is 23–37% (`delay_cause_shares.csv`).
   - Morning delays before 12:00 were mostly `NASDelay`: 76% at IAD and 39% at DCA, which is consistent with the ground stop.
   - In other words, a flight could not "enter service" until its inbound aircraft (and crew) arrived. That is a **second queue feeding the first**.

This is the System of Systems mechanism the project describes. The outage began in a shared information system (δ level). It stopped service at all three airports at once (β/γ). The disruption then outlived the cause by about 11–15 hours, because aircraft and crew rotations couple each departure to inbound flights from the rest of the national network. Recovery time is an **emergent property of the coupled airline network**, not of any single airport's departure capacity.


## 8b. Aircraft-rotation network: testing the explanation [derived / model]

Section 8 suggested that the long tail came from aircraft rotations. To test this, each DMV departure was linked to its **inbound aircraft**: the latest flight with the same `Tail_Number` scheduled to arrive at that airport before the departure. The match uses the nationwide BTS file.

- **Coverage.** 90–99% of operated departures link to an inbound leg (`network_link_coverage.csv`).
- **The network idea.** This is Winston Sec. 20.10 applied to aircraft: the departures of one node are the arrivals of the next.

**When a flight can leave.** A departure can push back only when both its scheduled time has passed and its aircraft has arrived and been turned:

ready = max(scheduled departure, inbound actual arrival + minimum turn time)

The minimum turn time (MTT) is 30 minutes, with 20 and 45 tested for sensitivity.

**Delay decomposition, event day** (`network_delay_decomposition.csv`). The table shows the share of positive departure delay explained by waiting for the inbound aircraft.

| | Before 12:00 | 12:00 onward | Comparison days, 12:00 onward |
|---|---|---|---|
| DCA | 36% | **58%** | 30% |
| IAD | 8% | **61%** | 35% |
| BWI | 45% | **61%** | 30% |

**Replay.** Each airport-day was replayed with a deterministic first-come-first-served server, using μ from the comparison days and the 07:15–09:00 pause. The results are in `network_replay_event.csv` and Figure 6.

| | Peak | Area, flight-hours | Recovery, h after 09:00 | RMSE vs observed |
|---|---|---|---|---|
| DCA observed | 68 | 500 | 14.1 | — |
| DCA, M0 schedule-only | 35 | 62 | 1.4 | 27.6 |
| DCA, **M1 aircraft-coupled** (MTT 20–45) | 37–42 | 232–292 | **13.2–13.4** | 16.0–17.8 |
| BWI observed | 50 | 441 | 15.1 | — |
| BWI, M0 schedule-only | 25 | 41 | 0.9 | 23.6 |
| BWI, **M1 aircraft-coupled** | 38–39 | 229–281 | **14.7–15.1** | 11.9–13.6 |
| IAD observed | 31 | 117 | 11.1 | — |
| IAD, M0 / M1 | 27 / 27 | 32 / 58–70 | 1.0 / 1.0 | 5.8 / 4.1–4.5 |

**What the replay shows.**

- **The aircraft dependency reproduces the recovery time at DCA and BWI** to within about one hour of observed. The single-queue models miss it by more than 12 hours.
- **It also explains about half of the excess delay area**, and it lowers the error against the observed curve by 35–50%.
- **The model is not tuned to the event.** On the five comparison days, M1's average backlog area is close to observed (DCA 42 vs 39; BWI 22 vs 26 flight-hours).

**What M1 still misses.**

- **The backlog that built up before 07:15.** Departures stopped earlier than the FAA's announcement.
- **About half of the delay area.** That share is plausibly crew connections, gate conflicts and other carrier recovery decisions, which BTS does not record.

**IAD does not improve.** BTS covers only a small part of IAD's traffic (reporting carriers only), and IAD's own tail was shorter.

**Caveats.**

- **M1 is a conditional replay, not a forecast.** It takes observed inbound arrival times as given, so the rest of the national network is an exogenous input.
- **An inbound leg that was cancelled or diverted is treated as no constraint.** This happened for 5–6% of links at DCA and BWI on the event day, probably because the airline swapped in another aircraft.

**Conclusion.** Recovery from the NOTAM outage was governed by the coupled aircraft network, not by any single airport's departure capacity. This is a direct quantitative demonstration of SoS interdependence. It also points to the design variable worth studying in the agent-based model: **aircraft and crew reassignment rules** during recovery.

## 9. Downstream components: status and scenarios

| Component | Status | Data class |
|---|---|---|
| WMATA daily and station-day ridership | Manual CSV export needed. An adapter and schema are ready. | observed (when exported) |
| WMATA rail station-hour data | Request needed (planning_ridership@wmata.com). Unconfirmed. | unavailable |
| Virginia speeds and travel times (INRIX/RITIS) | Account and permission needed | provider-estimated |
| Virginia and Maryland traffic counts | Event-day extract needed. Annual averages (AADT) must not be used instead. | observed |
| Hotels (STR) and short-term rentals (AirDNA) | Academic request needed | observed panel / provider-estimated |
| Passengers per flight (BTS T-100) | Not yet downloaded | monthly average |
| Individual passenger trajectories | No dataset exists | scenario only |

The full list is in `data_availability_manifest.csv`. Input schemas are in `data/templates/`.

**Passenger scenarios [assumption].** Cancelled departures (observed) × assumed passengers per flight (70 / 100 / 140) give an estimate of displaced passengers:

| | DCA | IAD | BWI |
|---|---|---|---|
| Displaced passengers, base case | 8,400 | 900 | 2,200 |
| Range (low–high) | 5,880–11,760 | 630–1,260 | 1,540–3,080 |

These passengers are split across five responses: wait at the airport, return home, stay in a hotel or short-term rental, switch airports, or use rail or road. The shares are set in `config.yaml`. Responses are not transport legs: a hotel stay also creates a road trip. **These are not observed impacts.** They are the input interface for the agent-based (BDI) model.


### 9a. Observed ground-transport signals (added)

**Metro.** WMATA weekday rail entries at Reagan National station were 2,875 on January 11. That is 20% below the comparison-day mean of 3,587 (z = −2.1), while the system as a whole was normal (+2%). Dulles station shows no clear change (−5%). Source: `wmata_event_vs_baseline.csv`.

**Taxi.** DC-licensed taxi trips touching DCA come from DFHV open data, converted to Eastern time (`taxi_event_vs_baseline.csv`).

- **Pickups at DCA fell.** On January 11 there were 542 pickups at DCA heading into DC, 31% below normal (z = −1.9). Between 9:00 and 10:00 there were 5 pickups, against a normal 54 — the hour when arriving flights had stopped.
- **Drop-offs at DCA rose.** Trips from DC to DCA were 117% above normal on January 11 and 174% above normal on January 12, concentrated between 10:00 and 16:00.
- **Interpretation.** Fewer arriving passengers were leaving the airport, while travelers returned for rebooked flights. This is consistent with the flight data but not proven: day-to-day variation in drop-offs is large (SD about 138 trips).


**External check in New York (NYC TLC, January 2023, user-supplied).** The same signal appears at LaGuardia, which like DCA is a domestic, short-haul airport.

- **LaGuardia.** Yellow-taxi pickups at LGA fell 21% on January 11 (z = −2.2). Between 9:00 and 10:00 there were 31 pickups, against a normal 172.
- **JFK.** JFK, which carries more international traffic, barely moved (−6%).

This mirrors the DCA vs. IAD contrast. The NYC data do **not** replicate DCA's rise in drop-offs, so that part stays unconfirmed. Tables: `nyc_airport_taxi_check.csv` and `nyc_airport_taxi_hourly_jan11.csv`.

**Rideshare.** Per DFHV, ride-hailing trip data are not publicly available. Airport-level TNC counts require a records request to MWAA (and to MAA for BWI).

## 10. Limitations

1. **BTS coverage.** BTS covers reporting carriers only. Coverage is weakest at IAD.
2. **What B(t) measures.** B(t) is a schedule backlog, not a runway queue. Cancellations are excluded, and BTS has no cancellation decision times.
3. **Timing of restrictions.** Airport-specific restriction times are unpublished, so the suspension window is a parameter.
4. **Capacity.** μ is a lower bound. True capacity cannot be identified from BTS alone.
5. **Comparison days.** Weather on the comparison days was screened by delay and cancellation thresholds, not by weather records.
6. **Arrival side.** The arrival-side queue was not modelled, because it needs an origin time-zone table.

## 11. Conclusion and next steps

M/M/1 from Chapter 20 is a **useful benchmark**. It:

- frames the outage as a service suspension (μ = 0, no steady state);
- shows why busy airports (ρ near 1) are fragile;
- reproduces the timing of the peak, and approximately its size at IAD.

It **cannot explain the 11–15-hour recovery**. That recovery comes from non-Poisson scheduled demand, throughput well below capacity after restoration, and aircraft-rotation dependence. These are exactly the SoS couplings the project targets.

Next steps:

- **Open queuing network, Sec. 20.10.** Model inbound aircraft as a queue feeding departures, using tail numbers already in the data.
- **M/M/s, Sec. 20.6.** Use it as a per-runway check.
- **T-100 passenger loads.** Replace the passenger assumption with monthly route averages.
- **Agent-based model.** Hand the cancellation and backlog curves to the agent-based model as inputs.

## Reproduce

```
pip install -r requirements.txt
python run_all.py          # about 1 minute; --quick for fewer replications
python -m pytest tests     # 13 tests
```

Main sources: BTS On-Time Performance (Jan 2023); FAA NOTAM statement; Winston, *Operations Research: Applications and Algorithms*, Ch. 20.
