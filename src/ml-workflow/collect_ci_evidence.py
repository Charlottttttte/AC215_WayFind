"""Turn the ML pipeline's downloaded CI artifacts into a committed evidence folder.

Used by the last job of .github/workflows/ml-pipeline.yml, which pushes the folder to a new
branch so the results of a long run are kept in the repository. Standard library only.

    python3 src/ml-workflow/collect_ci_evidence.py --artifacts ci-artifacts --out docs/ms5/ci-evidence/<run> \
        --run-url URL --commit SHA --result retrain=success --result broken=success
"""
import argparse
import json
import shutil
from pathlib import Path

KEEP = ("validation_report.json", "promotion.json", "training_report.json", "evaluation_report.json",
        "crossval_report.json", "train-log.txt", "split_manifest.json")


def table(report: dict) -> list[str]:
    lines = [f"Gate `{report['thresholds_version']}` on `{report['model_version']}`: "
             f"**{'PASSED' if report['passed'] else 'FAILED'}**", "",
             "| check | kind | value | threshold | result |", "| --- | --- | --- | --- | --- |"]
    for c in report["checks"]:
        lines.append(f"| {c['name']} | {c['kind']} | {c['value']} | {c['threshold']} | "
                     f"{'pass' if c['passed'] else '**FAIL**'} |")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--result", action="append", default=[], help="job=result")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    lines = ["# ML pipeline CI evidence", "", f"- Run: {args.run_url}", f"- Commit: `{args.commit}`"]
    lines += [f"- Job `{job}`: **{result}**" for job, result in (r.split("=", 1) for r in args.result)]
    for artifact in sorted(p for p in args.artifacts.iterdir() if p.is_dir()):
        target = args.out / artifact.name
        for name in KEEP:
            for found in artifact.rglob(name):
                if "index" in found.parts:
                    continue
                destination = target / found.relative_to(artifact)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(found, destination)
        lines += ["", f"## {artifact.name}", ""]
        reports = sorted(p for p in artifact.rglob("validation_report.json") if "index" not in p.parts)
        if not reports:
            lines.append("No validation report (the job stopped before the gate; see the run log).")
        for report in reports:
            lines += table(json.loads(report.read_text()))
        for promotion in sorted(artifact.rglob("promotion.json")):
            lines += ["", f"Deployment status: `{promotion.read_text().strip()}`"]
    (args.out / "README.md").write_text("\n".join(lines) + "\n")
    print((args.out / "README.md").read_text())


if __name__ == "__main__":
    main()
