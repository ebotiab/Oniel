"""Compara los tiempos de Playwright y de CI, incluidas las colas, con los de #548."""

import json
import statistics
import subprocess
from datetime import datetime
from pathlib import Path

REPO = "ebotiab/Oniel"
SIX = (
    50300270488,
    50293607316,
    50290656949,
    50280027750,
    50278094808,
    50272369177,
    50268388276,
    50264435355,
    50258019296,
    50252896064,
)
TEN = (50305608350, 50310058640, 50315983788, 50323916422)
OUT = Path(__file__).resolve().parent


def fetch(url):
    return json.loads(subprocess.check_output(["gh", "api", url]))


def seconds(start, end):
    return int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())


def summary(run, jobs, count):
    group = [j for j in jobs if "Playwright" in j["name"]]
    if (
        len(jobs) >= 100
        or len(group) != count
        or any(not j["name"].endswith(f"/{count}") for j in group)
    ):
        raise ValueError(f"Revisar la composición del CI {run['id']}")
    start = run["created_at"]
    return [
        f"https://github.com/{REPO}/actions/runs/{run['id']}",
        str(count),
        run["conclusion"],
        start,
        str(seconds(start, max(j["completed_at"] for j in group))),
        str(max(seconds(j["started_at"], j["completed_at"]) for j in group)),
        str(seconds(start, max(j["completed_at"] for j in jobs))),
        str(run["run_attempt"]),
    ]


def main():
    rows = []
    for count, ids in ((6, SIX), (10, TEN)):
        for rid in ids:
            url = f"repos/{REPO}/actions/runs/{rid}"
            run = fetch(url)
            # Desde la creación inicial hasta el resultado, incluidos los reintentos.
            rows.append(summary(run, fetch(url + "/jobs?per_page=100")["jobs"], count))
    header = "ejecución\tgrupos\testado\tinicio_utc\tvisor_s\tgrupo_más_largo_s\tci_s\tintentos\n"
    data = "".join("\t".join(r) + "\n" for r in rows)
    (OUT / "ejecuciones.tsv").write_text(header + data, encoding="utf-8")
    for n in ("6", "10"):
        selected = [r for r in rows if r[1] == n]
        successful = [r for r in selected if r[2] == "success"]
        print(
            n,
            len(selected),
            statistics.median(int(r[4]) for r in selected),
            len(successful),
            statistics.median(int(r[4]) for r in successful),
            statistics.median(int(r[6]) for r in successful),
        )


if __name__ == "__main__":
    main()
