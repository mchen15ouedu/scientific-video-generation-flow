"""The Research Brief: `research write P### <brief.json>` checks Claude's brief and
writes it into the Production Doc; `research park` Parks a Question the evidence
can't support.

Papers are checked against OpenAlex (faked here) so a DOI that does not exist,
or an open-access status that is wrong, is caught before anything is written.
"""

import json
from pathlib import Path

import pytest
from fake_web import body_response
from research_samples import brief_works, paper_pdf, valid_brief
from samples import doc_of, handle_sample_inbox, sections
from script_samples import approve_style_guide, valid_script, write_script


@pytest.fixture
def p001(workspace, openalex):
    """P001 'Why do rivers meander?' exists, and OpenAlex knows the brief's papers."""
    handle_sample_inbox(workspace)
    openalex.add(*brief_works())
    return workspace


def write_brief(workspace, brief, code="P001"):
    path = workspace.root / "brief.json"
    path.write_text(json.dumps(brief), encoding="utf-8")
    return workspace.run("research", "write", code, str(path))


def research_brief(workspace, code="P001") -> str:
    return sections(doc_of(workspace, code))["Research Brief"]


def test_a_valid_brief_replaces_the_placeholder_and_leaves_the_other_sections_alone(p001):
    before = sections(doc_of(p001, "P001"))

    result = write_brief(p001, valid_brief())

    assert result.exit_code == 0, result.err
    after = sections(doc_of(p001, "P001"))
    assert list(after) == ["Ideas", "Research Brief", "Timed Script"]
    assert after["Ideas"] == before["Ideas"]
    assert after["Timed Script"] == before["Timed Script"]
    assert not after["Research Brief"].startswith("_Placeholder:")
    assert p001.run("status", "P001").json()["research"]["sources"] == 5


def test_a_doc_the_creator_saved_with_crlf_line_endings_keeps_them_and_the_other_sections(p001):
    doc = Path(p001.run("status", "P001").json()["doc"])
    crlf = doc.read_bytes().replace(b"\n", b"\r\n") + b"My own note at the end.\r\n"
    doc.write_bytes(crlf)
    head, tail = crlf.split(b"## Research Brief\r\n")[0], crlf.split(b"## Timed Script\r\n")[1]

    write_brief(p001, valid_brief())

    written = doc.read_bytes()
    assert written.startswith(head + b"## Research Brief\r\n")
    assert written.endswith(b"## Timed Script\r\n" + tail)
    assert b"\n" not in written.replace(b"\r\n", b"")


def test_each_source_shows_its_id_type_finding_link_and_open_access_status(p001):
    write_brief(p001, valid_brief())

    brief = research_brief(p001)

    assert (
        "**S1** · Paper · Ruiz, A. & Ito, B. (2020). Meander migration rates in alluvial rivers. Earth Surface Dynamics.\n"
        "- Finding: Bends on rivers with bare banks move sideways about twice as fast as bends held by roots.\n"
        "- Link: https://doi.org/10.5194/esurf-8-1-2020\n"
        "- Open access: gold, open copy at https://esurf.copernicus.org/articles/8/1/2020/esurf-8-1-2020.pdf. "
        "Full text not read; finding from the abstract or summary."
    ) in brief
    assert "- Open access: closed. Full text not read; finding from the abstract or summary." in brief
    assert "**S4** · Agency report · U.S. Geological Survey (2019)." in brief
    assert "- Open access: public agency publication." in brief
    assert "**S5** · Agency dataset ·" in brief


def test_the_claims_table_maps_each_claim_to_source_ids(p001):
    write_brief(p001, valid_brief())

    brief = research_brief(p001)

    assert (
        "| # | Claim | Sources |\n"
        "|---|---|---|\n"
        "| 1 | River bends migrate as the outer bank erodes and the inner bank builds up. | S1, S4 |\n"
        "| 2 | Bare banks let bends migrate faster than banks held by plant roots. | S1, S3 |\n"
    ) in brief


def test_what_the_evidence_doesnt_say_lists_limits_disagreements_and_open_questions(p001):
    write_brief(p001, valid_brief())

    brief = research_brief(p001)

    assert (
        "### What the evidence doesn't say\n"
        "\n"
        "**Limits**\n"
        "\n"
        "- Most migration rates come from a few dozen well-studied rivers.\n"
        "\n"
        "**Disagreements**\n"
        "\n"
        "- How much plants slowed rivers differs by a factor of two between S1 and S3.\n"
        "\n"
        "**Open questions**\n"
        "\n"
        "- How will bigger floods change migration rates?"
    ) in brief


def test_the_question_chain_lists_each_sub_question_in_order_with_the_sources_that_answer_it(p001):
    write_brief(p001, valid_brief())

    brief = research_brief(p001)

    assert (
        "### The question chain\n"
        "\n"
        "_Planned before searching: each sub-question, in order, with the Sources that answer it._\n"
        "\n"
        "1. Why does water wear away the outside of a bend? _(the mechanism; S4, S1)_\n"
        "2. What would it take for a bend to stop growing? _(what it would take; S2)_\n"
        "3. Don't plant roots hold riverbanks in place? _(a viewer's objection; S1, S3)_\n"
        "4. How far can a bend move in a lifetime? _(a consequence; S5)_\n"
    ) in brief
    assert brief.index("### The question chain") < brief.index("### Sources")


def test_a_sub_question_no_source_answers_becomes_a_limit(p001):
    brief = valid_brief()
    brief["chain"].insert(4, {"question": "Do rivers on other planets bend the same way?", "kind": "consequence",
                              "sources": [], "no_source_found": True})

    result = write_brief(p001, brief)

    assert result.exit_code == 0, result.err
    text = research_brief(p001)
    assert "5. Do rivers on other planets bend the same way? _(a consequence; no Source found)_" in text
    assert (
        "**Limits**\n"
        "\n"
        "- Most migration rates come from a few dozen well-studied rivers.\n"
        "- No Source found: Do rivers on other planets bend the same way?\n"
    ) in text
    recorded = json.loads((p001.content / "productions" / "P001" / "research-brief.json").read_text(encoding="utf-8"))
    assert recorded["chain"][4]["no_source_found"] is True


def with_hypotheses(brief):
    """The creator's Idea guessed three things; research tested each one as a link of the chain,
    planned before the Reveal (link 8)."""
    brief["chain"][4:4] = [
        {"question": "Do rivers bend because the ground under them is uneven?", "kind": "hypothesis",
         "sources": ["S4"], "verdict": "contradicted"},
        {"question": "Do plants slow how fast bends move?", "kind": "hypothesis", "sources": ["S3"],
         "verdict": "supported"},
        {"question": "Do bigger floods make bends move faster?", "kind": "hypothesis", "sources": [],
         "no_source_found": True, "verdict": "untested"},
    ]
    return brief


def test_each_of_the_creators_hypotheses_gets_a_verdict_shown_near_the_top_of_the_doc(p001):
    result = write_brief(p001, with_hypotheses(valid_brief()))

    assert result.exit_code == 0, result.err
    brief = research_brief(p001)
    assert (
        "### Your hypotheses\n"
        "\n"
        "_Each hypothesis in your Idea, tested against the Sources before the script._\n"
        "\n"
        "- **Contradicted.** Do rivers bend because the ground under them is uneven? _Sources: S4._\n"
        "- **Supported.** Do plants slow how fast bends move? _Sources: S3._\n"
        "- **Untested.** Do bigger floods make bends move faster? _No Source found._\n"
    ) in brief
    assert brief.index("### Your hypotheses") < brief.index("### The question chain") < brief.index("### Sources")
    assert "5. Do rivers bend because the ground under them is uneven? _(your hypothesis; S4)_" in brief


def test_an_idea_with_no_hypothesis_says_so(p001):
    write_brief(p001, valid_brief())

    assert "### Your hypotheses\n\n_Your Idea states no hypothesis to test._" in research_brief(p001)


def test_the_reveal_is_a_link_of_the_chain_and_is_shown_near_the_top_of_the_doc(p001):
    result = write_brief(p001, valid_brief())

    assert result.exit_code == 0, result.err
    brief = research_brief(p001)
    assert (
        "### The Reveal\n"
        "\n"
        "_The belief a viewer likely holds that the evidence corrects. The script sets it up, lands the correction "
        "in a few lines of its own and closes on it._\n"
        "\n"
        "- **You'd think:** A river bends to go around rocks and hills in its way.\n"
        "- **The evidence:** Bends grow on their own: fast water wears away the outer bank while sand builds up "
        "inside. _Sources: S4, S1._\n"
    ) in brief
    assert brief.index("### Your hypotheses") < brief.index("### The Reveal") < brief.index("### The question chain")
    assert "5. Do rivers bend to get around rocks and hills in their way? _(the Reveal; S4, S1)_" in brief
    recorded = json.loads((p001.content / "productions" / "P001" / "research-brief.json").read_text(encoding="utf-8"))
    assert recorded["chain"][4]["belief"] == "A river bends to go around rocks and hills in its way."
    assert result.json()["reveal"] == {
        "belief": "A river bends to go around rocks and hills in its way.",
        "correction": "Bends grow on their own: fast water wears away the outer bank while sand builds up inside.",
        "sources": ["S4", "S1"],
    }


def test_a_brief_that_found_no_reveal_says_why_as_a_limit_and_leaves_going_ahead_to_the_creator(p001):
    brief = valid_brief()
    reveal = brief["chain"][4]
    del reveal["belief"], reveal["correction"]
    reveal["no_reveal"] = "The Sources agree with what a viewer would assume about bends."

    result = write_brief(p001, brief)

    assert result.exit_code == 0, result.err
    text = research_brief(p001)
    assert (
        "### The Reveal\n"
        "\n"
        "**No Reveal found.** The Sources agree with what a viewer would assume about bends. You decide whether to "
        "go ahead without one: the Timed Script will say so, and your Script Approval is your yes.\n"
    ) in text
    assert "5. Do rivers bend to get around rocks and hills in their way? _(the Reveal; S4, S1)_" in text
    assert "- No Reveal found: The Sources agree with what a viewer would assume about bends.\n" in text
    assert result.json()["reveal"] == {"none_found": "The Sources agree with what a viewer would assume about bends."}


def agency_source(number: int) -> dict:
    return {
        "id": f"S{number}",
        "type": "agency-report",
        "citation": f"NOAA (2022). River report {number}.",
        "link": f"https://www.noaa.gov/reports/{number}",
        "open_access": "public",
        "full_text_read": False,
        "finding": f"Report {number} measured river bends.",
    }


def only_four_sources(brief):
    brief["sources"].pop()
    brief["claims"].pop()


def sixteen_sources(brief):
    brief["sources"] += [agency_source(n) for n in range(6, 17)]
    brief["claims"].append({"claim": "Many agencies measure bends.", "sources": [f"S{n}" for n in range(6, 17)]})


def news_story_as_source(brief):
    brief["sources"][3]["type"] = "news"


def preprint_type(brief):
    brief["sources"][1]["type"] = "preprint"


def source_link_on_a_news_site(brief):
    brief["sources"][3]["link"] = "https://www.nytimes.com/2026/11/20/climate/rivers.html"


def source_link_on_social_media(brief):
    brief["sources"][4]["link"] = "https://x.com/someagency/status/123"


def agency_report_on_a_site_that_is_not_an_agencys(brief):
    brief["sources"][3]["link"] = "https://www.riverfacts.org/reports/mississippi-bends"


def agency_dataset_on_a_university_site(brief):
    brief["sources"][4]["link"] = "https://hydro.example.edu/data/mississippi-channels"


def duplicate_source_id(brief):
    brief["sources"][2]["id"] = "S2"


def source_id_not_in_the_s_number_form(brief):
    brief["sources"][2]["id"] = "Ref-3"


def claim_cites_an_unknown_source(brief):
    brief["claims"][1]["sources"] = ["S1", "S9"]


def claim_cites_a_news_peg(brief):
    brief["claims"][0]["sources"] = ["S1", "N1"]


def claim_cites_a_trend_source(brief):
    brief["claims"][0]["sources"] = ["S1", "T1"]  # spec 59: the Trend check's trend sources are never evidence


def claim_cites_nothing(brief):
    brief["claims"][2]["sources"] = []


def source_supports_no_claim(brief):
    brief["claims"].pop()  # the only claim citing S5


def no_claims(brief):
    brief["claims"] = []


def unknown_open_access_status(brief):
    brief["sources"][0]["open_access"] = "open"


def missing_open_access_status(brief):
    del brief["sources"][4]["open_access"]


def paper_called_a_public_agency_publication(brief):
    brief["sources"][0]["open_access"] = "public"


def open_paper_without_its_open_copy(brief):
    del brief["sources"][1]["oa_url"]


def agency_copy_named_instead_of_its_address(brief):
    brief["sources"][3]["oa_url"] = "Montana state copy"


def closed_paper_marked_as_read_in_full(brief):
    brief["sources"][2]["full_text_read"] = True


def paper_marked_read_but_never_fetched(brief):
    brief["sources"][0]["full_text_read"] = True


def paper_without_a_doi(brief):
    del brief["sources"][0]["doi"]


def agency_report_without_a_link(brief):
    del brief["sources"][3]["link"]


def finding_on_two_lines(brief):
    brief["sources"][1]["finding"] = "Loops get cut off.\nThen they become lakes."


def doi_unknown_to_openalex(brief):
    brief["sources"][1]["doi"] = "10.1000/made-up-doi"


def open_access_status_differs_from_openalex(brief):
    brief["sources"][0]["open_access"] = "green"


def retracted_paper(brief):
    brief["sources"][1]["doi"] = "10.1000/retracted-meanders"


def preprint_posing_as_a_paper(brief):
    brief["sources"][1]["doi"] = "10.31223/x5meander"


def no_limits(brief):
    brief["evidence_gaps"]["limits"] = []


def no_open_questions(brief):
    brief["evidence_gaps"]["open_questions"] = []


def blank_gap_item(brief):
    brief["evidence_gaps"]["limits"].append("  ")


def chain_link_with_no_source_and_no_note(brief):
    brief["chain"][2]["sources"] = []  # a sub-question with neither Source IDs nor "no Source found"


def chain_of_one_link(brief):
    del brief["chain"][1:]


def chain_link_not_a_question(brief):
    brief["chain"][0]["question"] = "Water wears away the outside of a bend."


def chain_link_of_an_unknown_kind(brief):
    brief["chain"][1]["kind"] = "background"


def chain_link_cites_an_unknown_source(brief):
    brief["chain"][3]["sources"] = ["S7"]


def chain_link_cites_a_news_peg(brief):
    brief["chain"][3]["sources"] = ["N1"]


def chain_link_with_sources_and_no_source_found(brief):
    brief["chain"][1]["no_source_found"] = True


def hypothesis_without_a_verdict(brief):
    del with_hypotheses(brief)["chain"][4]["verdict"]


def hypothesis_with_an_unknown_verdict(brief):
    with_hypotheses(brief)["chain"][5]["verdict"] = "partly"


def supported_hypothesis_with_no_source(brief):
    with_hypotheses(brief)["chain"][5].update(sources=[], no_source_found=True)


def untested_hypothesis_with_sources(brief):
    with_hypotheses(brief)["chain"][4]["verdict"] = "untested"


def verdict_on_a_link_that_is_not_a_hypothesis(brief):
    brief["chain"][0]["verdict"] = "supported"


def brief_without_a_reveal(brief):
    del brief["chain"][4]  # no link looks for the belief the evidence corrects, and none says why not


def reveal_without_its_correction(brief):
    del brief["chain"][4]["correction"]


def reveal_and_a_reason_none_was_found(brief):
    brief["chain"][4]["no_reveal"] = "Viewers hold no belief about bends."


def reveal_whose_correction_no_source_shows(brief):
    brief["chain"][4].update(sources=[], no_source_found=True)


def belief_on_two_lines(brief):
    brief["chain"][4]["belief"] = "A river bends\naround rocks."


def two_reveals(brief):
    brief["chain"].append({**brief["chain"][4], "question": "Isn't a meander just a lazy river?"})


def belief_on_a_link_that_is_not_the_reveal(brief):
    brief["chain"][0]["belief"] = "Water is lazy."


def news_peg_labelled_like_a_source(brief):
    brief["news_pegs"][0]["id"] = "S6"


def news_peg_without_a_web_address(brief):
    brief["news_pegs"][0]["url"] = "Example News, page 4"


def news_peg_date_not_iso(brief):
    brief["news_pegs"][0]["date"] = "Nov 20"


def assert_refused_and_nothing_written(workspace, result, *expected_in_error):
    assert result.exit_code == 1
    for text in expected_in_error:
        assert text in result.err
    assert research_brief(workspace).startswith("_Placeholder:")
    assert workspace.run("status", "P001").json()["research"] is None


@pytest.mark.parametrize(
    "change, expected_in_error",
    [
        (only_four_sources, ["4 Sources", "5", "Park"]),
        (sixteen_sources, ["16 Sources", "15"]),
        (news_story_as_source, ["S4", "news_pegs"]),
        (preprint_type, ["S2", "paper, agency-report, agency-dataset"]),
        (source_link_on_a_news_site, ["S4", "www.nytimes.com", "News Peg"]),
        (source_link_on_social_media, ["S5", "x.com", "News Peg"]),
        (agency_report_on_a_site_that_is_not_an_agencys, ["S4", "www.riverfacts.org", "agency site"]),
        (agency_dataset_on_a_university_site, ["S5", "hydro.example.edu", "agency site"]),
        (duplicate_source_id, ["Source IDs must run S1 to S5 in order", "S1, S2, S2, S4, S5"]),
        (source_id_not_in_the_s_number_form, ["Source IDs must run S1 to S5 in order", "Ref-3"]),
        (claim_cites_an_unknown_source, ["claim 2", "S9", "not a Source"]),
        (claim_cites_a_news_peg, ["claim 1", "N1", "News Peg"]),
        (claim_cites_a_trend_source, ["claim 1", "T1", "a trend source from the Trend check", "never supports a claim"]),
        (claim_cites_nothing, ["claim 3", "no Source"]),
        (source_supports_no_claim, ["S5", "supports no claim"]),
        (no_claims, ["claims table is empty"]),
        (unknown_open_access_status, ["S1", "open_access", "gold, diamond, green, hybrid, bronze, closed"]),
        (missing_open_access_status, ["S5", "open_access"]),
        (paper_called_a_public_agency_publication, ["S1", "public"]),
        (open_paper_without_its_open_copy, ["S2", "oa_url"]),
        (agency_copy_named_instead_of_its_address, ["S4", "oa_url", "http or https"]),
        (closed_paper_marked_as_read_in_full, ["S3", "closed", "open-access copies"]),
        (paper_marked_read_but_never_fetched, ["S1", "research fetch"]),
        (paper_without_a_doi, ["S1", "DOI"]),
        (agency_report_without_a_link, ["S4", "link"]),
        (finding_on_two_lines, ["S2", "finding"]),
        (doi_unknown_to_openalex, ["S2", "10.1000/made-up-doi", "OpenAlex has no work"]),
        (open_access_status_differs_from_openalex, ["S1", "green", "OpenAlex says gold"]),
        (retracted_paper, ["S2", "retracted"]),
        (preprint_posing_as_a_paper, ["S2", "preprint", "peer-reviewed"]),
        (no_limits, ["limits", "at least one"]),
        (no_open_questions, ["open_questions", "at least one"]),
        (blank_gap_item, ["limits", "one non-empty line"]),
        (chain_link_with_no_source_and_no_note,
         ["chain link 3", "Don't plant roots hold riverbanks in place?", "no Source IDs", "no_source_found"]),
        (chain_of_one_link, ["question chain has 1 link", "at least 2"]),
        (chain_link_not_a_question, ["chain link 1", "ending in '?'"]),
        (chain_link_of_an_unknown_kind,
         ["chain link 2", "'background'", "condition, mechanism, objection, consequence, hypothesis"]),
        (chain_link_cites_an_unknown_source, ["chain link 4", "S7", "not a Source"]),
        (chain_link_cites_a_news_peg, ["chain link 4", "N1", "News Peg"]),
        (chain_link_with_sources_and_no_source_found, ["chain link 2", "not both"]),
        (hypothesis_without_a_verdict, ["chain link 5", "verdict", "supported, contradicted, untested"]),
        (hypothesis_with_an_unknown_verdict, ["chain link 6", "'partly'", "supported, contradicted, untested"]),
        (supported_hypothesis_with_no_source, ["chain link 6", "supported", "Source IDs"]),
        (untested_hypothesis_with_sources, ["chain link 5", "untested", "no Source"]),
        (verdict_on_a_link_that_is_not_a_hypothesis, ["chain link 1", "only a hypothesis"]),
        (brief_without_a_reveal, ["no Reveal", "kind reveal", "belief", "correction", "no_reveal"]),
        (reveal_without_its_correction, ["chain link 5", "the Reveal", "belief and correction", "no_reveal"]),
        (reveal_and_a_reason_none_was_found, ["chain link 5", "not both"]),
        (reveal_whose_correction_no_source_shows, ["chain link 5", "correction", "Sources that show it"]),
        (belief_on_two_lines, ["chain link 5", "belief", "one non-empty line"]),
        (two_reveals, ["2 Reveal links", "one belief"]),
        (belief_on_a_link_that_is_not_the_reveal, ["chain link 1", "only the Reveal link"]),
        (news_peg_labelled_like_a_source, ["News Peg IDs must run N1 to N1 in order", "S6"]),
        (news_peg_without_a_web_address, ["N1", "url"]),
        (news_peg_date_not_iso, ["N1", "YYYY-MM-DD"]),
    ],
    ids=lambda value: getattr(value, "__name__", None),
)
def test_a_brief_that_breaks_a_rule_is_refused_and_nothing_is_written(p001, change, expected_in_error):
    brief = valid_brief()
    change(brief)

    result = write_brief(p001, brief)

    assert_refused_and_nothing_written(p001, result, *expected_in_error)


def test_an_agency_source_on_a_listed_agencys_own_host_is_accepted(p001):
    brief = valid_brief()
    brief["sources"][3].update(
        citation="US Army Corps of Engineers (2022). New York and New Jersey Harbor storm risk study.",
        link="https://www.usace.army.mil/Missions/Civil-Works/Project-Planning/nynjhats/",
    )

    result = write_brief(p001, brief)

    assert result.exit_code == 0, result.err


def test_an_agency_source_off_the_list_is_refused_with_where_the_list_lives(p001):
    brief = valid_brief()
    agency_report_on_a_site_that_is_not_an_agencys(brief)

    result = write_brief(p001, brief)

    assert_refused_and_nothing_written(
        p001, result, "www.riverfacts.org isn't on the agency site list (`AGENCY_DOMAINS` in media_pipeline/full_text.py)"
    )


@pytest.mark.parametrize(
    "brief, expected_in_error",
    [
        ([], "JSON object"),
        ({**valid_brief(), "summary": "Rivers bend."}, "unknown field 'summary'"),
        ({**valid_brief(), "sources": "S1, S2"}, "'sources' must be a list"),
        ({k: v for k, v in valid_brief().items() if k != "evidence_gaps"}, "'evidence_gaps' is missing"),
        ({**valid_brief(), "sources": [{**valid_brief()["sources"][0], "pages": "1-20"}] + valid_brief()["sources"][1:]},
         "S1: unknown field 'pages'"),
        ({**valid_brief(), "claims": [["S1"]]}, "claim 1 must be a JSON object"),
        ({k: v for k, v in valid_brief().items() if k != "chain"}, "'chain' is missing"),
        ({**valid_brief(), "chain": [{"question": "Why do bends grow?", "kind": "mechanism", "sources": [3]}]},
         "chain link 1: 'sources' must list Source IDs as text"),
    ],
    ids=["not-an-object", "unknown-field", "sources-not-a-list", "no-evidence-gaps", "unknown-source-field",
         "claim-not-an-object", "no-chain", "chain-source-not-text"],
)
def test_a_brief_that_is_not_the_expected_shape_is_refused_with_a_clear_message(p001, brief, expected_in_error):
    result = write_brief(p001, brief)

    assert_refused_and_nothing_written(p001, result, expected_in_error)


def test_a_source_read_in_full_through_research_fetch_is_shown_as_read(p001, web):
    web.route("esurf.copernicus.org", "/articles/", body_response(paper_pdf("Bare banks erode fast."), "application/pdf"))
    web.route("pubs.usgs.gov", "/fs/2019/3001/", body_response(b"<p>Water is fastest outside a bend.</p>", "text/html"))
    p001.run("research", "fetch", "P001", "--doi", "10.5194/esurf-8-1-2020")
    p001.run("research", "fetch", "P001", "--url", "https://pubs.usgs.gov/fs/2019/3001/")
    brief = valid_brief()
    brief["sources"][0]["full_text_read"] = True
    brief["sources"][3]["full_text_read"] = True

    result = write_brief(p001, brief)

    assert result.exit_code == 0, result.err
    text = research_brief(p001)
    assert "esurf-8-1-2020.pdf. Full text read." in text
    assert "- Open access: public agency publication. Full text read." in text


def test_an_agency_source_read_from_another_government_copy_shows_the_copy_read_beside_its_own_link(p001, web):
    mirror = "https://dnrc.mt.gov/docs/floodplain/usgs-fs-2019-3001.html"
    web.route("dnrc.mt.gov", "/docs/", body_response(b"<p>Water is fastest outside a bend.</p>", "text/html"))
    p001.run("research", "fetch", "P001", "--url", mirror)
    brief = valid_brief()
    brief["sources"][3].update(oa_url=mirror, full_text_read=True)

    result = write_brief(p001, brief)

    assert result.exit_code == 0, result.err
    assert (
        "- Link: https://pubs.usgs.gov/fs/2019/3001/\n"
        f"- Open access: public agency publication, copy at {mirror}. Full text read."
    ) in research_brief(p001)


def test_when_the_sources_agree_the_brief_says_no_disagreement_was_found(p001):
    brief = valid_brief()
    brief["evidence_gaps"]["disagreements"] = []

    write_brief(p001, brief)

    assert "**Disagreements**\n\n- None found among these Sources." in research_brief(p001)


CREATOR_PAPER_USED = "10.1029/2019WR026000"  # the brief's S2
CREATOR_PAPER_OFF_TOPIC = "10.5194/hess-25-1-2021"


@pytest.fixture
def creator_list(p001):
    (p001.content / "creator-papers.md").write_text(
        f"# Your papers\n\n{CREATOR_PAPER_USED}\nhttps://doi.org/{CREATOR_PAPER_OFF_TOPIC}\n", encoding="utf-8"
    )
    return p001


def accounted_for(brief):
    brief["creator_papers"] = [
        {"doi": CREATOR_PAPER_USED, "source": "S2"},
        {"doi": CREATOR_PAPER_OFF_TOPIC, "not_relevant": "About drought, not river bends."},
    ]
    return brief


def test_the_creators_cited_papers_are_marked_and_every_listed_paper_is_accounted_for(creator_list):
    result = write_brief(creator_list, accounted_for(valid_brief()))

    assert result.exit_code == 0, result.err
    text = research_brief(creator_list)
    assert "**S2** · Paper · Your paper · Okafor, K. (2019)." in text
    assert (
        "_Your papers checked first: 2 listed. Cited: S2. "
        "Not relevant: 10.5194/hess-25-1-2021 (About drought, not river bends.)_"
    ) in text


def creator_paper_not_checked(brief):
    brief["creator_papers"].pop()


def creator_paper_cited_by_a_missing_source(brief):
    brief["creator_papers"][0]["source"] = "S9"


def creator_paper_matched_to_the_wrong_source(brief):
    brief["creator_papers"][0]["source"] = "S1"


def paper_not_on_the_creators_list(brief):
    brief["creator_papers"].append({"doi": "10.1000/someone-else", "not_relevant": "Not mine."})


def creator_paper_both_cited_and_not_relevant(brief):
    brief["creator_papers"][0]["not_relevant"] = "Changed my mind."


@pytest.mark.parametrize(
    "change, expected_in_error",
    [
        (creator_paper_not_checked, ["10.5194/hess-25-1-2021", "not accounted for"]),
        (creator_paper_cited_by_a_missing_source, ["S9", "not a Source"]),
        (creator_paper_matched_to_the_wrong_source, ["S1", "DOI"]),
        (paper_not_on_the_creators_list, ["10.1000/someone-else", "creator-papers.md"]),
        (creator_paper_both_cited_and_not_relevant, [CREATOR_PAPER_USED.lower(), "either"]),
    ],
    ids=lambda value: getattr(value, "__name__", None),
)
def test_a_brief_must_account_for_each_listed_creator_paper_exactly_once(creator_list, change, expected_in_error):
    brief = accounted_for(valid_brief())
    change(brief)

    result = write_brief(creator_list, brief)

    assert_refused_and_nothing_written(creator_list, result, *expected_in_error)


def test_a_question_the_evidence_cant_support_is_parked_with_a_reason_instead_of_a_thin_brief(p001):
    before = sections(doc_of(p001, "P001"))
    reason = "Only two small studies address meander speed; not enough for a Master."

    result = p001.run("research", "park", "P001", reason)

    assert result.exit_code == 0, result.err
    after = sections(doc_of(p001, "P001"))
    assert after["Research Brief"].startswith(f"**Parked:** {reason}")
    assert after["Ideas"] == before["Ideas"]
    assert after["Timed Script"] == before["Timed Script"]
    assert p001.run("status", "P001").json()["research"]["parked"] == reason


@pytest.mark.parametrize("reason", ["", "Too thin.\nAlso beside the Question."], ids=["empty", "two-lines"])
def test_a_park_reason_must_be_one_line(p001, reason):
    result = p001.run("research", "park", "P001", reason)

    assert_refused_and_nothing_written(p001, result, "reason")


def test_rewriting_a_brief_before_script_approval_replaces_it(p001):
    write_brief(p001, valid_brief())
    revised = valid_brief()
    revised["sources"][0]["finding"] = "Bare banks roughly double how fast bends move."

    result = write_brief(p001, revised)

    assert result.exit_code == 0, result.err
    text = research_brief(p001)
    assert "Bare banks roughly double how fast bends move." in text
    assert "about twice as fast" not in text
    assert text.count("### Sources") == 1


@pytest.fixture
def scripted(p001):
    """P001 has its Research Brief and a Timed Script written from it, not yet approved."""
    write_brief(p001, valid_brief())
    approve_style_guide(p001)
    assert write_script(p001, valid_script()).exit_code == 0
    return p001


@pytest.mark.parametrize(
    "command, note",
    [(["research", "write", "P001"], "Research Brief changed"),
     (["research", "park", "P001", "Too thin after all."], "Parked")],
    ids=["write", "park"],
)
def test_researching_again_before_script_approval_removes_the_timed_script_written_from_the_old_research(
    scripted, command, note
):
    if command[1] == "write":
        path = scripted.root / "revised.json"
        path.write_text(json.dumps(valid_brief()), encoding="utf-8")
        command = [*command, str(path)]

    result = scripted.run(*command)

    assert result.exit_code == 0, result.err
    assert scripted.run("status", "P001").json()["script"] is None
    assert not (scripted.content / "productions" / "P001" / "timed-script.json").exists()
    timed_script = sections(doc_of(scripted, "P001"))["Timed Script"]
    assert timed_script.startswith("_Placeholder: the script stage writes")
    assert "### Segments" not in timed_script
    assert "removed" in timed_script and note in timed_script
    assert scripted.run("approve-script", "P001").exit_code == 1  # nothing stale left to approve


def test_research_without_a_timed_script_leaves_the_timed_script_placeholder_as_it_was(p001):
    before = sections(doc_of(p001, "P001"))["Timed Script"]

    write_brief(p001, valid_brief())
    write_brief(p001, valid_brief())

    assert sections(doc_of(p001, "P001"))["Timed Script"] == before


@pytest.mark.parametrize(
    "command",
    [["research", "park", "P001", "Not enough evidence."], ["research", "write", "P001"]],
    ids=["park", "write"],
)
def test_after_script_approval_the_research_brief_cannot_change(p001, command):
    write_brief(p001, valid_brief())
    approve_style_guide(p001)
    assert write_script(p001, valid_script()).exit_code == 0
    assert p001.run("approve-script", "P001").exit_code == 0
    approved_doc = doc_of(p001, "P001")
    if command[1] == "write":
        path = p001.root / "revised.json"
        path.write_text(json.dumps(valid_brief()), encoding="utf-8")
        command = [*command, str(path)]

    result = p001.run(*command)

    assert result.exit_code == 1
    assert "Script Approval" in result.err
    assert doc_of(p001, "P001") == approved_doc


def test_news_pegs_are_listed_apart_and_labelled_as_never_evidence(p001):
    write_brief(p001, valid_brief())

    brief = research_brief(p001)

    news = brief[brief.index("### News Pegs"):]
    assert "never evidence for a claim" in news
    assert (
        "- **N1** · News Peg · Mississippi bend threatens highway. Example News, 2026-11-20. "
        "https://news.example.com/mississippi-bend"
    ) in news
    assert brief.index("### News Pegs") > brief.index("### Claims")
