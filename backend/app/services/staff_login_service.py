"""
Signing in to the staff area (migration 018).

  1. The IT department or HR makes a one-time code for someone on the staff list.
  2. The person enters their address and the code, and chooses a password.
  3. From then on they sign in with their address and that password.

Staff passwords are short (4 to 8 characters), so guessing is what we guard against: after
TRIES_BEFORE_WAIT wrong tries the login waits, and after TRIES_BEFORE_BLOCK in a row it only
opens again with a new code. A try is counted before the password is checked, so sending many
at the same moment doesn't help.

A new code ends the old password and every open session.
"""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException

from app.core.security import create_jwt, hash_password, verify_password

PASSWORD_MIN, PASSWORD_MAX = 4, 8
CODE_DAYS = 7
TRIES_BEFORE_WAIT, WAIT_MINUTES = 5, 15
TRIES_BEFORE_BLOCK = 10
SESSION_MINUTES = 8 * 60
AREA = "staff"  # marks our login tokens: they don't open a VOCHE account, and the other way round

_RUNS = ("01234567890", "abcdefghijklmnopqrstuvwxyz", "qwertyuiop", "asdfghjkl", "zxcvbnm")
_COMMON = {"password", "passw0rd", "pass1234", "admin123", "admin", "welcome", "letmein", "iloveyou", "abc123",
           "abcd1234", "1q2w3e4r", "1q2w3e", "qwerty12", "voche", "voche123", "voche1"}
# Checked when there is nothing to check, so an unknown address takes as long as a known one
_NOTHING = hash_password(secrets.token_hex(8))

WRONG_PASSWORD = "The email address, password or code is wrong. Forgot your password, or is your code old? Ask IT or HR for a new code."
WRONG_CODE = "The email address or code is wrong, or the code was already used or has expired. Ask IT or HR for a new one."


def check_password_rules(password: str, code: str) -> None:
    def refuse(message: str):
        raise HTTPException(status_code=400, detail={"code": "password_rules", "message": message})

    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        refuse(f"Choose a password of {PASSWORD_MIN} to {PASSWORD_MAX} characters.")
    if any(c.isspace() or not c.isprintable() for c in password):
        refuse("Use letters, numbers and symbols, without spaces.")
    if password == code:
        refuse("Choose something else than the code.")
    low = password.lower()
    if len(set(low)) == 1 or low in _COMMON or any(low in run or low in run[::-1] for run in _RUNS):
        refuse("This password is too easy to guess. Avoid things like 1234, aaaa or password.")


def _token(login: Dict[str, Any]) -> Dict[str, Any]:
    token = create_jwt({"sub": str(login["id"]), "area": AREA, "v": login["session_version"]}, SESSION_MINUTES)
    return {"access_token": token, "expires_in": SESSION_MINUTES * 60}


async def _log(conn, action: str, login: Dict[str, Any], by_them: bool = True) -> None:
    from app.services.audit_service import AuditService
    row = await conn.fetchrow(
        "SELECT id FROM staff_access WHERE email = $1 ORDER BY is_active DESC, org_id NULLS FIRST LIMIT 1", login["email"])
    await AuditService(conn).log_action(
        user_id=None, action=action, target_type="staff_access", target_id=str(row["id"]) if row else None,
        metadata={"staff_login": str(login["id"])} if by_them else {},
    )


async def _count_try(conn, email: str) -> Optional[Dict[str, Any]]:
    """The login for this address, with this try counted. None if there is none."""
    login = await conn.fetchrow(
        """
        UPDATE staff_logins
        SET failed_tries = failed_tries + 1,
            locked_until = CASE WHEN failed_tries + 1 = $2 THEN NOW() + make_interval(mins => $3) ELSE locked_until END
        WHERE email = $1 AND failed_tries < $4 AND (locked_until IS NULL OR locked_until <= NOW())
        RETURNING *
        """, email, TRIES_BEFORE_WAIT, WAIT_MINUTES, TRIES_BEFORE_BLOCK)
    if login:
        return dict(login)
    tries = await conn.fetchval("SELECT failed_tries FROM staff_logins WHERE email = $1", email)
    if tries is None:
        return None
    if tries >= TRIES_BEFORE_BLOCK:
        raise HTTPException(status_code=429, detail={
            "code": "login_blocked", "message": "Too many wrong tries. Ask the IT department or HR for a new code."})
    raise HTTPException(status_code=429, detail={
        "code": "login_wait", "message": f"Too many wrong tries. Wait {WAIT_MINUTES} minutes and try again, or ask IT or HR for a new code."})


async def _wrong(conn, login: Optional[Dict[str, Any]], message: str) -> HTTPException:
    if login and login["failed_tries"] == TRIES_BEFORE_BLOCK:
        await _log(conn, "staff.login_blocked", login, by_them=False)
    return HTTPException(status_code=401, detail={"code": "wrong_login", "message": message})


async def _right(conn, login: Dict[str, Any]) -> None:
    await conn.execute("UPDATE staff_logins SET failed_tries = 0, locked_until = NULL WHERE id = $1", login["id"])


async def end_access(conn) -> None:
    """Switch off everyone whose last day is over, in every time zone. Asked before anything that depends on access,
    so it doesn't need a clock of its own. What else has to happen when someone leaves: staff_leaving_service."""
    ended = await conn.fetch(
        """
        WITH ended AS (
            UPDATE staff_access s SET is_active = FALSE, updated_at = NOW() FROM staff_profiles p
            WHERE p.staff_id = s.id AND s.is_active AND p.end_date < (NOW() AT TIME ZONE 'UTC' - INTERVAL '12 hours')::date
            RETURNING s.id, s.role, s.org_id
        ), kept AS (
            INSERT INTO staff_leaving (staff_id, access_ended_at) SELECT id, NOW() FROM ended
            ON CONFLICT (staff_id) DO UPDATE SET access_ended_at = NOW(), stopped_at = NULL
        )
        SELECT e.id, e.role, COALESCE(o.short_name, o.org_name) AS body_name FROM ended e LEFT JOIN organizations o ON o.org_id = e.org_id
        """)
    if ended:
        from app.services.audit_service import AuditService
        for row in ended:
            await AuditService(conn).log_action(
                user_id=None, action="staff.access_ended", target_type="staff_access", target_id=str(row["id"]),
                metadata={"body": row["body_name"] or "All bodies", "role": row["role"]})


async def _must_have_access(conn, email: str) -> None:
    await end_access(conn)
    if not await conn.fetchval("SELECT EXISTS (SELECT 1 FROM staff_access WHERE email = $1 AND is_active)", email):
        raise access_off()


def access_off() -> HTTPException:
    return HTTPException(status_code=403, detail={
        "code": "access_off", "message": "Your access to the staff area has ended. Ask HR or the IT department if this is a mistake."})


def _usable_code(login: Optional[Dict[str, Any]]) -> Optional[str]:
    """The hash of a code that is waiting and hasn't expired."""
    return login["code_hash"] if login and login["code_hash"] and login["code_expires_at"] > datetime.now(timezone.utc) else None


async def sign_in(conn, email: str, password: str) -> Dict[str, Any]:
    """With their password. The first time the code works here too, but only leads to choosing a password (409)."""
    login = await _count_try(conn, email)
    code = _usable_code(login)  # never together with a password: new_code clears it
    if code:
        password = "".join(password.split())
    if not verify_password(password, code or (login and login["password_hash"]) or _NOTHING):
        raise await _wrong(conn, login, WRONG_PASSWORD)
    await _right(conn, login)
    await _must_have_access(conn, email)
    if code:
        raise HTTPException(status_code=409, detail={
            "code": "choose_password", "message": "Your code is right. Choose \"I have a code\" to set your password."})
    return _token(login)


async def check_code(conn, email: str, code: str) -> Dict[str, Any]:
    """The code is right and can still be used. It is only used up once a password is chosen."""
    login = await _count_try(conn, email)
    if not verify_password(code, _usable_code(login) or _NOTHING):
        raise await _wrong(conn, login, WRONG_CODE)
    await _right(conn, login)
    await _must_have_access(conn, email)
    return login


async def choose_password(conn, email: str, code: str, password: str) -> Dict[str, Any]:
    check_password_rules(password, code)
    login = await check_code(conn, email, code)
    # Only if the code is still the one just checked, so it can't be used twice
    done = await conn.fetchrow(
        """
        UPDATE staff_logins
        SET password_hash = $3, code_hash = NULL, code_expires_at = NULL, session_version = session_version + 1, updated_at = NOW()
        WHERE id = $1 AND code_hash = $2
        RETURNING *
        """, login["id"], login["code_hash"], hash_password(password))
    if not done:
        raise HTTPException(status_code=401, detail={"code": "wrong_login", "message": WRONG_CODE})
    await _log(conn, "staff.password_chosen", dict(done))
    return _token(dict(done))


async def new_code(conn, email: str) -> Dict[str, Any]:
    """Make a code for this address. It is only shown now: we keep a hash. Who may ask: staff_service."""
    code = f"{secrets.randbelow(10 ** 6):06d}"
    expires = datetime.now(timezone.utc) + timedelta(days=CODE_DAYS)
    await conn.execute(
        """
        INSERT INTO staff_logins (email, code_hash, code_expires_at) VALUES ($1, $2, $3)
        ON CONFLICT (email) DO UPDATE
        SET code_hash = EXCLUDED.code_hash, code_expires_at = EXCLUDED.code_expires_at, password_hash = NULL,
            failed_tries = 0, locked_until = NULL, session_version = staff_logins.session_version + 1, updated_at = NOW()
        """, email, hash_password(code), expires)
    return {"code": code, "code_expires_at": expires}


async def has_password(conn, email: str) -> bool:
    return bool(await conn.fetchval("SELECT password_hash IS NOT NULL FROM staff_logins WHERE email = $1", email))


async def end_sessions(conn, login_id: str) -> None:
    await conn.execute("UPDATE staff_logins SET session_version = session_version + 1 WHERE id = $1", login_id)
