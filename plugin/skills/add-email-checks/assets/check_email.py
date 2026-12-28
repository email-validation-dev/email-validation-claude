"""Server only: it reads the secret key."""

import logging
import os
import re

from email_validation import AsyncEmailValidation, EmailValidation

API = {"us": "https://api.email-validation.org", "eu": "https://api-eu.email-validation.org"}


def ev_region(*value):
    """`us` and `eu` count in any case, with spaces around. None for any other value, a blank one too: nothing is sent."""
    if not value:
        return "us"
    named = value[0].strip().lower() if isinstance(value[0], str) else ""
    return named if named in ("us", "eu") else None


def _settings():
    # only a variable that is not there means the default; an empty one is a mistake
    region = ev_region(os.environ.get("EV_REGION", "us"))
    if region is None:
        raise RuntimeError("EV_REGION must be us or eu")
    key = os.environ.get("EV_API_KEY")
    if not key:
        raise RuntimeError("EV_API_KEY is not set")
    local = os.environ.get("EV_API_BASE")  # for tests: a server on this computer
    if local and not re.fullmatch(r"http://127\.0\.0\.1:\d+", local):
        raise RuntimeError("EV_API_BASE is for tests on 127.0.0.1")
    # no second try: the person at the form is waiting
    return {"api_key": key, "base_url": local or API[region], "timeout": 10.0, "max_retries": 0}


def check_email(email):
    """ok False means "ask for another address". checked False means nothing is known: never treat it as valid."""
    try:
        with EmailValidation(**_settings()) as client:
            return _result(client.validate(email, timeout=6))
    except Exception as error:  # whatever went wrong, it is not the person's fault
        return _skipped(error)


async def check_email_async(email):
    """The same for an `async def`: the server goes on with its other visitors while this one waits."""
    try:
        async with AsyncEmailValidation(**_settings()) as client:
            return _result(await client.validate(email, timeout=6))
    except Exception as error:
        return _skipped(error)


def _skipped(error):
    # our code or our own words; never the address, never the key
    words = str(error) if isinstance(error, RuntimeError) and str(error).startswith("EV_") else "error"
    logging.getLogger(__name__).error("Email check skipped: %s", getattr(error, "code", None) or words)
    return {"ok": True, "checked": False}


def _result(answer):
    if not isinstance(answer, dict):  # a proxy in between can answer anything
        raise TypeError("no result")
    action = answer.get("action")
    return {
        "ok": action != "remove",
        "checked": action in ("send", "send_with_caution", "remove"),
        "status": answer.get("status"),
        "reason": answer.get("reason"),
        "action": action,
        "checkedAt": answer.get("processed_at"),
        "suggestion": answer.get("did_you_mean"),
    }
