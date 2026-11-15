"""Compile locally without authentication, image builds, uploads or cloud calls."""
import argparse
from pathlib import Path
from pipeline import compile_request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("artifacts/workflow-compile"))
    args = parser.parse_args()
    compile_request("example.invalid/preprocess:compile-only", "example.invalid/training:compile-only",
                    "wayfind-compile-only", "compile-only", "compile-only@example.invalid", args.out)
    print(f"Compiled {args.out / 'request.json'}; placeholder images/identity are NOT deployable. No cloud calls made.")


if __name__ == "__main__":
    main()
