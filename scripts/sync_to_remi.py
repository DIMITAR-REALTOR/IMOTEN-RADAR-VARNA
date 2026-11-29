import csv
import gzip
import glob
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from urllib.parse import urlparse, urlsplit, urlunsplit

import requests

BG_MONTHS = {
    "януари": 1, "февруари": 2, "март": 3, "април": 4, "май": 5, "юни": 6,
    "юли": 7, "август": 8, "септември": 9, "октомври": 10, "ноември": 11, "декември": 12,
}

DEAL_TYPE_MAP = {"продажба": "sale", "наем": "rent"}

SOURCE_BY_HOST = {"olx.bg": "olx_bg", "alo.bg": "alo_bg", "imot.bg": "imot_bg"}
HISTORICAL_SOURCE_BY_HOST = {**SOURCE_BY_HOST, "fakti.bg": "fakti_bg"}
BATCH_SIZE = 50


def supported_source_from_url(url):
    parsed = urlparse(url or "")
    if parsed.scheme not in {"http", "https"}:
        return None
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return HISTORICAL_SOURCE_BY_HOST.get(host)


def source_from_url(url):
    # Backwards-compatible helper; the sync path uses the strict variant above
    # so unsupported domains are never silently mislabeled as imot.bg.
    return supported_source_from_url(url) or "imot_bg"


def listing_id_from_url(url):
    """Mirror scraper_safety.stable_listing_id for archive rows without an ID."""
    parsed = urlsplit(url or "")
    canonical = urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            "",
            "",
        )
    )
    return hashlib.sha1(canonical.encode("utf-8")).hexdigest()[:16] if canonical else ""


def parse_published_at(raw):
    if not raw:
        return None
    text = raw.strip().lower()
    if "днес" in text:
        return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    m = re.search(r"(\d{1,2})\s+([а-я]+)\s+(\d{4})", text)
    if m:
        month = BG_MONTHS.get(m.group(2))
        if month:
            try:
                return (
                    datetime(int(m.group(3)), month, int(m.group(1)), tzinfo=timezone.utc)
                    .isoformat(timespec="seconds")
                    .replace("+00:00", "Z")
                )
            except ValueError:
                return None
    return None


def normalize_seller_type(raw):
    value = (raw or "").strip().lower()
    if "част" in value or "private" in value:
        return "private"
    if "аген" in value or "фирм" in value or "agency" in value:
        return "agency"
    return "unknown"


def row_to_property(row):
    # The scraper's published CSV keeps the canonical listing URL in "Източник";
    # "Линк" and "ID_обява" are internal columns omitted from that export.
    link = (row.get("Източник") or row.get("Линк") or "").strip()
    description = (row.get("Описание") or "").strip()
    title = description.split(".")[0].strip()[:200] if description else (link or "Пазарен имот")

    price_eur = None
    price_raw = row.get("Цена")
    if price_raw not in (None, ""):
        try:
            price_eur = int(float(str(price_raw).replace(" ", "").replace("\xa0", "")))
        except (ValueError, TypeError, OverflowError):
            price_eur = None
    if price_eur is not None and not 0 <= price_eur <= 100_000_000:
        price_eur = None

    area_sqm = None
    area_raw = row.get("Площ_квм")
    if area_raw not in (None, ""):
        try:
            area_sqm = float(str(area_raw).replace(" ", "").replace(",", "."))
        except (ValueError, TypeError, OverflowError):
            area_sqm = None
    if area_sqm is not None and (not math.isfinite(area_sqm) or not 0 <= area_sqm <= 100_000):
        area_sqm = None

    photo_url = None
    img = (row.get("Снимка_URL") or "").strip()
    if img and is_http_url(img):
        photo_url = img

    return {
        "source_listing_id": (row.get("ID_обява") or "").strip() or listing_id_from_url(link),
        "source_url": link,
        "seller_type": normalize_seller_type(row.get("Тип_продавач")),
        "seller_phone": (row.get("Телефон") or "").strip() or None,
        "source_metadata": {str(key): value or "" for key, value in row.items()},
        "title": title,
        "description": description,
        "price_eur": price_eur,
        "area_sqm": area_sqm,
        "property_type": (row.get("Тип_имот") or "").strip() or None,
        "transaction_type": DEAL_TYPE_MAP.get((row.get("Тип_сделка") or "").strip().lower(), "sale"),
        "city": "Варна",
        "neighborhood": (row.get("Локация-район") or "").strip() or None,
        "urgency": (row.get("Спешност") or "").strip() or None,
        "is_new_construction": (row.get("Ново_строителство") or "").strip().upper() == "YES",
        "is_from_investor": (row.get("От_инвеститор") or "").strip().upper() == "YES",
        "photo_url": photo_url,
        "listing_date": parse_published_at(row.get("Дата_обява")),
    }


def post_json(url, payload, secret, timeout=60):
    return requests.post(
        url,
        json=payload,
        headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
        timeout=timeout,
    )


def chunks(items, size=BATCH_SIZE):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def is_http_url(value):
    parsed = urlparse(value or "")
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def property_quality(prop):
    """Prefer the richer copy when a search page returns the same listing twice."""
    return (
        sum(prop.get(key) not in (None, "") for key in (
            "price_eur", "area_sqm", "property_type", "transaction_type", "seller_type",
            "neighborhood", "photo_url", "listing_date",
        )),
        len(prop.get("description") or ""),
        len(prop.get("title") or ""),
    )


def is_existing_url_duplicate(rejected_row):
    """Return True only for the known idempotent raw-URL unique conflict."""
    if not isinstance(rejected_row, dict):
        return False
    reason = str(rejected_row.get("reason") or rejected_row.get("error") or "").lower()
    return (
        "23505" in reason
        and "market_listings_raw_url_key" in reason
        and "duplicate key" in reason
    )


HISTORY_SIGNATURE_FIELDS = (
    "Тип_имот", "Тип_продавач", "Тип_сделка", "Локация-район", "Площ_квм",
    "Цена", "Телефон", "Описание", "Снимка_URL", "Спешност",
    "Ново_строителство", "От_инвеститор",
)


def collect_history(history_dir):
    """Collect one current row per listing and only distinct historical states."""
    files = sorted(
        path for path in glob.glob(os.path.join(history_dir, "properties_varna_*.csv"))
        if os.path.isfile(path)
    )
    latest_by_key = {}
    first_seen = {}
    last_seen = {}
    last_signature = {}
    last_price = {}
    history_by_source = {}

    for path in files:
        filename = os.path.basename(path)
        match = re.search(r"properties_varna_(\d{4}-\d{2}-\d{2})", filename)
        if not match:
            continue
        day = match.group(1)
        daily_rows = {}
        with open(path, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                link = (row.get("Източник") or row.get("Линк") or "").strip()
                source = supported_source_from_url(link)
                if not source:
                    continue
                listing_id = listing_id_from_url(link)
                if not listing_id:
                    continue
                daily_rows[(source, listing_id)] = {
                    str(key): (value or "").strip() for key, value in row.items()
                }

        for key, row in daily_rows.items():
            source, listing_id = key
            link = row.get("Източник") or row.get("Линк") or ""
            signature = tuple(row.get(field, "") for field in HISTORY_SIGNATURE_FIELDS)
            if last_signature.get(key) != signature:
                price = row.get("Цена", "")
                try:
                    price_eur = float(price.replace(" ", "").replace(",", ".")) if price else None
                except (ValueError, TypeError):
                    price_eur = None
                if price_eur is not None and not 0 <= price_eur <= 100_000_000:
                    price_eur = None
                if price_eur is not None and last_price.get(key) == price_eur:
                    price_eur = None
                elif price_eur is not None:
                    last_price[key] = price_eur
                history_by_source.setdefault(source, []).append({
                    "source_listing_id": listing_id,
                    "source_url": link,
                    "captured_at": f"{day}T23:59:59Z",
                    "snapshot": row,
                    "price_eur": price_eur,
                })
                last_signature[key] = signature
            first_seen.setdefault(key, day)
            last_seen[key] = day
            merged = latest_by_key.setdefault(key, {})
            for field, value in row.items():
                if value:
                    merged[field] = value

    return latest_by_key, first_seen, last_seen, history_by_source


def collect_checkpoint_rows(checkpoint_dir):
    """Load durably checkpointed rows from an interrupted scrape for REMI sync."""
    if not checkpoint_dir or not os.path.isdir(checkpoint_dir):
        return []

    rows = []
    paths = sorted(
        path for pattern in ("**/*.jsonl", "**/*.jsonl.gz")
        for path in glob.glob(os.path.join(checkpoint_dir, pattern), recursive=True)
        if os.path.isfile(path)
    )
    for path in paths:
        opener = gzip.open if path.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8-sig") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError(f"Невалиден checkpoint ред: {path}:{line_number}")
                # CSV imports expose strings for every field; normalize JSONL
                # values the same way, including numeric prices and areas.
                row = {
                    str(key): "" if value is None else str(value)
                    for key, value in row.items()
                }
                link = (row.get("Източник") or row.get("Линк") or "").strip()
                if not supported_source_from_url(link):
                    continue
                # Checkpoints are written before the final CSV pass normalizes
                # IDs. Always use the same canonical URL hash as the final CSV.
                row["Източник"] = link
                row["ID_обява"] = listing_id_from_url(link)
                rows.append(row)
    return rows


def merge_nonempty_rows(older, newer):
    merged = dict(older)
    for field, value in newer.items():
        if value not in (None, ""):
            merged[field] = value
    return merged


def current_complete_sources(path="data/source_snapshot_status.json"):
    """Return sources that were refreshed by this run and whether all are fresh."""
    expected = set(SOURCE_BY_HOST.values())
    if not os.path.exists(path):
        return expected, True
    try:
        with open(path, encoding="utf-8") as handle:
            sources = json.load(handle).get("sources", {})
    except (OSError, ValueError, json.JSONDecodeError):
        return set(), False
    fresh_hosts = {host for host, state in sources.items() if state.get("status") == "updated"}
    fresh = {
        source for host, source in SOURCE_BY_HOST.items()
        if host in fresh_hosts or f"www.{host}" in fresh_hosts
    }
    return fresh, fresh == expected


def main():
    api_url = os.environ.get("REMI_API_URL", "").rstrip("/")
    secret = os.environ.get("REMI_INGESTION_SECRET", "")
    csv_path = os.environ.get("REMI_CSV_PATH", "data/properties_varna.csv")

    if not api_url:
        print("ГРЕШКА: REMI_API_URL не е зададен")
        return 2
    if not secret:
        print("ГРЕШКА: REMI_INGESTION_SECRET не е зададен")
        return 2
    if not os.path.exists(csv_path):
        print(f"ГРЕШКА: CSV файл не е намерен: {csv_path}")
        return 2

    current_rows = []
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        current_rows = list(csv.DictReader(f))

    checkpoint_dir = os.environ.get("REMI_CHECKPOINT_DIR", "").strip()
    checkpoint_rows = collect_checkpoint_rows(checkpoint_dir)
    checkpoint_keys = {
        (supported_source_from_url(row.get("Източник")), row.get("ID_обява"))
        for row in checkpoint_rows
    }
    if checkpoint_rows:
        current_rows.extend(checkpoint_rows)
        print(
            f"Добавени са {len(checkpoint_rows)} реда от запазени scrape checkpoint-и "
            "към REMI импорта."
        )

    include_history = os.environ.get("REMI_IMPORT_HISTORY", "").strip().lower() in {"1", "true", "yes"}
    fresh_sources, all_sources_fresh = current_complete_sources()
    history_latest, history_first_seen, history_last_seen, history_by_source = {}, {}, {}, {}
    if include_history:
        history_dir = os.environ.get("REMI_HISTORY_DIR", "data/history")
        history_latest, history_first_seen, history_last_seen, history_by_source = collect_history(history_dir)

    current_keys = set()
    current_rows_by_key = {}
    by_source = {}
    skipped_unsupported = 0
    skipped_invalid = 0
    collapsed_duplicates = 0
    sanitized_prices = 0
    sanitized_photos = 0
    for raw_row in current_rows:
        row = raw_row
        link = (row.get("Източник") or "").strip()
        source_hint = supported_source_from_url(link)
        key = (source_hint, listing_id_from_url(link)) if source_hint else None
        if include_history and key in history_latest:
            row = merge_nonempty_rows(history_latest[key], row)
        prop = row_to_property(row)
        source = supported_source_from_url(prop["source_url"])
        if source is None:
            skipped_unsupported += 1
            continue
        if (source, prop["source_listing_id"]) not in checkpoint_keys and source not in fresh_sources:
            continue
        if not prop["source_listing_id"] or not is_http_url(prop["source_url"]):
            skipped_invalid += 1
            continue
        if (row.get("Цена") or "").strip() and prop["price_eur"] is None:
            sanitized_prices += 1
        raw_photo = (row.get("Снимка_URL") or "").strip()
        if raw_photo and prop["photo_url"] is None:
            sanitized_photos += 1
        source_properties = by_source.setdefault(source, {})
        listing_id = prop["source_listing_id"]
        current_keys.add((source, listing_id))
        current_rows_by_key[(source, listing_id)] = row
        existing = source_properties.get(listing_id)
        if existing is None:
            source_properties[listing_id] = prop
        else:
            collapsed_duplicates += 1
            if property_quality(prop) > property_quality(existing):
                source_properties[listing_id] = prop

    by_source = {source: list(properties.values()) for source, properties in by_source.items()}

    historical_properties_by_source = {}
    if include_history:
        for (source, listing_id), raw_row in history_latest.items():
            row = dict(raw_row)
            # Historical snapshots and backfilled listing rows must use the
            # same URL-derived key as the scraper's final CSV, even when an
            # older archive has a portal-native or stale ID_обява value.
            row["ID_обява"] = listing_id
            if (source, listing_id) in current_keys:
                # A blank current value must not erase the non-empty historical value.
                current_row = current_rows_by_key.get((source, listing_id))
                if current_row:
                    row = merge_nonempty_rows(row, current_row)
            prop = row_to_property(row)
            prop["first_seen_at"] = f"{history_first_seen[(source, listing_id)]}T00:00:00Z"
            prop["last_seen_at"] = f"{history_last_seen[(source, listing_id)]}T23:59:59Z"
            if source in fresh_sources:
                prop["status"] = "active" if (source, listing_id) in current_keys else "removed"
            else:
                # An incomplete source cannot prove that unseen listings went
                # inactive. Omit status so REMI preserves any known value.
                prop.pop("status", None)
            historical_properties_by_source.setdefault(source, {})[listing_id] = prop
        historical_properties_by_source = {
            source: list(properties.values())
            for source, properties in historical_properties_by_source.items()
        }

    max_listings_raw = os.environ.get("REMI_MAX_LISTINGS", "").strip()
    if max_listings_raw:
        try:
            max_listings = int(max_listings_raw)
        except ValueError:
            print("ГРЕШКА: REMI_MAX_LISTINGS трябва да е цяло число от 1 до 50")
            return 2
        if not 1 <= max_listings <= BATCH_SIZE:
            print("ГРЕШКА: REMI_MAX_LISTINGS трябва да е цяло число от 1 до 50")
            return 2
        limited = []
        for source, props in by_source.items():
            for prop in props:
                if len(limited) >= max_listings:
                    break
                limited.append((source, prop))
            if len(limited) >= max_listings:
                break
        by_source = {}
        for source, prop in limited:
            by_source.setdefault(source, []).append(prop)
        include_history = False
        history_by_source = {}
        historical_properties_by_source = {}
        print(f"Ограничен sync run: ще бъдат изпратени най-много {len(limited)} обяви.")

    row_count = sum(len(props) for props in by_source.values())
    if skipped_unsupported or skipped_invalid or collapsed_duplicates or sanitized_prices or sanitized_photos:
        print(
            f"Предварителна проверка: пропуснати неподдържани източници {skipped_unsupported}, "
            f"невалидни URL/ID {skipped_invalid}, слети дубликати {collapsed_duplicates}, "
            f"невалидни цени, оставени неизвестни {sanitized_prices}, "
            f"невалидни снимки, пропуснати {sanitized_photos}"
        )
    if not row_count:
        print("Няма валидни обяви за импорт; съпоставянето няма да бъде стартирано.")
        return 5

    batch_started_at = datetime.now(timezone.utc)
    batch_id = f"scraper-{batch_started_at.strftime('%Y%m%d-%H%M%S')}"

    total_inserted = 0
    total_updated = 0
    total_price_changes = 0
    total_rejected = 0
    total_existing_url_duplicates = 0
    ingestion_failures = []

    for source, props in by_source.items():
        pending_batches = list(chunks(props))
        batch_no = 0
        batch_index = 0
        while batch_index < len(pending_batches):
            batch = pending_batches[batch_index]
            batch_no += 1
            source_payload = {"batch_id": batch_id, "source": source, "properties": batch}
            try:
                resp = post_json(f"{api_url}/api/v1/market/import", source_payload, secret)
            except requests.RequestException as err:
                print(f"ГРЕШКА при ingestion за {source}, партида {batch_no}: {err}")
                ingestion_failures.append(f"{source} партида {batch_no}: мрежова грешка")
                break
            if resp.status_code in (400, 413) and len(batch) > 1:
                midpoint = len(batch) // 2
                pending_batches[batch_index:batch_index + 1] = [
                    batch[:midpoint], batch[midpoint:]
                ]
                print(
                    f"REMI върна HTTP {resp.status_code} за {source}, партида от {len(batch)} обяви; "
                    "разделям я, за да продължа с валидните записи."
                )
                continue
            if resp.status_code == 413:
                if len(batch) == 1:
                    listing_id = batch[0].get("source_listing_id") or "неизвестен ID"
                    print(
                        f"ГРЕШКА: REMI отхвърли и единичната обява {listing_id} "
                        f"като твърде голям payload: {resp.text[:200]}"
                    )
                    ingestion_failures.append(f"{source} listing {listing_id}: payload твърде голям")
                    batch_index += 1
                continue
            if resp.status_code == 401:
                print("ГРЕШКА: неуспешна автентикация към REMI ingestion")
                return 3
            if resp.status_code >= 400:
                print(
                    f"ГРЕШКА при ingestion за {source}, партида {batch_no}: "
                    f"HTTP {resp.status_code} {resp.text[:200]}"
                )
                ingestion_failures.append(f"{source} партида {batch_no}: HTTP {resp.status_code}")
                batch_index += 1
                continue
            try:
                data = resp.json().get("data", {})
            except (ValueError, AttributeError):
                print(f"ГРЕШКА: невалиден JSON от ingestion за {source}, партида {batch_no}")
                ingestion_failures.append(f"{source} партида {batch_no}: невалиден JSON")
                batch_index += 1
                continue
            if not isinstance(data, dict) or data.get("received") != len(batch):
                print(f"ГРЕШКА: REMI не потвърди всички записи от {source}, партида {batch_no}")
                ingestion_failures.append(f"{source} партида {batch_no}: непълно потвърждение")
                batch_index += 1
                continue
            total_inserted += data.get("inserted", 0)
            total_updated += data.get("updated", 0)
            total_price_changes += data.get("price_changes", 0)
            total_rejected += data.get("rejected", 0)
            print(
                f"Импорт {source}, партида {batch_no}: "
                f"получени {data.get('received', len(batch))}, "
                f"вкарани {data.get('inserted', 0)}, актуализирани {data.get('updated', 0)}, "
                f"отхвърлени {data.get('rejected', 0)}"
            )
            if data.get("rejected_rows"):
                print(f"Отхвърлени редове ({source}): {data['rejected_rows']}")
            if data.get("rejected", 0):
                rejected_count = int(data.get("rejected", 0))
                rejected_rows = data.get("rejected_rows")
                if (
                    isinstance(rejected_rows, list)
                    and len(rejected_rows) == rejected_count
                    and all(is_existing_url_duplicate(row) for row in rejected_rows)
                ):
                    total_existing_url_duplicates += rejected_count
                    print(
                        f"{rejected_count} обяви вече съществуват в REMI по URL; "
                        "продължавам със съпоставянето."
                    )
                else:
                    print("Съпоставянето няма да бъде стартирано заради отхвърлени обяви.")
                    ingestion_failures.append(f"{source} партида {batch_no}: отхвърлени редове")
            batch_index += 1

    if include_history and not max_listings_raw:
        for source, properties in historical_properties_by_source.items():
            for batch_no, batch in enumerate(chunks(properties, 250), start=1):
                try:
                    resp = post_json(
                        f"{api_url}/api/v1/market/import",
                        {
                            "batch_id": f"{batch_id}-history-backfill",
                            "source": source,
                            "history_backfill": True,
                            "properties": batch,
                        },
                        secret,
                    )
                except requests.RequestException as err:
                    print(f"ГРЕШКА при архивния импорт {source}, партида {batch_no}: {err}")
                    ingestion_failures.append(f"{source} архивни обяви партида {batch_no}: мрежова грешка")
                    continue
                if resp.status_code >= 400:
                    print(f"ГРЕШКА при архивния импорт {source}, партида {batch_no}: HTTP {resp.status_code} {resp.text[:200]}")
                    ingestion_failures.append(f"{source} архивни обяви партида {batch_no}: HTTP {resp.status_code}")
                    continue
                try:
                    data = resp.json().get("data", {})
                except (ValueError, AttributeError):
                    ingestion_failures.append(f"{source} архивни обяви партида {batch_no}: невалиден JSON")
                    continue
                if data.get("received") != len(batch) or data.get("rejected", 0):
                    print(f"ГРЕШКА: непълно потвърждение за архивния импорт {source}, партида {batch_no}")
                    ingestion_failures.append(f"{source} архивни обяви партида {batch_no}: непълно потвърждение")
                    continue
                print(
                    f"Архивен импорт {source}, партида {batch_no}: "
                    f"получени {data.get('received')}, вкарани {data.get('inserted', 0)}, "
                    f"актуализирани {data.get('updated', 0)}"
                )

        for source, observations in history_by_source.items():
            for batch_no, batch in enumerate(chunks(observations, 100), start=1):
                try:
                    resp = post_json(
                        f"{api_url}/api/v1/market/import",
                        {"batch_id": f"{batch_id}-observations", "source": source, "history": batch},
                        secret,
                    )
                except requests.RequestException as err:
                    print(f"ГРЕШКА при историческите наблюдения {source}, партида {batch_no}: {err}")
                    ingestion_failures.append(f"{source} наблюдения партида {batch_no}: мрежова грешка")
                    continue
                if resp.status_code >= 400:
                    print(f"ГРЕШКА при историческите наблюдения {source}, партида {batch_no}: HTTP {resp.status_code} {resp.text[:200]}")
                    ingestion_failures.append(f"{source} наблюдения партида {batch_no}: HTTP {resp.status_code}")
                    continue
                try:
                    data = resp.json().get("data", {})
                except (ValueError, AttributeError):
                    ingestion_failures.append(f"{source} наблюдения партида {batch_no}: невалиден JSON")
                    continue
                if data.get("history_received") != len(batch) or data.get("history_unmatched", 0):
                    print(f"ГРЕШКА: непълно потвърждение за наблюденията {source}, партида {batch_no}")
                    ingestion_failures.append(
                        f"{source} наблюдения партида {batch_no}: непълно потвърждение; "
                        f"без свързан запис {data.get('history_unmatched', 0)}"
                    )
                    continue
                print(
                    f"История {source}, партида {batch_no}: "
                    f"получени {data.get('history_received')}, "
                    f"нови snapshot-и {data.get('history_inserted', 0)}, "
                    f"нови ценови точки {data.get('history_price_points_inserted', 0)}"
                )

    if skipped_invalid:
        print("Съпоставянето няма да бъде стартирано заради обяви с невалидни URL/ID.")
        return 5

    print(
        f"Импорт завершен: вкарани {total_inserted}, актуализирани {total_updated}, "
        f"промени на цените {total_price_changes}, отхвърлени {total_rejected}, "
        f"вече съществуващи URL дубликати {total_existing_url_duplicates}"
    )

    if ingestion_failures:
        print(
            "Съпоставянето няма да бъде стартирано заради грешки при импорта; "
            "останалите източници и партиди бяха обработени."
        )
        return 5

    if os.environ.get("REMI_SKIP_MATCHING", "").strip().lower() in {"1", "true", "yes"}:
        print("Съпоставянето е пропуснато по настройка на ограничен sync run.")
        return 0

    try:
        expected_sources = set(SOURCE_BY_HOST.values())
        observed_sources = set(by_source)
        complete_snapshot = (
            not bool(max_listings_raw)
            and observed_sources == expected_sources
            and all_sources_fresh
        )
        if not complete_snapshot:
            print(
                "Непълен snapshot: няма да маркирам обяви като неактивни "
                f"(източници: {', '.join(sorted(observed_sources)) or 'няма'})."
            )
        sync_payload = {
            "complete_snapshot": complete_snapshot,
            "snapshot_started_at": batch_started_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
        }
        if complete_snapshot:
            # The sync API accepts only the live scraper sources. Historical
            # archives may also contain fakti_bg, and incomplete snapshots do
            # not use this list to mark listings inactive anyway.
            sync_payload["snapshot_sources"] = sorted(observed_sources)
        sync_resp = post_json(f"{api_url}/api/v1/market/sync", sync_payload, secret, timeout=120)
        if sync_resp.status_code == 200:
            sync_data = sync_resp.json().get("data", {})
            print(
                f"Съпоставяне стартирано: клиенти {sync_data.get('clients_processed')}, "
                f"предложения {sync_data.get('proposals_created')}, "
                f"неактивни обяви {sync_data.get('inactive_listings', 0)}, "
                f"пропуснати {sync_data.get('notifications_skipped')}"
            )
        else:
            print(f"Съпоставянето върна HTTP {sync_resp.status_code}: {sync_resp.text[:200]}")
            return 4
    except requests.RequestException as err:
        print(f"ГРЕШКА при извикване на съпоставяне: {err}")
        return 4

    if skipped_invalid:
        return 5
    if skipped_unsupported:
        print("ЗАБЕЛЕЖКА: неподдържаните източници не са изпратени към REMI.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
