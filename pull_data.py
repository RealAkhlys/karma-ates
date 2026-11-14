"""Fetch NASA PSI combustion data from the public, anonymous S3 bucket `nasa-psi`.

NASA publishes PSI as an open-data bucket (https://registry.opendata.aws/nasa-psi,
no AWS account needed), so no private API or key is involved.

Typical workflow (inspect first, then download):
    python pull_data.py --top-level              # see how the bucket is organised
    python pull_data.py                          # inventory of files for the combustion keywords
    python pull_data.py --download               # fetch small CSV/XLSX files into ./raw_psi_data
    python pull_data.py --prefix SOME_PREFIX/    # target an exact folder instead of keywords
"""
from __future__ import annotations

import argparse
import os
import sys
import xml.etree.ElementTree as ET

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BUCKET_URL = "https://nasa-psi.s3.us-west-2.amazonaws.com"
S3_NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"

# Combustion-science experiment families relevant to spacecraft fire safety.
TARGET_EXPERIMENTS = ["SAFFIRE", "BASS", "FLEX", "ACME", "SPICE", "SOFIE", "SAME"]
DOWNLOAD_EXTENSIONS = {".csv", ".xlsx"}
RAW_DATA_DIR = "./raw_psi_data"
INVENTORY_FILE = "psi_file_inventory.csv"


def make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(total=4, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504))
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = "NASA-SpaceApps-2026-FlameInFreefall/1.0"
    return session


def list_bucket(session, prefix: str = "", delimiter: str | None = "/"):
    """List one level (delimiter='/') or everything (delimiter=None) under a prefix.

    Returns (common_prefixes, objects) where objects are dicts with key and size.
    """
    prefixes, objects, token = [], [], None
    while True:
        params = {"list-type": 2, "prefix": prefix, "max-keys": 1000}
        if delimiter:
            params["delimiter"] = delimiter
        if token:
            params["continuation-token"] = token
        resp = session.get(BUCKET_URL, params=params, timeout=30)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        prefixes += [p.findtext(f"{S3_NS}Prefix") for p in root.findall(f"{S3_NS}CommonPrefixes")]
        for item in root.findall(f"{S3_NS}Contents"):
            key = item.findtext(f"{S3_NS}Key")
            if key and not key.endswith("/"):
                objects.append({"key": key, "size": int(item.findtext(f"{S3_NS}Size") or 0)})
        if root.findtext(f"{S3_NS}IsTruncated") == "true":
            token = root.findtext(f"{S3_NS}NextContinuationToken")
            if not token:
                break
        else:
            break
    return prefixes, objects


def match_prefixes(top_prefixes, keywords):
    return [p for p in top_prefixes if any(k.lower() in p.lower() for k in keywords)]


def build_inventory(session, prefixes, max_objects: int) -> pd.DataFrame:
    rows = []
    for prefix in prefixes:
        try:
            _, objects = list_bucket(session, prefix, delimiter=None)
        except requests.RequestException as exc:
            print(f"[WARN] could not list '{prefix}': {exc}")
            continue
        print(f"[OK] {prefix}: {len(objects)} files")
        for obj in objects[:max_objects]:
            rows.append({
                "Investigation_Prefix": prefix,
                "Key": obj["key"],
                "Extension": os.path.splitext(obj["key"])[1].lower(),
                "Size_MB": round(obj["size"] / 1024 / 1024, 3),
            })
    return pd.DataFrame(rows, columns=["Investigation_Prefix", "Key", "Extension", "Size_MB"])


def download_files(session, inventory: pd.DataFrame, out_dir: str, max_mb: float) -> int:
    os.makedirs(out_dir, exist_ok=True)
    wanted = inventory[inventory["Extension"].isin(DOWNLOAD_EXTENSIONS) & (inventory["Size_MB"] <= max_mb)]
    print(f"Downloading {len(wanted)} files (<= {max_mb} MB, {', '.join(sorted(DOWNLOAD_EXTENSIONS))}) to {out_dir}")
    done = 0
    for key in wanted["Key"]:
        dest = os.path.join(out_dir, key.replace("/", "__"))
        if os.path.exists(dest):
            done += 1
            continue
        tmp = dest + ".part"
        try:
            with session.get(f"{BUCKET_URL}/{key}", stream=True, timeout=60) as resp:
                resp.raise_for_status()
                with open(tmp, "wb") as fh:
                    for chunk in resp.iter_content(chunk_size=1 << 16):
                        fh.write(chunk)
            os.replace(tmp, dest)
            done += 1
        except requests.RequestException as exc:
            print(f"[WARN] {key}: {exc}")
            if os.path.exists(tmp):
                os.remove(tmp)
    return done


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--top-level", action="store_true", help="print the bucket's top-level folders and exit")
    parser.add_argument("--prefix", action="append", help="exact folder prefix to inventory (repeatable)")
    parser.add_argument("--keywords", nargs="+", default=TARGET_EXPERIMENTS, help="match folder names containing these")
    parser.add_argument("--download", action="store_true", help="download CSV/XLSX files from the inventory")
    parser.add_argument("--max-mb", type=float, default=25.0, help="skip files larger than this when downloading")
    parser.add_argument("--max-objects", type=int, default=5000, help="cap inventory rows per folder")
    parser.add_argument("--out-dir", default=RAW_DATA_DIR)
    args = parser.parse_args(argv)

    session = make_session()
    try:
        top, root_files = list_bucket(session, "")
    except (requests.RequestException, ET.ParseError) as exc:
        print(f"[ERROR] Could not read the PSI bucket ({BUCKET_URL}): {exc}\n"
              "Check your internet/proxy settings, or browse https://nasa-psi.s3.us-west-2.amazonaws.com/index.html")
        return 1

    if args.top_level:
        print(f"{len(top)} top-level folders, {len(root_files)} root files:")
        for prefix in top:
            print("  ", prefix)
        return 0

    prefixes = args.prefix or match_prefixes(top, args.keywords)
    if not prefixes:
        print(f"No top-level folder matches {args.keywords}. Run with --top-level to see the layout, "
              "then pass --prefix <folder>/.")
        return 1

    inventory = build_inventory(session, prefixes, args.max_objects)
    if inventory.empty:
        print("The selected folders contain no files.")
        return 1
    inventory.to_csv(INVENTORY_FILE, index=False, encoding="utf-8-sig")
    print(f"\n{len(inventory)} files from {inventory['Investigation_Prefix'].nunique()} folders "
          f"saved to '{INVENTORY_FILE}'.")

    if args.download:
        n = download_files(session, inventory, args.out_dir, args.max_mb)
        print(f"{n} files available in '{args.out_dir}'. Next: python harmonize_data.py")
    else:
        print("Review the inventory, then re-run with --download.")
    return 0


if __name__ == "__main__":
    sys.exit(main())