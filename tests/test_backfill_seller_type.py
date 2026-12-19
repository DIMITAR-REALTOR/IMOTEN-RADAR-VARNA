import csv
import json
import os
import tempfile
import unittest

from scripts.backfill_seller_type import (
    collect_input_rows,
    dedup_listings,
    classify_listing,
)


def write_csv(path, rows, fieldnames):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


class BackfillTests(unittest.TestCase):
    def base_fields(self):
        return ["Тип_имот", "Тип_продавач", "Тип_сделка", "Локация-район",
                "Площ_квм", "Цена", "Телефон", "Описание", "Източник",
                "ID_обява"]

    def test_reliable_agency_evidence(self):
        rows = [
            {"Тип_имот": "апартамент", "Тип_продавач": "", "Тип_сделка": "продажба",
             "Локация-район": "Център", "Площ_квм": "50", "Цена": "100000",
             "Телефон": "0888123456", "Описание": "Агенция предлага апартамент",
             "Източник": "https://www.olx.bg/ad/1", "ID_обява": "1"},
            {"Тип_имот": "апартамент", "Тип_продавач": "", "Тип_сделка": "продажба",
             "Локация-район": "Център", "Площ_квм": "60", "Цена": "120000",
             "Телефон": "0888123456", "Описание": "Агенция предлага друг",
             "Източник": "https://www.olx.bg/ad/2", "ID_обява": "2"},
        ]
        listings = dedup_listings(rows)
        phone_counts = {"0888123456": 2}
        for lid, row in listings.items():
            proposed, reason, evidence, missing = classify_listing(row, phone_counts)
            self.assertEqual(proposed, "agency")

    def test_insufficient_evidence(self):
        rows = [
            {"Тип_имот": "апартамент", "Тип_продавач": "", "Тип_сделка": "продажба",
             "Локация-район": "Център", "Площ_квм": "50", "Цена": "100000",
             "Телефон": "0888000001", "Описание": "Описание без ключови думи",
             "Източник": "https://www.olx.bg/ad/3", "ID_обява": "3"},
        ]
        listings = dedup_listings(rows)
        phone_counts = {"0888000001": 1}
        for lid, row in listings.items():
            proposed, reason, evidence, missing = classify_listing(row, phone_counts)
            self.assertEqual(proposed, "uncertain")

    def test_contradictory_evidence(self):
        rows = [
            {"Тип_имот": "апартамент", "Тип_продавач": "", "Тип_сделка": "продажба",
             "Локация-район": "Център", "Площ_квм": "50", "Цена": "100000",
             "Телефон": "0888000002", "Описание": "Агенция, но от собственик",
             "Източник": "https://www.olx.bg/ad/4", "ID_обява": "4"},
            {"Тип_имот": "апартамент", "Тип_продавач": "", "Тип_сделка": "продажба",
             "Локация-район": "Център", "Площ_квм": "50", "Цена": "100000",
             "Телефон": "0888000002", "Описание": "Агенция, но от собственик",
             "Източник": "https://www.olx.bg/ad/5", "ID_обява": "5"},
        ]
        listings = dedup_listings(rows)
        phone_counts = {"0888000002": 2}
        for lid, row in listings.items():
            proposed, reason, evidence, missing = classify_listing(row, phone_counts)
            self.assertEqual(proposed, "uncertain")
            self.assertIn("contradictory", reason)

    def test_empty_description(self):
        rows = [
            {"Тип_имот": "апартамент", "Тип_продавач": "", "Тип_сделка": "продажба",
             "Локация-район": "Център", "Площ_квм": "50", "Цена": "100000",
             "Телефон": "0888000003", "Описание": "",
             "Източник": "https://www.olx.bg/ad/6", "ID_обява": "6"},
        ]
        listings = dedup_listings(rows)
        phone_counts = {"0888000003": 1}
        for lid, row in listings.items():
            proposed, reason, evidence, missing = classify_listing(row, phone_counts)
            self.assertEqual(proposed, "uncertain")
            self.assertIn("description", missing)

    def test_duplicate_phones(self):
        rows = [
            {"Тип_имот": "апартамент", "Тип_продавач": "", "Тип_сделка": "продажба",
             "Локация-район": "Център", "Площ_квм": "50", "Цена": "100000",
             "Телефон": "0888000004", "Описание": "Описание",
             "Източник": "https://www.olx.bg/ad/7", "ID_обява": "7"},
        ]
        listings = dedup_listings(rows)
        phone_counts = {"0888000004": 1}
        for lid, row in listings.items():
            proposed, reason, evidence, missing = classify_listing(row, phone_counts)
            self.assertEqual(proposed, "uncertain")

    def test_preserve_known_seller_type(self):
        rows = [
            {"Тип_имот": "апартамент", "Тип_продавач": "частно лице", "Тип_сделка": "продажба",
             "Локация-район": "Център", "Площ_квм": "50", "Цена": "100000",
             "Телефон": "0888000005", "Описание": "Агенция предлага",
             "Източник": "https://www.olx.bg/ad/8", "ID_обява": "8"},
            {"Тип_имот": "апартамент", "Тип_продавач": "агенция", "Тип_сделка": "продажба",
             "Локация-район": "Център", "Площ_квм": "50", "Цена": "100000",
             "Телефон": "0888000006", "Описание": "Частно лице",
             "Източник": "https://www.olx.bg/ad/9", "ID_обява": "9"},
        ]
        listings = dedup_listings(rows)
        phone_counts = {}
        for r in listings.values():
            ph = (r.get("Телефон") or "").strip()
            if ph:
                phone_counts[ph] = phone_counts.get(ph, 0) + 1
        unknown = []
        for (source, lid), row in listings.items():
            from scripts.sync_to_remi import normalize_seller_type
            if normalize_seller_type(row.get("Тип_продавач")) in ("private", "agency"):
                continue
            unknown.append((source, lid))
        self.assertEqual(len(unknown), 0)

    def test_dry_run_no_modification(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.csv")
            write_csv(path, [
                {"Тип_имот": "апартамент", "Тип_продавач": "", "Тип_сделка": "продажба",
                 "Локация-район": "Център", "Площ_квм": "50", "Цена": "100000",
                 "Телефон": "0888000007", "Описание": "Описание",
                 "Източник": "https://www.olx.bg/ad/10", "ID_обява": "10"},
            ], self.base_fields())
            before = os.path.getmtime(path)
            rows = collect_input_rows([path])
            self.assertEqual(len(rows), 1)
            after = os.path.getmtime(path)
            self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
