# rssdigest-cli

RSS and Atom items land in one Markdown file, newest first. The sqlite
seen table means a second run in the same hour prints nothing instead of
the same ten links.

## Behaviour

- feed list is plain text, one URL or local path per line, `#` starts a comment
- RSS 2.0 `<item>` and Atom `<entry>` both parse
- `--since` takes `m`, `h`, `d`, `w`; `90m`, `24h`, `7d`
- dedupe key is `link|title` lowercased then sha1, so a rewritten summary does not resurface an item
- date parsing tries RFC 822 first, then ISO 8601; anything else drops the item
- output is capped by `--limit` (40 by default), applied after dedupe
- exit 2 on a bad duration, a missing feed list, or `--limit` below 1

## Usage

    python -m rssdigest.cli feeds.txt --since 24h --out digest.md

`feeds.txt`:

    # archive blogs
    https://lwn.net/headlines/rss
    ./fixtures/archive.xml

Digest shape:

    # RSS digest

    _2024-05-02 12:00 UTC - 2 new item(s)_

    ## [Rotating tar archives](https://lwn.net/a)

    - feed: ./fixtures/archive.xml
    - published: 2024-05-02 09:00 UTC
    - Keep the last seven tarballs.

## Caveats

- undated items are skipped, not queued for later
- the sqlite file is never pruned; delete it to re-read old items
- fetch is a plain urlopen with a 10s timeout, no retries and no ETag cache

## Tests

    python -m unittest discover -s tests -v
