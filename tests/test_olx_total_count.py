import os
import unittest

from scraper import olx_total_count


class FakeLocator:
    def __init__(self, text):
        self._text = text

    def inner_text(self, timeout=5000):
        return self._text


class FakePage:
    def __init__(self, html):
        self._html = html

    def content(self, timeout=5000):
        return self._html

    def locator(self, selector):
        return FakeLocator(self._html)


class OlxTotalCountTests(unittest.TestCase):
    FIXTURE = os.path.join(
        os.path.dirname(__file__), "fixtures", "olx_prerendered_state.html"
    )

    def _page(self, html=None):
        if html is None:
            with open(self.FIXTURE, encoding="utf-8") as handle:
                html = handle.read()
        return FakePage(html)

    def test_reads_total_elements_from_real_olx_escaped_format(self):
        page = self._page()
        self.assertEqual(olx_total_count(page), 210)

    def test_invalid_json_returns_none_then_fallback(self):
        html = (
            '<html><body>показани 120 обяви общо</body>'
            '<script>window.__PRERENDERED_STATE__= "{not valid json";</script>'
        )
        page = self._page(html)
        self.assertEqual(olx_total_count(page), 120)

    def test_missing_totalelements_returns_none_then_fallback(self):
        html = (
            '<html><body>показани 55 обяви</body>'
            '<script>window.__PRERENDERED_STATE__= '
            '"{\\"listing\\":{\\"listing\\":{\\"pageNumber\\":0}}}";</script>'
        )
        page = self._page(html)
        self.assertEqual(olx_total_count(page), 55)

    def test_fallback_to_visible_text(self):
        html = "<html><body>показани 77 обяви общо</body></html>"
        page = self._page(html)
        self.assertEqual(olx_total_count(page), 77)

    def test_no_count_anywhere_returns_none(self):
        html = "<html><body>няма обяви</body></html>"
        page = self._page(html)
        self.assertIsNone(olx_total_count(page))

    def test_listing_listing_totalelements_takes_priority(self):
        html = (
            '<html><body>показани 999 обяви</body>'
            '<script>window.__PRERENDERED_STATE__= '
            '"{\\"listing\\":{\\"listing\\":{\\"pageNumber\\":0,'
            '\\"totalElements\\":210,\\"visibleElements\\":210},'
            '\\"other\\":{\\"totalElements\\":999}}}";</script>'
        )
        page = self._page(html)
        self.assertEqual(olx_total_count(page), 210)
