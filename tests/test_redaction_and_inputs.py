"""Every prompt is redacted locally before it is sent; log loading is bounded."""

import argparse
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest
from test_common import _args, _client, _reply

from sre_ai_toolkit.log_anomaly_detector import MAX_LINE_CHARS, load_logs
from sre_ai_toolkit.redact import redact

# Assembled at runtime so secret scanners do not flag the fixtures themselves.
AWS_KEY = "AKIA" + "Q" * 16
GH_TOKEN = "gh" + "p_" + "a1" * 18


@pytest.mark.parametrize(
    "line, secret",
    [
        (f"boto: using key {AWS_KEY}", AWS_KEY),
        (f"git push with {GH_TOKEN}", GH_TOKEN),
        ("connecting postgres://app:hunter2@db:5432/app", "hunter2"),
        ("env DB_PASSWORD=sup3rsecret loaded", "sup3rsecret"),
        ("client_secret: abcdef123456", "abcdef123456"),
        ("Authorization: Bearer abcdefghijklmnop1234", "abcdefghijklmnop1234"),
    ],
)
def test_redact_replaces_secrets(line, secret):
    out, findings = redact(line)
    assert secret not in out
    assert findings


def test_redact_placeholders_are_stable_within_a_call():
    out, findings = redact(f"{AWS_KEY} then again {AWS_KEY}")
    assert out == "[AWS_ACCESS_KEY_1] then again [AWS_ACCESS_KEY_1]"
    assert findings == {"AWS_ACCESS_KEY": 1}


def test_redact_leaves_ordinary_logs_alone():
    line = "2026-11-30T10:00:00Z ERROR checkout timeout after 30s (max_tokens=16000)"
    assert redact(line) == (line, {})


def test_ask_redacts_the_prompt_before_sending(capsys):
    seen: list = []
    client = _client(_reply(), seen)
    from sre_ai_toolkit import common

    common.ask(_args(), system="s", user=f"log: key {AWS_KEY}", client=client)
    body = json.loads(seen[0].content)
    assert AWS_KEY not in json.dumps(body)
    assert "[AWS_ACCESS_KEY_1]" in body["messages"][0]["content"]
    assert "redacted before sending" in capsys.readouterr().err


def test_no_redact_sends_input_verbatim():
    seen: list = []
    client = _client(_reply(), seen)
    from sre_ai_toolkit import common

    common.ask(_args(no_redact=True), system="s", user=f"key {AWS_KEY}", client=client)
    assert AWS_KEY in json.loads(seen[0].content)["messages"][0]["content"]


def test_dry_run_shows_the_redacted_request(capsys):
    from sre_ai_toolkit import common

    common.ask(_args(dry_run=True), system="s", user=f"key {AWS_KEY}")
    out = capsys.readouterr().out
    assert AWS_KEY not in out and "[AWS_ACCESS_KEY_1]" in out


# --------------------------------------------------------------------------- log loading


def _log_args(path, lines=150, severity=None):
    return SimpleNamespace(stdin=False, log=str(path), lines=lines, severity=severity)


@pytest.mark.parametrize("n", [0, -5])
def test_non_positive_lines_is_rejected_not_the_whole_file(tmp_path, n):
    log = tmp_path / "a.log"
    log.write_text("x\n" * 10)
    with pytest.raises(ValueError, match="at least 1"):
        load_logs(_log_args(log, lines=n))


def test_tail_with_severity_filter(tmp_path):
    log = tmp_path / "a.log"
    log.write_text("".join(f"{'ERROR' if i % 2 else 'INFO'} line {i}\n" for i in range(100)))
    out = load_logs(_log_args(log, lines=3, severity="error"))
    assert out == ["ERROR line 95", "ERROR line 97", "ERROR line 99"]


def test_non_utf8_bytes_do_not_abort(tmp_path):
    log = tmp_path / "a.log"
    log.write_bytes(b"ERROR caf\xe9 down\n")
    assert load_logs(_log_args(log)) == ["ERROR caf� down"]


def test_overlong_lines_are_clipped(tmp_path):
    log = tmp_path / "a.log"
    log.write_text("E" * (MAX_LINE_CHARS * 5) + "\n")
    (line,) = load_logs(_log_args(log))
    assert len(line) < MAX_LINE_CHARS + 20 and line.endswith("[truncated]")


# --------------------------------------------------------------------------- env validation


@pytest.mark.parametrize(
    "env",
    [{"SRE_AI_MAX_TOKENS": "lots"}, {"SRE_AI_TIMEOUT": "-1"}, {"SRE_AI_EFFORT": "maximum"}],
)
def test_bad_env_defaults_fail_with_one_line(env):
    proc = subprocess.run(
        [sys.executable, "-m", "sre_ai_toolkit.log_anomaly_detector", "--help"],
        env={**__import__("os").environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert proc.stderr.startswith("error: $") and "Traceback" not in proc.stderr


def test_common_args_expose_no_redact():
    parser = argparse.ArgumentParser()
    from sre_ai_toolkit import common

    common.add_common_args(parser)
    assert parser.parse_args(["--no-redact"]).no_redact is True
