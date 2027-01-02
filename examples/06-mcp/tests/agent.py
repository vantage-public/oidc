"""An MCP client as far as the example needs one. It knows the library's address and its own client
id, and finds out the rest as Claude Code does."""

from __future__ import annotations

import json
import re
import sys
from base64 import urlsafe_b64encode
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import urljoin

import httpx

EXAMPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXAMPLE.parents[1] / "provider"))
import pages  # noqa: E402

PROVIDER = pages.Provider(EXAMPLE, 6)
MCP = "http://127.0.0.1:8106/mcp"
CLIENT_ID = "library-agent"
CALLBACK = "http://localhost:8126/callback"
PASSWORD = "demo"
HEADERS = {"Accept": "application/json, text/event-stream"}


def ask(headers: dict, method: str, params: dict) -> httpx.Response:
    """One MCP request."""
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return httpx.post(MCP, headers=HEADERS | headers, json=body, timeout=4)


def hello(token: str | None = None) -> httpx.Response:
    """The first request of an MCP session."""
    return ask({"Authorization": f"Bearer {token}"} if token else {}, "initialize", {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "tests", "version": "1"}})


class Agent:
    """An MCP session of the person whose token it is."""

    def __init__(self, token: str) -> None:
        session = hello(token).raise_for_status().headers["mcp-session-id"]
        self.headers = {"Authorization": f"Bearer {token}", "Mcp-Session-Id": session}

    def request(self, method: str, **params) -> dict:
        answer = ask(self.headers, method, params).raise_for_status()
        [data] = re.findall(r"^data: (\{.*)$", answer.text, re.MULTILINE)
        return json.loads(data)["result"]

    def call(self, tool: str, **arguments) -> dict:
        """What the tool answers: its result, or a refusal with a `detail`."""
        return self.request("tools/call", name=tool, arguments=arguments)["structuredContent"]


def where_to_sign_in() -> dict:
    """The refusal names a document, and the document names the provider."""
    refused = hello()
    assert refused.status_code == 401
    [url] = re.findall(r'resource_metadata="([^"]+)"', refused.headers["www-authenticate"])
    return httpx.get(url, timeout=4).raise_for_status().json()


def sign_in(username: str, client_id: str = CLIENT_ID,
            callback: str = CALLBACK) -> tuple[str | None, str]:
    """Sign a person in at the provider, and return the access token and the page that asked
    them whether the agent may, if there was one. The token is None when the provider refused
    to sign anyone in for this client."""
    tokens, consent = sign_in_tokens(username, client_id, callback)
    return (tokens["access_token"] if tokens else None), consent


def refresh(refresh_token: str) -> httpx.Response:
    """What the agent does when its access token runs out: the refresh token, for the library."""
    issuer = where_to_sign_in()["authorization_servers"][0]
    provider = httpx.get(f"{issuer}/.well-known/openid-configuration", timeout=4).json()
    return httpx.post(provider["token_endpoint"], timeout=4, data={
        "grant_type": "refresh_token", "refresh_token": refresh_token,
        "client_id": CLIENT_ID, "resource": MCP})


def sign_in_tokens(username: str, client_id: str = CLIENT_ID,
                   callback: str = CALLBACK) -> tuple[dict | None, str]:
    """As sign_in, with the provider's whole token answer (the refresh token too)."""
    found = where_to_sign_in()
    [issuer] = found["authorization_servers"]
    provider = httpx.get(f"{issuer}/.well-known/openid-configuration", timeout=4).json()
    verifier = token_urlsafe(32)
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    ask = {"response_type": "code", "client_id": client_id, "redirect_uri": callback,
           "scope": "openid", "code_challenge": challenge, "code_challenge_method": "S256",
           "state": token_urlsafe(16), "nonce": token_urlsafe(16)}
    # RFC 8707: the token is for the library. Keycloak ignores it and adds the address with its
    # audience mapper; Vantage's provider takes it when it is in the app's `audience`.
    resource = {"resource": found["resource"]}
    browser = httpx.Client(timeout=4)
    if pages.PROVIDER == "keycloak":
        form = follow(browser, "GET", provider["authorization_endpoint"], params={
            **ask, **resource, "prompt": "consent"})    # else Keycloak asks only the first time
        answer = send(browser, form, {"username": username, "password": PASSWORD})
        consent = ""
        if not answer.is_redirect:
            consent = answer.text
            answer = send(browser, answer, {"accept": "Yes"})
    else:
        http = Pages(browser)
        answer = PROVIDER.through(http, http.get(provider["authorization_endpoint"],
                                                 params={**ask, **resource}))
        if not answer.is_redirect:
            answer = PROVIDER.fill_in(http, answer, username)
        # The provider's `allow` hook asks its question on a "Continue" page, which
        # PROVIDER.through pressed.
        consent = next((page.text for page in http.seen if continue_page(page)), "")
    back = httpx.URL(answer.headers["location"]).params
    if "code" not in back:
        assert back.get("error"), f"neither a code nor an error: {back}"
        return None, consent
    token = httpx.post(provider["token_endpoint"], timeout=4, data={
        "grant_type": "authorization_code", "code": back["code"], "redirect_uri": callback,
        "client_id": client_id, "code_verifier": verifier, **resource})
    return token.raise_for_status().json(), consent


def continue_page(page: httpx.Response) -> bool:
    """Whether the Vantage provider asks to continue on this page."""
    return any(a.endswith("/authorize/continue") for a, _ in pages.forms(page.text))


class Pages:
    """The agent's browser as provider/pages.py drives it, keeping every page it saw."""

    def __init__(self, client: httpx.Client) -> None:
        self.client, self.seen = client, []

    def get(self, url: str, **kw) -> httpx.Response:
        self.seen.append(self.client.get(url, **kw))
        return self.seen[-1]

    def post(self, url: str, **kw) -> httpx.Response:
        self.seen.append(self.client.post(url, **kw))
        return self.seen[-1]


def follow(browser: httpx.Client, method: str, url: str, **kw) -> httpx.Response:
    """Follow redirects to a page, or to the one that leaves the provider."""
    for _ in range(10):
        answer = browser.request(method, url, **kw)
        # Keycloak marks its cookies `Secure`. A browser sends those to http://localhost too;
        # Python's cookie jar wouldn't.
        for cookie in browser.cookies.jar:
            cookie.secure = False
        if not answer.is_redirect:
            return answer
        method, kw = "GET", {}
        url = urljoin(str(answer.url), answer.headers["location"])
        if httpx.URL(url).netloc != answer.url.netloc:
            return answer
    raise AssertionError(f"too many redirects, the last to {url}")


def send(browser: httpx.Client, page: httpx.Response, data: dict) -> httpx.Response:
    """Fill in the page's form, with its hidden fields."""
    actions: list[str] = []
    hidden: dict[str, str] = {}

    class Form(HTMLParser):
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "form":
                actions.append(attrs["action"])
            if tag == "input" and attrs.get("type") == "hidden":
                hidden[attrs["name"]] = attrs.get("value") or ""

    Form().feed(page.text)
    assert actions, f"no form in: {page.text[:300]}"
    return follow(browser, "POST", urljoin(str(page.url), actions[0]), data=hidden | data)
