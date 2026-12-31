import unittest

from scraper import extract_phone_data, reveal_phone


class Element:
    def __init__(self, text):
        self.text = text

    def get_attribute(self, name):
        return None

    def inner_text(self):
        return self.text


class Page:
    def __init__(self, seller, body):
        self.seller, self.body = seller, body

    def query_selector_all(self, selector):
        return [Element(self.seller)] if "seller-phone" in selector and self.seller else []

    def inner_text(self, selector):
        return self.body


class PhoneTests(unittest.TestCase):
    def test_formats(self):
        for text in ("0888 123 456", "+359 888 123 456", "00359888123456",
                     "+359 (0) 888 123 456", "0888 123 456 2 стаи"):
            self.assertEqual(extract_phone_data(text)["normalized"], "+359888123456", text)

    def test_zero_one_is_not_a_phone(self):
        self.assertEqual(extract_phone_data("ID 0123456789")["normalized"], "")

    def test_seller_number_wins_over_page_number(self):
        page = Page("0888 123 456", "Поддръжка 0899 111 222")
        self.assertEqual(reveal_phone(page)["normalized"], "+359888123456")


if __name__ == "__main__":
    unittest.main()
