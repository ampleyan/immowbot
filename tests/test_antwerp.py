import unittest

from src.antwerp import ANTWERP_POSTCODES, antwerp_postcodes, is_antwerp_postcode


class AntwerpTest(unittest.TestCase):
    def test_only_antwerp_postcodes_are_kept(self):
        self.assertEqual(antwerp_postcodes(["BE-2018", "9000", "2000", "2018"]), ["2018", "2000"])

    def test_nothing_requested_or_nothing_in_antwerp_means_all_of_antwerp(self):
        self.assertEqual(antwerp_postcodes(None), list(ANTWERP_POSTCODES))
        self.assertEqual(antwerp_postcodes(["9000", "1000"]), list(ANTWERP_POSTCODES))

    def test_postcode_check(self):
        self.assertTrue(is_antwerp_postcode("BE-2060"))
        self.assertFalse(is_antwerp_postcode("2800"))
        self.assertFalse(is_antwerp_postcode(""))
