"""Static report figures (PNG). Colour slots follow a validated categorical order:
observed = slot 1 (blue), M(t)/M(t)/1 = slot 2 (orange), Sched/M(t)/1 = slot 3 (aqua);
baselines are neutral grey. Every multi-series panel has a legend."""
from __future__ import annotations

import argparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import clock_to_minutes, load_config, p

BLUE, ORANGE, AQUA, GREY, INK, MUTED = "#2a78d6", "#eb6834", "#1baf7a", "#9a9993", "#0b0b0b", "#52514e"
plt.rcParams.update({"figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb", "axes.edgecolor": "#c9c8c2",
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#ebeae6", "grid.linewidth": 0.8, "font.size": 10, "lines.linewidth": 2})


def hours(t, day):
    return (pd.to_datetime(t) - pd.Timestamp(day)).dt.total_seconds() / 3600


def shade(ax, cfg):
    d = cfg["disruption"]
    ax.axvspan(clock_to_minutes(d["base_start"]) / 60, clock_to_minutes(d["base_end"]) / 60,
               color="#f0efec", zorder=0, label="FAA pause window (07:15–09:00)")


def fmt_x(ax, x1=27):
    ax.set_xlim(4, x1)
    ticks = np.arange(4, x1 + 1, 4)
    ax.set_xticks(ticks, [f"{int(h % 24):02d}:00" for h in ticks])


def main(cfg):
    ev, aps = cfg["dates"]["event"], cfg["airports"]
    fig_dir = p("outputs", "figures", "x").parent
    cur = pd.read_csv(p(cfg["data"]["processed_dir"], "backlog_minute.csv.gz"), parse_dates=["t"])

    # 1 observed backlog vs baseline envelope
    fig, axes = plt.subplots(1, 3, figsize=(14, 4), sharey=True)
    for ax, ap in zip(axes, aps):
        e = pd.read_csv(p(cfg["data"]["processed_dir"], f"envelope_{ap}.csv"), parse_dates=["t"])
        x = hours(e.t, ev)
        shade(ax, cfg)
        ax.fill_between(x, 0, e.base_mean + np.maximum(2 * e.base_sd, 2), color=GREY, alpha=0.35, lw=0,
                        label="Comparison-day envelope")
        ax.plot(x, e.base_mean, color=GREY, lw=1.5, label="Comparison-day mean")
        ax.plot(x, e.event, color=BLUE, label="Jan 11, 2023 (observed)")
        ax.set_title(ap, loc="left", fontweight="bold"); fmt_x(ax)
    axes[0].set_ylabel("Flights past scheduled time,\nnot yet pushed back")
    axes[0].legend(frameon=False, fontsize=8, loc="upper right")
    fig.suptitle("Observed gate-departure backlog B(t), BTS reporting carriers", x=0.01, ha="left", fontweight="bold")
    fig.tight_layout(); fig.savefig(fig_dir / "fig1_observed_backlog.png", dpi=160); plt.close(fig)

    # 2 observed vs simulated
    sim = pd.read_csv(p(cfg["data"]["processed_dir"], "sim_series_base.csv.gz"), parse_dates=["t"])
    fig, axes = plt.subplots(1, 3, figsize=(14, 4), sharey=True)
    for ax, ap in zip(axes, aps):
        o = cur[(cur.airport == ap) & (cur.day == ev)]
        shade(ax, cfg)
        for model, col in [("M(t)/M(t)/1", ORANGE), ("Sched/M(t)/1", AQUA)]:
            s = sim[(sim.airport == ap) & (sim.model == model) & (sim.demand == "operated")]
            x = hours(s.t, ev)
            ax.fill_between(x, s.p05, s.p95, color=col, alpha=0.15, lw=0)
            ax.plot(x, s["mean"], color=col, label=f"{model} mean (5–95% band)")
        ax.plot(hours(o.t, ev), o.backlog_gate, color=BLUE, label="Observed B(t)")
        ax.set_title(ap, loc="left", fontweight="bold"); fmt_x(ax)
    axes[0].set_ylabel("Flights in queue")
    axes[0].legend(frameon=False, fontsize=8, loc="upper right")
    fig.suptitle("Observed vs simulated backlog, Jan 11 (μ from comparison days; not fitted to the event)",
                 x=0.01, ha="left", fontweight="bold")
    fig.tight_layout(); fig.savefig(fig_dir / "fig2_observed_vs_simulated.png", dpi=160); plt.close(fig)

    # 3 cumulative curves
    fig, axes = plt.subplots(1, 3, figsize=(14, 4))
    for ax, ap in zip(axes, aps):
        o = cur[(cur.airport == ap) & (cur.day == ev)]
        x = hours(o.t, ev)
        shade(ax, cfg)
        ax.plot(x, o.cum_sched_operated, color=GREY, label="Cumulative scheduled (operated)")
        ax.plot(x, o.cum_gate_dep, color=BLUE, label="Cumulative gate departures")
        ax.plot(x, o.cum_wheels_off, color=ORANGE, lw=1.5, label="Cumulative wheels-off")
        ax.set_title(ap, loc="left", fontweight="bold"); fmt_x(ax)
    axes[0].set_ylabel("Flights (cumulative)")
    axes[0].legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle("Cumulative curves, Jan 11: vertical gap = backlog", x=0.01, ha="left", fontweight="bold")
    fig.tight_layout(); fig.savefig(fig_dir / "fig3_cumulative_curves.png", dpi=160); plt.close(fig)

    # 4 post-restoration throughput vs mu
    thr = pd.read_csv(p("outputs", "tables", "post_restoration_throughput.csv"))
    fig, axes = plt.subplots(1, 3, figsize=(14, 3.8), sharey=True)
    for ax, ap in zip(axes, aps):
        t = thr[thr.airport == ap]
        ax.bar(t.hour, t.gate_departures, color=BLUE, width=0.8, label="Observed gate departures / hour")
        ax.axhline(t.mu_assumed.iloc[0], color=INK, lw=1.2, ls="--", label=f"μ from comparison days ({t.mu_assumed.iloc[0]:.0f}/h)")
        ax.set_title(ap, loc="left", fontweight="bold")
        ax.set_xticks(range(9, 24, 2), [f"{h:02d}:00" for h in range(9, 24, 2)])
    axes[0].set_ylim(0, 52)
    axes[0].set_ylabel("Departures per hour"); axes[0].legend(frameon=False, fontsize=8, loc="upper right")
    fig.suptitle("After restoration, DCA and BWI pushed back well below μ despite backlogs of 11–59 flights",
                 x=0.01, ha="left", fontweight="bold")
    fig.tight_layout(); fig.savefig(fig_dir / "fig4_post_restoration_throughput.png", dpi=160); plt.close(fig)

    # 5 M/M/1 Wq vs rho with airport operating points
    perf = pd.read_csv(p("outputs", "tables", "mm1_performance.csv"))
    fig, ax = plt.subplots(figsize=(7, 4.2))
    rho = np.linspace(0.05, 0.97, 200)
    ax.plot(rho, rho / (1 - rho), color=GREY, label="L = ρ/(1−ρ)  (Winston Eq. 26)")
    marks = {"DCA": ("o", BLUE), "IAD": ("s", ORANGE), "BWI": ("D", AQUA)}
    for ap, (m, c) in marks.items():
        r = perf[(perf.airport == ap) & (perf.mu_scenario == "rolling60_max") & (perf.regime == "steady_state")]
        ax.scatter(r.rho, r.L, marker=m, s=60, color=c, edgecolor="#fcfcfb", linewidth=2, zorder=3, label=ap)
    ax.set_xlabel("Traffic intensity ρ = λ/μ"); ax.set_ylabel("Expected flights in system L")
    ax.set_ylim(0, 25); ax.legend(frameon=False, fontsize=8)
    ax.set_title("Operating points (baseline avg, peak hour, event avg, post-restoration)", loc="left", fontsize=10)
    fig.tight_layout(); fig.savefig(fig_dir / "fig5_mm1_rho_curve.png", dpi=160); plt.close(fig)

    # 6 aircraft-rotation network replay
    nr = pd.read_csv(p(cfg["data"]["processed_dir"], "network_replay_event_curves.csv.gz"), parse_dates=["t"])
    fig, axes = plt.subplots(1, 3, figsize=(14, 4), sharey=True)
    for ax, ap in zip(axes, aps):
        shade(ax, cfg)
        for model, col, lab in [("M0 schedule-only", ORANGE, "Single queue, schedule only (M0)"),
                                ("M1 aircraft-coupled MTT=30", AQUA, "Aircraft-coupled network (M1, MTT 30 min)"),
                                ("observed", BLUE, "Observed B(t)")]:
            g = nr[(nr.airport == ap) & (nr.model == model)]
            ax.plot(hours(g.t, ev), g.backlog, color=col, label=lab, lw=2 if model == "observed" else 1.8)
        ax.set_title(ap, loc="left", fontweight="bold"); fmt_x(ax)
    axes[0].set_ylabel("Flights in queue"); axes[0].legend(frameon=False, fontsize=8, loc="upper right")
    fig.suptitle("Adding the inbound-aircraft dependency reproduces the long recovery at DCA and BWI",
                 x=0.01, ha="left", fontweight="bold")
    fig.tight_layout(); fig.savefig(fig_dir / "fig6_network_replay.png", dpi=160); plt.close(fig)
    print("figures written to", fig_dir)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--config")
    main(load_config(ap.parse_args().config))
