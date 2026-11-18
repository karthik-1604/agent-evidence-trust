"""Parsing tests use small hand-written responses shaped like each vendor's documented format."""
from aet.benchmark.vendors import Exa, Serper, Tavily, config_hash


def test_tavily_parse_and_cost():
    raw = {"results": [{"url": "https://a.com/x", "title": "A", "content": "Acme raised $40M", "published_date": "2026-11-17"},
                       {"url": "https://b.com/y", "title": "B", "content": "other"}],
           "usage": {"credits": 1}}
    res = Tavily().parse(raw)
    assert [r["rank"] for r in res] == [1, 2]
    assert res[0]["snippet"] == "Acme raised $40M"
    assert res[1]["published_date"] is None
    usage, usd = Tavily().cost(raw)
    assert usage == {"credits": 1} and abs(usd - 0.008) < 1e-12


def test_exa_joins_highlights_and_reads_cost():
    raw = {"results": [{"url": "https://a.com", "title": None, "highlights": ["first part", "second part"],
                        "publishedDate": "2026-11-17T00:00:00.000Z"}],
           "costDollars": {"total": 0.007}}
    res = Exa().parse(raw)
    assert res[0]["snippet"] == "first part … second part"
    assert res[0]["title"] == ""
    assert Exa().cost(raw)[1] == 0.007


def test_serper_parse_organic_only():
    raw = {"organic": [{"link": "https://a.com", "title": "A", "snippet": "s", "position": 1}],
           "peopleAlsoAsk": [{"question": "ignored"}], "credits": 1}
    res = Serper().parse(raw)
    assert len(res) == 1 and res[0]["url"] == "https://a.com"
    assert Serper().cost(raw) == ({"credits": 1}, 0.001)


def test_missing_fields_do_not_crash():
    assert Tavily().parse({}) == [] and Exa().parse({"results": None}) == [] and Serper().parse({}) == []
    assert Exa().cost({}) == ({}, None)


def test_config_hash_is_stable():
    assert config_hash(Tavily()) == config_hash(Tavily())
    assert config_hash(Tavily()) != config_hash(Serper())
