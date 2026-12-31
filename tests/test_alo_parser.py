import unittest

from scraper import (
    classify_alo_seller,
    extract_alo_param,
    extract_alo_publisher,
    is_from_investor,
    to_eur,
)


class FakeElement:
    def __init__(self, text="", attrs=None, children=None, collections=None):
        self.text = text
        self.attrs = attrs or {}
        self.children = children or {}
        self.collections = collections or {}

    def inner_text(self):
        return self.text

    def get_attribute(self, name):
        return self.attrs.get(name)

    def query_selector(self, selector):
        return self.children.get(selector)

    def query_selector_all(self, selector):
        return self.collections.get(selector, [])


class FakeCard(FakeElement):
    pass


class AloParserTests(unittest.TestCase):
    def test_reads_price_from_new_ads_params_multi(self):
        price = FakeElement("309 900 €")
        param = FakeElement(
            "Цена: 309 900 €",
            attrs={"title": "Цена"},
            children={".price_nowrap": price},
        )
        card = FakeCard(collections={".ads-params-multi[title]": [param]})

        raw = extract_alo_param(card, "Цена")

        self.assertEqual(raw, "309 900 €")
        self.assertEqual(to_eur(raw), 309900)

    def test_reads_area_from_new_ads_params_multi(self):
        param = FakeElement("210 кв.м", attrs={"title": "Квадратура"})
        card = FakeCard(collections={".ads-params-multi[title]": [param]})

        self.assertEqual(extract_alo_param(card, "Квадратура"), "210 кв.м")

    def test_reads_rent_price_aliases(self):
        param = FakeElement("Месечен наем: 850 €", attrs={"title": "Месечен наем"})
        card = FakeCard(collections={".ads-params-multi[title]": [param]})
        self.assertEqual(extract_alo_param(card, "Цена"), "850 €")

    def test_reads_area_aliases(self):
        param = FakeElement("РЗП: 120 кв.м", attrs={"title": "РЗП"})
        card = FakeCard(collections={".ads-params-multi[title]": [param]})
        self.assertEqual(extract_alo_param(card, "Квадратура"), "120 кв.м")

    def test_keeps_compatibility_with_old_parameter_rows(self):
        label = FakeElement("Цена")
        value = FakeElement("180 000 €")
        row = FakeElement(children={
            ".ads-param-title": label,
            ".ads-params-cell": value,
        })
        card = FakeCard(collections={".ads-params-row": [row]})

        self.assertEqual(extract_alo_param(card, "Цена"), "180 000 €")

    def test_skips_vip_date_when_extracting_publisher(self):
        yesterday = FakeElement("вчера")
        fresh = FakeElement("от днес", attrs={"class": "ad-fresh"})
        publisher = FakeElement(
            collections={"span": [yesterday, fresh]},
            text="вчера\nот днес",
        )
        card = FakeCard(children={
            ".listvip-publisher, .listtop-publisher": publisher,
        })

        self.assertEqual(extract_alo_publisher(card), "")

    def test_extracts_company_publisher_before_freshness_label(self):
        company = FakeElement("WEST BUILDING")
        fresh = FakeElement("от днес", attrs={"class": "ad-fresh"})
        publisher = FakeElement(
            collections={"span": [company, fresh]},
            text="WEST BUILDING\nот днес",
        )
        card = FakeCard(children={
            ".listvip-publisher, .listtop-publisher": publisher,
        })

        self.assertEqual(extract_alo_publisher(card), "WEST BUILDING")

    def test_company_publisher_is_not_classified_as_private(self):
        self.assertEqual(
            classify_alo_seller("WEST BUILDING", "Продажба на апартаменти от строителна фирма"),
            "агенция",
        )

    def test_explicit_builder_signal_is_classified_as_business(self):
        self.assertEqual(
            classify_alo_seller("", "Продажба на апартаменти от строителна фирма"),
            "агенция",
        )

    def test_explicit_owner_signal_is_classified_as_private(self):
        self.assertEqual(
            classify_alo_seller("", "Директно от собственик. Продава се двустаен апартамент."),
            "частно лице",
        )

    def test_missing_seller_evidence_remains_unidentified(self):
        self.assertEqual(
            classify_alo_seller("", "Двустаен апартамент, Варна, ново строителство."),
            "неидентифициран",
        )

    def test_builder_signal_marks_listing_as_from_investor(self):
        self.assertTrue(
            is_from_investor("Продажба на апартаменти от строителна фирма", "WEST BUILDING")
        )


if __name__ == "__main__":
    unittest.main()
