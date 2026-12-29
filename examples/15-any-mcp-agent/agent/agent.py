"""Night Owl, an MCP agent nobody registered. Its client id is the URL of its client metadata
document, which it serves itself, with the loopback address the provider sends the browser back
to. It finds the provider from the MCP server's 401, pushes its sign-in request (PAR), and asks
for a token for that MCP server only (`resource`).

    python3 agent/agent.py list                 # the open incidents
    python3 agent/agent.py ack inc-42           # acknowledge one
    python3 agent/agent.py --no-resource list   # at an idp-mock, which refuses `resource`

MCP_URL names the server (http://127.0.0.1:8118/mcp). The token is kept in memory only: each run
signs in again."""

from __future__ import annotations

import json
import re
import secrets
import sys
import threading
import time
import webbrowser
from base64 import urlsafe_b64encode
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from os import environ
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

HOST, PORT = "127.0.0.1", 8119
CLIENT_ID = f"http://{HOST}:{PORT}/client.json"   # who the agent is: its document's URL
CALLBACK = f"http://{HOST}:{PORT}/callback"
MCP_URL = environ.get("MCP_URL", "http://127.0.0.1:8118/mcp")
PENDING_FOR = 600                                  # seconds a sign-in may take
HEADERS = {"Accept": "application/json, text/event-stream"}

DOCUMENT = {
    "client_id": CLIENT_ID,
    "client_name": "Night Owl",
    "client_uri": "https://night-owl.example.com",
    "redirect_uris": [CALLBACK],
    "grant_types": ["authorization_code"],
    "response_types": ["code"],
    "token_endpoint_auth_method": "none",          # a public client: PKCE, no secret
}


class Home:
    """The agent's own address: its document, and the browser coming back. `fetched` counts
    the provider's requests for the document, `knocks` every connection, readable or not."""

    def __init__(self) -> None:
        self.fetched = self.knocks = 0
        self.returned: list[dict] = []
        self.arrived = threading.Event()
        home = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self) -> None:
                home.knocks += 1
                super().setup()

            def do_GET(self) -> None:
                url = urlsplit(self.path)
                if url.path == "/client.json":
                    home.fetched += 1
                    return self.send(200, "application/json", json.dumps(DOCUMENT),
                                     [("Cache-Control", "max-age=300")])
                if url.path == "/callback":
                    home.returned.append({k: v[0] for k, v in parse_qs(url.query).items()})
                    home.arrived.set()
                    return self.send(200, "text/html; charset=utf-8",
                                     "<p>Night Owl is signed in. You can close this tab.</p>")
                self.send(404, "text/plain", "not here")

            def send(self, status: int, kind: str, body: str, extra=()) -> None:
                data = body.encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                for name, value in extra:
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_) -> None:
                pass

        self.server = ThreadingHTTPServer((HOST, PORT), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class Refused(Exception):
    """The provider said no: its `error` and `error_description`."""


class Agent:
    def __init__(self, mcp_url: str = MCP_URL, resource: bool = True) -> None:
        self.mcp_url, self.send_resource = mcp_url, resource
        self.token: str | None = None
        self.session: str | None = None

    # ------------------------------------------------------------------ signing in

    def discover(self) -> None:
        """The MCP server's 401 names its protected resource metadata (RFC 9728), and that
        names the provider and the resource to ask for."""
        refused = self.ask("initialize", self.hello(), auth=False)
        if refused.status_code != 401:
            raise Refused(f"the MCP server answered {refused.status_code} without a token")
        [where] = re.findall(r'resource_metadata="([^"]+)"', refused.headers["www-authenticate"])
        found = httpx.get(where, timeout=5).raise_for_status().json()
        [self.issuer] = found["authorization_servers"]
        self.resource = found["resource"]
        self.provider = httpx.get(f"{self.issuer}/.well-known/openid-configuration",
                                  timeout=5).raise_for_status().json()
        if not self.provider.get("client_id_metadata_document_supported"):
            raise Refused(f"{self.issuer} takes no client metadata documents")

    def begin(self) -> str:
        """Push the sign-in request (RFC 9126), and return where the browser goes: the
        authorization endpoint with nothing but the client id and the request's handle."""
        self.discover()
        self.verifier = secrets.token_urlsafe(32)
        self.state, self.nonce = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
        self.started = time.monotonic()
        challenge = urlsafe_b64encode(sha256(self.verifier.encode()).digest()).rstrip(b"=").decode()
        pushed = httpx.post(self.provider["pushed_authorization_request_endpoint"], timeout=5, data={
            "client_id": CLIENT_ID, "response_type": "code", "redirect_uri": CALLBACK,
            "scope": "openid", "state": self.state, "nonce": self.nonce,
            "code_challenge": challenge, "code_challenge_method": "S256", **self.resource_param()})
        if pushed.status_code != 201:
            raise Refused(said(pushed))
        query = urlencode({"client_id": CLIENT_ID, "request_uri": pushed.json()["request_uri"]})
        return f"{self.provider['authorization_endpoint']}?{query}"

    def finish(self, back: dict) -> None:
        """The browser came back to CALLBACK with `back` as its query: the code, for a token."""
        if time.monotonic() - self.started > PENDING_FOR:
            raise Refused("the sign-in took too long; start again")
        if not secrets.compare_digest(back.get("state", ""), self.state):
            raise Refused("this answer isn't for the sign-in the agent started")
        if back.get("iss", self.issuer) != self.issuer:          # RFC 9207: not a mix-up
            raise Refused("this answer is from another provider")
        if "code" not in back:
            raise Refused(f"{back.get('error')}: {back.get('error_description', '')}")
        tokens = httpx.post(self.provider["token_endpoint"], timeout=5, data={
            "grant_type": "authorization_code", "code": back["code"], "client_id": CLIENT_ID,
            "redirect_uri": CALLBACK, "code_verifier": self.verifier, **self.resource_param()})
        if tokens.is_error:
            raise Refused(said(tokens))
        self.token = tokens.json()["access_token"]
        self.state = ""                                           # one answer per sign-in

    def resource_param(self) -> dict:
        return {"resource": self.resource} if self.send_resource else {}

    # ------------------------------------------------------------------ MCP

    @staticmethod
    def hello() -> dict:
        return {"protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "night-owl", "version": "1"}}

    def ask(self, method: str, params: dict, auth: bool = True) -> httpx.Response:
        headers = dict(HEADERS)
        if auth:
            headers["Authorization"] = f"Bearer {self.token}"
            if self.session:
                headers["Mcp-Session-Id"] = self.session
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return httpx.post(self.mcp_url, headers=headers, json=body, timeout=5)

    def connect(self) -> httpx.Response:
        """The first request with the token: the MCP server's answer, a session when it took it."""
        answer = self.ask("initialize", self.hello())
        if answer.is_success:
            self.session = answer.headers["mcp-session-id"]
        return answer

    def request(self, method: str, **params) -> dict:
        answer = self.ask(method, params).raise_for_status()
        [data] = re.findall(r"^data: (\{.*)$", answer.text, re.MULTILINE)
        return json.loads(data)["result"]

    def call(self, tool: str, **arguments) -> dict:
        return self.request("tools/call", name=tool, arguments=arguments)["structuredContent"]


def said(answer: httpx.Response) -> str:
    try:
        body = answer.json()
        return f"{body.get('error')}: {body.get('error_description', '')}"
    except ValueError:
        return f"{answer.status_code}: {answer.text[:200]}"


def main(args: list[str]) -> int:
    resource = "--no-resource" not in args
    args = [a for a in args if a != "--no-resource"]
    if not args or args[0] not in ("list", "ack") or (args[0] == "ack") != (len(args) == 2):
        print(__doc__, file=sys.stderr)
        return 2
    home, agent = Home(), Agent(resource=resource)
    try:
        url = agent.begin()
        print(f"Sign in to let Night Owl in:\n  {url}", flush=True)
        webbrowser.open(url)
        if not home.arrived.wait(PENDING_FOR):
            raise Refused("nobody signed in")
        agent.finish(home.returned[-1])
        answer = agent.connect()
        if answer.is_error:
            raise Refused(f"the MCP server answered {answer.status_code}: {answer.text[:200]}")
        if args[0] == "list":
            result = agent.call("list_incidents")
        else:
            result = agent.call("acknowledge", incident_id=args[1])
        print(json.dumps(result, indent=2))
        return 0
    except Refused as why:
        print(f"Night Owl: {why}", file=sys.stderr)
        return 1
    finally:
        home.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
