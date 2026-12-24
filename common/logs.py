"""Is this output going somewhere public?

GitHub Actions logs on this repository can be read by anyone. Which jobs the
operator matched, why, and what they applied to must not appear there; counts
and errors may. Locally everything is printed as before.
"""

from __future__ import annotations

import os


def public() -> bool:
    return os.environ.get("GITHUB_ACTIONS", "").lower() == "true"
