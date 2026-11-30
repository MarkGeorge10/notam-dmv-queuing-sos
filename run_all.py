"""Run the whole pipeline in order. Usage:  python run_all.py [--quick]"""
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
STEPS = [["acquire_bts.py", "--no-download"], ["clean_bts.py"], ["reconstruct_backlog.py"],
         ["estimate_rates.py"], ["simulate_queue.py"], ["validate_model.py"], ["aircraft_network.py"], ["scenario_sim.py"], ["cost_estimates.py"],
         ["tsa_throughput.py"], ["h3_switching.py"], ["h3_switching_model.py"], ["h4_incidence.py"],
         ["downstream_inputs.py"], ["plot_results.py"], ["data_dictionary.py"]]

if __name__ == "__main__":
    quick = "--quick" in sys.argv
    for step in STEPS:
        cmd = [sys.executable, str(SRC / step[0]), *step[1:]]
        if quick and step[0] == "simulate_queue.py":
            cmd.append("--quick")
        print(f"\n=== {' '.join(step)}", flush=True)
        subprocess.run(cmd, check=True, cwd=SRC, stdout=subprocess.DEVNULL)
    print("\nDone. Tables: outputs/tables  Figures: outputs/figures  Report: outputs/report/report.md")
