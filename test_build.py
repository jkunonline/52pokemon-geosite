import unittest
from build import decode, merge

# One legacy category "old" with keyword "abc".
BASE = bytes.fromhex("00 01 03 6f6c64 00 01 02 03 616263")


class MergeTests(unittest.TestCase):
    def test_preservation_and_boundaries(self):
        stream = {"stream-test": ["a.com"]}
        db = merge(BASE, stream)
        groups = decode(db)
        self.assertEqual(groups["old"], (1, b"\x02\x03abc"))
        self.assertEqual(groups["stream-test"], (2, b"\x00\x05a.com\x01\x06.a.com"))
        self.assertEqual(db, merge(BASE, stream))
        with self.assertRaises(ValueError):
            merge(db, stream)

    def test_reject_corrupt_input(self):
        for db in (BASE[:-1], b"\1" + BASE[1:], BASE + b"?", BASE[:6] + b"\1" + BASE[7:]):
            with self.assertRaises(ValueError):
                decode(db)
