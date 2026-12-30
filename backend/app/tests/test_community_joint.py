"""Joint spaces: how communities agree to run one together, who may do what in it, and how it ends."""
import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.tests.test_community_committees import settings, slugs
from app.tests.test_community_hosting import overview
from app.tests.test_community_items import get, suggest
from app.tests.test_community_spaces import (  # noqa: F401  (people is a fixture)
    call, code, make_post_waiting, make_space, names, people, show, told,
)
from app.tests.test_moderation import BASE, fetch, fetchrow, make_post, make_user

pytestmark = pytest.mark.anyio

NEW = {"name": "One Health", "description": "Where animal and human health meet.", "partners": ["phcc"]}
SPACE = "one-health"


@pytest.fixture
async def ida(people):  # noqa: F811
    return await make_space(**{role: people[role] for role in ("owner", "admin", "moderator", "member", "guest")})


@pytest.fixture
async def phcc(client, people):  # noqa: F811
    """Its owner, its admin and a member."""
    them = {role: await make_user(client, f"phcc-{role}@example.com", "patient") for role in ("owner", "admin", "member")}
    await make_space("phcc", **them)
    return them


async def start(client, user, slug="ida", **changes):
    return await call(client, "POST", f"/{slug}/joint", user, json={**NEW, **changes})


async def answer(client, user, accept=True, slug="phcc", space=SPACE):
    return await call(client, "POST", f"/{slug}/joint-invitations/{space}", user, json={"accept": accept})


async def runs(client, user=None, slug=SPACE) -> list:
    return [partner["slug"] for partner in (await show(client, user, slug))["partners"]]


async def id_of(slug) -> str:
    return str((await fetchrow("SELECT community_id FROM communities WHERE slug = $1", slug))["community_id"])


@pytest.fixture
async def space(client, people, ida, phcc):  # noqa: F811
    """IDA and PHCC run it together."""
    assert (await start(client, people["admin"])).status_code == 201
    assert (await answer(client, phcc["admin"])).status_code == 204
    return await id_of(SPACE)


# ----------------------------------------------------------------------
# Starting one, and the answer
# ----------------------------------------------------------------------
async def test_two_communities_start_a_space(client, people, ida, phcc):  # noqa: F811
    res = await start(client, people["admin"], partners=["phcc", "ida", "phcc"])  # itself, and one twice, is no problem
    assert res.status_code == 201 and res.json() == {"slug": SPACE, "name": "One Health", "is_group": False, "is_joint": True}
    seen = await show(client, people["admin"], SPACE)
    assert (seen["my_role"], seen["is_joint"], seen["visibility"], seen["joining"]) == ("owner", True, "listed", "request")
    assert [p["slug"] for p in seen["partners"]] == ["ida"] and [p["slug"] for p in seen["invited_partners"]] == ["phcc"]

    # Until they say yes: no power, and only the admins of the space see that PHCC was asked
    for user in (None, people["outsider"], phcc["admin"]):
        seen = await show(client, user, SPACE)
        assert not seen["can_manage"] and seen["invited_partners"] == [] and not seen["can_read"]
    assert (await show(client, phcc["admin"], "phcc"))["waiting_joint"] == 1
    assert (await show(client, phcc["member"], "phcc"))["waiting_joint"] == 0
    assert (await show(client, slug="phcc"))["joint_count"] == 0 and (await show(client))["joint_count"] == 1
    assert "Run a space together?" in await told(phcc["owner"]) and "Run a space together?" in await told(phcc["admin"])
    assert "Run a space together?" not in await told(phcc["member"])
    invited = (await call(client, "GET", "/phcc/joint-invitations", phcc["admin"])).json()
    assert [(i["slug"], i["name"], i["run_by"]) for i in invited] == [(SPACE, "One Health", ["Space ida"])]

    # Who may answer: only the admins of PHCC
    for user in (people["admin"], phcc["member"], people["outsider"]):
        assert (await answer(client, user)).status_code == 403
        assert (await call(client, "GET", "/phcc/joint-invitations", user)).status_code == 403
    assert (await answer(client, phcc["admin"])).status_code == 204
    assert code(await answer(client, phcc["owner"])) == (409, "ALREADY_ANSWERED")

    assert await runs(client) == ["ida", "phcc"]  # visitors read who runs it
    seen = await show(client, phcc["admin"], SPACE)
    assert (seen["my_role"], seen["can_name_admins"], seen["member_count"]) == ("owner", True, 2)
    assert (await show(client, slug="phcc"))["joint_count"] == 1
    assert "Space phcc helps to run One Health" in await told(people["admin"])
    listed = {s["slug"]: s for s in (await call(client, "GET", "")).json()}
    assert [p["slug"] for p in listed[SPACE]["partners"]] == ["ida", "phcc"] and listed[SPACE]["parent_slug"] is None
    assert [p["you_run_it"] for p in listed[SPACE]["partners"]] == [False, False]
    done = [row["action"] for row in await fetch("SELECT action FROM audit_logs WHERE action LIKE 'community.%' ORDER BY created_at")]
    assert done == ["community.joint_created", "community.partner_asked", "community.partner_joined"]


async def test_a_no(client, people, ida, phcc):  # noqa: F811
    await start(client, people["admin"])
    assert (await answer(client, phcc["owner"], accept=False)).status_code == 204
    assert "An answer to your invitation" in await told(people["admin"])
    seen = await show(client, people["admin"], SPACE)
    assert [p["slug"] for p in seen["partners"]] == ["ida"] and seen["invited_partners"] == []
    assert not (await show(client, phcc["owner"], SPACE))["can_manage"]
    assert code(await answer(client, phcc["owner"])) == (409, "ALREADY_ANSWERED")


@pytest.mark.parametrize("who, status", [(None, 401), ("outsider", 403), ("guest", 403), ("member", 403), ("moderator", 403)])
async def test_only_admins_start_one(client, people, ida, phcc, who, status):  # noqa: F811
    assert (await start(client, people[who] if who else None)).status_code == status
    assert await fetchrow("SELECT 1 FROM communities WHERE is_joint") is None


async def test_which_communities_can_run_one(client, people, ida, phcc):  # noqa: F811
    await make_space("secret", "hidden", "invite", owner=people["admin"])
    committee = (await call(client, "POST", "/ida/committees", people["admin"], json={"name": "Vaccines", "description": "V."})).json()["slug"]
    # Something hidden gets the same answer as something that doesn't exist
    for other in ("secret", "nowhere", committee):
        assert code(await start(client, people["admin"], partners=[other])) == (404, "NOT_FOUND")
    assert code(await start(client, people["admin"], "secret")) == (409, "IS_HIDDEN")
    assert code(await start(client, people["admin"], committee)) == (400, "NOT_A_COMMUNITY")
    assert code(await start(client, people["admin"], partners=["ida"])) == (422, "NOBODY_ASKED")
    assert (await start(client, people["admin"], partners=[])).status_code == 422
    assert (await start(client, people["admin"], visibility="hidden")).status_code == 422
    assert await fetchrow("SELECT 1 FROM communities WHERE is_joint") is None  # nothing is left of a refused one

    # A name that is taken, and one that only a hidden community has
    assert code(await start(client, people["admin"], name="space PHCC")) == (409, "NAME_TAKEN")
    assert (await start(client, people["admin"], name="Space secret")).status_code == 201
    assert code(await start(client, people["admin"], name="space secret")) == (409, "NAME_TAKEN")
    # A joint space can't run another one
    assert code(await start(client, people["admin"], "space-secret")) == (400, "NOT_A_COMMUNITY")


# ----------------------------------------------------------------------
# Who may do what
# ----------------------------------------------------------------------
async def test_the_admins_of_each_community_run_it(client, people, phcc, space):  # noqa: F811
    # ida's owner and phcc's owner are not in it. They can read, manage and choose admins; the others can't
    for user in (people["owner"], phcc["owner"]):
        seen = await show(client, user, SPACE)
        assert seen["my_role"] is None and seen["can_read"] and seen["can_write"] and seen["can_manage"] and seen["can_name_admins"]
        assert list((await names(client, user, SPACE)).values()) == ["owner", "owner"]
        assert (await settings(client, user, SPACE, description="Changed.")).status_code == 204
    for user in (people["moderator"], people["member"], people["guest"], phcc["member"], people["outsider"]):
        seen = await show(client, user, SPACE)
        assert not (seen["can_read"] or seen["can_write"] or seen["can_moderate"] or seen["can_manage"])

    # What is in it: the feed, a post and an event
    post = f"/community/{space}/posts/{(await make_post(client, space, people['admin'], title='For both'))['post_id']}"
    for user, status in ((phcc["owner"], 200), (people["owner"], 200), (phcc["member"], 404), (None, 404)):
        assert (await get(client, post, user)).status_code == status
    event = (await suggest(client, phcc["admin"], space)).json()["event_id"]
    for user, status in ((people["owner"], 200), (phcc["owner"], 200), (phcc["member"], 404)):
        assert (await get(client, f"/events/{event}", user)).status_code == status


async def test_joining_is_as_in_any_community(client, people, phcc, space):  # noqa: F811
    res = await call(client, "POST", f"/{SPACE}/join", phcc["member"], json={"note": "I work on this"})
    assert res.json() == {"status": "requested"}
    assert (await call(client, "POST", f"/{SPACE}/requests/{phcc['member']['id']}", people["owner"], json={"accept": True})).status_code == 204
    assert (await show(client, phcc["member"], SPACE))["my_role"] == "member"
    # Whoever is put out of one community stays in what others run too
    assert (await call(client, "DELETE", f"/phcc/members/{phcc['member']['id']}", phcc["owner"])).status_code == 204
    assert (await show(client, phcc["member"], SPACE))["my_role"] == "member"
    # An admin of phcc who is put out there also loses what they could do from above
    await call(client, "PATCH", f"/{SPACE}/members/{phcc['admin']['id']}", people["owner"], json={"role": "member"})
    assert (await show(client, phcc["admin"], SPACE))["can_manage"]
    await call(client, "DELETE", f"/phcc/members/{phcc['admin']['id']}", phcc["owner"])
    seen = await show(client, phcc["admin"], SPACE)
    assert seen["my_role"] == "member" and not seen["can_manage"]


async def test_working_groups_in_it(client, people, phcc, space):  # noqa: F811
    res = await call(client, "POST", f"/{SPACE}/groups", phcc["owner"], json={"name": "Joint brief", "description": "Write it."})
    assert res.status_code == 201
    group = res.json()["slug"]
    assert (await show(client, people["owner"], group))["can_manage"]  # from above, through ida
    assert not (await show(client, people["member"], group))["can_read"]
    group_id = await id_of(group)
    post = f"/community/{group_id}/posts/{(await make_post(client, group_id, phcc['owner'], title='Draft'))['post_id']}"
    assert (await get(client, post, people["owner"])).status_code == 200
    # Once it is hidden, only its own people see it
    assert (await settings(client, phcc["owner"], group, visibility="hidden")).status_code == 204
    assert (await call(client, "GET", f"/{group}", people["owner"])).status_code == 404
    assert (await get(client, post, people["owner"])).status_code == 404
    assert code(await call(client, "POST", f"/{SPACE}/committees", people["owner"], json={"name": "Board", "description": "B."})) == (400, "IS_JOINT")


async def test_who_hears_that_something_waits(client, people, phcc, space):  # noqa: F811
    # Nobody in the space can approve: the admins of both communities hear it
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE community_members SET role = 'member' WHERE community_id = $1", space)
        await conn.execute("INSERT INTO community_members (community_id, user_id) VALUES ($1, $2)", space, people["member"]["id"])
    await make_post_waiting(client, space, people["member"])
    for user in (people["owner"], phcc["owner"]):
        assert "New post in One Health" in await told(user)
    assert "New post in One Health" not in await told(people["moderator"])


async def test_its_settings(client, people, phcc, space):  # noqa: F811
    assert (await settings(client, phcc["owner"], SPACE, name="One Health Forum")).status_code == 204  # no VOCHE admin needed
    assert code(await settings(client, people["owner"], SPACE, name="Space phcc")) == (409, "NAME_TAKEN")
    assert code(await settings(client, people["owner"], SPACE, visibility="hidden")) == (409, "IS_JOINT")
    # Its page shows who runs it, so a community that runs one can't become hidden
    assert code(await settings(client, people["owner"], "ida", visibility="hidden")) == (409, "RUNS_JOINT_SPACE")
    assert (await call(client, "GET", "/ida/joint-invitations", people["owner"])).json() == []


# ----------------------------------------------------------------------
# More communities, leaving, and the end
# ----------------------------------------------------------------------
async def test_asking_another_community(client, people, phcc, space):  # noqa: F811
    boss = await make_user(client, "ghfc@example.com", "patient")
    await make_space("ghfc", owner=boss)

    async def ask(user, slug="ghfc"):
        return await call(client, "POST", f"/{SPACE}/partners", user, json={"slug": slug})

    assert (await ask(people["member"])).status_code == 403
    assert code(await ask(people["owner"], "nowhere")) == (404, "NOT_FOUND")
    assert code(await ask(people["owner"], "phcc")) == (409, "ALREADY_ASKED")
    assert code(await call(client, "POST", "/ida/partners", people["owner"], json={"slug": "ghfc"})) == (400, "NOT_JOINT")
    assert (await ask(phcc["owner"])).status_code == 204
    assert code(await ask(people["owner"])) == (409, "ALREADY_ASKED")
    # Taken back before they answered
    assert (await call(client, "DELETE", f"/{SPACE}/partners/ghfc", people["owner"])).status_code == 204
    assert code(await answer(client, boss, slug="ghfc")) == (409, "ALREADY_ANSWERED")
    assert (await ask(people["owner"])).status_code == 204
    assert (await answer(client, boss, slug="ghfc")).status_code == 204
    assert await runs(client) == ["ghfc", "ida", "phcc"]


async def test_a_community_leaves(client, people, phcc, space):  # noqa: F811
    async def leave(user, slug):
        return await call(client, "DELETE", f"/{SPACE}/partners/{slug}", user)

    # Nobody puts another community out, and nobody closes it for the others
    assert code(await leave(people["owner"], "phcc")) == (403, "NOT_YOURS")
    assert (await leave(phcc["member"], "phcc")).status_code == 403
    assert code(await call(client, "POST", f"/{SPACE}/close", people["owner"])) == (409, "RUN_TOGETHER")
    assert (await leave(phcc["owner"], "phcc")).status_code == 204
    assert await runs(client) == ["ida"] and "Space phcc no longer runs One Health" in await told(people["admin"])
    assert not (await show(client, phcc["owner"], SPACE))["can_read"]
    assert (await show(client, phcc["admin"], SPACE))["my_role"] == "owner"  # its people stay

    # The last one closes it, and can open it again
    assert code(await leave(people["owner"], "ida")) == (409, "LAST_ONE")
    assert (await call(client, "POST", f"/{SPACE}/close", people["owner"])).status_code == 204
    assert (await call(client, "GET", f"/{SPACE}", people["owner"])).status_code == 404
    assert SPACE not in await slugs(client, people["admin"]) and (await show(client))["joint_count"] == 0
    closed = (await call(client, "GET", "/ida/closed-committees", people["owner"])).json()
    assert closed == [{"slug": SPACE, "name": "One Health", "is_group": False, "is_joint": True}]
    assert (await call(client, "GET", "/phcc/closed-committees", phcc["owner"])).json() == []
    assert (await call(client, "POST", f"/phcc/closed-committees/{SPACE}", phcc["owner"])).status_code == 404
    assert (await call(client, "POST", f"/ida/closed-committees/{SPACE}", people["owner"])).status_code == 204
    assert await runs(client) == ["ida"]


async def test_a_voche_admin_can_help(client, people, phcc, space):  # noqa: F811
    boss = await make_user(client, "ghfc@example.com", "patient")
    await make_space("ghfc", owner=boss)
    assert (await call(client, "POST", f"/{SPACE}/partners", people["voche"], json={"slug": "ghfc"})).status_code == 204
    assert (await answer(client, people["voche"], slug="ghfc")).status_code == 204
    assert (await show(client, people["voche"], SPACE))["my_role"] is None  # they only answered for it
    assert (await call(client, "DELETE", f"/{SPACE}/partners/ghfc", people["voche"])).status_code == 204
    assert (await call(client, "POST", f"/{SPACE}/close", people["voche"])).status_code == 204
    # It isn't a community of its own for the list of the admins
    assert SPACE not in {c["slug"] for c in (await overview(client, people["voche"]))["communities"]}


async def test_when_a_community_that_runs_it_closes(client, people, phcc, space):  # noqa: F811
    group = (await call(client, "POST", f"/{SPACE}/groups", phcc["owner"], json={"name": "Joint brief", "description": "Write it."})).json()["slug"]
    # PHCC goes: IDA goes on alone, and PHCC's admins have no more say
    assert (await call(client, "POST", "/phcc/close", people["voche"])).status_code == 204
    assert await runs(client) == ["ida"]
    assert not (await show(client, phcc["owner"], SPACE))["can_manage"]
    # IDA goes too: nobody is left to run it, so it closes with IDA, and opens again with it
    assert (await call(client, "POST", "/ida/close", people["voche"])).status_code == 204
    assert not {SPACE, group} & set(await slugs(client, people["voche"]))
    res = await client.post(f"{BASE}/community/hosting/communities/ida/open", headers=people["voche"]["headers"])
    assert res.status_code == 204
    assert {SPACE, group} <= set(await slugs(client, people["voche"]))
    assert await runs(client) == ["ida"]


async def test_the_migration_can_run_again(client, people, space):  # noqa: F811
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute((MIGRATIONS_DIR / "052_joint_spaces.sql").read_text(encoding="utf-8"))
    assert await runs(client) == ["ida", "phcc"]
