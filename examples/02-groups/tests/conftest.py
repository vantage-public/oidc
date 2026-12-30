import httpx
import pytest

from browser import APP, REALM, Browser, pages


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


def administrator() -> httpx.Client:
    """Keycloak's administrator. The token lasts about a minute."""
    token = httpx.post(
        f"{pages.KEYCLOAK}/realms/master/protocol/openid-connect/token",
        data={"grant_type": "password", "client_id": "admin-cli",
              "username": "admin", "password": "demo-admin"},
    ).raise_for_status().json()["access_token"]
    return httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=4)


def vantage_groups(change):
    """At the Vantage provider, groups are those of the person's grant in this app (`groups`),
    a row in its directory. An idp-mock's are fixed in its API file."""
    if pages.PROVIDER == "idp-mock":
        pytest.skip("idp-mock: an idp-mock's people are fixed in its API file (CONCERNS.md C5)")
    undo = []

    def apply(username: str, *args) -> None:
        now = pages.groups("vantage-oidc", "groups", username)
        undo.append(pages.set_groups("vantage-oidc", "groups", username, change(now, *args)))

    return apply, undo


@pytest.fixture
def leave_group():
    """leave_group(username, group): undone after the test."""
    if pages.PROVIDER != "keycloak":
        leave, undo = vantage_groups(lambda now, group: [g for g in now if g != f"/{group}"])
        yield leave
        for step in reversed(undo):
            step()
        return
    admin = administrator()
    users = REALM.replace("/realms/", "/admin/realms/") + "/users"
    left = []

    def leave(username: str, group: str) -> None:
        [user] = admin.get(users, params={"username": username, "exact": "true"}).json()
        joined = f"{users}/{user['id']}/groups"
        [found] = [g for g in admin.get(joined).json() if g["name"] == group]
        left.append(f"{joined}/{found['id']}")
        admin.delete(left[-1]).raise_for_status()

    yield leave
    for membership in left:
        administrator().put(membership).raise_for_status()


@pytest.fixture
def join_group():
    """join_group(username, group): undone after the test."""
    if pages.PROVIDER != "keycloak":
        join, undo = vantage_groups(lambda now, group: [*now, f"/{group}"])
        yield join
        for step in reversed(undo):
            step()
        return
    admin = administrator()
    base = REALM.replace("/realms/", "/admin/realms/")
    joined = []

    def join(username: str, group: str) -> None:
        [user] = admin.get(f"{base}/users", params={"username": username, "exact": "true"}).json()
        [found] = [g for g in admin.get(f"{base}/groups").json() if g["name"] == group]
        joined.append(f"{base}/users/{user['id']}/groups/{found['id']}")
        admin.put(joined[-1]).raise_for_status()

    yield join
    for membership in joined:
        administrator().delete(membership).raise_for_status()


@pytest.fixture
def join_new_group():
    """join_new_group(username, parent, name): a group made for the test and removed after it.
    At the Vantage provider a group is only a path in a grant, so it needs no making."""
    if pages.PROVIDER != "keycloak":
        join, undo = vantage_groups(lambda now, parent, name: [*now, f"/{parent}/{name}"])
        yield lambda username, parent, name: join(username, parent, name)
        for step in reversed(undo):
            step()
        return
    admin = administrator()
    base = REALM.replace("/realms/", "/admin/realms/")
    made = []

    def join(username: str, parent: str, name: str) -> None:
        [above] = [g for g in admin.get(f"{base}/groups").json() if g["name"] == parent]
        answer = admin.post(f"{base}/groups/{above['id']}/children", json={"name": name})
        made.append(f"{base}/groups/{answer.raise_for_status().json()['id']}")
        [user] = admin.get(f"{base}/users", params={"username": username, "exact": "true"}).json()
        admin.put(made[-1].replace("/groups/", f"/users/{user['id']}/groups/")).raise_for_status()

    yield join
    for group in made:
        administrator().delete(group).raise_for_status()
