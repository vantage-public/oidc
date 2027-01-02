"""Night Owl, an agent nobody registered, at the on-call desk. Needs the desk: PROVIDER=idp
./start.sh. The tests serve Night Owl's document themselves, on 8415: stop the agent first."""

from __future__ import annotations

import json
from base64 import urlsafe_b64decode

import httpx
import pytest

from agent import CALLBACK, CLIENT_ID, Agent, Refused

OTHER_AGENT = "http://127.0.0.1:8415/other.json"   # served at the same place, but not an app


def claims(jwt: str) -> dict:
    body = jwt.split(".")[1]
    return json.loads(urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def test_an_agent_nobody_registered_signs_in_with_its_document(home, sign_in, incidents):
    agent = sign_in("maya")
    token = claims(agent.token)
    assert token["client_id"] == CLIENT_ID and token["sub"] == "maya"
    # The token is for the desk's MCP address, and nothing else.
    assert token["aud"] in ("http://127.0.0.1:8115/mcp", ["http://127.0.0.1:8115/mcp"])
    assert home.fetched <= 1          # fetched once, then kept for its max-age

    assert agent.connect().status_code == 200
    tools = {t["name"] for t in agent.request("tools/list")["tools"]}
    assert {"list_incidents", "acknowledge"} <= tools
    listed = agent.call("list_incidents")["rows"]
    assert {i["id"] for i in listed} == {"inc-41", "inc-42", "inc-43"}
    assert agent.call("acknowledge", incident_id="inc-42")["acknowledged_by"] == "maya"
    assert agent.call("acknowledge", incident_id="inc-42")["detail"] == "maya is on it already."
    assert agent.call("acknowledge", incident_id="inc-43")["detail"] == "omar is on it already."


def test_the_sign_in_request_is_pushed_and_used_once(home):
    agent = Agent()
    url = httpx.URL(agent.begin())
    # The browser carries a handle, not the request: the redirect, PKCE and state stay off it.
    assert set(url.params) == {"client_id", "request_uri"}
    assert url.params["request_uri"].startswith("urn:ietf:params:oauth:request_uri:")
    first = httpx.get(url, timeout=5)
    assert first.status_code == 200                       # the provider's sign-in page
    second = httpx.get(url, timeout=5)
    assert second.status_code == 400                      # used up
    # Nor may another client use the handle.
    other = url.copy_set_param("client_id", OTHER_AGENT)
    assert httpx.get(other, timeout=5).status_code == 400


def test_only_the_redirects_in_the_document_are_taken(home):
    agent = Agent()
    agent.discover()
    pushed = httpx.post(agent.provider["pushed_authorization_request_endpoint"], timeout=5, data={
        "client_id": CLIENT_ID, "response_type": "code", "scope": "openid", "state": "s",
        "nonce": "n", "redirect_uri": CALLBACK.replace("/callback", "/elsewhere"),
        "code_challenge": "x" * 43, "code_challenge_method": "S256", "resource": agent.resource})
    assert pushed.status_code == 400, pushed.text


def test_someone_not_on_call_gets_nothing_from_the_desk(sign_in):
    agent = sign_in("noor")
    answer = agent.connect()
    assert answer.status_code == 403
    assert answer.json()["detail"] == "You aren't on the on-call rota."


def test_only_the_documents_the_provider_lists_are_fetched(home):
    agent = Agent()
    agent.discover()
    assert agent.provider["client_id_metadata_document_supported"] is True
    fetched = home.fetched
    pushed = httpx.post(agent.provider["pushed_authorization_request_endpoint"], timeout=5, data={
        "client_id": OTHER_AGENT, "response_type": "code", "scope": "openid", "state": "s",
        "nonce": "n", "redirect_uri": CALLBACK, "code_challenge": "x" * 43,
        "code_challenge_method": "S256", "resource": agent.resource})
    assert pushed.status_code in (400, 401) and pushed.json()["error"] == "invalid_client"
    assert home.fetched == fetched, "the provider fetched a document nobody listed"


def test_its_tokens_open_the_desk_alone(home):
    agent = Agent()
    agent.discover()
    pushed = httpx.post(agent.provider["pushed_authorization_request_endpoint"], timeout=5, data={
        "client_id": CLIENT_ID, "response_type": "code", "scope": "openid", "state": "s",
        "nonce": "n", "redirect_uri": CALLBACK, "code_challenge": "x" * 43,
        "code_challenge_method": "S256",
        "resource": "http://127.0.0.1:8101/tools"})      # another app's address
    assert pushed.status_code == 400 and pushed.json()["error"] == "invalid_target", pushed.text


def test_without_a_resource_there_is_no_token(home):
    """A metadata-document app gets tokens only for a `resource` in its `audience`."""
    with pytest.raises(Refused, match="invalid_target: this client needs a resource"):
        Agent(resource=False).begin()
