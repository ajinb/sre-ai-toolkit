"""Local secret redaction, applied to every prompt before it leaves the machine.

Logs, Slack threads, alert payloads and Kubernetes events are where people
paste — or where software prints — the thing that should never be pasted: a
token, a key, a connection string with a password in it. ``ask`` runs every
user prompt through :func:`redact` unless ``--no-redact`` is given.

Placeholders are stable within one call (``[AWS_ACCESS_KEY_1]``), so the model
can still tell that two lines mention the same credential without seeing it.

The patterns match the ones in incident-scribe; keep the two in step.
"""

from __future__ import annotations

import re

# Most specific first, so a JWT is not half-eaten by the generic bearer rule.
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "PRIVATE_KEY",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY-----"),
    ),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("ANTHROPIC_KEY", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OPENAI_KEY", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}")),
    ("AWS_ACCESS_KEY", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})")),
    ("GITLAB_TOKEN", re.compile(r"\bgl(?:pat|dt|rt|ptt|cbt|soat)-[A-Za-z0-9_-]{20,}")),
    ("SLACK_TOKEN", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("SLACK_WEBHOOK", re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+")),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("STRIPE_KEY", re.compile(r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("NPM_TOKEN", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("URL_CREDENTIALS", re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)")),
    ("BEARER_TOKEN", re.compile(r"(?i)(?<=bearer )[A-Za-z0-9._~+/=-]{16,}")),
    ("BASIC_AUTH", re.compile(r"(?i)(?<=basic )[A-Za-z0-9+/]{12,}={0,2}")),
    (
        "SECRET_VALUE",
        re.compile(
            # (?<![A-Za-z0-9]) rather than \b, so DB_PASSWORD= and client_secret:
            # match: `_` is a word character and \b never fires after it.
            r"(?i)(?<![A-Za-z0-9])"
            r"(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key"
            r"|account[_-]?key|private[_-]?key|credentials?)"
            r"[\"']?\s*[:=]\s*[\"']?(?P<v>(?!\[[A-Z_]+_\d+\])[^\s\"',;]{6,})"
        ),
    ),
]


def redact(text: str) -> tuple[str, dict[str, int]]:
    """Return ``(redacted_text, {category: distinct values redacted})``."""
    seen: dict[tuple[str, str], str] = {}
    counts: dict[str, int] = {}

    for kind, pattern in _PATTERNS:

        def _sub(m: re.Match[str], kind: str = kind) -> str:
            whole = m.group(0)
            value = m.groupdict().get("v") or whole
            key = (kind, value)
            if key not in seen:
                counts[kind] = counts.get(kind, 0) + 1
                seen[key] = f"[{kind}_{counts[kind]}]"
            start = m.start("v") - m.start() if "v" in m.groupdict() else 0
            return whole[:start] + seen[key] + whole[start + len(value) :]

        text = pattern.sub(_sub, text)
    return text, counts
