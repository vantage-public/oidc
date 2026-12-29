"""Night Owl, an agent nobody registered, at the on-call desk. The whole sign-in runs at an
idp-mock. The full provider takes only https documents on its list, and this machine has none
it can fetch (CONCERNS.md C36), so there the tests show the refusals."""

from __future__ import annotations

import json
from base64 import urlsafe_b64decode

import httpx
import pytest

from agent import CALLBACK, CLIENT_ID, Agent, Refused
from conftest import pages

ONLY_MOCK = "the full provider fetches only https documents, and none here is (CONCERNS.md C36)"


def claims(jwt: str) -> dict:
    body = jwt.split(".")[1]
    return json.loads(urlsafe_b64decode(body + "=" * (-len(body) % 4)))


@pages.runs_on("idp-mock", why=ONLY_MOCK)
def test_an_agent_nobody_registered_signs_in_with_its_document(home, sign_in, incidents):
    agent = sign_in("maya")
    token = claims(agent.token)
    assert token["client_id"] == CLIENT_ID and token["sub"] == "maya"
    assert home.fetched <= 1          # fetched once, then kept for its max-age

    assert agent.connect().status_code == 200
    tools = {t["name"] for t in agent.request("tools/list")["tools"]}
    assert {"list_incidents", "acknowledge"} <= tools
    listed = agent.call("list_incidents")["rows"]
    assert {i["id"] for i in listed} == {"inc-41", "inc-42", "inc-43"}
    assert agent.call("acknowledge", incident_id="inc-42")["acknowledged_by"] == "maya"
    assert agent.call("acknowledge", incident_id="inc-42")["detail"] == "maya is on it already."
    assert agent.call("acknowledge", incident_id="inc-43")["detail"] == "omar is on it already."


@pages.runs_on("idp-mock", why=ONLY_MOCK)
def test_the_sign_in_request_is_pushed_and_used_once(home):
    agent = Agent(resource=False)
    url = httpx.URL(agent.begin())
    # The browser carries a handle, not the request: the redirect, PKCE and state stay off it.
    assert set(url.params) == {"client_id", "request_uri"}
    assert url.params["request_uri"].startswith("urn:ietf:params:oauth:request_uri:")
    first = httpx.get(url, timeout=5)
    assert first.status_code == 200                       # the provider's sign-in page
    second = httpx.get(url, timeout=5)
    assert second.status_code == 400                      # used up
    # Nor may another client use the handle.
    other = url.copy_set_param("client_id", "http://127.0.0.1:8119/other.json")
    assert httpx.get(other, timeout=5).status_code == 400


@pages.runs_on("idp-mock", why=ONLY_MOCK)
def test_only_the_redirects_in_the_document_are_taken(home):
    agent = Agent(resource=False)
    agent.discover()
    pushed = httpx.post(agent.provider["pushed_authorization_request_endpoint"], timeout=5, data={
        "client_id": CLIENT_ID, "response_type": "code", "scope": "openid", "state": "s",
        "nonce": "n", "redirect_uri": CALLBACK.replace("/callback", "/elsewhere"),
        "code_challenge": "x" * 43, "code_challenge_method": "S256"})
    assert pushed.status_code == 400, pushed.text


@pages.runs_on("idp-mock", why=ONLY_MOCK)
def test_someone_not_on_call_gets_nothing_from_the_desk(sign_in):
    agent = sign_in("noor")
    answer = agent.connect()
    assert answer.status_code == 403
    assert answer.json()["detail"] == "You aren't on the on-call rota."


@pages.runs_on("idp-mock", why="the full provider takes `resource`; it is the mock that refuses "
                                "it (CONCERNS.md C7)")
def test_the_mock_cant_make_a_token_for_the_desk_alone(home):
    """An idp-mock refuses `resource` (CONCERNS.md C7): its token is for the agent, and the desk
    there takes tokens made for this one agent."""
    with pytest.raises(Refused, match="invalid_target"):
        Agent(resource=True).begin()


@pages.runs_on("idp", why="an idp-mock takes any document on this machine, without a list")
def test_the_full_provider_takes_only_the_documents_on_its_list(home):
    agent = Agent(resource=True)
    agent.discover()
    assert agent.provider["client_id_metadata_document_supported"] is True
    assert agent.resource == "http://127.0.0.1:8118/mcp"
    before = home.knocks
    # Night Owl's document is at an http address, not on `mcp_clients.allow`: refused before
    # the provider asks for it.
    with pytest.raises(Refused, match="invalid_client"):
        agent.begin()
    assert home.knocks == before


@pages.runs_on("idp", why="an idp-mock takes any document on this machine, without a list")
def test_the_listed_https_address_is_fetched_but_nothing_here_answers_it(home):
    """The address on the list is Night Owl's, over https. The agent here speaks http only, so
    the provider's fetch fails, and the agent is refused (CONCERNS.md C36)."""
    agent = Agent(resource=True)
    agent.discover()
    knocks, fetched = home.knocks, home.fetched
    pushed = httpx.post(agent.provider["pushed_authorization_request_endpoint"], timeout=10, data={
        "client_id": "https://localhost:8119/client.json", "response_type": "code",
        "redirect_uri": CALLBACK, "scope": "openid", "state": "s", "nonce": "n",
        "code_challenge": "x" * 43, "code_challenge_method": "S256", "resource": agent.resource})
    assert pushed.status_code == 401 and pushed.json()["error"] == "invalid_client", pushed.text
    # It did come for the document, over TLS, which an http listener can't read.
    assert home.knocks > knocks and home.fetched == fetched
