"""TSA checkpoint throughput (FOIA reading room, hourly by airport/checkpoint) -> tidy CSV.
Source PDFs: tsa.gov/foia/readingroom; parsed JSON from github.com/mikelor/TsaThroughput
(validated: national January total within 3% of TSA's published 60,548,344)."""
import glob, json
import pandas as pd
from common import p

DMV = ["DCA", "IAD", "BWI"]

def load(all_airports=False):
    rows = []
    for f in sorted(glob.glob(str(p("data", "external", "tsa", "*.json")))):
        for ap in json.load(open(f))["Airports"]:
            code = ap["AirportCode"]
            if not all_airports and code not in DMV:
                continue
            for d in ap["Days"]:
                for c in d["Checkpoints"]:
                    for h in c["Hours"]:
                        t = pd.Timestamp(h["Hour"])
                        rows.append((code, c["CheckpointName"], t.normalize(), t.hour, h["Amount"]))
    df = pd.DataFrame(rows, columns=["airport", "checkpoint", "date", "hour", "pax"])
    return df.drop_duplicates()

if __name__ == "__main__":
    df = load()
    df.to_csv(p("data", "external", "tsa_checkpoint_hourly_dmv_2022-12-25_2023-01-28.csv"), index=False)
    print(df.groupby(["airport", "date"]).pax.sum().unstack(0).loc["2023-01-04":"2023-01-19"])
    a = load(all_airports=True)
    jan = int(a[(a.date >= "2023-01-01") & (a.date <= "2023-01-31")].pax.sum())
    pd.DataFrame([{"check": "national screened, January 2023", "parsed_FOIA_hourly": jan, "TSA_published": 60548344,
                   "diff_pct": round(100 * (jan / 60548344 - 1), 2)}]).to_csv(p("outputs", "tables", "tsa_validation.csv"), index=False)
