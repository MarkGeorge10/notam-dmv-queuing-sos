"""PD-3 figures (H1-H5 + architecture). Same visual style as plot_results.py.
Colour slots in validated categorical order; neutral grey for baselines; every multi-series chart has a legend."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import numpy as np, pandas as pd
from common import p
import plot_results  # noqa: F401  (applies rcParams)
plt.rcParams["axes.axisbelow"] = True

S = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
GREY, INK, MUTED = "#9a9993", "#0b0b0b", "#52514e"
T = lambda *a: p("outputs", "tables", *a)
F = lambda n: p("outputs", "figures", n)

def save(fig, name):
    fig.tight_layout(); fig.savefig(F(name), dpi=160); plt.close(fig)

def architecture():
    fig, ax = plt.subplots(figsize=(12, 6.2)); ax.set_axis_off(); ax.set_xlim(0, 12); ax.set_ylim(0, 6.6)
    def box(x, y, w, h, title, body, c):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc="#fcfcfb", ec=c, lw=2))
        ax.text(x + 0.15, y + h - 0.25, title, fontsize=10.5, weight="bold", va="top", color=INK)
        ax.text(x + 0.15, y + h - 0.62, body, fontsize=8.6, va="top", color=MUTED, linespacing=1.35)
    def arrow(x0, y0, x1, y1, txt="", dy=0.12):
        ax.annotate("", (x1, y1), (x0, y0), arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.4))
        if txt: ax.text((x0 + x1) / 2, (y0 + y1) / 2 + dy, txt, fontsize=8, color=MUTED, ha="center")
    box(0.2, 4.6, 3.4, 1.8, "Data (public)", "BTS on-time (schedules, tails)\nT-100 seats & passengers\nTSA checkpoint counts (hourly)\nWMATA, DC taxi, A4A, DOT VTTS", GREY)
    box(4.3, 4.6, 3.4, 1.8, "Step 1  Queue benchmark", "Winston Ch. 20: M/M/1, M(t)/M(t)/1\nObserved backlog B(t), μ, ρ\nLittle's law check", S[0])
    box(8.4, 4.6, 3.4, 1.8, "Step 2  Aircraft-rotation replay", "Departures linked to inbound legs\nby tail number (MTT 20-45 min)\nJan 11 replay vs observed", S[1])
    box(4.3, 2.2, 3.4, 1.9, "Step 3  Tail-chain scenario sim", "679 tails, 3,065 legs, base day Jan 18\nCaps: DCA 42, IAD 27, BWI 28/h; PCT 92/h\nS1, S2, national pause; H5 levers", S[2])
    box(8.4, 2.2, 3.4, 1.9, "Step 4  Passenger & cost layer", "Rebooking / switching model (T-100)\nTSA, Metro, taxi signals (observed)\nCost incidence by party (A4A, VTTS)", S[3])
    box(0.2, 2.2, 3.4, 1.9, "Measures (PD-2)", "Delay, cancellations, TR, R\nSpatial spread, inbound share\nSwitching, landside, cost & who pays", GREY)
    box(2.2, 0.15, 7.6, 1.45, "Hypotheses tested", "H1 shared vs local failure (Step 3)   H2 rotations carry the delay (Steps 1-2)\n"
        "H3 airport switching (Steps 3-4, TSA)   H4 who pays (Step 4)   H5 slack & metering vs capacity (Step 3)", S[4])
    arrow(3.6, 5.5, 4.3, 5.5, "fit μ"); arrow(7.7, 5.5, 8.4, 5.5, "gap")
    arrow(10.1, 4.6, 7.0, 4.1); ax.text(10.2, 4.3, "calibrated MTT", fontsize=8, color=MUTED); arrow(7.7, 3.15, 8.4, 3.15, "flight times")
    arrow(4.3, 3.15, 3.6, 3.15); arrow(6.0, 2.2, 6.0, 1.6); arrow(10.1, 2.2, 8.6, 1.6)
    ax.set_title("PD-3 model: staged hybrid of queuing, network replay and scenario simulation", loc="left", fontsize=12, weight="bold")
    save(fig, "fig7_model_architecture.png")

def h2():
    d = pd.read_csv(T("delay_cause_shares.csv")); aps = ["DCA", "IAD", "BWI"]
    per = [("comparison_days", "Comparison days", GREY), ("event_sched_before_12", "Jan 11, before noon", S[0]), ("event_sched_12_on", "Jan 11, noon on", S[1])]
    fig, ax = plt.subplots(figsize=(8, 4)); x = np.arange(3); w = 0.26
    for k, (code, lab, c) in enumerate(per):
        v = [100 * d[(d.Origin == a) & (d.period == code)].LateAircraftDelay_share.iloc[0] for a in aps]
        b = ax.bar(x + (k - 1) * w, v, w - 0.02, color=c, label=lab)
        ax.bar_label(b, fmt="%.0f%%", fontsize=8, color=MUTED, padding=2)
    ax.set_xticks(x, aps); ax.set_ylabel("Late-aircraft share of delay minutes (%)"); ax.set_ylim(0, 100); ax.legend(frameon=False, loc="upper left")
    ax.set_title("H2: after noon, late inbound aircraft carried most of the delay", loc="left", weight="bold")
    save(fig, "fig8_h2_late_aircraft_share.png")

def h1():
    d = pd.read_csv(T("scenario_h1_h5.csv")); d = d[d.test == "H1"]
    durs = sorted(d.duration_min.unique())
    ser = [("S1 shared failure", "DCA+IAD+BWI", "S1: all three airports"), ("S2 local event", "DCA", "S2: DCA only"),
           ("S2 local event", "BWI", "S2: BWI only"), ("S2 local event", "IAD", "S2: IAD only")]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.3)); x = np.arange(len(durs)); w = 0.2
    for k, (sc, st, lab) in enumerate(ser):
        q = d[(d.scenario == sc) & (d.stopped == st)].set_index("duration_min").reindex(durs)
        axes[0].bar(x + (k - 1.5) * w, q.excess_DMV_dep_delay_min / 1000, w - 0.02, color=S[k], label=lab)
        axes[1].bar(x + (k - 1.5) * w, q.other_airports_mean_excess_over_15min, w - 0.02, color=S[k], label=lab)
    s2sum = d[d.scenario == "S2 local event"].groupby("duration_min").excess_DMV_dep_delay_min.sum().reindex(durs) / 1000
    axes[0].plot(x - 1.5 * w, s2sum, "_", color=INK, ms=22, mew=2, label="Sum of the three S2 runs")
    axes[0].set_ylabel("Excess DMV departure delay (thousand min)"); axes[1].set_ylabel("Other airports with mean excess > 15 min")
    for a in axes: a.set_xticks(x, [f"{t} min stop" for t in durs])
    axes[0].legend(frameon=False, fontsize=8.5); axes[0].set_title("Delay inside the region", loc="left", weight="bold")
    axes[1].set_title("Spread to the rest of the network", loc="left", weight="bold")
    fig.suptitle("H1: a shared stop is worse than any single-airport stop, and equals the sum of the three", x=0.01, ha="left", weight="bold")
    save(fig, "fig9_h1_shared_vs_local.png")

def h5():
    d = pd.read_csv(T("scenario_h1_h5.csv")); d = d[d.test == "H5"]
    order = ["S1 baseline policy", "S1 + schedule slack +15 min", "S1 + restart metering (most remaining legs first)",
             "S1 + slack +15 and metering", "S1 + DCA capacity +25% (single airport)", "S1 + PCT capacity +25%"]
    lab = ["Baseline policy", "Slack +15 min", "Restart metering", "Slack + metering", "DCA capacity +25%", "PCT capacity +25%"]
    col = [GREY, S[2], S[2], S[2], S[1], S[1]]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4), sharey=True)
    for ax, dur in zip(axes, [105, 180]):
        q = d[d.duration_min == dur].set_index("scenario").reindex(order)
        b = ax.barh(range(6), q.TR_h_after_restart, color=col); ax.bar_label(b, fmt="%.2f h", fontsize=8, color=MUTED, padding=3)
        ax.set_yticks(range(6), lab); ax.invert_yaxis(); ax.set_xlabel("Regional recovery time TR (h after restart)")
        ax.set_title(f"{dur}-min stop at all three airports", loc="left", weight="bold"); ax.set_xlim(0, 11)
    from matplotlib.patches import Patch
    axes[1].legend(handles=[Patch(color=GREY, label="Baseline"), Patch(color=S[2], label="Network levers (slack, metering)"),
                            Patch(color=S[1], label="Capacity levers")], frameon=False, fontsize=8.5, loc="lower right", bbox_to_anchor=(1.0, -0.42), ncol=3)
    fig.suptitle("H5: for long stops, slack + metering halves recovery; extra capacity barely helps", x=0.01, ha="left", weight="bold")
    save(fig, "fig10_h5_levers.png")

def h3_obs():
    from tsa_throughput import load
    from h3_switching import ordinary_days
    d = load(); tot = d.groupby(["airport", "date"]).pax.sum()
    w = (100 * d[(d.hour >= 7) & (d.hour < 10)].groupby(["airport", "date"]).pax.sum() / tot).unstack(0)
    days = ordinary_days(w.index); ev = pd.Timestamp("2023-01-11")
    fig, ax = plt.subplots(figsize=(8, 3.8))
    for i, a in enumerate(["DCA", "IAD", "BWI"]):
        o = w.loc[[x for x in days if x != ev], a]
        ax.scatter(o, np.full(len(o), i) + np.random.default_rng(1).uniform(-0.12, 0.12, len(o)), s=40, color=GREY, label="Ordinary weekday" if i == 0 else None, zorder=3)
        ax.scatter([w.loc[ev, a]], [i], s=110, color=S[1], edgecolor="#fcfcfb", lw=2, label="Jan 11 (ground stop)" if i == 0 else None, zorder=4)
    ax.set_yticks(range(3), ["DCA", "IAD", "BWI"]); ax.invert_yaxis(); ax.set_xlabel("Share of the day's passengers screened 07:00-10:00 (%)")
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0.0, 0.78)); ax.set_title("H3: DCA and BWI passengers waited - lowest morning share of 17 weekdays", loc="left", weight="bold")
    save(fig, "fig11_h3_tsa_morning_share.png")

def h3_model():
    d = pd.read_csv(T("h3_switching_model.csv"))
    d = d[(d.transfer_time_factor == 1.0) & (d.cancellations != "none")]
    scen = ["S1 shared (DCA+IAD+BWI)", "S1 national pause", "S2 local at DCA", "S2 local at IAD", "S2 local at BWI"]
    lab = ["S1 shared", "S1 national", "S2 DCA", "S2 IAD", "S2 BWI"]
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.9), sharey=True)
    for ax, dur in zip(axes, [105, 180, 480]):
        x = np.arange(5)
        for k, (rb, c) in enumerate([("same carrier", S[0]), ("any carrier", S[2])]):
            v = d[(d.duration_min == dur) & (d.rebooking == rb)].set_index("scenario").reindex(scen).cancelled_share_switch_helps_pct
            ax.bar(x + (k - 0.5) * 0.38, v, 0.36, color=c, label=f"Rebook with {rb}")
        ax.set_xticks(x, lab, fontsize=8.5); ax.set_title(f"{dur}-min stop", loc="left", weight="bold"); ax.set_ylim(0, 75)
    axes[0].set_ylabel("Cancelled passengers for whom\nswitching airports saves time (%)"); axes[0].legend(frameon=False, fontsize=8.5)
    fig.suptitle("H3 model: switching helps a minority, about equally in S1 and S2, until outages get long", x=0.01, ha="left", weight="bold")
    save(fig, "fig12_h3_switching_model.png")

def h4():
    d = pd.read_csv(T("h4_cost_incidence.csv")); d = d[~d.party.str.startswith("Transfer")]
    air = d[d.party == "Airlines"][["low_usd", "central_usd", "high_usd"]].sum()
    rows = [("Airlines: gate hold (net)", air, S[0])] + [
        (f"Passengers: {n}", d[d.item == it][["low_usd", "central_usd", "high_usd"]].iloc[0], c) for n, it, c in
        [("delay on operated flights", "Delay on operated flights (time)", S[1]),
         ("cancelled-trip waiting", "Cancelled passengers' wait for rebooking (time)", S[2]),
         ("meals & lodging (assumed)", "Meals and lodging paid out of pocket", S[3])]]
    fig, ax = plt.subplots(figsize=(12, 3.8)); cases = ["low_usd", "central_usd", "high_usd"]; left = np.zeros(3)
    for lab, v, c in rows:
        vals = np.array([v[k] for k in cases]) / 1e6
        ax.barh(range(3), vals, left=left, color=c, label=lab, edgecolor="#fcfcfb", lw=2); left += vals
    for i, t in enumerate(left): ax.text(t + 0.2, i, f"${t:.1f} M", va="center", fontsize=9, color=INK)
    ax.text(10.5, 0.05, "FAA (originating organization): $0 in every case", fontsize=9, color=MUTED, va="center")
    ax.set_yticks(range(3), ["Low", "Central", "High"]); ax.invert_yaxis(); ax.set_xlabel("Social cost of Jan 11 at DCA/IAD/BWI (US$ million)")
    ax.set_xlim(0, 19); ax.legend(frameon=False, fontsize=8.5, loc="center left", bbox_to_anchor=(1.01, 0.5))
    ax.set_title("H4: passengers bear 84-92% of the cost, airlines the rest, the FAA nothing", loc="left", weight="bold")
    save(fig, "fig13_h4_cost_incidence.png")

if __name__ == "__main__":
    architecture(); h2(); h1(); h5(); h3_obs(); h3_model(); h4()
