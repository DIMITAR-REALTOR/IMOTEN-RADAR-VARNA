import os
import tempfile
import unittest

import phone_blocklist as pb

KEY = "k" * 32
BLOCKED = {pb.fingerprint("+359888123456", KEY)}


class BlocklistTests(unittest.TestCase):
    def test_removes_only_blocked_number(self):
        self.assertEqual(pb.scrub("+359888123456 | +359899111222", BLOCKED, KEY), "+359899111222")
        self.assertEqual(pb.scrub("тел. 0899 111 222", BLOCKED, KEY), "тел. 0899 111 222")

    def test_file_keeps_rows_and_links_and_previews_first(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.csv")
            text = "Телефон,Източник\n0888 123 456,https://x.test/0888123456\n"
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            self.assertEqual(pb.scrub_file(path, BLOCKED, KEY, False), 1)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), text)
            pb.scrub_file(path, BLOCKED, KEY, True)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "Телефон,Източник\n,https://x.test/0888123456\n")


if __name__ == "__main__":
    unittest.main()
