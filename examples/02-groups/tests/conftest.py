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


def groups_of(username: str) -> list[str]:
    """The person's groups at the Vantage provider: their people row's `groups`."""
    with PROVIDER.idp_admin() as admin:
        return admin.get(f"/people/{username}").raise_for_status().json()["groups"] or []


@pytest.fixture
def change_groups():
    """At the Vantage provider a group is a path in the person's `groups` list, changed on its
    admin desk: change_groups(username, how), where `how` makes the new list from the old.
    Undone after the test."""
    undo = []
    yield lambda username, how: undo.append(
        PROVIDER.change_person(username, groups=how(groups_of(username))))
    for step in reversed(undo):
        step()


@pytest.fixture
def leave_group(change_groups):
    """leave_group(username, group): undone after the test."""
    if pages.PROVIDER != "keycloak":
        yield lambda username, group: change_groups(
            username, lambda now: [g for g in now if g != f"/{group}"])
        return
    admin = PROVIDER.keycloak_admin()
    left = []

    def leave(username: str, group: str) -> None:
        [user] = admin.get("/users", params={"username": username, "exact": "true"}).json()
        joined = f"/users/{user['id']}/groups"
        [found] = [g for g in admin.get(joined).json() if g["name"] == group]
        left.append(f"{joined}/{found['id']}")
        admin.delete(left[-1]).raise_for_status()

    yield leave
    with PROVIDER.keycloak_admin() as admin:
        for membership in left:
            admin.put(membership).raise_for_status()


@pytest.fixture
def join_group(change_groups):
    """join_group(username, group): undone after the test."""
    if pages.PROVIDER != "keycloak":
        yield lambda username, group: change_groups(username, lambda now: [*now, f"/{group}"])
        return
    admin = PROVIDER.keycloak_admin()
    joined = []

    def join(username: str, group: str) -> None:
        [user] = admin.get("/users", params={"username": username, "exact": "true"}).json()
        [found] = [g for g in admin.get("/groups").json() if g["name"] == group]
        joined.append(f"/users/{user['id']}/groups/{found['id']}")
        admin.put(joined[-1]).raise_for_status()

    yield join
    with PROVIDER.keycloak_admin() as admin:
        for membership in joined:
            admin.delete(membership).raise_for_status()


@pytest.fixture
def join_new_group(change_groups):
    """join_new_group(username, parent, name): a group made for the test and removed after it.
    At the Vantage provider a group is only a path in the person's list, so it needs no making."""
    if pages.PROVIDER != "keycloak":
        yield lambda username, parent, name: change_groups(
            username, lambda now: [*now, f"/{parent}/{name}"])
        return
    admin = PROVIDER.keycloak_admin()
    made = []

    def join(username: str, parent: str, name: str) -> None:
        [above] = [g for g in admin.get("/groups").json() if g["name"] == parent]
        answer = admin.post(f"/groups/{above['id']}/children", json={"name": name})
        made.append(f"/groups/{answer.raise_for_status().json()['id']}")
        [user] = admin.get("/users", params={"username": username, "exact": "true"}).json()
        admin.put(made[-1].replace("/groups/", f"/users/{user['id']}/groups/")).raise_for_status()

    yield join
    with PROVIDER.keycloak_admin() as admin:
        for group in made:
            admin.delete(group).raise_for_status()
