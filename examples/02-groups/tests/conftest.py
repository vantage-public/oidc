import httpx
import pytest

from browser import APP, PROVIDER, REALM, Browser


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
    """The provider's administrator. The token lasts about a minute."""
    token = httpx.post(
        f"{PROVIDER}/realms/master/protocol/openid-connect/token",
        data={"grant_type": "password", "client_id": "admin-cli",
              "username": "admin", "password": "demo-admin"},
    ).raise_for_status().json()["access_token"]
    return httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=4)


@pytest.fixture
def leave_group():
    """leave_group(username, group): undone after the test."""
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
    """join_new_group(username, parent, name): a group made for the test and removed after it."""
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
