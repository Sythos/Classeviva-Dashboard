# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Check of the live Validation badge. The workflow badge.yml runs it.
# The required pull request checks test it with fixed responses only.
# Run: python3 .github/scripts/check_badge.py
import http.client
import re
import sys
import urllib.request

WORKFLOW_URL = (
    "https://github.com/Sythos/Classeviva-Dashboard/actions/workflows/validate.yml"
)
BADGE_URL = f"{WORKFLOW_URL}/badge.svg?branch=main&event=schedule"

# "no status" means that the query does not match a run.
_STATE = re.compile(r"<title>Validation - (passing|failing)</title>")


def badge_state(image):
    """Return the validation state of the badge image."""
    match = _STATE.search(image)
    if match is None:
        raise ValueError("The badge does not show a validation state.")
    return match.group(1)


def main(opener=urllib.request.urlopen):
    """Read the live badge. Return the exit code."""
    try:
        with opener(BADGE_URL, timeout=30) as response:
            image = response.read().decode("utf-8")
        state = badge_state(image)
    except (OSError, http.client.HTTPException) as error:
        print(f"::error::Network failure. Cannot read the badge: {error!r}")
        return 1
    except ValueError as error:
        print(f"::error::Invalid badge response: {error}")
        return 1
    print(f"The badge shows the state: {state}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
