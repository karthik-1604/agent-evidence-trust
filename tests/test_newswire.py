from datetime import datetime, timezone

from aet.benchmark.newswire import parse_et, parse_listing, parse_release

LISTING = """
<div class="row newsCards">
  <a class="newsreleaseconsolidatelink display-outline w-100" href="/news-releases/acme-raises-40m-301.html">
    <div class="card"><h3><small>Nov 17, 2026, 08:00 ET</small> Acme Raises $40M Series B </h3>
    <p class="remove-outline">Acme today announced...</p></div>
  </a>
  <a class="newsreleaseconsolidatelink" href="/news-releases/no-date-302.html"><h3>No date here</h3></a>
</div>
"""

RELEASE = """
<html lang="en"><head><meta name="date" content="2026-11-17T13:00:00Z"></head>
<body><h1>Acme Raises $40M Series B</h1>
<section class="release-body container"><p>NEW YORK, Nov. 17, 2026 /PRNewswire/ --
<b>Acme</b> today announced a $40 million Series B led by Example Ventures.</p></section>
</body></html>
"""


def test_parse_et_converts_to_utc():
    # 08:00 EST (UTC-5) in November
    assert parse_et("Nov 17, 2026, 08:00 ET") == datetime(2026, 11, 17, 13, 0, tzinfo=timezone.utc)
    assert parse_et("08:00 ET") is None
    assert parse_et(None) is None


def test_parse_listing_skips_cards_without_timestamp():
    items = parse_listing(LISTING)
    assert len(items) == 1
    item = items[0]
    assert item.url == "https://www.prnewswire.com/news-releases/acme-raises-40m-301.html"
    assert item.title == "Acme Raises $40M Series B"
    assert item.summary.startswith("Acme today")


def test_parse_release_reads_utc_meta_and_body():
    r = parse_release("https://www.prnewswire.com/x.html", RELEASE)
    assert r is not None
    assert r.published_at == datetime(2026, 11, 17, 13, 0, tzinfo=timezone.utc)
    assert r.lang == "en"
    assert "$40 million Series B" in r.text
    assert "<b>" not in r.text


def test_parse_release_missing_body_returns_none():
    assert parse_release("u", "<html><head><meta name='date' content='2026-11-17T13:00:00Z'></head></html>") is None
