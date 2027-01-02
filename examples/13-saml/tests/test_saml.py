"""What the example promises. Needs the services: ./start.sh, with the same PROVIDER."""

from __future__ import annotations

import base64

from browser import HANDBOOK, WIKI, Browser

PERSISTENT = "urn:oasis:names:tc:SAML:2.0:nameid-format:persistent"


def name_id(service: str, username: str) -> str:
    browser = Browser()
    browser.sign_in(service, username)
    found = browser.me(service).json()
    assert found["format"] == PERSISTENT
    return found["name_id"]


def test_maya_signs_in_to_the_wiki_as_its_editor():
    maya = Browser()
    page = maya.sign_in(WIKI, "maya")
    assert "Signed in as Maya Lind: you may edit pages" in page.text, page.text[:300]
    me = maya.me(WIKI).json()
    assert me["email"] == "maya@example.com" and me["roles"] == ["editor"]


def test_omar_only_reads_it():
    omar = Browser()
    assert "you may read pages" in omar.sign_in(WIKI, "omar").text
    assert omar.me(WIKI).json()["roles"] == ["reader"]


def test_the_post_binding_signs_in_too():
    maya = Browser()
    page = maya.sign_in(HANDBOOK, "maya", binding="post")
    assert "Signed in as Maya Lind" in page.text, page.text[:300]
    # The wiki's roles are the wiki's: the handbook gets none.
    assert maya.me(HANDBOOK).json()["roles"] == []


def test_one_sign_in_at_the_provider_does_for_both_services():
    maya = Browser()
    maya.sign_in(WIKI, "maya")
    # Her session at the provider answers the handbook's request without a page of its own.
    action, fields = maya.response_for(HANDBOOK, "nobody-else")
    assert action == f"{HANDBOOK}/saml/acs"
    assert "Staff handbook" in maya.follow(maya.post(action, data=fields)).text


def test_each_service_sees_a_name_id_of_its_own_and_always_the_same_one():
    wiki, handbook = name_id(WIKI, "maya"), name_id(HANDBOOK, "maya")
    assert wiki != handbook
    assert name_id(WIKI, "maya") == wiki
    assert "maya" not in wiki.lower() and name_id(WIKI, "omar") != wiki


def test_a_changed_response_is_refused():
    omar = Browser()
    action, fields = omar.response_for(WIKI, "omar")
    xml = base64.b64decode(fields["SAMLResponse"]).decode()
    assert ">reader<" in xml
    fields["SAMLResponse"] = base64.b64encode(xml.replace(">reader<", ">editor<").encode()).decode()
    answer = omar.post(action, data=fields)
    assert answer.status_code == 400 and "no signature by the provider" in answer.text
    assert omar.me(WIKI).status_code == 401


def test_a_response_is_taken_once():
    maya = Browser()
    action, fields = maya.response_for(WIKI, "maya")
    assert maya.post(action, data=fields).status_code == 303
    again = maya.post(action, data=fields)
    assert again.status_code == 400 and "started in this browser" in again.text


def test_a_response_for_the_handbook_doesnt_open_the_wiki():
    maya = Browser()
    _, fields = maya.response_for(HANDBOOK, "maya")
    answer = maya.post(f"{WIKI}/saml/acs", data=fields)
    assert answer.status_code == 400
    assert maya.me(WIKI).status_code == 401


def test_a_response_counts_only_in_the_browser_that_asked_for_it():
    """Login CSRF: Omar signs in, keeps his Response, and gets Maya's browser to post it. The
    wiki would sign her in as Omar; it refuses, as her browser never asked."""
    _, omars = Browser().response_for(WIKI, "omar")
    maya = Browser()
    maya.get(f"{WIKI}/saml/login")                # she has a sign-in of her own under way
    answer = maya.post(f"{WIKI}/saml/acs", data=omars)
    assert answer.status_code == 400 and "started in this browser" in answer.text
    assert maya.me(WIKI).status_code == 401
