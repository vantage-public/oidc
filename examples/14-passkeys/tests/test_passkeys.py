"""The night-shift kiosk. Run in this order: the last test locks passkey sign-in from this
machine for 15 minutes (restart the provider to run them again sooner)."""

from __future__ import annotations

import httpx

from browser import Browser, phone

DESK = "http://127.0.0.1:8196"


def didnt_work(answer: httpx.Response) -> bool:
    """The provider's one answer to a passkey that failed, whatever the reason."""
    return answer.status_code == 400 and answer.json()["error"].startswith("That didn't work.")


def test_the_manager_makes_a_link_and_someone_new_enrols_on_it_once(manager):
    link = manager.enrolment_link("aiko")
    assert link.status_code == 200 and link.json()["name"] == "Aiko Tanaka"
    url = link.json()["link"]
    assert url.startswith("http://localhost:8195/passkeys/enrol/")
    before = len(manager.passkeys("aiko"))

    held = phone()
    saved = Browser().enrol(url, held, name="Aiko's phone")
    assert saved.status_code == 200, saved.text
    assert "passkey is saved" in saved.json()["message"]
    assert len(manager.passkeys("aiko")) == before + 1
    assert manager.passkeys("aiko")[-1] == {"name": "Aiko's phone", "disabled": False}

    # The link is used up: opened again, by anyone, it makes nothing.
    again = Browser()
    assert again.get(url).status_code == 404
    assert again.enrol(url, phone()).status_code == 404
    assert len(manager.passkeys("aiko")) == before + 1


def test_staff_clock_in_with_a_passkey_and_no_name(manager, enrolled):
    held = enrolled("aiko")
    kiosk = Browser()
    page = kiosk.clock_in(held)
    assert page.status_code == 200, page.text[:300]
    assert "<strong>Aiko Tanaka</strong> clocked in at" in page.text
    # Usernameless: the provider named no passkey, the phone picked its own for the site.
    assert kiosk.options["allowCredentials"] == []
    assert kiosk.options["rpId"] == "localhost"
    assert kiosk.options["userVerification"] == "required"
    assert manager.staff()["clock_ins"][-1]["name"] == "Aiko Tanaka"

    # The kiosk keeps no one signed in: the next clock-in is a passkey again.
    assert 'id="pk"' in kiosk.picker().text


def test_the_kiosk_takes_passkeys_only():
    page = Browser().clock_in_upstream("tomas")
    assert page.status_code == 403
    assert "the kiosk takes passkeys only" in page.text


def test_only_the_night_manager_makes_links():
    page = Browser().manager_sign_in("aiko")
    assert page.status_code == 403
    assert "only the night manager signs in here" in page.text
    assert httpx.get(f"{DESK}/staff").status_code == 401


def test_a_copied_passkey_is_refused_and_switched_off(manager, enrolled):
    held = enrolled("tomas")
    assert Browser().clock_in(held).status_code == 200
    twin = held.copy()                            # copied off the phone after one use
    assert Browser().clock_in(held).status_code == 200

    # The copy's counter is behind the phone's: the provider takes it for a clone.
    refused = Browser().clock_in(twin)
    assert didnt_work(refused)
    assert manager.passkeys("tomas")[-1]["disabled"] is True
    # It can't tell which is the real one, so the phone is refused too, until a new link.
    assert didnt_work(Browser().clock_in(held))


def test_a_lost_phone_s_passkeys_are_taken_away(manager, enrolled):
    held = enrolled("tomas")
    assert Browser().clock_in(held).status_code == 200

    removed = manager.remove_passkeys("tomas")
    assert removed.status_code == 200 and removed.json()["removed"] >= 1
    assert manager.passkeys("tomas") == []
    assert didnt_work(Browser().clock_in(held))


def test_failed_passkeys_lock_the_kiosk_for_a_while(enrolled):
    """Last: this locks passkey sign-in from 127.0.0.1 for 15 minutes."""
    aiko, dana = enrolled("aiko"), enrolled("dana")
    answers = []
    for _ in range(5):
        aiko.break_next = True                    # a signature that doesn't verify
        answers.append(Browser().clock_in(aiko))
        if answers[-1].status_code == 429:
            break
    assert didnt_work(answers[0])
    assert answers[-1].status_code == 429, [a.text for a in answers]
    assert "Wait 15 minutes" in answers[-1].json()["error"]

    # Locked now: Aiko's right passkey too, and anyone else's at the same kiosk (its address).
    assert Browser().clock_in(aiko).status_code == 429
    assert Browser().clock_in(dana).status_code == 429
