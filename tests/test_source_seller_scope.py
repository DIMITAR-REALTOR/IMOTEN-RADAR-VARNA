import unittest

import pandas as pd

from scraper import IMOT_AGKIND_PASSES, OLX_SELLER_PASSES
from scripts.merge_scrape_partitions import site_is_complete


class SourceSellerScopeTests(unittest.TestCase):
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

    def test_olx_page_limit_expands_to_advertised_total(self):
        from scraper import olx_dynamic_page_limit
        self.assertEqual(olx_dynamic_page_limit(1200, 200, 40), 201)
        self.assertEqual(olx_dynamic_page_limit(4000, 200, 40), 201)

    def test_olx_page_limit_uses_observed_page_size(self):
        from scraper import olx_dynamic_page_limit
        self.assertEqual(olx_dynamic_page_limit(1200, 10, 30), 41)

    def test_olx_page_limit_unknown_total_uses_high_safety_ceiling(self):
        from scraper import olx_dynamic_page_limit
        self.assertEqual(olx_dynamic_page_limit(None, 200, 40), 2000)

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
