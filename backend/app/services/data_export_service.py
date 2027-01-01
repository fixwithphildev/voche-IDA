"""Download my data: everything VOCHE keeps about a member, as a ZIP with a page to read and a file for other programs.

It holds what the person gave us, wrote or did, and nothing private about someone else: no reporters, no moderators,
no messages others wrote, no patients' details. A new table or column about members goes into SECTIONS, or into
LEFT_OUT with the reason (a test checks that nothing is forgotten)."""
import html
import io
import json
import re
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, NamedTuple, Tuple

from app.services.item_access import readable_sql


class Section(NamedTuple):
    title: str
    query: str  # $1: the person. The column names are shown, so they are written for people.
    note: str = ""


# How another member is shown. The person sees the same name on the website.
_NAME = "COALESCE(NULLIF(TRIM({0}.display_name), ''), 'A member')"

SECTIONS: List[Section] = [
    Section("Your account", """
        SELECT email, first_name, last_name, display_name, user_type AS kind_of_member, platform_role AS role_on_voche, country,
               language_preference AS language, status, suspended_until, suspended_reason, is_verified AS verified,
               avatar AS picture, message_permission AS who_can_message_you, notification_preferences, created_at AS joined,
               last_login AS last_signed_in, conduct_version AS code_of_conduct_you_accepted,
               conduct_accepted_at AS code_of_conduct_accepted_on, onboarding_completed_at AS sign_up_finished, deletion_scheduled_at AS account_will_be_deleted_on
        FROM users WHERE id = $1"""),
    Section("Your profile", """
        SELECT bio, interests, location, condition, specialization, license_number AS licence_number,
               profile_visibility, show_saved_trials, show_organization AS show_my_organisations,
               notification_enabled AS notifications, email_alerts, push_notifications, updated_at AS changed
        FROM user_profiles WHERE user_id = $1"""),
    Section("Your profile in the people directory", """
        SELECT status, role_title AS role, country, about, languages, topics, link, submitted_at AS changed, decided_at AS checked,
               reason AS why_not
        FROM directory_profiles WHERE user_id = $1"""),
    Section("Signing in with Google", """
        SELECT provider, provider_email AS email, provider_user_id AS account_number, created_at AS connected
        FROM user_oauth_accounts WHERE user_id = $1"""),
    Section("Licence and company checks", """
        SELECT v.target_type AS check_of, o.org_name AS organisation, v.license_number AS licence_number, v.issuing_authority,
               v.issuing_region, v.role_title, v.institution, v.country, v.specialization, v.conflicts_of_interest,
               v.expiration_date AS valid_until, v.status, v.rejection_reason, (v.document_url IS NOT NULL) AS document_uploaded,
               v.created_at AS sent, v.reviewed_at AS decided
        FROM verifications v LEFT JOIN organizations o ON o.org_id = v.organisation_id
        WHERE v.user_id = $1 ORDER BY v.created_at"""),
    Section("Organisations", """
        SELECT o.org_name AS organisation, m.role, m.status, m.joined_at AS joined
        FROM organization_members m JOIN organizations o USING (org_id) WHERE m.user_id = $1 ORDER BY m.joined_at"""),
    Section("Working groups", """
        SELECT g.name AS working_group, m.role, m.status, m.joined_at AS joined
        FROM working_group_members m JOIN working_groups g USING (group_id) WHERE m.user_id = $1 ORDER BY m.joined_at"""),
    Section("Communities", """
        SELECT c.name AS community, m.role, m.status, m.request_note AS what_you_wrote_to_the_admins,
               m.was_removed AS removed_by_an_admin, m.guest_until AS your_last_day_as_a_guest, m.muted_until, m.joined_at AS joined
        FROM community_members m JOIN communities c USING (community_id) WHERE m.user_id = $1 ORDER BY m.joined_at"""),
    Section("Communities you asked for", """
        SELECT organisation, name, purpose, run_by AS who_will_run_it, link, language, membership AS member_of_ida, status,
               submitted_at AS sent, decided_at AS decided, reason AS why_not
        FROM community_applications WHERE user_id = $1 ORDER BY submitted_at"""),
    Section("Posts", """
        SELECT c.name AS community, p.title, p.content AS text, p.post_type AS type, p.tags,
               ARRAY(SELECT f.file_name FROM content_files f WHERE f.post_id = p.post_id AND f.comment_id IS NULL ORDER BY f.created_at) AS files,
               p.moderation_status AS status,
               p.is_deleted AS deleted, p.created_at AS written, p.edited_at AS edited
        FROM forum_posts p JOIN communities c USING (community_id) WHERE p.user_id = $1 ORDER BY p.created_at"""),
    Section("Replies", """
        SELECT p.title AS reply_to, m.content AS text,
               ARRAY(SELECT f.file_name FROM content_files f WHERE f.comment_id = m.comment_id ORDER BY f.created_at) AS files,
               m.moderation_status AS status, m.is_deleted AS deleted,
               m.created_at AS written, m.edited_at AS edited
        FROM comments m JOIN forum_posts p USING (post_id) WHERE m.user_id = $1 ORDER BY m.created_at"""),
    Section("Your reactions to posts and replies", """
        SELECT 'Post' AS what, p.title AS post, l.reaction FROM post_likes l JOIN forum_posts p USING (post_id) WHERE l.user_id = $1
        UNION ALL
        SELECT 'Reply', p.title, l.reaction FROM comment_likes l JOIN comments m USING (comment_id) JOIN forum_posts p ON p.post_id = m.post_id
        WHERE l.user_id = $1"""),
    Section("Discussions you follow or stopped following", """
        SELECT p.title AS post, f.following, f.created_at AS since
        FROM post_follows f JOIN forum_posts p USING (post_id) WHERE f.user_id = $1 ORDER BY f.created_at"""),
    Section("Requests you posted", """
        SELECT r.title, r.description AS text, r.request_type AS type, r.target_audience AS for_whom, r.offer_summary AS offer,
               r.compensation_amount, r.compensation_currency, r.compensation_details, r.participants_needed, r.language,
               r.place_codes AS places, o.org_name AS for_organisation, r.status, r.security_note AS note_from_the_voche_team,
               r.deadline_at AS deadline, r.created_at AS written, r.submitted_at AS sent, r.closed_at AS closed
        FROM requests r LEFT JOIN organizations o ON o.org_id = r.organisation_id
        WHERE r.posted_by_user_id = $1 ORDER BY r.created_at"""),
    Section("Your answers to Requests", """
        SELECT r.title AS request, a.pitch_text AS text, a.availability, a.status, a.created_at AS written,
               ARRAY(SELECT f.file_name FROM request_response_files f WHERE f.response_id = a.id ORDER BY f.created_at) AS files
        FROM request_responses a JOIN requests r ON r.id = a.request_id
        WHERE a.responder_user_id = $1 ORDER BY a.created_at"""),
    Section("Ratings on Requests", """
        SELECT r.title AS request, CASE WHEN f.from_user_id = $1 THEN 'You gave it' ELSE 'You got it' END AS rating_by,
               f.rating, f.comment, f.created_at AS written
        FROM request_feedback f JOIN requests r ON r.id = f.request_id
        WHERE $1 IN (f.from_user_id, f.to_user_id) ORDER BY f.created_at"""),
    Section("Connections", f"""
        SELECT {_NAME.format('u')} AS member, CASE WHEN c.requester_id = $1 THEN 'You' ELSE 'They' END AS who_asked,
               c.status, c.created_at AS asked, c.responded_at AS answered
        FROM user_connections c JOIN users u ON u.id = CASE WHEN c.requester_id = $1 THEN c.addressee_id ELSE c.requester_id END
        WHERE $1 IN (c.requester_id, c.addressee_id) ORDER BY c.created_at"""),
    Section("People you blocked", f"""
        SELECT {_NAME.format('u')} AS member, b.created_at AS blocked
        FROM user_blocks b JOIN users u ON u.id = b.blocked_id WHERE b.blocker_id = $1 ORDER BY b.created_at"""),
    Section("Chats you are in", f"""
        SELECT c.channel_type AS type, c.title,
               CASE WHEN c.community_id IS NULL THEN ARRAY(SELECT {_NAME.format('u')} FROM chat_members o JOIN users u ON u.id = o.user_id
                     WHERE o.channel_id = c.id AND o.user_id <> $1 ORDER BY 1) END AS with_whom,
               m.role, m.joined_at AS joined, m.last_read_at AS last_read, m.is_quiet AS notifications_off
        FROM chat_members m JOIN chat_channels c ON c.id = m.channel_id WHERE m.user_id = $1 ORDER BY m.joined_at"""),
    Section("Messages you sent", f"""
        SELECT COALESCE(c.title, (SELECT {_NAME.format('u')} FROM chat_members o JOIN users u ON u.id = o.user_id
                                  WHERE o.channel_id = c.id AND o.user_id <> $1 LIMIT 1)) AS chat,
               d.body AS text, ARRAY(SELECT f.file_name FROM message_files f WHERE f.message_id = d.id ORDER BY f.created_at) AS files,
               d.is_deleted AS deleted, d.created_at AS sent
        FROM direct_messages d JOIN chat_channels c ON c.id = d.channel_id
        WHERE d.sender_id = $1 ORDER BY d.created_at""", "Messages other people wrote to you are theirs, so they are not here."),
    Section("Trials you saved", """
        SELECT t.title AS trial, t.nct_id AS register_number, s.notes, s.saved_at AS saved
        FROM trial_saves s JOIN clinical_trials t USING (trial_id) WHERE s.user_id = $1 ORDER BY s.saved_at"""),
    Section("Trial alerts", """
        SELECT t.title AS trial, a.disease_area, a.location, a.phase, a.filter_criteria AS other_choices, a.alert_frequency AS how_often,
               a.is_active AS switched_on, a.last_notified AS last_alert, a.created_at AS created
        FROM trial_alerts a LEFT JOIN clinical_trials t USING (trial_id) WHERE a.user_id = $1 ORDER BY a.created_at"""),
    Section("Trials your doctor referred you to", f"""
        SELECT t.title AS trial, {_NAME.format('u')} AS referred_by, r.patient_email AS email_used, r.clinical_notes AS notes,
               r.status, r.created_at AS referred
        FROM trial_referrals r JOIN clinical_trials t USING (trial_id) LEFT JOIN users u ON u.id = r.hcp_user_id
        WHERE r.patient_user_id = $1 ORDER BY r.created_at"""),
    Section("Patients you referred to trials", """
        SELECT t.title AS trial, r.status, r.created_at AS referred
        FROM trial_referrals r JOIN clinical_trials t USING (trial_id) WHERE r.hcp_user_id = $1 ORDER BY r.created_at""",
            "Who the patients are, and your notes about them, are the patients' information, so they are not here."),
    Section("Consent forms you signed", """
        SELECT t.title AS trial, c.consent_version AS version, c.consent_text AS text, c.signed_name, c.signed_at AS signed
        FROM trial_consents c JOIN clinical_trials t USING (trial_id) WHERE c.user_id = $1 ORDER BY c.signed_at"""),
    Section("Your reviews of trials", """
        SELECT t.title AS trial, r.participation_date AS took_part, r.overall_rating AS overall, r.communication_rating AS communication,
               r.burden_rating AS burden, r.travel_rating AS travel, r.support_rating AS support, r.review_text AS text,
               r.is_anonymous_public AS name_hidden, r.moderation_status AS status, r.created_at AS written
        FROM experience_reviews r JOIN clinical_trials t USING (trial_id) WHERE r.author_id = $1 ORDER BY r.created_at"""),
    Section("What you agreed to", """
        SELECT consent_type AS about, version, granted AS agreed, granted_at AS agreed_on, revoked_at AS taken_back_on
        FROM user_consents WHERE user_id = $1 ORDER BY granted_at"""),
    Section("Topics you follow", """
        SELECT t.name AS topic, i.created_at AS since
        FROM user_topic_interests i JOIN topics t ON t.id = i.topic_id WHERE i.user_id = $1 ORDER BY i.created_at"""),
    Section("Guides that name you as a reviewer", """
        SELECT g.title AS guide, g.last_reviewed_at AS last_reviewed
        FROM guide_reviewers r JOIN guides g ON g.id = r.guide_id WHERE r.user_id = $1 ORDER BY g.title"""),
    Section("Observations you recorded in trials", """
        SELECT t.title AS trial, o.severity_level AS severity, o.flagged, o.created_at AS written
        FROM clinical_observations o JOIN clinical_trials t USING (trial_id) WHERE o.doctor_id = $1 ORDER BY o.created_at""",
            "What you wrote can be about patients, so the text is not here."),
    Section("Trials you manage", """
        SELECT title AS trial, nct_id AS register_number, status FROM clinical_trials WHERE managed_by_id = $1 ORDER BY title"""),
    Section("Events you registered for", """
        SELECT e.title AS event, e.event_date AS date, r.status, r.registered_at AS registered
        FROM event_registrations r JOIN events e USING (event_id) WHERE r.user_id = $1 ORDER BY r.registered_at"""),
    Section("Events you sent in", f"""
        SELECT title, description AS text, type, organizer AS organiser, speakers, language, event_date AS date, location,
               CASE WHEN {readable_sql('event', 'events', '$1')} THEN virtual_link END AS link,
               approval_status AS status, rejection_reason, created_at AS sent
        FROM events WHERE created_by = $1 ORDER BY created_at"""),
    Section("Resources you sent in", """
        SELECT title, description AS text, type, category, disease_area, version_note AS version, url AS link, author, tags,
               file_name AS file, approval_status AS status,
               rejection_reason, created_at AS sent
        FROM resources WHERE submitted_by = $1 ORDER BY created_at"""),
    Section("What you shared with other communities", """
        SELECT COALESCE(p.title, e.title, r.title) AS title, home.name AS from_community,
               COALESCE(target.name, 'All of VOCHE') AS shared_with, s.status, s.created_at AS shared
        FROM community_shares s JOIN communities home ON home.community_id = s.shared_from
        LEFT JOIN communities target ON target.community_id = s.shared_with
        LEFT JOIN forum_posts p USING (post_id) LEFT JOIN events e USING (event_id) LEFT JOIN resources r USING (resource_id)
        WHERE s.shared_by = $1 ORDER BY s.created_at"""),
    Section("Your reviews of resources", """
        SELECT r.title AS resource, a.rating, a.review, a.created_at AS written
        FROM resource_ratings a JOIN resources r USING (resource_id) WHERE a.user_id = $1 ORDER BY a.created_at"""),
    Section("Resources you opened", """
        SELECT r.title AS resource, p.progress AS percent_done, p.last_position, p.updated_at AS last_opened
        FROM resource_progress p JOIN resources r USING (resource_id) WHERE p.user_id = $1 ORDER BY p.updated_at"""),
    Section("Surveys you were invited to", """
        SELECT s.title AS survey, a.status, a.due_date, a.draft_answers AS answers_not_sent_yet, a.created_at AS invited,
               a.completed_at AS completed
        FROM survey_assignments a JOIN surveys s USING (survey_id) WHERE a.patient_user_id = $1 ORDER BY a.created_at"""),
    Section("Surveys you completed", """
        SELECT s.title AS survey, c.submitted_at AS sent
        FROM survey_completions c JOIN surveys s USING (survey_id) WHERE c.user_id = $1 ORDER BY c.submitted_at"""),
    Section("Your survey answers", """
        SELECT s.title AS survey, q.question_text AS question, a.answer, a.submitted_at AS sent
        FROM survey_responses a JOIN surveys s USING (survey_id) JOIN survey_questions q USING (question_id)
        WHERE a.user_id = $1 ORDER BY a.submitted_at, q.order_position""",
            "Answers you gave anonymously are stored without your name, so we can't find them."),
    Section("Chats with the VOCHE Assistant", """
        SELECT c.title AS chat, CASE WHEN m.sender_role = 'user' THEN 'You' ELSE 'VOCHE Assistant' END AS written_by,
               m.content AS text, m.created_at AS written
        FROM chat_messages m JOIN chat_conversations c ON c.id = m.conversation_id
        WHERE c.user_id = $1 ORDER BY c.created_at, m.created_at"""),
    Section("Your ratings of the VOCHE Assistant", """
        SELECT m.content AS answer, f.rating, f.comment, f.created_at AS written
        FROM chat_feedback f JOIN chat_messages m ON m.id = f.message_id WHERE f.user_id = $1 ORDER BY f.created_at"""),
    Section("Notifications", """
        SELECT title, message AS text, read, created_at AS sent FROM notifications WHERE user_id = $1 ORDER BY created_at"""),
    Section("Reports you made", """
        SELECT target_type AS about_a, reason, description AS text, status, created_at AS sent
        FROM content_reports WHERE reporter_id = $1 ORDER BY created_at"""),
    Section("Decisions of the VOCHE Team and of moderators about you", """
        SELECT a.action_type AS decision, a.target_type AS about_your, c.name AS only_in_the_community, a.reason, a.duration_hours AS hours,
               a.created_at AS decided
        FROM moderation_actions a LEFT JOIN communities c USING (community_id)
        WHERE a.target_user_id = $1 AND a.action_type <> 'resolve_report' ORDER BY a.created_at"""),
    Section("Feedback you sent us", """
        SELECT category, message AS text, rating, ip_address AS internet_address, user_agent AS browser, created_at AS sent
        FROM platform_feedback WHERE user_id = $1 ORDER BY created_at"""),
    Section("What you did on VOCHE", """
        SELECT action, entity_type AS with_a, ip_address AS internet_address, user_agent AS browser, created_at AS done
        FROM user_activity_log WHERE user_id = $1 ORDER BY created_at"""),
    Section("What you did for the VOCHE Team", """
        SELECT action, target_type AS with_a, ip_address AS internet_address, created_at AS done
        FROM audit_logs WHERE user_id = $1 ORDER BY created_at"""),
]

_TEAM_WORK = "who in the VOCHE Team decided: their work, listed for them in the audit log"
_TECHNICAL = "only for the website to work, says nothing more about the person"
# Columns of an account or profile, or that point to a member, which are not exported, with the reason
LEFT_OUT: Dict[str, str] = {
    "users.password_hash": "a secret, and scrambled",
    "users.audience": "follows from the kind of member",
    "users.verification": "the licence and company checks are listed",
    "users.user_type_needs_review": _TECHNICAL,
    "users.message_digest_sent_at": _TECHNICAL,
    "users.is_active": _TECHNICAL,
    "users.profile_completed": _TECHNICAL,
    "users.consent_given": _TECHNICAL,
    "users.updated_at": _TECHNICAL,
    "user_profiles.organization_id": "the organisations are listed",
    "user_profiles.created_at": _TECHNICAL,
    "password_reset_tokens.user_id": "a secret: whoever has it can set a new password",
    "calendar_links.user_id": "a secret: whoever has it can see the person's calendar. They find it on the calendar page",
    "content_mentions.user_id": "others wrote it. The notifications say who mentioned the person, and where",
    "content_reports.moderator_id": _TEAM_WORK,
    "content_reports.escalation_sent_by": _TEAM_WORK,
    "moderation_actions.moderator_id": _TEAM_WORK,
    "guides.created_by": _TEAM_WORK,
    "clinical_trials.reviewed_by": "who last checked the text of a trial's page. The trials they manage are listed",
    "events.reviewed_by": _TEAM_WORK,
    "events.recording_added_by": _TEAM_WORK,
    "resources.reviewed_by": _TEAM_WORK,
    "community_shares.decided_by": "what a moderator accepted or not is their work, listed for them in the audit log",
    "verifications.reviewed_by": _TEAM_WORK,
    "directory_profiles.decided_by": _TEAM_WORK,
    "community_applications.decided_by": _TEAM_WORK,
    "requests.security_reviewed_by": _TEAM_WORK,
    "staff_access.added_by": "the staff area is separate from VOCHE accounts: HR gives staff their information",
    "survey_assignments.assigned_by_id": "whom a professional invited is the patient's information",
    "request_responses.suggested_by_enabler_id": "someone else's answer",
    "chat_channels.created_by": "the chat itself is in the list of chats",
}

NOT_INCLUDED = [
    "Your password. We only keep it in scrambled form and can't read it.",
    "Files you uploaded, such as a licence. The lists above show which ones we have.",
    "Private information about other people: what they wrote to you, and who reported something you wrote.",
    "Survey answers you gave anonymously.",
    "Your staff records, if you work for IDA or one of its bodies. Ask HR for them.",
]


async def export(conn, user_id: str) -> Tuple[str, bytes]:
    """The file's name, and the ZIP itself."""
    now = datetime.now(timezone.utc)
    data: List[Tuple[Section, List[Dict[str, Any]]]] = []
    async with conn.transaction(isolation="repeatable_read", readonly=True):  # all of it as it was at one moment
        for section in SECTIONS:
            query = await conn.prepare(section.query)
            as_json = {column.name for column in query.get_attributes() if column.type.name in ("json", "jsonb")}  # arrives as text
            data.append((section, [
                {key: json.loads(value) if key in as_json and value is not None else value for key, value in row.items()}
                for row in await query.fetch(user_id)
            ]))

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("my-data.html", _page(data, now))
        archive.writestr("my-data.json", json.dumps(
            {"made_on": now.isoformat(), "data": {section.title: rows for section, rows in data}, "not_included": NOT_INCLUDED},
            ensure_ascii=False, indent=2, default=_plain,
        ))
    return f"voche-my-data-{now:%Y-%m-%d}.zip", buffer.getvalue()


def _plain(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return float(value) if isinstance(value, Decimal) else str(value)


# ----------------------------------------------------------------------
# The page
# ----------------------------------------------------------------------
_STYLE = """
body{font:16px/1.5 system-ui,sans-serif;color:#1f2340;max-width:860px;margin:0 auto;padding:24px}
h1{margin:0 0 8px}h2{margin:40px 0 8px;padding-top:16px;border-top:1px solid #d9dfec}a{color:#0066cc}
.muted{color:#5b6280;font-size:14px}ul.list{columns:2;padding-left:20px}@media(max-width:600px){ul.list{columns:1}}
dl{display:grid;grid-template-columns:200px 1fr;gap:4px 16px;margin:0 0 12px;padding:14px 16px;background:#f4f7fc;border-radius:12px}
@media(max-width:600px){dl{grid-template-columns:1fr}dd{margin-bottom:8px}}
dt{color:#5b6280;font-size:14px}dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}@media print{dl{break-inside:avoid}}
"""


def _page(data: List[Tuple[Section, List[Dict[str, Any]]]], now: datetime) -> str:
    filled = [(f"part{i}", section, rows) for i, (section, rows) in enumerate(data) if rows]
    contents = "".join(f'<li><a href="#{anchor}">{html.escape(section.title)}</a> ({len(rows)})</li>' for anchor, section, rows in filled)
    parts = "".join(
        f'<h2 id="{anchor}">{html.escape(section.title)}</h2>'
        + (f'<p class="muted">{html.escape(section.note)}</p>' if section.note else "")
        + "".join(_record(row) for row in rows)
        for anchor, section, rows in filled
    )
    empty = ", ".join(html.escape(section.title) for section, rows in data if not rows)
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>My VOCHE data</title><style>{_STYLE}</style></head><body>"
        f'<h1>My VOCHE data</h1><p class="muted">Made on {_text(now)}. This file is private: keep it in a safe place.</p>'
        f'<ul class="list">{contents}</ul>{parts}'
        + (f"<h2>Nothing there</h2><p>We have nothing about you under: {empty}.</p>" if empty else "")
        + "<h2>What is not in this file</h2><ul>" + "".join(f"<li>{html.escape(line)}</li>" for line in NOT_INCLUDED) + "</ul>"
        "<p>If you have a question about your information, write to info@id-alliance.org.</p></body></html>"
    )


def _record(row: Dict[str, Any]) -> str:
    shown = ((key, _text(value)) for key, value in row.items())
    return "<dl>" + "".join(f"<dt>{html.escape(_label(key))}</dt><dd>{html.escape(text)}</dd>" for key, text in shown if text) + "</dl>"


def _label(key: str) -> str:
    """notification_types and notificationTypes: Notification types."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key).replace("_", " ").capitalize().replace("voche", "VOCHE")


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return f"{value.astimezone(timezone.utc):%d %B %Y, %H:%M} UTC".lstrip("0")
    if isinstance(value, date):
        return f"{value:%d %B %Y}".lstrip("0")
    if isinstance(value, dict):
        return "\n".join(
            f"{_label(str(key))}:" + ("\n" + _text(item) if isinstance(item, dict) else f" {_text(item)}") for key, item in value.items()
        )
    if isinstance(value, (list, tuple)):
        return ", ".join(_text(item) for item in value)
    text = str(value)
    return text.replace("_", " ") if re.fullmatch(r"[a-z]+(_[a-z]+)+", text) else text  # such as same_community
