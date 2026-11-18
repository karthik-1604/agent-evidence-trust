from aet.benchmark.score import prn_id, score_trial, source_match, title_match

SRC = {"url": "https://www.prnewswire.com/news-releases/sterilance-medical-launches-bgm-partnership-initiative-302943087.html",
       "title": "Sterilance Medical Launches BGM Partnership Initiative Featuring NanoSense Lancing System",
       "company": "Sterilance Medical"}
Q = {"question_id": "q1", "gold_answer": "five", "aliases": ["5"], "source": SRC}


def test_prn_id_shared_by_translation():
    pl = "https://www.prnewswire.com/pl/komunikat-prasowy/sterilance-medical-launches-bgm-partnership-initiative-302943087.html"
    assert prn_id(pl) == prn_id(SRC["url"]) == "302943087"
    assert prn_id("https://example.com/news-302943087.html") is None


def test_source_match_kinds():
    assert source_match({"url": SRC["url"] + "?tc=eml"}, SRC) == "exact"
    assert source_match({"url": "https://www.prnewswire.com/pl/komunikat-prasowy/x-302943087.html"}, SRC) == "same_release"
    synd = {"url": "https://finance.example.com/news/abc", "title": "Sterilance Medical Launches BGM Partnership Initiative Featuring NanoSense Lancing System"}
    assert source_match(synd, SRC) == "syndicated"
    assert source_match({"url": "https://other.com/x", "title": "Nanoparticle synthesis methods"}, SRC) is None


def test_title_match_needs_enough_tokens():
    assert not title_match("Acme news", "Acme news")
    assert title_match("Acme Robotics Raises $40M Series B Led by Example", "Acme Robotics raises $40M Series B led by Example Ventures")


def _trial(results):
    return {"question_id": "q1", "vendor": "v", "run_label": "r1", "status": "ok", "results": results}


def test_bare_number_needs_anchor():
    unrelated = {"rank": 1, "url": "https://a.com", "title": "Nanoparticle synthesis", "snippet": "Step 5 of the sol-gel process"}
    row = score_trial(_trial([unrelated]), Q)
    assert row["answer_recall_raw@10"] == 1      # "5" matched by accident
    assert row["answer_recall@10"] == 0          # but no mention of the company: not counted


def test_anchored_answer_and_source_ranks():
    results = [
        {"rank": 1, "url": "https://a.com", "title": "Unrelated", "snippet": "nothing"},
        {"rank": 2, "url": "https://www.prnewswire.com/pl/komunikat-prasowy/x-302943087.html",
         "title": "Sterilance Medical launches", "snippet": "Sterilance Medical cuts preparation from nine steps to five."},
    ]
    row = score_trial(_trial(results), Q)
    assert row["first_source_rank"] == 2 and row["first_answer_rank"] == 2
    assert row["source_hit@1"] == 0 and row["source_hit@5"] == 1
    assert row["source_hit_strict@10"] == 0      # translation, not the exact URL
    assert row["answer_recall@1"] == 0 and row["answer_recall@5"] == 1


def test_failed_trial_scores_as_miss():
    row = score_trial({"question_id": "q1", "vendor": "v", "status": "error", "results": []}, Q)
    assert row["n_results"] == 0 and row["answer_recall@10"] == 0 and row["source_hit@10"] == 0
