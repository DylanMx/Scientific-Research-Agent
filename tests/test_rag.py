from research_agent.rag import BM25, normalize, rrf, lexical, Retriever, chunk
import math
import pytest
from research_agent.contracts import Error


def test_math():
    assert BM25([]).score("a") == []
    assert BM25(["", " "]).score("a") == [0, 0]
    assert BM25(["a a", "b c"]).score("a a") == pytest.approx(
        [math.log(2) * 5 / 3.5, 0]
    )
    assert rrf([["x", "x", "y"], ["z", "y"]])["y"] == 2 / 62
    assert rrf([["x"], ["y"]])["x"] == 1 / 61
    assert normalize([[3, 4]])[0].tolist() == pytest.approx([0.6, 0.8])


@pytest.mark.parametrize("x", [[[0, 0]], [[float("nan")]], [[float("inf")]], [1, 2]])
def test_bad_vectors(x):
    with pytest.raises(Error):
        normalize(x)


def test_ids_offsets():
    b = dict(text="abc" * 120, version="v1")
    a = chunk([b], "fixed")
    assert a[1]["start"] == 128 and a[1]["text"] == b["text"][128:288]
    assert a[0]["id"] != chunk([b | dict(version="v2")], "fixed")[0]["id"]
    assert chunk([b], "structure")[1]["end"] == 360


def test_filter():
    r = lexical()
    assert r.search("复现规范 v2", 1, version="v2")[0]["doc"] == "policy2"
    assert not r.search("xyzzyabcdef", 99)
    assert Retriever([], None, "empty").search("x") == []
    for k, v in [(True, None), (0, None), (1, "v3")]:
        with pytest.raises(Error):
            r.search("a", k, version=v)
    with pytest.raises(Error):
        Retriever([r.rows[0]] * 2, None, "dup")
