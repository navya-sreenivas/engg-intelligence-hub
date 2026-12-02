def top(hub, q, k=1):
    return [r["chunk"].name for r in hub.search(q, k)]


def test_keyword_style_queries(hub):
    assert top(hub, "Where is multiplication implemented?") == ["multiply"]
    assert top(hub, "addition sum numbers") == ["add"]
    assert top(hub, "main function imports calculator") == ["main"]


def test_concept_query_finds_differently_named_code(hub):
    assert top(hub, "Which part of the application calculates the total cost?") == ["calculate_amount"]


def test_top_k_and_modes(hub):
    assert len(hub.search("calculator", 2)) <= 2
    assert hub.search("zzzz qqqq", 3) == []
    assert hub.search("multiply", 3, mode="semantic")
