"""An old service that only speaks SAML 2.0: the team wiki (or, with other settings, the staff
handbook). It sends people to the identity provider with an AuthnRequest, and takes them back
only with a Response the provider signed, for this service, in answer to a request this
browser made.

    python3 sp/app.py        # the wiki at http://127.0.0.1:8113

SP_URL is the service's address (its entity id is SP_URL/saml/metadata), SP_NAME its name,
IDP_METADATA the provider's SAML metadata, which says where to send people and which
certificate signs. Python with `httpx` and `signxml`."""

from __future__ import annotations

import base64
import html
import json
import os
import secrets
import sys
import time
import zlib
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from lxml import etree
from signxml import SignatureConfiguration, XMLVerifier
from signxml.exceptions import InvalidInput, InvalidSignature

HERE = os.environ.get("SP_URL", "http://127.0.0.1:8113")
NAME = os.environ.get("SP_NAME", "Team wiki")
IDP_METADATA = os.environ.get("IDP_METADATA", "http://127.0.0.1:8213/saml/metadata")
ENTITY, ACS = f"{HERE}/saml/metadata", f"{HERE}/saml/acs"
PENDING_FOR = 600                 # seconds a sign-in may take
SESSION_FOR, IDLE_FOR = 8 * 3600, 30 * 60
SKEW = 60                         # seconds the provider's clock may differ from this one's
LOGIN_COOKIE, SESSION_COOKIE = "sp_login", "sp_session"
NS = {"md": "urn:oasis:names:tc:SAML:2.0:metadata", "ds": "http://www.w3.org/2000/09/xmldsig#",
      "samlp": "urn:oasis:names:tc:SAML:2.0:protocol",
      "saml": "urn:oasis:names:tc:SAML:2.0:assertion"}
REDIRECT = "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"
POST = "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"
PERSISTENT = "urn:oasis:names:tc:SAML:2.0:nameid-format:persistent"
SUCCESS = "urn:oasis:names:tc:SAML:2.0:status:Success"
PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)


def provider() -> dict:
    """What the provider's metadata says: its entity id, where its sign-in is per binding, and
    the certificates that sign its answers."""
    root = etree.fromstring(httpx.get(IDP_METADATA, timeout=10).raise_for_status().content,
                            PARSER)
    sso = root.find("md:IDPSSODescriptor", NS)
    certs = ["".join(c.text.split()) for c in sso.iterfind(
        "md:KeyDescriptor[@use='signing']/ds:KeyInfo/ds:X509Data/ds:X509Certificate", NS)] or [
        "".join(c.text.split()) for c in sso.iterfind(
            "md:KeyDescriptor/ds:KeyInfo/ds:X509Data/ds:X509Certificate", NS)]
    return {"entity": root.get("entityID"), "certs": certs,
            "sso": {s.get("Binding"): s.get("Location")
                    for s in sso.iterfind("md:SingleSignOnService", NS)}}


IDP = provider()
pending: dict[str, dict] = {}    # AuthnRequest ID → the sign-in under way
sessions: dict[str, dict] = {}   # cookie → who is signed in


def instant(at: float | None = None) -> str:
    return datetime.fromtimestamp(at or time.time(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seconds(text: str | None) -> float:
    if not text:
        raise ValueError("a time is missing")
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def authn_request(request_id: str, destination: str) -> str:
    return (f'<samlp:AuthnRequest xmlns:samlp="{NS["samlp"]}" xmlns:saml="{NS["saml"]}" '
            f'ID="{request_id}" Version="2.0" IssueInstant="{instant()}" '
            f'Destination="{html.escape(destination)}" AssertionConsumerServiceURL="{ACS}" '
            f'ProtocolBinding="{POST}"><saml:Issuer>{ENTITY}</saml:Issuer>'
            f'<samlp:NameIDPolicy Format="{PERSISTENT}" AllowCreate="true"/>'
            '</samlp:AuthnRequest>')


def verified_response(encoded: str) -> etree._Element:
    """The Response, as signed by the provider: only what the signature covers is read."""
    data = base64.b64decode(encoded, validate=True)
    # Keycloak and Vantage's provider sign both the Response and its Assertion. This takes the
    # Response's own signature (a ds:Signature right under the root), which covers all of it.
    config = SignatureConfiguration(location="./")
    for cert in IDP["certs"]:
        pem = f"-----BEGIN CERTIFICATE-----\n{cert}\n-----END CERTIFICATE-----\n"
        try:
            signed = XMLVerifier().verify(data, x509_cert=pem, expect_config=config,
                                          id_attribute="ID").signed_xml
        except (InvalidSignature, InvalidInput):
            continue
        if etree.QName(signed).localname != "Response":
            raise ValueError("the signature isn't the Response's")
        return signed
    raise ValueError("no signature by the provider")


def check(response: etree._Element, started: dict) -> dict:
    """What the Response says about the person, or ValueError for why it can't be taken."""
    now = time.time()
    if response.get("Destination") != ACS:
        raise ValueError("it is for another address")
    if response.get("InResponseTo") != started["id"]:
        raise ValueError("it doesn't answer this browser's request")
    status = response.find("samlp:Status/samlp:StatusCode", NS)
    if status is None or status.get("Value") != SUCCESS:
        raise ValueError(f"the provider said {status.get('Value') if status is not None else '?'}")
    [assertion] = response.findall("saml:Assertion", NS) or [None]
    if assertion is None or assertion.findtext("saml:Issuer", namespaces=NS) != IDP["entity"]:
        raise ValueError("no assertion from the provider")
    conditions = assertion.find("saml:Conditions", NS)
    subject = assertion.find("saml:Subject", NS)
    if conditions is None or subject is None or subject.find("saml:NameID", NS) is None:
        raise ValueError("the assertion has no conditions or no subject")
    audiences = [a.text for a in conditions.iterfind("saml:AudienceRestriction/saml:Audience", NS)]
    if ENTITY not in audiences:
        raise ValueError("the assertion is for another service")
    if not seconds(conditions.get("NotBefore")) - SKEW <= now < seconds(
            conditions.get("NotOnOrAfter")) + SKEW:
        raise ValueError("the assertion isn't valid now")
    data = subject.find("saml:SubjectConfirmation/saml:SubjectConfirmationData", NS)
    if (data is None or data.get("Recipient") != ACS
            or data.get("InResponseTo") != started["id"]
            or now >= seconds(data.get("NotOnOrAfter")) + SKEW):
        raise ValueError("the assertion's subject isn't confirmed for this sign-in")
    name_id = subject.find("saml:NameID", NS)
    attributes = {a.get("Name"): [v.text or "" for v in a.iterfind("saml:AttributeValue", NS)]
                  for a in assertion.iterfind("saml:AttributeStatement/saml:Attribute", NS)}
    name = (attributes.get("name") or [" ".join(attributes.get("givenName", [])
                                               + attributes.get("surname", []))])[0]
    return {"name_id": name_id.text, "format": name_id.get("Format"),
            "name": name or name_id.text, "email": (attributes.get("email") or [""])[0],
            "roles": attributes.get("roles", [])}


def forget_stale() -> None:
    now = time.monotonic()
    for key in [k for k, p in pending.items() if now - p["started"] > PENDING_FOR]:
        pending.pop(key, None)
    for key in [k for k, s in sessions.items()
                if now - s["started"] > SESSION_FOR or now - s["used"] > IDLE_FOR]:
        sessions.pop(key, None)


class ServiceProvider(BaseHTTPRequestHandler):
    def handle_one_request(self) -> None:
        self.headers_out: list[tuple[str, str]] = []
        super().handle_one_request()

    def end_headers(self) -> None:
        for name, value in self.headers_out:
            self.send_header(name, value)
        self.headers_out = []
        super().end_headers()

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/saml/login":
            return self.login(parse_qs(url.query).get("binding", ["redirect"])[0])
        if url.path == "/saml/metadata":
            return self.metadata()
        if url.path == "/me":
            who = self.session()
            return self.answer(200 if who else 401, who or {"detail": "not signed in"})
        if url.path != "/":
            return self.page(404, "<p>Not here.</p>")
        who = self.session()
        if not who:
            return self.page(200, '<p><a href="/saml/login">Sign in</a> with your staff account.</p>')
        can = "edit pages" if "editor" in who["roles"] else "read pages"
        self.page(200, f"<p>Signed in as {html.escape(who['name'])}: you may {can}.</p>"
                       f"<p><small>NameID {html.escape(who['name_id'])}</small></p>")

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/saml/acs":
            return self.page(404, "<p>Not here.</p>")
        length = int(self.headers.get("Content-Length") or 0)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        self.acs(form)

    # ------------------------------------------------------------------ sign-in

    def login(self, binding: str) -> None:
        """An AuthnRequest, by the Redirect binding or the POST one. Its ID is bound to this
        browser by a cookie, so a Response someone else's browser asked for is refused."""
        forget_stale()
        request_id = "_" + secrets.token_hex(16)
        browser = secrets.token_urlsafe(32)
        pending[request_id] = {"id": request_id, "browser": browser, "started": time.monotonic()}
        # The Response comes back as a POST from the provider's site: a SameSite=Lax cookie
        # wouldn't come with it.
        self.headers_out.append(("Set-Cookie", f"{LOGIN_COOKIE}={browser}; Path=/saml/acs; "
                                               f"Max-Age={PENDING_FOR}; HttpOnly; Secure; "
                                               "SameSite=None"))
        relay = request_id
        if binding == "post":
            where = IDP["sso"][POST]
            xml = authn_request(request_id, where)
            encoded = base64.b64encode(xml.encode()).decode()
            return self.page(200, f'<form method="post" action="{html.escape(where)}">'
                                  f'<input type="hidden" name="SAMLRequest" value="{encoded}">'
                                  f'<input type="hidden" name="RelayState" value="{relay}">'
                                  '<button>Continue</button></form>'
                                  '<script>document.forms[0].submit()</script>')
        where = IDP["sso"][REDIRECT]
        squeezed = zlib.compress(authn_request(request_id, where).encode())[2:-4]   # raw DEFLATE
        query = urlencode({"SAMLRequest": base64.b64encode(squeezed).decode(), "RelayState": relay})
        self.redirect(f"{where}{'&' if '?' in where else '?'}{query}")

    def acs(self, form: dict) -> None:
        forget_stale()
        self.headers_out.append(("Set-Cookie", f"{LOGIN_COOKIE}=; Path=/saml/acs; Max-Age=0; "
                                               "HttpOnly; Secure; SameSite=None"))
        mine = SimpleCookie(self.headers.get("Cookie") or "").get(LOGIN_COOKIE)
        try:
            response = verified_response(form.get("SAMLResponse", ""))
            started = pending.get(response.get("InResponseTo") or "")
            if not started or not mine or not secrets.compare_digest(mine.value, started["browser"]):
                raise ValueError("this sign-in wasn't started in this browser")
            pending.pop(started["id"], None)    # a Response is taken once
            person = check(response, started)
        except (ValueError, TypeError, etree.XMLSyntaxError) as why:
            return self.page(400, f"<p>Not signed in: {html.escape(str(why))}. "
                                  '<a href="/saml/login">Sign in</a> again.</p>')
        cookie = secrets.token_urlsafe(32)
        now = time.monotonic()
        sessions[cookie] = {**person, "started": now, "used": now}
        self.headers_out.append(("Set-Cookie", f"{SESSION_COOKIE}={cookie}; Path=/; "
                                               f"Max-Age={SESSION_FOR}; HttpOnly; SameSite=Lax"))
        self.redirect("/", 303)

    def session(self) -> dict | None:
        forget_stale()
        cookie = SimpleCookie(self.headers.get("Cookie") or "").get(SESSION_COOKIE)
        found = sessions.get(cookie.value) if cookie else None
        if found:
            found["used"] = time.monotonic()
            return {k: v for k, v in found.items() if k not in ("started", "used")}
        return None

    def metadata(self) -> None:
        body = (f'<md:EntityDescriptor xmlns:md="{NS["md"]}" entityID="{ENTITY}">'
                f'<md:SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true" '
                f'protocolSupportEnumeration="{NS["samlp"]}"><md:NameIDFormat>{PERSISTENT}'
                f'</md:NameIDFormat><md:AssertionConsumerService Binding="{POST}" '
                f'Location="{ACS}" index="0"/></md:SPSSODescriptor></md:EntityDescriptor>').encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/samlmetadata+xml")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ------------------------------------------------------------------ answers

    def redirect(self, to: str, status: int = 302) -> None:
        self.send_response(status)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def answer(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def page(self, status: int, body: str) -> None:
        data = (f"<!doctype html><title>{html.escape(NAME)}</title>"
                f"<h1>{html.escape(NAME)}</h1>{body}").encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_) -> None:
        pass


if __name__ == "__main__":
    host, port = HERE.removeprefix("http://").split(":")
    print(f"{NAME} at {HERE}, signing in at {IDP['entity']}", flush=True)
    ThreadingHTTPServer((host, int(port)), ServiceProvider).serve_forever()
    sys.exit(0)
