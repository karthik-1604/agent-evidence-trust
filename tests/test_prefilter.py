from aet.benchmark.author import prefilter

EN = ("Acme Corp today announced that it has raised $40 million in a Series B round led by Example "
      "Ventures. The company will use the funding to expand its platform and to hire engineers in "
      "the United States and Europe. Acme serves more than 500 customers in the logistics sector, "
      "and its software is used by carriers to plan routes, track shipments and manage fleets. ") * 2

FR = ("Acme annonce aujourd'hui une levée de fonds de 40 millions de dollars menée par Example "
      "Ventures. L'entreprise utilisera ce financement pour développer sa plateforme et recruter des "
      "ingénieurs aux États-Unis et en Europe. Acme compte plus de 500 clients dans la logistique, "
      "et son logiciel est utilisé par les transporteurs pour planifier les itinéraires. ") * 2


def test_english_release_passes():
    assert prefilter("Acme Raises $40M Series B", EN) is None


def test_non_english_release_rejected_before_llm():
    assert prefilter("Acme lève 40 M$", FR) == "prefilter_not_english"


def test_law_firm_notice_rejected():
    assert prefilter("INVESTOR ALERT: Law Firm Announces Class Action Against Acme", EN) == "prefilter_legal_notice"


def test_short_text_rejected():
    assert prefilter("Acme update", "Short note.") == "prefilter_too_short"
