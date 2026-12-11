"""Edge cases for the --since duration parser."""

import datetime as dt
import unittest

from rssdigest.core import parse_since


class SinceEdgeCaseTest(unittest.TestCase):
    def test_minutes(self):
        self.assertEqual(parse_since('90m'), dt.timedelta(minutes=90))

    def test_days(self):
        self.assertEqual(parse_since('3d'), dt.timedelta(days=3))

    def test_whitespace_is_trimmed(self):
        self.assertEqual(parse_since(' 12h '), dt.timedelta(hours=12))

    def test_bad_unit_rejected(self):
        with self.assertRaises(ValueError):
            parse_since('12s')

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            parse_since('-3h')


if __name__ == '__main__':
    unittest.main()
