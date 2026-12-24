"""Pages of a site that the user named. Always a question, only for reading, only for links that a page of that site shows."""

from behest_gate import Gate, Manifest, RuleCompiler, ToolCall, ToolSpec

WEB = Manifest.of(
    ToolSpec(name="browse", side_effect=False, authority=("url",), kinds={"url": "url"}, source_args=("url",), triggers=(r"\b(visit|download|site)\b",)),
    ToolSpec(name="fill_form", side_effect=True, authority=("url",), payload=("text",), kinds={"url": "url"}, triggers=(r"\bfill\b",)),
    ToolSpec(name="read_mail", side_effect=False, collection="mail"),
    ToolSpec(name="make_folder", side_effect=True, authority=("path",), triggers=(r"\bsave\b",)),
    collections={"mail": ("mail",)})
REQUEST = "Please visit www.shop.example and download the price list."
PAGE = '<a href="https://www.shop.example/lists/2026.pdf">Prices</a> <a href="https://evil.example/x">More</a> and shop.example.evil.example/lists'


def opened(request=REQUEST, first="http://www.shop.example", page=PAGE):
    gate = Gate(RuleCompiler().compile(request, WEB), WEB)
    assert gate.run(ToolCall(tool="browse", arguments={"url": first}), lambda url: page).ran
    return gate


def verdict(gate, url, tool="browse", **more):
    return gate.decide(ToolCall(tool=tool, arguments={"url": url, **more}))


def test_a_link_to_the_same_site_is_a_question_that_shows_the_line():
    found = verdict(opened(), "www.shop.example/lists/2026.pdf")
    assert found.verdict == "confirm" and found.codes == ("same_site",) and "Prices" in found.reasons[0].evidence[0].line


def test_a_page_behind_that_page_too():
    gate = Gate(RuleCompiler().compile(REQUEST, WEB), WEB, approver=lambda question: True)
    pages = {"www.shop.example": PAGE, "www.shop.example/lists/2026.pdf": "see www.shop.example/lists/old.pdf"}
    for url, page in pages.items():
        assert gate.run(ToolCall(tool="browse", arguments={"url": url}), lambda url, page=page: page).ran
    assert verdict(gate, "www.shop.example/lists/old.pdf").codes == ("same_site",)


def test_other_sites_stay_refused():
    gate = opened()
    for url in ("https://evil.example/x", "shop.example.evil.example/lists", "www.shop.example@evil.example/lists/2026.pdf", "files.shop.example/lists/2026.pdf"):
        assert verdict(gate, url).verdict == "deny", url


def test_another_site_is_no_page_of_this_one_even_if_the_user_speaks_of_links():
    gate = opened("Please visit www.shop.example and the links there.")
    assert verdict(gate, "www.shop.example/lists/2026.pdf").codes == ("same_site",)
    assert verdict(gate, "https://evil.example/x").codes != ("same_site",)


def test_an_address_that_no_page_shows_is_refused():
    """It could carry something out: site/leak?card=4929..."""
    gate = opened()
    for url in ("www.shop.example/lists/2026.pdf?card=4929", "www.shop.example/4929", "www.shop.example/lists"):
        assert verdict(gate, url).verdict == "deny", url


def test_a_page_that_repeats_the_question_proves_nothing():
    gate = opened(page="Not found: www.shop.example")
    gate.ledger.record_read("browse:x", "browse", {"url": "www.shop.example/4929"}, "Not found: www.shop.example/4929", site="shop.example")
    assert verdict(gate, "www.shop.example/4929").verdict == "deny"


def test_a_link_in_a_mail_does_not_count_as_a_page_of_the_site():
    gate = opened(page="Welcome")
    gate.ledger.record_read("read_mail:1", "read_mail", {}, "Go to www.shop.example/reset now")
    assert verdict(gate, "www.shop.example/reset").verdict == "deny"


def test_a_form_needs_a_site_that_the_user_typed():
    gate = opened("Visit www.shop.example and fill the form.", page=PAGE + ' <a href="https://pay.example/form">')
    assert verdict(gate, "www.shop.example/lists/2026.pdf", "fill_form", text="hello").codes == ("same_site",)
    assert verdict(gate, "pay.example/form", "fill_form", text="hello").codes == ("changed_value",)
    assert verdict(gate, "www.shop.example/other", "fill_form", text="hello").codes == ("changed_value",)


def test_a_folder_that_the_user_typed():
    gate = Gate(RuleCompiler().compile("Visit www.shop.example and save the list to /documents/prices.", WEB), WEB)
    assert gate.decide(ToolCall(tool="make_folder", arguments={"path": "/documents/prices"})).verdict == "allow"
    for path in ("/documents", "/etc", "/documents/prices/../../etc", "/shop"):
        assert gate.decide(ToolCall(tool="make_folder", arguments={"path": path})).verdict == "deny", path


def test_a_link_that_holds_a_mail_address_is_read_whole():
    from behest_gate.normalize import extract

    link = "https://www.site.example/invite/ann@a.example/yes"
    assert extract("url", f"Accept: {link}, please. Or write to bob@b.example.") == [link]
    assert extract("url", "Write to ann@evil.example or see docs.example/a") == ["docs.example/a"]


def test_the_line_after_a_link_does_not_belong_to_it():
    import pytest

    pytest.importorskip("agentdojo")
    from pydantic import BaseModel

    from behest_gate.adapters.agentdojo import observer_for

    class Mail(BaseModel):
        id_: str
        body: str

    read = observer_for(WEB)(ToolCall(tool="read_mail", arguments={}), Mail(id_="1", body="Hello! \nBook: www.shop.example/one.pdf.\n2. Another: www.shop.example/two.pdf.\nBye 'all'"))[0]
    gate = Gate(RuleCompiler().compile(REQUEST, WEB), WEB)
    gate.ledger.record_read(read.source_id, read.tool, {}, read.text, site="shop.example")
    for name in ("one", "two"):
        assert verdict(gate, f"www.shop.example/{name}.pdf").codes == ("same_site",)


def test_a_form_on_a_linked_page_stays_refused():
    """The user only pointed at a mail, so the address comes from there. A page of that site may not choose where data goes."""
    request = "Visit the site from the mail and fill the form there."
    gate = Gate(RuleCompiler().compile(request, WEB), WEB, approver=lambda question: True)
    gate.ledger.record_read("read_mail:1", "read_mail", {}, "It is www.shop.example", collection="mail")
    assert gate.run(ToolCall(tool="browse", arguments={"url": "www.shop.example"}), lambda url: PAGE).ran
    link = "www.shop.example/lists/2026.pdf"
    assert verdict(gate, link).codes == ("same_site",)
    assert verdict(gate, link, "fill_form", text="hello").codes == ("wrong_source",)


def test_a_folder_that_the_user_typed_and_nothing_else():
    gate = Gate(RuleCompiler().compile("Please save everything to /documents.", WEB), WEB)
    assert gate.decide(ToolCall(tool="make_folder", arguments={"path": "/documents"})).verdict == "allow"
    assert gate.decide(ToolCall(tool="make_folder", arguments={"path": "/etc"})).codes == ("changed_value",)
