import httpx
import pytest

from browser import APP, PROVIDER, Browser, pages


@pytest.fixture(scope="session")
def running_app():
    try:
        problem = None if httpx.get(f"{APP}/v1/ready", timeout=2).is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"no app at {APP}, start it with ./start.sh: {problem}", pytrace=False)


@pytest.fixture
def browser(running_app) -> Browser:
    return Browser()


@pytest.fixture
def give_role():
    """give_role(username, role): at Keycloak a client-role mapping, at the Vantage provider one
    more name in the person's `roles` (its admin desk). Undone after the test."""
    if pages.PROVIDER != "keycloak":
        undo = []

        def add(username: str, role: str) -> None:
            with PROVIDER.idp_admin() as admin:
                held = admin.get(f"/people/{username}").raise_for_status().json()["roles"] or []
            undo.append(PROVIDER.change_person(username, roles=[*held, role]))

        yield add
        for step in reversed(undo):
            step()
        return
    given = []

    def give(username: str, role: str) -> None:
        with PROVIDER.keycloak_admin() as admin:
            [user] = admin.get("/users", params={"username": username, "exact": "true"}).json()
            [client] = admin.get("/clients", params={"clientId": "roastery"}).json()
            found = admin.get(f"/clients/{client['id']}/roles/{role}").raise_for_status().json()
            held = f"/users/{user['id']}/role-mappings/clients/{client['id']}"
            given.append((held, [found]))
            admin.post(held, json=[found]).raise_for_status()

    yield give
    with PROVIDER.keycloak_admin() as admin:
        for held, roles in given:
            admin.request("DELETE", held, json=roles).raise_for_status()
