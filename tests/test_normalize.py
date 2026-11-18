from aet.common.normalize import answer_forms, contains_answer, norm, numeric_variants, url_key


def test_norm_strips_currency_and_separators():
    assert norm("$1,250,000 raised!") == "1250000 raised"
    assert norm("Acme’s 3.5% stake.") == "acme s 3.5 percent stake"


def test_numeric_variants_cover_common_money_forms():
    v = numeric_variants("$40 million")
    assert {"40 million", "40m", "40000000"} <= v


def test_numeric_variants_decimal_billions():
    v = numeric_variants("1.2 billion")
    assert {"1.2 billion", "1.2bn", "1200 million", "1200000000"} <= v


def test_contains_answer_whole_token_only():
    assert contains_answer("The company raised $40M in Series B.", "$40 million")
    assert not contains_answer("It has 400 employees.", "40")
    assert contains_answer("Jane Doe joins as CFO", "jane doe")


def test_contains_answer_uses_aliases():
    assert contains_answer("appointed J. Smith as CTO", "John Smith", ["J. Smith"])


def test_answer_forms_never_empty_strings():
    assert "" not in answer_forms("  ", ["", "  "])


def test_url_key_ignores_scheme_www_query_and_slash():
    a = "https://www.prnewswire.com/news-releases/x-123.html?tc=eml"
    b = "http://prnewswire.com/news-releases/x-123.html/"
    assert url_key(a) == url_key(b)
