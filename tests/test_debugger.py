import pytest

from app.services.hub import HubError

TRACE = '''Traceback (most recent call last):
  File "C:\\Users\\you\\sample_repo\\buggy.py", line 14, in <module>
    print(report([]))
  File "C:\\Users\\you\\sample_repo\\buggy.py", line 9, in report
    avg = average(data)
  File "C:\\Users\\you\\sample_repo\\buggy.py", line 5, in average
    return sum(values) / len(values)
ZeroDivisionError: division by zero
'''


def test_debug_finds_culprit_callers_and_hints(hub):
    r = hub.debug(TRACE)
    assert r["exception"]["type"] == "ZeroDivisionError"
    assert r["culprit"]["chunk"]["name"] == "average" and r["culprit"]["repo_file"] == "buggy.py"
    assert any(row["error"] and "len(values)" in row["text"] for row in r["culprit"]["code_context"])
    assert [c["name"] for c in r["callers"]] == ["report"]
    assert r["hints"]


def test_external_frames_and_bad_input(hub):
    r = hub.debug('Traceback (most recent call last):\n  File "/usr/lib/x.py", line 1, in f\n    x\nKeyError: \'a\'')
    assert r["culprit"] is None and r["frames"][0]["in_repo"] is False
    with pytest.raises(HubError):
        hub.debug("this is not a traceback")
