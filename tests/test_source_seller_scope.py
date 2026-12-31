import unittest

import pandas as pd

from scraper import IMOT_AGKIND_PASSES, OLX_SELLER_PASSES
from scripts.merge_scrape_partitions import site_is_complete


class SourceSellerScopeTests(unittest.TestCase):
    """Source scope and OLX pagination regression tests."""

    def olx_report(self, passes=None):
        return {
            "sites": {
                "olx.bg": {
                    "status": "успешен",
                    "listings": 2,
                    "passes": passes if passes is not None else {
                        "продажба/частно лице": {"stop_reason": "край на резултатите"},
                        "наем/частно лице": {"stop_reason": "край на резултатите"},
                    },
                    "agency_coverage": {
                        "продажба": {"verified": False},
                        "наем": {"verified": False},
                    },
                }
            }
        }

    def olx_frame(self):
        return pd.DataFrame({
            "Източник": ["https://www.olx.bg/nedvizhimi-imoti/prodazhbi/varna/d-123"]
        })

    def test_olx_seller_passes_are_private_only(self):
        self.assertEqual(OLX_SELLER_PASSES, (("private", "частно лице"),))

    def test_olx_completion_uses_private_passes_not_agency_coverage(self):
        self.assertTrue(site_is_complete(self.olx_report(), "olx.bg", self.olx_frame()))

    def test_olx_completion_requires_both_private_deal_passes(self):
        report = self.olx_report({
            "продажба/частно лице": {"stop_reason": "край на резултатите"},
        })
        self.assertFalse(site_is_complete(report, "olx.bg", self.olx_frame()))

    def test_olx_completion_rejects_agency_passes(self):
        report = self.olx_report({
            "продажба/частно лице": {"stop_reason": "край на резултатите"},
            "наем/частно лице": {"stop_reason": "край на резултатите"},
            "продажба/агенция": {"stop_reason": "край на резултатите"},
        })
        self.assertFalse(site_is_complete(report, "olx.bg", self.olx_frame()))

    def test_olx_pagination_stops_when_page_repeats(self):
        from scraper import olx_page_repeats
        links = {"https://www.olx.bg/d/nedvizhimi-imoti/d-123"}
        self.assertTrue(olx_page_repeats(links, set(links)))

    def test_olx_pagination_does_not_stop_on_new_page(self):
        from scraper import olx_page_repeats
        first = {"https://www.olx.bg/d/nedvizhimi-imoti/d-123"}
        second = {"https://www.olx.bg/d/nedvizhimi-imoti/d-456"}
        self.assertFalse(olx_page_repeats(first, second))

    def test_imot_bg_keeps_private_agency_and_investor_builder_passes(self):
        self.assertEqual(
            IMOT_AGKIND_PASSES,
            [
                (0, "частно лице", False),
                (2, "агенция", True),
                (4, "агенция", True),
            ],
        )


if __name__ == "__main__":
    unittest.main()
