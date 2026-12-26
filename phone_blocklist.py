#!/usr/bin/env python3
"""Deletion on request: remove one phone everywhere, keep the listings.

  FORGET_PHONE=... RADAR_DATA_KEY=... python phone_blocklist.py [--apply]

Without --apply it only reports what would change. The blocklist holds keyed
fingerprints, never the numbers themselves.
"""
import csv
import glob
import gzip
import hashlib
import hmac
import io
import os
import re
import sys

import radar_crypto

BLOCKLIST_PATH = "data/phone_blocklist.txt"
# Anything that looks like a BG number, in any of the usual spellings.
NUMBER_RE = re.compile(
    r"(?<!\d)(?:(?:\+|00)?359[\s()./-]*(?:\(0\)[\s()./-]*)?|0)[2-9](?:[\s()./-]*\d){8}(?!\d)")


def canonical(raw):
    digits = re.sub(r"\D", "", re.sub(r"\(0\)", "", raw or ""))
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("359") and len(digits) == 12:
        digits = "0" + digits[3:]
    return "+359" + digits[1:] if len(digits) == 10 and digits[0] == "0" else None


def fingerprint(number, key):
    return hmac.new(key.encode("utf-8"), number.encode("utf-8"), hashlib.sha256).hexdigest()


def load(path=BLOCKLIST_PATH):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as handle:
        return {line.strip() for line in handle if line.strip()}


def scrub(text, blocked, key):
    """Return text without blocked numbers."""
    def replace(match):
        number = canonical(match.group(0))
        return "" if number and fingerprint(number, key) in blocked else match.group(0)

    cleaned = NUMBER_RE.sub(replace, text)
    if cleaned == text:
        return text
    return re.sub(r"(\s*\|\s*){2,}", " | ", cleaned).strip(" |")


def scrub_row(row, blocked=None):
    """Clean a freshly scraped row in place."""
    blocked = load() if blocked is None else blocked
    if not blocked:
        return row
    key = radar_crypto.secret("RADAR_DATA_KEY")
    for column, value in row.items():
        if isinstance(value, str) and column not in ("Източник", "Линк", "Снимка_URL"):
            row[column] = scrub(value, blocked, key)
    return row


def scrub_file(path, blocked, key, apply):
    """Scrub one CSV or checkpoint .jsonl.gz; return the number of hits."""
    with open(path, "rb") as handle:
        data = handle.read()
    packed = path.endswith(".gz")
    text = (gzip.decompress(data) if packed else data).decode("utf-8")
    hits = 0

    def replace(match):
        nonlocal hits
        number = canonical(match.group(0))
        if number and fingerprint(number, key) in blocked:
            hits += 1
            return ""
        return match.group(0)

    # URLs are left untouched: listing ids may look like numbers.
    parts = re.split(r'(https?://[^\s",]+)', text)
    parts[::2] = [NUMBER_RE.sub(replace, part) for part in parts[::2]]
    if hits and apply:
        result = "".join(parts).encode("utf-8")
        if packed:
            result = gzip.compress(result, mtime=0)
        with open(path, "wb") as handle:
            handle.write(result)
    return hits


def data_files():
    return sorted(p for pattern in radar_crypto.SEALED_PATTERNS
                  for p in glob.glob(pattern, recursive=True))


def main(argv):
    apply = "--apply" in argv
    key = radar_crypto.secret("RADAR_DATA_KEY")
    number = canonical(os.environ.get("FORGET_PHONE", ""))
    if not number:
        raise SystemExit("FORGET_PHONE липсва или не е валиден номер")
    radar_crypto.main(["open"])
    blocked = {fingerprint(number, key)}
    changed = {p: n for p in data_files() if (n := scrub_file(p, blocked, key, apply))}
    print(f"{'Изчистени' if apply else 'Ще бъдат изчистени'}: "
          f"{sum(changed.values())} срещания в {len(changed)} файла")
    if not apply:
        print("Нищо не е променено. За изпълнение добави --apply.")
        return 0
    with open(BLOCKLIST_PATH, "w", encoding="utf-8") as handle:
        handle.write("".join(f"{h}\n" for h in sorted(load() | blocked)))
    radar_crypto.seal(list(changed), key)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
