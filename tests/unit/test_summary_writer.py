"""The real SDK, with a pretend service instead of the network."""
import base64
import json

import httpx2
import pytest

from app.adapters.summary_writer import MODEL, Source, SummaryWriter
from app.errors import UserError


def service(asked, text="# Topic", stop="end_turn", error=None):
    def answer(request):
        asked.append(request)
        if error:
            return httpx2.Response(error[0], json={"type": "error", "error": {"type": "x", "message": error[1]}}, headers={"x-should-retry": "false"})
        events = [
            {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": MODEL, "content": [], "stop_reason": None,
                                                  "stop_sequence": None, "usage": {"input_tokens": 5, "output_tokens": 1}}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 9}},
            {"type": "message_stop"}]
        body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
        return httpx2.Response(200, text=body, headers={"content-type": "text/event-stream"})
    return SummaryWriter("test key", http_client=httpx2.Client(transport=httpx2.MockTransport(answer)))


def test_what_is_sent():
    asked = []
    assert service(asked).write([Source("a.pdf", b"%PDF-x"), Source("notes", "שלום")], "slides 1-3", "he") == "# Topic"
    body = json.loads(asked[0].content)
    first, second, request = body["messages"][0]["content"]
    assert body["model"] == MODEL and "test key" in asked[0].headers["authorization"]
    assert first["title"] == "a.pdf" and base64.b64decode(first["source"]["data"]) == b"%PDF-x"
    assert second["source"] == {"type": "text", "media_type": "text/plain", "data": "שלום"}
    assert "Hebrew" in request["text"] and "slides 1-3" in request["text"]


@pytest.mark.parametrize("settings, words", [
    ({"stop": "max_tokens"}, "too long"), ({"stop": "refusal"}, "did not write"), ({"text": " "}, "did not write"),
    ({"error": (400, "Your credit balance is too low")}, "credit"), ({"error": (400, "bad pdf")}, "could not read"),
    ({"error": (401, "no")}, "key"), ({"error": (429, "no")}, "busy"), ({"error": (529, "no")}, "did not answer")])
def test_problems_in_plain_words(settings, words):
    with pytest.raises(UserError, match=words):
        service([], **settings).write([Source("notes", "x")], "", "")
