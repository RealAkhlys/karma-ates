"""ETL: raw NASA PSI tables -> one standardised master dataset.

Usage:
    python harmonize_data.py            # read ./raw_psi_data/*.csv|xlsx
    python harmonize_data.py --sample   # write the illustrative sample (not NASA data)
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import pandas as pd

from flame_core import harmonize_frame, sample_dataset

RAW_DATA_DIR = "./raw_psi_data"
OUTPUT_FILE = "master_combustion_dataset.csv"


def load_raw_files(raw_dir: str = RAW_DATA_DIR):
    frames, reports = [], {}
    for path in sorted(glob.glob(os.path.join(raw_dir, "*.*"))):
        ext = os.path.splitext(path)[1].lower()
        name = os.path.basename(path)
        try:
            if ext == ".csv":
                raw = pd.read_csv(path)
            elif ext == ".xlsx":
                raw = pd.read_excel(path)
            else:
                continue
            df, report = harmonize_frame(raw, source=name)
        except Exception as exc:  # one bad file must not stop the rest
            print(f"[ERROR] {name}: {exc}")
            continue
        frames.append(df)
        reports[name] = report
        print(f"[OK] {name}: {report['rows']} rows"
              + (f", missing: {', '.join(report['missing_inputs'])}" if report["missing_inputs"] else "")
              + (f", {report['unknown_outcome_rows']} rows with unknown outcome" if report["unknown_outcome_rows"] else ""))
    return frames, reports


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sample", action="store_true", help="write the illustrative sample dataset")
    parser.add_argument("--raw-dir", default=RAW_DATA_DIR)
    parser.add_argument("--output", default=OUTPUT_FILE)
    args = parser.parse_args(argv)

    if args.sample:
        combined = sample_dataset()
        print("Writing ILLUSTRATIVE sample rows (flagged Is_Illustrative=True) - not NASA measurements.")
    else:
        os.makedirs(args.raw_dir, exist_ok=True)
        frames, reports = load_raw_files(args.raw_dir)
        if not frames:
            print(f"No usable CSV/XLSX files found in '{args.raw_dir}'.\n"
                  "Fetch data with `python pull_data.py --download`, drop your own files there, "
                  "or run with --sample for demo rows.")
            return 1
        combined = pd.concat(frames, ignore_index=True)
        unmapped = {n: r["unmapped_columns"] for n, r in reports.items() if r["unmapped_columns"]}
        for name, cols in unmapped.items():
            print(f"[NOTE] {name}: columns not recognised (add them to COLUMN_MAPPING in flame_core.py if needed): {cols}")

    combined.to_csv(args.output, index=False, encoding="utf-8-sig")
    print(f"\nSaved {len(combined)} rows to '{args.output}'.")
    print(combined[["Experiment_ID", "Fuel", "O2_pct", "Outcome", "Risk_Score", "Mission_Profile"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
