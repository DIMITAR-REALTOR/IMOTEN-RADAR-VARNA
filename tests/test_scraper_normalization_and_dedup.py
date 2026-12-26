import unittest

import pandas as pd

from scraper import (
    IMOT_AGKIND_PASSES,
    IMOT_EXCLUDED_SELLER_RE,
    classify_imot_seller,
    extract_sqm,
    to_eur,
)
from scraper_safety import FINAL_COLUMNS
from scripts.merge_scrape_partitions import merge_rows


class NormalizationTests(unittest.TestCase):
    def test_price_uses_explicit_eur_only(self):
        self.assertEqual(to_eur("125 000 EUR / 244 479 лв."), 125000)
        self.assertEqual(to_eur("244 479 лв. / 125 000 €"), 125000)
        self.assertIsNone(to_eur("244 479 лв."))
        self.assertIsNone(to_eur("по договаряне"))
        self.assertIsNone(to_eur("0 EUR"))

    def test_area_requires_explicit_clean_area_label(self):
        self.assertEqual(extract_sqm("Чиста площ: 82 кв.м."), 82)
        self.assertEqual(extract_sqm("82 кв.м. чиста площ"), 82)
        self.assertEqual(extract_sqm("ЧЗП 74.5"), 74)
        self.assertIsNone(extract_sqm("РЗП: 120 кв.м.; ЗП: 95 кв.м."))
        self.assertIsNone(extract_sqm("Обща площ: 105 кв.м."))
        self.assertIsNone(extract_sqm("Квадратура: 90 кв.м."))

    def test_imot_builder_and_investor_are_one_seller_category(self):
        self.assertEqual(
            IMOT_AGKIND_PASSES,
            [
                (0, "частно лице", False),
                (2, "агенция", True),
                (4, "агенция", True),
            ],
        )

    def test_imot_bank_and_bailiff_exclusion_patterns(self):
        for text in ("Банка ДСК", "банкова институция", "ЧСИ Иван Иванов", "Ч.С.И. Иван Иванов", "Частен съдебен изпълнител"):
            self.assertRegex(text, IMOT_EXCLUDED_SELLER_RE)

    def test_imot_missing_seller_marker_is_not_assumed_private(self):
        self.assertEqual(classify_imot_seller(False), "неидентифициран")
        self.assertEqual(classify_imot_seller(True), "агенция")
        self.assertEqual(classify_imot_seller(False, "частно лице"), "частно лице")


class DeduplicationTests(unittest.TestCase):
    def _row(self, url, description, phone="0888123456", price=100000, area=80):
        row = {column: "" for column in FINAL_COLUMNS}
        row.update({
            "Източник": url,
            "Описание": description,
            "Телефон": phone,
            "Цена": price,
            "Площ_квм": area,
            "Цена_кв.м": "",
        })
        return row

    def test_same_url_is_deduplicated(self):
        frame = merge_rows([pd.DataFrame([
            self._row("https://alo.bg/123", "Описание А"),
            self._row("https://alo.bg/123", "Описание Б"),
        ])])
        self.assertEqual(len(frame), 1)

    def test_same_price_and_full_description_is_deduplicated(self):
        frame = merge_rows([pd.DataFrame([
            self._row("https://alo.bg/123", "Едно и също пълно описание"),
            self._row("https://imot.bg/456", "Едно и също пълно описание"),
        ])])
        self.assertEqual(len(frame), 1)

    def test_same_prefix_but_different_full_description_is_kept(self):
        prefix = "Еднакви първи петдесет символа " * 2
        frame = merge_rows([pd.DataFrame([
            self._row("https://alo.bg/123", prefix + "различен край А"),
            self._row("https://imot.bg/456", prefix + "различен край Б"),
        ])])
        self.assertEqual(len(frame), 2)

    def test_same_seller_price_and_area_does_not_merge_different_ads(self):
        frame = merge_rows([pd.DataFrame([
            self._row("https://alo.bg/123", "Описание А"),
            self._row("https://imot.bg/456", "Описание Б"),
        ])])
        self.assertEqual(len(frame), 2)

    def test_missing_prices_do_not_make_identical_descriptions_duplicates(self):
        frame = merge_rows([pd.DataFrame([
            self._row("https://alo.bg/123", "Еднакво описание", price=""),
            self._row("https://imot.bg/456", "Еднакво описание", price=""),
        ])])
        self.assertEqual(len(frame), 2)


if __name__ == "__main__":
    unittest.main()
