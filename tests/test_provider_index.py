import pytest
from research_agent.gateway import decode
from research_agent.evidence import intents
from research_agent.contracts import Error


def turn(index):
    return {
        "choices": [
            {
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "dynamically_generated_opaque",
                            "type": "function",
                            "index": index,
                            "function": {
                                "name": "get_experiment",
                                "arguments": '{"record":"R001","version":"v1"}',
                            },
                        }
                    ],
                },
            }
        ]
    }


def test_index():
    m = decode(turn(0))
    assert "index" not in m["tool_calls"][0]
    assert intents(m)[0]["args"] == {"record": "R001", "version": "v1"}


@pytest.mark.parametrize("index", [True, 1, -1, "0", None])
def test_bad_index(index):
    with pytest.raises(Error):
        decode(turn(index))


def test_rogue():
    x = turn(0)
    x["choices"][0]["message"]["tool_calls"][0]["trusted"] = True
    with pytest.raises(Error):
        decode(x)
