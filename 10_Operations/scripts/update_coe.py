#!/usr/bin/env python3
"""Read official LTA COE bidding prices; publish only validated, complete A/B snapshots."""
import argparse
import datetime as dt
import json
import os
import pathlib
import re
import tempfile
import urllib.parse
import urllib.request

DATASET_ID = "d_69b3380ad7e51aff3a7dcc84eba52b8a"
SOURCE_URL = "https://data.gov.sg/datasets/" + DATASET_ID + "/view"
API = "https://data.gov.sg/api/action/datastore_search"
ROOT = pathlib.Path(__file__).resolve().parents[2]
DEST = ROOT / "04_Architecture" / "data" / "coe" / "latest.json"

def parse(rows, previous=None):
    found = {}
    current_month = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime('%Y-%m')
    for row in rows:
        month = str(row.get("month", "")).strip()
        bid = str(row.get("bidding_no", "")).strip()
        category = str(row.get("vehicle_class", "")).lower().strip()
        if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", month) or bid not in ("1", "2"):
            continue
        if category not in ("category a", "category b"):
            continue
        value = str(row.get("premium", "")).strip().replace(",", "").replace("$", "")
        if not re.fullmatch(r"[0-9]+", value):
            continue
        premium = int(value)
        if not 1000 < premium < 500000:
            continue
        if month > current_month:
            raise ValueError("Future COE exercise rejected")
        key = (month, int(bid))
        cat = "A" if category.endswith("a") else "B"
        pair = found.setdefault(key, {})
        if cat in pair and pair[cat] != premium:
            raise ValueError("Conflicting duplicate COE records; manual verification required")
        pair[cat] = premium
    complete = [(k, v) for k, v in found.items() if set(v) == {"A", "B"}]
    if not complete:
        raise ValueError("No complete same-exercise Category A+B records found")
    (month, bidding), premiums = max(complete, key=lambda item: item[0])
    if previous:
        old = (previous["exercise"]["month"], int(previous["exercise"]["bidding_no"]))
        if (month, bidding) < old:
            raise ValueError("Source appears older than last validated COE snapshot")
        if (month, bidding) == old and premiums != previous["premiums_sgd"]:
            raise ValueError("Previously published exercise changed; manual verification required")
    return {"schema_version": 1, "source": SOURCE_URL,
            "exercise": {"month": month, "bidding_no": bidding},
            "premiums_sgd": premiums, "status": "verified_dataset_snapshot"}

def fetch_all():
    result, offset, limit = [], 0, 1000
    while True:
        query = urllib.parse.urlencode({"resource_id": DATASET_ID, "limit": limit, "offset": offset})
        with urllib.request.urlopen(API + "?" + query, timeout=30) as resp:
            payload = json.load(resp)
        records = payload.get("result", {}).get("records", [])
        if not isinstance(records, list) or not records:
            break
        result.extend(records)
        if len(records) < limit:
            break
        offset += len(records)
        if offset > 50000:
            raise ValueError("Unexpectedly large source response")
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", help="Offline JSON array of mock source records")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.fixture and not args.dry_run:
        parser.error('--fixture requires --dry-run; synthetic publication prohibited')
    previous = json.loads(DEST.read_text(encoding="utf-8")) if DEST.exists() else None
    rows = json.loads(pathlib.Path(args.fixture).read_text(encoding="utf-8")) if args.fixture else fetch_all()
    proposed = parse(rows, previous)
    # Corroborate even an unchanged dataset snapshot. This detects a newer
    # same-month LTA result when data.gov.sg has not yet refreshed.
    if not args.fixture:
        from coe_corroboration import fetch_verify
        print("LTA completed exercise corroborated", fetch_verify(proposed))
    now_utc = dt.datetime.now(dt.timezone.utc)
    unchanged = bool(previous and previous["exercise"] == proposed["exercise"] and previous["premiums_sgd"] == proposed["premiums_sgd"])
    if unchanged:
        checked_raw = previous.get("checked_at_utc", "")
        try:
            checked_at = dt.datetime.fromisoformat(str(checked_raw).replace("Z", "+00:00"))
            if checked_at.tzinfo is None:
                checked_at = checked_at.replace(tzinfo=dt.timezone.utc)
        except (TypeError, ValueError):
            checked_at = None
        if checked_at and checked_at > now_utc + dt.timedelta(minutes=5):
            raise ValueError("Previous COE verification timestamp is in the future")
        if checked_at and now_utc - checked_at < dt.timedelta(days=7):
            print("UNCHANGED; latest LTA result re-corroborated", json.dumps(previous))
            return
        proposed["checked_at_utc"] = now_utc.isoformat(timespec="seconds")
        print("REVERIFIED unchanged COE snapshot; refreshed verification timestamp")
    else:
        proposed["checked_at_utc"] = now_utc.isoformat(timespec="seconds")
    if args.dry_run:
        print("DRY RUN", json.dumps(proposed))
        return
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=DEST.parent, suffix=".tmp", delete=False) as tmp:
        json.dump(proposed, tmp, indent=2)
        tmp.write("\n")
        pending = tmp.name
    os.replace(pending, DEST)
    print("UPDATED", proposed["exercise"], proposed["premiums_sgd"])

if __name__ == "__main__":
    main()
