"""Communities with a space of their own, the committees and working groups in them, and joint spaces: who may do what is
decided in community_space_service, community_committee_service and community_joint_service."""
from contextlib import contextmanager
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.api.dependencies.connections import get_connection
from app.api.middleware.auth_middleware import auth_middleware, auth_middleware_optional, member_middleware
from app.schemas.community_spaces import (
    CommitteeAddress, GroupResult, Invite, JoinRequest, JoinResponse, JointInvitation, Mute, NewCommittee, NewGroup, NewJointSpace,
    PartnerInvitation, PinRequest, PostDecision, ReportDecision, ReportedPost, RequestDecision, RequestsResponse, RoleChange,
    SpaceDetails, SpaceMemberList, SpaceSettings, SpaceSummary, WaitingPost, Warn,
)
from app.services import community_committee_service as committees
from app.services import community_joint_service as joint
from app.services import community_moderation_service as moderation
from app.services import community_space_service as spaces
from app.services.approval_service import ApprovalError
from app.services.avatar_service import delete_avatar, save_avatar

router = APIRouter(prefix="/community/spaces", tags=["Community spaces"])


@contextmanager
def _refusals():
    try:
        yield
    except ApprovalError as e:
        raise HTTPException(
            status_code=e.status_code,
            detail={"success": False, "error": {"code": e.code, "message": e.message}},
        )


@router.get("", response_model=List[SpaceSummary])
async def list_spaces(conn=Depends(get_connection), user: Optional[dict] = Depends(auth_middleware_optional)):
    return await spaces.list_spaces(conn, user)


@router.get("/{slug}", response_model=SpaceDetails)
async def show_space(
    slug: str,
    invite: Optional[str] = Query(None, max_length=64),
    conn=Depends(get_connection),
    user: Optional[dict] = Depends(auth_middleware_optional),
):
    """What everyone may know about it, and what this person may do in it."""
    with _refusals():
        return await spaces.show_space(conn, slug, user, invite)


# ── Members ─────────────────────────────────────────────────────────────────
@router.post("/{slug}/join", response_model=JoinResponse)
async def join(slug: str, request: JoinRequest, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    with _refusals():
        return {"status": await spaces.join(conn, slug, user, request.invite, request.note or None)}


@router.delete("/{slug}/join", status_code=status.HTTP_204_NO_CONTENT)
async def leave(slug: str, conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    """Leave, or take back a request to join."""
    with _refusals():
        await spaces.leave(conn, slug, user)


@router.get("/{slug}/members", response_model=SpaceMemberList)
async def list_members(
    slug: str,
    search: Optional[str] = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    conn=Depends(get_connection),
    user: dict = Depends(auth_middleware),
):
    with _refusals():
        return await spaces.list_members(conn, slug, user, (search or "").strip() or None, page, limit)


@router.patch("/{slug}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def change_role(
    slug: str, user_id: UUID, request: RoleChange, conn=Depends(get_connection), user: dict = Depends(member_middleware)
):
    with _refusals():
        await spaces.change_role(conn, slug, user, str(user_id), request.role, request.guest_until)


@router.delete("/{slug}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(slug: str, user_id: UUID, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    with _refusals():
        await spaces.remove_member(conn, slug, user, str(user_id))


@router.post("/{slug}/members/{user_id}/warning", status_code=status.HTTP_204_NO_CONTENT)
async def warn_member(slug: str, user_id: UUID, request: Warn, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """For the moderators. The person is told why."""
    with _refusals():
        await moderation.warn(conn, slug, user, str(user_id), request.reason)


@router.put("/{slug}/members/{user_id}/mute", status_code=status.HTTP_204_NO_CONTENT)
async def mute_member(slug: str, user_id: UUID, request: Mute, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """For the moderators. They can read everything here, but not write until it is over."""
    with _refusals():
        await moderation.mute(conn, slug, user, str(user_id), request.days, request.reason)


@router.delete("/{slug}/members/{user_id}/mute", status_code=status.HTTP_204_NO_CONTENT)
async def end_mute(slug: str, user_id: UUID, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    with _refusals():
        await moderation.end_mute(conn, slug, user, str(user_id))


@router.get("/{slug}/requests", response_model=RequestsResponse)
async def list_requests(slug: str, conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    with _refusals():
        return await spaces.list_requests(conn, slug, user)


@router.post("/{slug}/requests/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def decide_request(
    slug: str, user_id: UUID, request: RequestDecision, conn=Depends(get_connection), user: dict = Depends(member_middleware)
):
    with _refusals():
        await spaces.decide_request(conn, slug, user, str(user_id), request.accept)


@router.post("/{slug}/invite", response_model=Invite)
async def new_invite(slug: str, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    with _refusals():
        return await spaces.new_invite(conn, slug, user)


@router.delete("/{slug}/invite", status_code=status.HTTP_204_NO_CONTENT)
async def stop_invite(slug: str, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    with _refusals():
        await spaces.stop_invite(conn, slug, user)


# ── Settings ────────────────────────────────────────────────────────────────
@router.put("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def change_settings(slug: str, request: SpaceSettings, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    with _refusals():
        await spaces.change_settings(conn, slug, user, {**request.model_dump(), "rules": request.rules or None})


async def _set_picture(conn, slug: str, user: dict, picture: str, file: UploadFile) -> None:
    """PNG, JPEG or WEBP, up to 2 MB. Anyone with its address can see it, like a profile picture."""
    with _refusals():
        await spaces.managed(conn, slug, user)  # before a file is stored
        url = await save_avatar(f"community-{slug}-{picture}", file)
        try:
            await delete_avatar(await spaces.set_picture(conn, slug, user, picture, url))
        except ApprovalError:
            await delete_avatar(url)
            raise


async def _remove_picture(conn, slug: str, user: dict, picture: str) -> None:
    with _refusals():
        await delete_avatar(await spaces.set_picture(conn, slug, user, picture, None))


@router.put("/{slug}/logo", status_code=status.HTTP_204_NO_CONTENT)
async def set_logo(slug: str, file: UploadFile = File(...), conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    await _set_picture(conn, slug, user, "logo", file)


@router.delete("/{slug}/logo", status_code=status.HTTP_204_NO_CONTENT)
async def remove_logo(slug: str, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    await _remove_picture(conn, slug, user, "logo")


@router.put("/{slug}/banner", status_code=status.HTTP_204_NO_CONTENT)
async def set_banner(slug: str, file: UploadFile = File(...), conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """A wide picture at the top of its page: the website cuts it to a strip."""
    await _set_picture(conn, slug, user, "banner", file)


@router.delete("/{slug}/banner", status_code=status.HTTP_204_NO_CONTENT)
async def remove_banner(slug: str, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    await _remove_picture(conn, slug, user, "banner")


# ── Committees and working groups ───────────────────────────────────────────
@router.post("/{slug}/committees", response_model=CommitteeAddress, status_code=status.HTTP_201_CREATED)
async def create_committee(slug: str, request: NewCommittee, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """A committee, board or team inside this community. Whoever makes it is its first owner."""
    with _refusals():
        return await committees.create(conn, slug, user, request.model_dump())


@router.post("/{slug}/groups", response_model=CommitteeAddress, status_code=status.HTTP_201_CREATED)
async def create_group(slug: str, request: NewGroup, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """A working group inside this community or committee. Whoever makes it is its first owner."""
    with _refusals():
        return await committees.create(conn, slug, user, request.model_dump(), is_group=True)


@router.post("/{slug}/finish", status_code=status.HTTP_204_NO_CONTENT)
async def finish_group(slug: str, request: GroupResult, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """The work of this group is done: everyone in it can still read it, and nobody can write in it."""
    with _refusals():
        await committees.finish(conn, slug, user, request.outcome or None)


@router.delete("/{slug}/finish", status_code=status.HTTP_204_NO_CONTENT)
async def resume_group(slug: str, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    with _refusals():
        await committees.resume(conn, slug, user)


@router.get("/{slug}/closed-committees", response_model=List[CommitteeAddress])
async def list_closed_committees(slug: str, conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    """The closed committees and working groups in it, and the joint spaces it runs."""
    with _refusals():
        return await committees.list_closed(conn, slug, user)


@router.post("/{slug}/closed-committees/{committee}", status_code=status.HTTP_204_NO_CONTENT)
async def reopen_committee(slug: str, committee: str, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    with _refusals():
        await committees.reopen(conn, slug, committee, user)


@router.post("/{slug}/close", status_code=status.HTTP_204_NO_CONTENT)
async def close_committee(slug: str, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """Nobody can open it any more. Nothing is deleted, so it can be opened again."""
    with _refusals():
        await committees.close(conn, slug, user)


# ── Joint spaces, run by several communities ────────────────────────────────
@router.post("/{slug}/joint", response_model=CommitteeAddress, status_code=status.HTTP_201_CREATED)
async def create_joint_space(slug: str, request: NewJointSpace, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """A space that this community runs with others, once they say yes. Whoever makes it is its first owner."""
    with _refusals():
        return await joint.create(conn, slug, user, request.model_dump(exclude={"partners"}), request.partners)


@router.get("/{slug}/joint-invitations", response_model=List[JointInvitation])
async def list_joint_invitations(slug: str, conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    """The spaces that other communities want to run together with this one."""
    with _refusals():
        return await joint.invitations(conn, slug, user)


@router.post("/{slug}/joint-invitations/{space}", status_code=status.HTTP_204_NO_CONTENT)
async def answer_joint_invitation(
    slug: str, space: str, request: RequestDecision, conn=Depends(get_connection), user: dict = Depends(member_middleware)
):
    with _refusals():
        await joint.answer(conn, slug, user, space, request.accept)


@router.post("/{slug}/partners", status_code=status.HTTP_204_NO_CONTENT)
async def ask_partner(slug: str, request: PartnerInvitation, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """Ask another community to run this joint space too."""
    with _refusals():
        await joint.ask_another(conn, slug, user, request.slug)


@router.delete("/{slug}/partners/{community}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_partner(slug: str, community: str, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """Take an invitation back, or stop running this joint space with your own community."""
    with _refusals():
        await joint.take_out(conn, slug, user, community)


# ── Posts, for its moderators ───────────────────────────────────────────────
@router.get("/{slug}/waiting-posts", response_model=List[WaitingPost])
async def list_waiting_posts(slug: str, conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    with _refusals():
        return await spaces.list_waiting_posts(conn, slug, user)


@router.post("/{slug}/waiting-posts/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def decide_post(
    slug: str, item_id: UUID, request: PostDecision, conn=Depends(get_connection), user: dict = Depends(member_middleware)
):
    with _refusals():
        await spaces.decide_post(conn, slug, user, str(item_id), request.publish, request.reason or None)


@router.get("/{slug}/reports", response_model=List[ReportedPost])
async def list_reports(slug: str, conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    """What members reported here, without who did it. Not what only the VOCHE Team decides about."""
    with _refusals():
        return await moderation.list_reports(conn, slug, user)


@router.post("/{slug}/reports/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def decide_report(
    slug: str, item_id: UUID, request: ReportDecision, conn=Depends(get_connection), user: dict = Depends(member_middleware)
):
    """item_id: of the post, the reply or the chat message."""
    with _refusals():
        await moderation.decide_report(conn, slug, user, str(item_id), request.remove, request.person, request.days, request.reason or None)


@router.put("/{slug}/posts/{post_id}/pin", status_code=status.HTTP_204_NO_CONTENT)
async def pin_post(
    slug: str, post_id: UUID, request: PinRequest, conn=Depends(get_connection), user: dict = Depends(member_middleware)
):
    with _refusals():
        await spaces.pin_post(conn, slug, user, str(post_id), request.pinned)
