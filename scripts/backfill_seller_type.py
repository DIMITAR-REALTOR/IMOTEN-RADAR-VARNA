#!/usr/bin/env python3
"""Dry-run analysis of listings with missing/unknown seller type.

This script NEVER modifies any data. It only reads CSV files (current snapshot
and/or historical snapshots), analyses listings whose seller type is missing or
"unknown", and writes a JSON report with proposed classifications and reasons.

Run:
    python scripts/backfill_seller_type.py
    python scripts/backfill_seller_type.py --input data/history --output data/backfill_dryrun.json
"""

import argparse
import csv
import glob
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scraper_safety import FINAL_COLUMNS
from scripts.sync_to_remi import (
    normalize_row_columns,
    normalize_seller_type,
    listing_id_from_url,
    supported_source_from_url,
    merge_nonempty_rows,
)

AGENCY_KEYWORDS = [
    "агенция", "agency", "брокер", "broker", "фирма", "риелтор", "realtor",
]
PRIVATE_KEYWORDS = [
    "частно лице", "частен собственик", "собственик", "private", "owner",
    "от собственик",
]

MIN_PHONE_MULTIPLICITY = 2  # phone must be shared by at least this many listings
MIN_PHONE_HIGH_CONFIDENCE = 3  # phone shared by this many+ listings => agency


def load_csv(path):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            normalize_row_columns(row)
            rows.append({str(k): (v if v is not None else "") for k, v in row.items()})
    return rows


def collect_input_rows(inputs):
    rows = []
    for item in inputs:
        if os.path.isdir(item):
            for path in sorted(glob.glob(os.path.join(item, "**", "*.csv"), recursive=True)):
                rows.extend(load_csv(path))
        elif os.path.isfile(item):
            rows.extend(load_csv(item))
        else:
            # glob pattern
            for path in sorted(glob.glob(item)):
                if os.path.isfile(path):
                    rows.extend(load_csv(path))
    return rows


def dedup_listings(rows):
    """Deduplicate by (source, listing_id), merging observations."""
    by_key = {}
    for row in rows:
        link = (row.get("Източник") or row.get("Линк") or "").strip()
        source = supported_source_from_url(link)
        if not source:
            continue
        lid = listing_id_from_url(link)
        if not lid:
            continue
        key = (source, lid)
        if key not in by_key:
            by_key[key] = dict(row)
        else:
            by_key[key] = merge_nonempty_rows(by_key[key], row)
    return by_key


def classify_listing(row, phone_counts):
    """Return (proposed, reason, evidence_list, missing_fields)."""
    evidence = []  # list of (signal, classification, detail)
    missing = []

    phone = (row.get("Телефон") or "").strip()
    desc = (row.get("Описание") or "").strip()
    title = (row.get("title") or row.get("Заглавие") or "").strip()
    text = (desc + " " + title).lower()

    if not phone:
        missing.append("phone")
    if not desc:
        missing.append("description")

    # phone multiplicity signal
    if phone:
        cnt = phone_counts.get(phone, 0)
        if cnt >= MIN_PHONE_MULTIPLICITY:
            evidence.append(("phone_multiplicity", "agency",
                             "phone shared by %d listings" % cnt))
        else:
            evidence.append(("phone_singleton", "private",
                             "phone appears in 1 listing only"))

    # keyword signals
    agency_kw = [kw for kw in AGENCY_KEYWORDS if kw in text]
    private_kw = [kw for kw in PRIVATE_KEYWORDS if kw in text]
    if agency_kw:
        evidence.append(("desc_agency_keyword", "agency",
                        "keywords: %s" % ", ".join(sorted(set(agency_kw)))))
    if private_kw:
        evidence.append(("desc_private_keyword", "private",
                        "keywords: %s" % ", ".join(sorted(set(private_kw)))))

    agency_signals = [e for e in evidence if e[1] == "agency"]
    private_signals = [e for e in evidence if e[1] == "private"]

    # contradictory signals -> uncertain
    if agency_signals and private_signals:
        return "uncertain", "contradictory signals", evidence, missing

    # high confidence: phone shared by many listings is a strong, specific
    # agency signal (not a single match).
    phone_mult = [e for e in agency_signals if e[0] == "phone_multiplicity"]
    if phone_mult:
        detail = phone_mult[0][2]
        try:
            count = int(detail.split()[-2])
        except (ValueError, IndexError):
            count = 0
        if count >= MIN_PHONE_HIGH_CONFIDENCE and not private_signals:
            return "agency", "phone shared by %d listings (high confidence)" % count, evidence, missing

    # high confidence requires at least 2 independent signals of same class
    if len(agency_signals) >= 2 and not private_signals:
        return "agency", "multiple independent agency signals", evidence, missing
    if len(private_signals) >= 2 and not agency_signals:
        return "private", "multiple independent private signals", evidence, missing

    if evidence:
        return "uncertain", "insufficient evidence (single signal)", evidence, missing
    return "uncertain", "no evidence", evidence, missing


def main():
    parser = argparse.ArgumentParser(description="Dry-run seller type backfill analysis")
    parser.add_argument("--input", nargs="+", default=["data/properties_varna.csv", "data/history"],
                        help="CSV files or directories to analyse")
    parser.add_argument("--output", default=None, help="Output JSON path")
    parser.add_argument("--max-examples", type=int, default=20, help="Examples per category in report")
    args = parser.parse_args()

    rows = collect_input_rows(args.input)
    listings = dedup_listings(rows)

    # phone counts across ALL listings (including known) for multiplicity context
    phone_counts = Counter()
    for r in listings.values():
        ph = (r.get("Телефон") or "").strip()
        if ph:
            phone_counts[ph] += 1

    results = []
    for (source, lid), row in listings.items():
        current = normalize_seller_type(row.get("Тип_продавач"))
        if current in ("private", "agency"):
            continue  # preserve known
        proposed, reason, evidence, missing = classify_listing(row, phone_counts)
        results.append({
            "source": source,
            "listing_id": lid,
            "source_url": (row.get("Източник") or "").strip(),
            "current_seller_type": current,
            "proposed_seller_type": proposed,
            "reason": reason,
            "evidence": [{"signal": e[0], "class": e[1], "detail": e[2]} for e in evidence],
            "missing_fields": missing,
        })

    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": "DRY-RUN (no data modified)",
        "total_listings_analysed": len(listings),
        "unknown_or_missing": len(results),
        "proposed_private": sum(1 for r in results if r["proposed_seller_type"] == "private"),
        "proposed_agency": sum(1 for r in results if r["proposed_seller_type"] == "agency"),
        "uncertain": sum(1 for r in results if r["proposed_seller_type"] == "uncertain"),
        "missing_data": sum(1 for r in results if r["missing_fields"]),
        "reasons": dict(Counter(r["reason"] for r in results)),
    }

    # examples: high confidence + contradictory + missing
    high_conf = [r for r in results if r["proposed_seller_type"] in ("private", "agency")]
    contradictory = [r for r in results if "contradictory" in r["reason"]]
    missing_data = [r for r in results if r["missing_fields"]]

    examples = {
        "high_confidence": high_conf[:args.max_examples],
        "contradictory": contradictory[:args.max_examples],
        "missing_data": missing_data[:args.max_examples],
    }

    output = {"summary": summary, "examples": examples, "results": results}

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        print("Wrote %s" % args.output)
    else:
        print(json.dumps(summary, ensure_ascii=False, indent=2))

    print()
    print("=== DRY-RUN SUMMARY ===")
    print("Total listings analysed: %d" % summary["total_listings_analysed"])
    print("Unknown/missing: %d" % summary["unknown_or_missing"])
    print("Proposed private: %d" % summary["proposed_private"])
    print("Proposed agency: %d" % summary["proposed_agency"])
    print("Uncertain: %d" % summary["uncertain"])
    print("Missing data: %d" % summary["missing_data"])
    print()
    print("Reasons:")
    for reason, count in sorted(summary["reasons"].items()):
        print("  %s: %d" % (reason, count))


if __name__ == "__main__":
    main()
