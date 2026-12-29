"""The home page of a member: what is new in their communities, and one calendar with the events of all of them."""
from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status

from app.api.dependencies.connections import get_connection
from app.api.middleware.auth_middleware import auth_middleware
from app.models.event_model import EventModel
from app.models.member_home_model import MemberHomeModel
from app.schemas.member_home import CalendarEvent, CalendarLink, Feed
from app.services.event_calendar_service import add_start_times, calendar_of_member, link_in, link_key

router = APIRouter(prefix="/home", tags=["Home page of a member"])

LONGEST = timedelta(days=370)
KEPT = timedelta(days=30)  # so that an event doesn't vanish from someone's calendar right after it


@router.get("/feed", response_model=Feed)
async def feed(
    only_mine: bool = Query(False, description="Leave out what is for all of VOCHE"),
    page: int = Query(1, ge=1, le=1000),
    limit: int = Query(10, ge=1, le=50),
    conn=Depends(get_connection),
    user: dict = Depends(auth_middleware),
):
    """What is new in the communities this person is in, and for all of VOCHE."""
    items, has_more = await MemberHomeModel(conn).list_feed(user["id"], only_mine, page, limit)
    events = [item for item in items if item["kind"] == "event"]
    for item in events:
        item["event_id"] = item["item_id"]
    await add_start_times(conn, events)
    return {"data": items, "has_more": has_more}


@router.get("/calendar", response_model=List[CalendarEvent])
async def calendar(
    date_from: date = Query(...),
    date_to: date = Query(...),
    conn=Depends(get_connection),
    user: dict = Depends(auth_middleware),
):
    """The events of the communities this person is in, and those for all of VOCHE."""
    if not timedelta(0) <= date_to - date_from <= LONGEST:
        raise HTTPException(status_code=422, detail="Ask for a year at most, and for the first day first")
    return await _events(conn, user["id"], date_from, date_to)


async def _events(conn, user_id: str, date_from: date, date_to: Optional[date] = None) -> List[dict]:
    events = (await EventModel(conn).list_events(user_id=user_id, member=user_id, date_from=date_from, date_to=date_to))["data"]
    await add_start_times(conn, events)
    return events


@router.get("/calendar-link", response_model=Optional[CalendarLink])
async def my_calendar_link(conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    """The private link to this person's calendar, if they have made one."""
    link = await MemberHomeModel(conn).get_calendar_link(user["id"])
    return link and {**link, "key": link_key(link["link_id"])}


@router.post("/calendar-link", response_model=CalendarLink, status_code=status.HTTP_201_CREATED)
async def new_calendar_link(conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    """Make a private link. An older one stops working."""
    link = await MemberHomeModel(conn).new_calendar_link(user["id"])
    return {**link, "key": link_key(link["link_id"])}


@router.delete("/calendar-link", status_code=status.HTTP_204_NO_CONTENT)
async def remove_calendar_link(conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    await MemberHomeModel(conn).remove_calendar_link(user["id"])


@router.get("/calendar/{key}.ics", response_class=Response)
async def calendar_for_an_app(key: str = Path(..., max_length=100), conn=Depends(get_connection)):
    """The calendar of whoever made this link, for their phone or calendar program: it opens this without a sign-in, and
    comes back for changes. It never has the link to join an event."""
    link_id = link_in(key)
    user_id = await MemberHomeModel(conn).owner_of_calendar_link(link_id) if link_id else None
    if not user_id:
        raise HTTPException(status_code=404, detail="This calendar link doesn't work any more")
    events = await _events(conn, user_id, date.today() - KEPT)
    return Response(calendar_of_member(events), media_type="text/calendar; charset=utf-8", headers={
        "Content-Disposition": 'inline; filename="voche.ics"',
        "Cache-Control": "private, no-cache", "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex",
    })
