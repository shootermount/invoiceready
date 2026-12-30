"""The LLM is optional; its output is checked before use. Ollama itself is mocked here."""
import pytest

from backend import config, llm


@pytest.fixture
def fake(monkeypatch):
    def set_answer(text):
        monkeypatch.setattr(llm, "available", lambda: True)
        monkeypatch.setattr(llm, "_intros", {})
        monkeypatch.setattr(llm, "_generate", lambda *a, **k: text)
    return set_answer


def test_off_and_unreachable(monkeypatch):
    monkeypatch.setattr(config, "LLM_MODE", "off")
    assert not llm.available() and llm.polish_intro("x") is None and llm.extract_fields("x", ["trn"]) == {}
    monkeypatch.setattr(config, "LLM_MODE", "auto")
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.setitem(llm._status, "checked", 0.0)
    assert llm.polish_intro("x") is None


def test_only_values_present_in_the_reply_are_accepted(fake):
    fake('{"trn": "999123456700003", "city": "Dubai", "tin": null}')
    assert llm.extract_fields("it is 999 1234 5670 0003", ["trn", "city", "tin"]) == {"trn": "999123456700003"}
    fake("not json")
    assert llm.extract_fields("x", ["trn"]) == {}


@pytest.mark.parametrize("text", ["Pay 500 AED now to keep your account.", "Visit https://x.example today please.", "ok"])
def test_suspicious_intro_is_dropped(fake, text):
    fake(text)
    assert llm.polish_intro("default") is None


def test_intro_must_keep_its_meaning(fake):
    fake("Please send us the necessary information soon.")
    assert llm.polish_intro("default", "reminder") is None
    fake("A kind reminder that we still need the information.")
    assert llm.polish_intro("default", "reminder").startswith("A kind reminder")


def test_numbers_are_cleaned_and_a_city_is_not_an_address(fake):
    fake('{"trn": "999 1234 5670 0003", "tin": "999 1234", "address": "Fujairah"}')
    reply = "it is 999 1234 5670 0003, we are in Fujairah"
    assert llm.extract_fields(reply, ["trn", "tin", "address"]) == {"trn": "999123456700003"}


def test_model_is_not_asked_when_the_parser_understood_the_reply(client, monkeypatch):
    from tests.test_agent import card, load, reply, row
    load(client, row(address="").replace("Dubai,Dubai", "Fujairah,"))
    client.post("/api/customers/X1/run")
    monkeypatch.setattr(llm, "extract_fields", lambda *a: pytest.fail("the model was called"))
    reply(client, "City: Fujairah")
    assert [c["field"] for c in card(client)["changes"]] == ["city"]
