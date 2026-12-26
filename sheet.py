"""Client for the Google Apps Script web app that stores the post queue."""
import os

import requests


def call_sheet(action, **data):
    """POST one action and return the JSON reply.

    The web app URL works like a password and this repository's Actions logs are
    public, so errors raised here never include a URL.
    """
    try:
        response = requests.post(
            os.environ["SHEET_WEBHOOK_URL"].strip(),
            json={"action": action, **data},
            timeout=60,
        )
    except requests.RequestException as e:
        raise RuntimeError(f"Sheet '{action}' request failed: {type(e).__name__}") from None

    if not response.ok:
        raise RuntimeError(f"Sheet '{action}' returned HTTP {response.status_code}")
    try:
        reply = response.json()
    except ValueError:
        # Apps Script reports crashes and login pages as HTML with status 200.
        raise RuntimeError(f"Sheet '{action}' did not return JSON. Check the Apps Script deployment.") from None
    if not isinstance(reply, dict) or reply.get("error") or reply.get("status") == "error":
        raise RuntimeError(f"Sheet '{action}' reported an error: {reply}")
    return reply
