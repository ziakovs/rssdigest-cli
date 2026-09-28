"""Unit tests for parsing, dedupe and CLI behaviour."""

import datetime as dt
import tempfile
import unittest
from pathlib import Path

from rssdigest.cli import build_parser, run
from rssdigest.core import (
    FeedError,
    Item,
    SeenStore,
    parse_document,
    parse_since,
    render_digest,
    within_window,
)

NOW = dt.datetime(2024, 5, 2, 12, 0, tzinfo=dt.timezone.utc)

RSS = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>Archive notes</title>
<item><title>Rotating tar archives</title><link>https://lwn.net/a</link>
<pubDate>Thu, 02 May 2024 09:00:00 GMT</pubDate>
<description>Keep the last seven tarballs.</description></item>
<item><title>Old entry</title><link>https://lwn.net/b</link>
<pubDate>Mon, 01 Jan 2024 09:00:00 GMT</pubDate></item>
<item><title>Undated note</title><link>https://lwn.net/d</link></item>
</channel></rss>"""

ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Log archive</title>
<entry><title>Cold storage notes</title>
<link rel="alternate" href="https://lwn.net/c"/>
<published>2024-05-02T08:30:00Z</published>
<summary>Indexes move to object storage.</summary></entry>
</feed>"""


class ParseSinceTest(unittest.TestCase):
    def test_hours(self):
        self.assertEqual(parse_since('24h'), dt.timedelta(hours=24))

    def test_weeks(self):
        self.assertEqual(parse_since('2w'), dt.timedelta(days=14))

    def test_rejects_plain_number(self):
        with self.assertRaises(ValueError):
            parse_since('24')

    def test_rejects_zero(self):
        with self.assertRaises(ValueError):
            parse_since('0h')


class ParseDocumentTest(unittest.TestCase):
    def test_undated_rss_items_are_dropped(self):
        items = parse_document(RSS, 'archive.xml')
        self.assertEqual([item.title for item in items], ['Rotating tar archives', 'Old entry'])

    def test_atom_entry(self):
        items = parse_document(ATOM, 'atom.xml')
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].link, 'https://lwn.net/c')
        self.assertEqual(items[0].published.tzinfo, dt.timezone.utc)

    def test_broken_xml_raises(self):
        with self.assertRaises(FeedError):
            parse_document('<rss><channel>', 'broken.xml')

    def test_fingerprint_ignores_case(self):
        first = Item('a', 'Rotating Tar', 'HTTPS://lwn.net/a', NOW)
        second = Item('b', 'rotating tar', 'https://lwn.net/a', NOW)
        self.assertEqual(first.fingerprint, second.fingerprint)


class WindowTest(unittest.TestCase):
    def test_since_cuts_old_items(self):
        fresh = Item('f', 'Fresh', 'https://lwn.net/f', NOW - dt.timedelta(hours=2))
        stale = Item('f', 'Stale', 'https://lwn.net/s', NOW - dt.timedelta(days=2))
        self.assertEqual(within_window([fresh, stale], dt.timedelta(hours=24), NOW), [fresh])


class StoreTest(unittest.TestCase):
    def test_remembers_and_reports_new(self):
        item = Item('feed.xml', 'Rotating tar archives', 'https://lwn.net/a', NOW)
        with tempfile.TemporaryDirectory() as tmp:
            with SeenStore(Path(tmp) / 'seen.sqlite3') as store:
                self.assertTrue(store.is_new(item))
                store.remember([item])
                self.assertFalse(store.is_new(item))
                self.assertEqual(store.count(), 1)


class RenderTest(unittest.TestCase):
    def test_newest_first_and_limited(self):
        older = Item('feed.xml', 'Old entry', 'https://lwn.net/b', NOW - dt.timedelta(days=3))
        newer = Item('feed.xml', 'Rotating tar archives', 'https://lwn.net/a', NOW - dt.timedelta(hours=1), 'Keep seven.')
        text = render_digest([older, newer], 'Archive digest', NOW, limit=1)
        self.assertIn('# Archive digest', text)
        self.assertIn('Rotating tar archives', text)
        self.assertNotIn('Old entry', text)
        self.assertIn('1 new item(s)', text)

    def test_empty_window(self):
        self.assertIn('Nothing new', render_digest([], now=NOW))


class CliTest(unittest.TestCase):
    def _workspace(self, root: Path) -> Path:
        (root / 'archive.xml').write_text(RSS, encoding='utf-8')
        feeds = root / 'feeds.txt'
        feeds.write_text(f'# local fixture\n{root / "archive.xml"}\n', encoding='utf-8')
        return feeds

    def test_digest_written_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            feeds = self._workspace(root)
            out = root / 'digest.md'
            args = build_parser().parse_args([
                str(feeds), '--since', '48h', '--out', str(out),
                '--db', str(root / 'seen.sqlite3'), '--title', 'Archive digest',
            ])
            self.assertEqual(run(args, now=NOW), 0)
            text = out.read_text(encoding='utf-8')
            self.assertIn('# Archive digest', text)
            self.assertIn('Rotating tar archives', text)
            self.assertNotIn('Old entry', text)

    def test_second_run_reports_nothing_new(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            feeds = self._workspace(root)
            out = root / 'digest.md'
            argv = [str(feeds), '--since', '48h', '--out', str(out), '--db', str(root / 'seen.sqlite3')]
            self.assertEqual(run(build_parser().parse_args(argv), now=NOW), 0)
            self.assertEqual(run(build_parser().parse_args(argv), now=NOW), 0)
            self.assertIn('Nothing new in this window.', out.read_text(encoding='utf-8'))

    def test_missing_feed_list_exits_two(self):
        args = build_parser().parse_args(['/nonexistent/feeds.txt', '--db', ':memory:'])
        self.assertEqual(run(args, now=NOW), 2)

    def test_bad_duration_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            feeds = self._workspace(root)
            args = build_parser().parse_args([str(feeds), '--since', '24', '--db', str(root / 'seen.sqlite3')])
            self.assertEqual(run(args, now=NOW), 2)


if __name__ == '__main__':
    unittest.main()
