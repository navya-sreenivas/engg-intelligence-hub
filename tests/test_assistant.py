class FakeLLM:
    available = True

    def complete(self, system, user, max_tokens=0):
        assert "calculator.py" in user  # retrieved context was passed in
        return "multiply is defined in [calculator.py:6-8]"


class BrokenLLM:
    available = True

    def complete(self, *a, **k):
        raise RuntimeError("boom")


def test_retrieval_only_answer_has_sources(hub):
    res = hub.ask("Where is multiplication implemented?")
    assert res["mode"] == "retrieval-only" and "calculator.py:6-8" in res["answer"]
    assert res["sources"][0]["name"] == "multiply"


def test_llm_answer_and_graceful_failure(hub):
    hub.llm = FakeLLM()
    assert hub.ask("Where is multiplication implemented?")["mode"] == "llm"
    hub.llm = BrokenLLM()
    res = hub.ask("Where is multiplication implemented?")
    assert res["mode"] == "retrieval-only" and "LLM call failed" in res["answer"]
