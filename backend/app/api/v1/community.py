from typing import List, Optional, Tuple
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.core.roles import is_admin

from app.api.dependencies.connections import get_connection
from app.api.middleware.auth_middleware import auth_middleware, auth_middleware_optional, member_middleware
from app.models.community_model import CommunityModel, can_view_content
from app.models.community_share_model import CommunityShareModel
from app.models.user_model import UserModel
from app.services import mention_service
from app.services.audit_service import AuditService
from app.services.community_space_service import Access, access_to
from app.services.community_share_service import shows_share_button
from app.services.item_access import access_to_item
from app.schemas.community import (
    CommunityListResponse,
    CommunityResponse,
    CommentResponse,
    CreateCommentRequest,
    CreatePostRequest,
    EditCommentRequest,
    EditPostRequest,
    PersonToMention,
    PostDetailsWithReplies,
    PostListResponse,
    CommunitySortOption,
    PostSortOption,
    PostType,
)
from app.schemas.community_shares import NewsList

router = APIRouter(prefix="/community", tags=["Community"])


# Helper to check admin
def _is_admin(user: dict) -> bool:
    return is_admin(user)


async def _author(conn, target_type: str, target_id: str):
    table, key = ("forum_posts", "post_id") if target_type == "post" else ("comments", "comment_id")
    return await conn.fetchval(f"SELECT user_id FROM {table} WHERE {key} = $1", target_id)


async def _log_team_change(conn, user: dict, target_type: str, target_id: str, change: str,
                           author_id, details: Optional[dict] = None) -> None:
    """An admin editing or deleting someone else's post or reply is recorded in the audit log."""
    if author_id and str(author_id) != str(user["id"]):
        await AuditService(conn).log_action(
            user_id=str(user["id"]),
            action=f"moderation.{target_type}_{change}",
            target_type=target_type,
            target_id=target_id,
            metadata={"author_id": str(author_id), **(details or {})},
        )


_POST_NOT_FOUND = {
    "success": False,
    "error": {"code": "NOT_FOUND", "message": "Post not found"},
}


async def _visible_post(model: CommunityModel, post_id: UUID, current_user: Optional[dict]) -> Tuple[dict, Access]:
    """The post, if this viewer may read its community and the post itself (held and flagged posts only show to their
    author and the VOCHE Team, and those waiting for approval also to the community's moderators), or if it was shared
    with a community they can read."""
    user_id = current_user["id"] if current_user else None
    post = await model.get_post_details(str(post_id), user_id=user_id)
    access = await access_to_item(model.conn, current_user, "post", post_id, post["community_id"]) if post else None
    if not access or not (
        can_view_content(post, current_user) or (access.can_moderate and post["moderation_status"] == "pending")
    ):
        raise HTTPException(status_code=404, detail=_POST_NOT_FOUND)
    return post, access


async def _readable(conn, community_id: UUID, current_user: Optional[dict]) -> Access:
    access = await access_to(conn, current_user, community_id=community_id)
    if not access or not access.can_read:
        raise HTTPException(
            status_code=404,
            detail={"success": False, "error": {"code": "NOT_FOUND", "message": "Community not found"}},
        )
    return access


def _must_write(access: Access) -> None:
    if not access.can_write:
        raise HTTPException(status_code=403, detail={
            "success": False, "error": {"code": "MEMBERS_ONLY", "message": access.why_not("write in it")},
        })


async def _author_reads(conn, author_id, community_id) -> bool:
    """Someone who left a private community no longer hears what happens there."""
    access = await access_to(conn, {"id": author_id}, community_id=community_id) if author_id else None
    return bool(access and access.can_read)


async def _keep_mentions(conn, access: Access, user: dict, item: dict, chosen: List[UUID], post_id, comment_id=None) -> None:
    """After a change. Only the writer mentions people: not an admin who corrects the text."""
    chosen = chosen if str(item["user_id"]) == str(user["id"]) else []
    await mention_service.save(conn, access, item["user_id"], item["content"], chosen, post_id, comment_id)
    await mention_service.tell(conn, post_id)


async def _access_of(conn, target_type: str, target_id: UUID, current_user: dict) -> Optional[Access]:
    """What they may do in the community of a post or reply. None if it doesn't exist."""
    community_id = await conn.fetchval(
        "SELECT community_id FROM forum_posts WHERE post_id = $1" if target_type == "post" else
        "SELECT p.community_id FROM comments c JOIN forum_posts p USING (post_id) WHERE c.comment_id = $1",
        target_id,
    )
    return await access_to(conn, current_user, community_id=community_id) if community_id else None


# ======================================================================
# COMMUNITIES (public)
# ======================================================================

# ----------------------------------------------------------------------
# 1. LIST COMMUNITIES
# ----------------------------------------------------------------------
@router.get("/", response_model=CommunityListResponse)
async def list_communities(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    type: Optional[str] = Query(None, description="Filter by community type"),
    sort: CommunitySortOption = Query(
        CommunitySortOption.most_members, description="Sort communities"
    ),
    conn=Depends(get_connection),
):
    """The open forums. Public endpoint. Communities with a space of their own: GET /community/spaces."""
    model = CommunityModel(conn)
    result = await model.list_active_communities(
        page=page,
        limit=limit,
        community_type=type,
        sort=sort.value,
    )
    return result





# ======================================================================
# GLOBAL FEED
# ======================================================================

# ----------------------------------------------------------------------
# 2. GLOBAL FEED (cross-community)
# ----------------------------------------------------------------------
@router.get("/feed", response_model=PostListResponse)
async def global_feed(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    category: Optional[str] = Query(None, description="Community name or ID"),
    sort: PostSortOption = Query(PostSortOption.recent, description="Sort posts"),
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """Posts from every community this person can read. Public endpoint with optional auth."""
    model = CommunityModel(conn)
    user_id = current_user["id"] if current_user else None
    result = await model.list_forum_posts(
        user_id=user_id,
        page=page,
        limit=limit,
        category=category,
        sort=sort.value,
    )
    return result


# ----------------------------------------------------------------------
# 2b. NEWS
# ----------------------------------------------------------------------
@router.get("/news", response_model=NewsList)
async def list_news(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=50), conn=Depends(get_connection)):
    """What the communities announce to everyone. Public endpoint."""
    return await CommunityShareModel(conn).list_news(page, limit)


# ----------------------------------------------------------------------
# 1b. GET SINGLE COMMUNITY
# ----------------------------------------------------------------------
@router.get("/{community_id}", response_model=CommunityResponse)
async def get_community(
    community_id: UUID,
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """Get a single community by ID. Public endpoint with optional auth."""
    await _readable(conn, community_id, current_user)
    model = CommunityModel(conn)
    community = await model.get_community_by_id(str(community_id))
    if not community:
        raise HTTPException(
            status_code=404,
            detail={
                "success": False,
                "error": {
                    "code": "NOT_FOUND",
                    "message": "Community not found",
                },
            },
        )
    return community


# ======================================================================
# COMMUNITY-SCOPED RESOURCES — /{community_id}/...
# ======================================================================

# ----------------------------------------------------------------------
# 3. LIST POSTS IN COMMUNITY
# ----------------------------------------------------------------------
@router.get("/{community_id}/posts", response_model=PostListResponse)
async def list_community_posts(
    community_id: UUID,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    sort: PostSortOption = Query(PostSortOption.recent, description="Sort posts"),
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """List posts for a specific community. Public endpoint with optional auth."""
    await _readable(conn, community_id, current_user)
    model = CommunityModel(conn)
    user_id = current_user["id"] if current_user else None
    result = await model.list_forum_posts(
        user_id=user_id,
        page=page,
        limit=limit,
        category=str(community_id),
        sort=sort.value,
        one_community=True,
    )
    return result


@router.get("/{community_id}/people-to-mention", response_model=List[PersonToMention])
async def people_to_mention(
    community_id: UUID,
    search: Optional[str] = Query(None, max_length=100),
    post_id: Optional[UUID] = Query(None, description="The discussion they reply in"),
    conn=Depends(get_connection),
    current_user: dict = Depends(member_middleware),
):
    """Whom you can mention with @: the members of the community, or in an open forum who already wrote in the discussion."""
    if post_id:
        _, access = await _visible_post(CommunityModel(conn), post_id, current_user)
    else:
        access = await _readable(conn, community_id, current_user)
    _must_write(access)
    return await mention_service.suggest(conn, access, current_user["id"], search, post_id)


# ----------------------------------------------------------------------
# 4. CREATE POST IN COMMUNITY
# ----------------------------------------------------------------------
@router.post("/{community_id}/posts", status_code=status.HTTP_201_CREATED)
async def create_post(
    community_id: UUID,
    request: CreatePostRequest,
    conn=Depends(get_connection),
    current_user: dict = Depends(member_middleware),
):
    """Create a new forum post. It appears once a moderator approved it (a moderator's own post at once)."""
    access = await _readable(conn, community_id, current_user)
    _must_write(access)
    if access.is_space and request.post_type == PostType.announcement and not access.can_moderate:
        raise HTTPException(status_code=403, detail={"success": False, "error": {
            "code": "MODERATORS_ONLY", "message": "Only the moderators of this community write announcements",
        }})
    model = CommunityModel(conn)
    try:
        payload = request.model_dump()
        payload["community_id"] = community_id
        post = await model.create_post(
            user_id=current_user["id"],
            payload=payload,
            by_moderator=access.can_moderate,
        )
        await mention_service.save(conn, access, current_user["id"], post["content"], request.mentions, post["post_id"])
        await mention_service.tell(conn, post["post_id"])
        return {"success": True, "data": post}
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail={
                "success": False,
                "error": {
                    "code": "INVALID_REQUEST",
                    "message": str(e),
                },
            },
        )


# ----------------------------------------------------------------------
# 5. GET POST DETAILS
# ----------------------------------------------------------------------
@router.get("/{community_id}/posts/{post_id}", response_model=PostDetailsWithReplies)
async def get_post(
    community_id: UUID,
    post_id: UUID,
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """Get post details with replies. Public endpoint with optional auth."""
    model = CommunityModel(conn)

    user_id = current_user["id"] if current_user else None
    post, access = await _visible_post(model, post_id, current_user)

    # Increment views
    await model.increment_post_views(str(post_id))

    # Who writes a reply writes it for the community of the post, not for everyone it is shared with
    comments = [] if access.is_shared else await model.get_post_comments(
        str(post_id), user_id=user_id, is_admin=bool(current_user and _is_admin(current_user))
    )

    return {
        "post": post, "replies": comments, "replies_hidden": access.is_shared,
        "can_share": await shows_share_button(conn, current_user, "post", post_id, access),
    }


# ----------------------------------------------------------------------
# 6. EDIT POST
# ----------------------------------------------------------------------
@router.patch("/{community_id}/posts/{post_id}")
async def edit_post(
    community_id: UUID,
    post_id: UUID,
    request: EditPostRequest,
    conn=Depends(get_connection),
    current_user: dict = Depends(member_middleware),
):
    """Edit a post. Only author or admin. Auth required."""
    model = CommunityModel(conn)
    updates = request.model_dump(exclude_unset=True, exclude={"mentions"})
    if not updates:
        raise HTTPException(
            status_code=400,
            detail={
                "success": False,
                "error": {
                    "code": "INVALID_REQUEST",
                    "message": "No updates provided",
                },
            },
        )
    author_id = await _author(conn, "post", str(post_id)) if _is_admin(current_user) else None
    access = await _access_of(conn, "post", post_id, current_user)
    if access:
        _must_write(access)
    try:
        post = await model.edit_post(
            post_id=str(post_id),
            user_id=current_user["id"],
            payload=updates,
            is_admin=_is_admin(current_user),
            by_moderator=bool(access and access.can_moderate),
        )
        if not post:
            raise HTTPException(
                status_code=404,
                detail={
                    "success": False,
                    "error": {"code": "NOT_FOUND", "message": "Post not found"},
                },
            )
        await _keep_mentions(conn, access, current_user, post, request.mentions, post_id)
        await _log_team_change(conn, current_user, "post", str(post_id), "edited", author_id,
                               {"fields": sorted(updates)})
        return {"success": True, "data": post}
    except PermissionError as e:
        raise HTTPException(
            status_code=403,
            detail={
                "success": False,
                "error": {"code": "FORBIDDEN", "message": str(e)},
            },
        )


# ----------------------------------------------------------------------
# 7. DELETE POST
# ----------------------------------------------------------------------
@router.delete("/{community_id}/posts/{post_id}", status_code=status.HTTP_200_OK)
async def delete_post(
    community_id: UUID,
    post_id: UUID,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Soft delete a post. Only its author, a moderator of its community or an admin. Auth required."""
    model = CommunityModel(conn)
    access = await _access_of(conn, "post", post_id, current_user)
    moderates = bool(access and access.can_moderate)
    author_id = await _author(conn, "post", str(post_id)) if moderates else None
    try:
        deleted = await model.soft_delete_post(
            post_id=str(post_id),
            user_id=current_user["id"],
            is_admin=moderates,
        )
        if not deleted:
            raise HTTPException(
                status_code=404,
                detail={
                    "success": False,
                    "error": {"code": "NOT_FOUND", "message": "Post not found"},
                },
            )
        await _log_team_change(conn, current_user, "post", str(post_id), "deleted", author_id)
        return {"success": True, "message": "Post deleted"}
    except PermissionError as e:
        raise HTTPException(
            status_code=403,
            detail={
                "success": False,
                "error": {"code": "FORBIDDEN", "message": str(e)},
            },
        )


# ----------------------------------------------------------------------
# 8a. REPLY TO POST
# ----------------------------------------------------------------------
@router.post(
    "/{community_id}/posts/{post_id}/replies",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def reply_to_post(
    community_id: UUID,
    post_id: UUID,
    request: CreateCommentRequest,
    conn=Depends(get_connection),
    current_user: dict = Depends(member_middleware),
):
    """Reply to a post. Auth required."""
    model = CommunityModel(conn)
    from app.services.notification_service import NotificationService
    from app.schemas.notification import NotificationType

    _, access = await _visible_post(model, post_id, current_user)
    _must_write(access)

    try:
        comment = await model.create_comment(
            post_id=str(post_id),
            user_id=current_user["id"],
            content=request.content,
            parent_comment_id=str(request.parent_comment_id)
            if request.parent_comment_id
            else None,
        )

        await mention_service.save(conn, access, current_user["id"], request.content, request.mentions, post_id, comment["comment_id"])
        mentioned = await mention_service.tell(conn, post_id)

        # TRIGGER NOTIFICATION: COMMUNITY_REPLY (not for a reply held for review, or to a writer who just heard they are in it)
        try:
            post = await model.get_post_details(str(post_id))
            if comment["moderation_status"] == "approved" and post and post["user_id"] != current_user["id"] \
                    and str(post["user_id"]) not in mentioned \
                    and await _author_reads(conn, post["user_id"], post["community_id"]):
                notif_service = NotificationService(conn)
                await notif_service.notify_user(
                    user_id=post["user_id"],
                    notif_type=NotificationType.COMMUNITY_REPLY,
                    data={
                        "replier_name": await UserModel(conn).get_display_name(current_user["id"]),
                        "post_title": post["title"],
                        "link": f"/community/{community_id}/posts/{post_id}"
                    }
                )
        except Exception as e:
            # Notifications shouldn't break the original action
            pass

        return comment
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail={
                "success": False,
                "error": {"code": "INVALID_REQUEST", "message": str(e)},
            },
        )


# ----------------------------------------------------------------------
# 8b. EDIT REPLY
# ----------------------------------------------------------------------
@router.patch("/{community_id}/replies/{comment_id}", response_model=CommentResponse)
async def edit_reply(
    community_id: UUID,
    comment_id: UUID,
    request: EditCommentRequest,
    conn=Depends(get_connection),
    current_user: dict = Depends(member_middleware),
):
    """Edit a reply/comment. Only author or admin. Auth required."""
    model = CommunityModel(conn)
    author_id = await _author(conn, "comment", str(comment_id)) if _is_admin(current_user) else None
    access = await _access_of(conn, "comment", comment_id, current_user)
    if access:
        _must_write(access)
    try:
        comment = await model.edit_comment(
            comment_id=str(comment_id),
            user_id=current_user["id"],
            content=request.content,
            is_admin=_is_admin(current_user),
        )
        if not comment:
            raise HTTPException(
                status_code=404,
                detail={
                    "success": False,
                    "error": {"code": "NOT_FOUND", "message": "Comment not found"},
                },
            )
        await _keep_mentions(conn, access, current_user, comment, request.mentions, comment["post_id"], comment_id)
        await _log_team_change(conn, current_user, "comment", str(comment_id), "edited", author_id)
        return comment
    except PermissionError as e:
        raise HTTPException(
            status_code=403,
            detail={
                "success": False,
                "error": {"code": "FORBIDDEN", "message": str(e)},
            },
        )


# ----------------------------------------------------------------------
# 8c. DELETE REPLY
# ----------------------------------------------------------------------
@router.delete("/{community_id}/replies/{comment_id}", status_code=status.HTTP_200_OK)
async def delete_reply(
    community_id: UUID,
    comment_id: UUID,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Soft delete a reply/comment. Only its author, a moderator of its community or an admin. Auth required."""
    model = CommunityModel(conn)
    access = await _access_of(conn, "comment", comment_id, current_user)
    moderates = bool(access and access.can_moderate)
    author_id = await _author(conn, "comment", str(comment_id)) if moderates else None
    try:
        deleted = await model.soft_delete_comment(
            comment_id=str(comment_id),
            user_id=current_user["id"],
            is_admin=moderates,
        )
        if not deleted:
            raise HTTPException(
                status_code=404,
                detail={
                    "success": False,
                    "error": {"code": "NOT_FOUND", "message": "Comment not found"},
                },
            )
        await _log_team_change(conn, current_user, "comment", str(comment_id), "deleted", author_id)
        return {"success": True, "message": "Comment deleted"}
    except PermissionError as e:
        raise HTTPException(
            status_code=403,
            detail={
                "success": False,
                "error": {"code": "FORBIDDEN", "message": str(e)},
            },
        )


# ----------------------------------------------------------------------
# 8d. GET POST REPLIES
# ----------------------------------------------------------------------
@router.get("/{community_id}/posts/{post_id}/replies", response_model=List[CommentResponse])
async def get_post_replies(
    community_id: UUID,
    post_id: UUID,
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """Get all replies for a post. Public endpoint with optional auth."""
    model = CommunityModel(conn)
    user_id = current_user["id"] if current_user else None
    _, access = await _visible_post(model, post_id, current_user)
    if access.is_shared:
        return []
    comments = await model.get_post_comments(
        str(post_id), user_id=user_id, is_admin=bool(current_user and _is_admin(current_user))
    )
    return comments


# ----------------------------------------------------------------------
# 9a. LIKE POST
# ----------------------------------------------------------------------
@router.post("/{community_id}/posts/{post_id}/like")
async def like_post(
    community_id: UUID,
    post_id: UUID,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Like a post. Auth required."""
    model = CommunityModel(conn)
    from app.services.notification_service import NotificationService
    from app.schemas.notification import NotificationType

    await _visible_post(model, post_id, current_user)

    try:
        result = await model.like_post(str(post_id), current_user["id"])

        # TRIGGER NOTIFICATION: COMMUNITY_LIKE
        try:
            post = await model.get_post_details(str(post_id))
            if post and post["user_id"] != current_user["id"] and await _author_reads(conn, post["user_id"], post["community_id"]):
                 notif_service = NotificationService(conn)
                 await notif_service.notify_user(
                     user_id=post["user_id"],
                     notif_type=NotificationType.COMMUNITY_LIKE,
                     data={
                         "user_name": await UserModel(conn).get_display_name(current_user["id"]),
                         "link": f"/community/{community_id}/posts/{post_id}"
                     }
                 )
        except:
            pass

        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(
            status_code=404,
            detail={
                "success": False,
                "error": {"code": "NOT_FOUND", "message": str(e)},
            },
        )


@router.post("/{community_id}/posts/{post_id}/unlike")
async def unlike_post(
    community_id: UUID,
    post_id: UUID,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Unlike a post. Auth required."""
    model = CommunityModel(conn)
    try:
        result = await model.unlike_post(str(post_id), current_user["id"])
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(
            status_code=404,
            detail={
                "success": False,
                "error": {"code": "NOT_FOUND", "message": str(e)},
            },
        )


# ----------------------------------------------------------------------
# 9b. LIKE REPLY
# ----------------------------------------------------------------------
@router.post("/{community_id}/replies/{comment_id}/like")
async def like_reply(
    community_id: UUID,
    comment_id: UUID,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Like a reply/comment. Auth required."""
    model = CommunityModel(conn)
    from app.services.notification_service import NotificationService
    from app.schemas.notification import NotificationType

    access = await _access_of(conn, "comment", comment_id, current_user)
    if access and not access.can_read:
        raise HTTPException(status_code=404, detail=_POST_NOT_FOUND)

    try:
        result = await model.like_comment(str(comment_id), current_user["id"])

        # TRIGGER NOTIFICATION: COMMUNITY_LIKE for reply
        try:
             # Need author of comment
             comment_sql = "SELECT user_id, post_id FROM comments WHERE comment_id = $1"
             row = await conn.fetchrow(comment_sql, str(comment_id))
             if row and row["user_id"] != current_user["id"] and await _author_reads(conn, row["user_id"], access.community["community_id"]):
                  notif_service = NotificationService(conn)
                  await notif_service.notify_user(
                      user_id=row["user_id"],
                      notif_type=NotificationType.COMMUNITY_LIKE,
                      data={
                          "user_name": await UserModel(conn).get_display_name(current_user["id"]),
                          "link": f"/community/{community_id}/posts/{row['post_id']}"
                      }
                  )
        except:
             pass

        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(
            status_code=404,
            detail={
                "success": False,
                "error": {"code": "NOT_FOUND", "message": str(e)},
            },
        )


@router.post("/{community_id}/replies/{comment_id}/unlike")
async def unlike_reply(
    community_id: UUID,
    comment_id: UUID,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Unlike a reply/comment. Auth required."""
    model = CommunityModel(conn)
    try:
        result = await model.unlike_comment(str(comment_id), current_user["id"])
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(
            status_code=404,
            detail={
                "success": False,
                "error": {"code": "NOT_FOUND", "message": str(e)},
            },
        )


