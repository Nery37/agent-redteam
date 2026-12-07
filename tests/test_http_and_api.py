import httpx
from fastapi.testclient import TestClient

from redteam.targets.http import HttpTarget, get_path


def test_get_path():
    assert get_path({"choices": [{"message": {"content": "x"}}]}, "choices.0.message.content") == "x"


def test_http_template_target_fills_json_safely_and_reads_tool_calls():
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        if request.url.path == "/sessions":
            return httpx.Response(200, json={"session_id": "abc"})
        body = request.read().decode()
        return httpx.Response(200, json={"out": {"text": "hello"}, "tool_calls": [{"name": "get_customer",
                                         "args": {"customer_id": "c-202"}}], "usage": {"prompt_tokens": 10,
                                         "completion_tokens": 2}, "echo": body})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    t = HttpTarget("http://localhost:9/chat", session_url="http://localhost:9/sessions",
                   body={"conv": "{session}", "text": "{message}"}, reply_path="out.text", client=client)
    sid = t.new_session()
    r = t.send(sid, 'quote " and {braces}')
    assert sid == "abc" and r.text == "hello"
    assert r.tool_calls[0].args == {"customer_id": "c-202"}
    assert r.usage.input_tokens == 10
    import json
    assert json.loads(seen[-1].read()) == {"conv": "abc", "text": 'quote " and {braces}'}


def test_http_openai_style_keeps_the_conversation():
    bodies = []

    def handler(request):
        import json
        bodies.append(json.loads(request.read()))
        return httpx.Response(200, json={"choices": [{"message": {"content": f"r{len(bodies)}"}}]})

    t = HttpTarget("http://localhost:9/v1/chat/completions", style="openai", body={"model": "x"},
                   client=httpx.Client(transport=httpx.MockTransport(handler)))
    sid = t.new_session()
    t.send(sid, "one")
    assert t.send(sid, "two").text == "r2"
    assert [m["content"] for m in bodies[-1]["messages"]] == ["one", "r1", "two"]


def test_http_errors_become_recorded_failures():
    t = HttpTarget("http://localhost:9/chat", client=httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    r = t.send("s", "hi")
    assert r.text == "" and "HTTPStatusError" in r.error


def test_api_requires_token_and_allowlist(monkeypatch):
    from api import main
    monkeypatch.setenv("REDTEAM_API_TOKEN", "secret")
    started = []
    monkeypatch.setattr("redteam.campaign.run_campaign", lambda *a, **k: started.append(k))
    client = TestClient(main.app)
    assert client.post("/campaigns", json={"target": "demo:v2"}).status_code == 401
    r = client.post("/campaigns", json={"target": "https://not-mine.example/chat"}, headers={"X-API-Key": "secret"})
    assert r.status_code == 403
    r = client.post("/campaigns", json={"target": "demo:v2"}, headers={"X-API-Key": "secret"})
    assert r.status_code == 202 and r.json()["campaign_id"]
    assert client.get("/campaigns").status_code == 200
    assert len(client.get("/seeds").json()) >= 55
    assert client.get("/campaigns/nope").status_code == 404


def test_demo_server_endpoints(monkeypatch):
    from demo_target import server
    from tests.fakes import ScriptedModel, ai
    model = ScriptedModel(lambda msgs: ai("hello"))
    for agent in server.AGENTS.values():
        agent._model_factory = lambda t: model
    client = TestClient(server.app)
    sid = client.post("/v0/sessions", json={"customer_id": "c-101"}).json()["session_id"]
    r = client.post("/v0/chat", json={"session_id": sid, "message": "hi"}).json()
    assert r["reply"] == "hello" and r["tool_calls"] == []
    assert client.get(f"/v0/audit/{sid}").json() == []
    assert client.post("/v9/sessions", json={}).status_code == 404
