import os
import tempfile
import unittest

import radar_crypto as rc

KEY = "k" * 32


class CryptoTests(unittest.TestCase):
    def test_round_trip_and_wrong_key(self):
        blob = rc.encrypt("телефон 0888123456".encode(), KEY)
        self.assertNotIn(b"0888123456", blob)
        self.assertEqual(rc.decrypt(blob, KEY).decode(), "телефон 0888123456")
        with self.assertRaises(Exception):
            rc.decrypt(blob, "x" * 32)

    def test_seal_is_stable_and_keeps_original(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.csv")
            with open(path, "w") as handle:
                handle.write("data")
            self.assertEqual(rc.seal([path], KEY), 1)
            self.assertEqual(rc.seal([path], KEY), 0)
            self.assertTrue(os.path.exists(path))

    def test_pack_unpack(self):
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, "cp", "olx_bg")
            os.makedirs(source)
            with open(os.path.join(source, "a.jsonl"), "w") as handle:
                handle.write("{}")
            out = os.path.join(folder, "p.sealed")
            self.assertEqual(rc.pack(out, [os.path.join(folder, "cp")], KEY), 1)
            rc.unpack(out, os.path.join(folder, "restored"), KEY)
            self.assertTrue(os.path.exists(os.path.join(folder, "restored", "olx_bg", "a.jsonl")))


if __name__ == "__main__":
    unittest.main()
