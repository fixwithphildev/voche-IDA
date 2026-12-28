"""
The chat of a working group: who is in it. Writing and reading is the same as in any chat: chat_service.

Everyone in the group is in its chat, except company accounts. Nobody approves a chat message before the others read it,
and companies may only be in touch with patients and caregivers through a Request the VOCHE Team approved
(messaging_rules). In the discussions of the group, which its moderators approve, companies take part as usual.
"""
from typing import Any

_IN_THE_CHAT = """
    SELECT m.user_id FROM community_members m
    JOIN communities c ON c.community_id = m.community_id AND c.is_active
    JOIN users u ON u.id = m.user_id
    WHERE m.community_id = $2 AND m.status = 'active' AND u.status <> 'deleted' AND u.user_type IS DISTINCT FROM 'industry'
"""


async def sync(conn, community_id: Any) -> None:
    """After every change to a group's name or members, or when it is closed or opened. Nothing happens for a community
    or a committee: they have no chat. A closed group has nobody in its chat; its messages stay."""
    channel_id = await conn.fetchval(
        """
        INSERT INTO chat_channels (channel_type, community_id, title)
        SELECT 'community_chat', community_id, name FROM communities WHERE community_id = $1 AND is_group
        ON CONFLICT (community_id) WHERE community_id IS NOT NULL DO UPDATE SET title = EXCLUDED.title
        RETURNING id
        """,
        community_id,
    )
    if not channel_id:
        return
    await conn.execute(f"DELETE FROM chat_members WHERE channel_id = $1 AND user_id NOT IN ({_IN_THE_CHAT})", channel_id, community_id)
    await conn.execute(
        f"INSERT INTO chat_members (channel_id, user_id) SELECT $1, user_id FROM ({_IN_THE_CHAT}) people ON CONFLICT DO NOTHING",
        channel_id, community_id,
    )
