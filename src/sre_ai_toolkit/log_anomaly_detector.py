"""
log_anomaly_detector.py — Log file → AI anomaly summary via Claude

Reads a log file (or stdin), groups lines into a sliding window,
and asks Claude to identify anomalies, error clusters, and patterns
worth investigating. Designed for logs that are too noisy to read manually.

Usage:
    sre-log-anomaly --log app.log
    sre-log-anomaly --log app.log --lines 200
    sre-log-anomaly --log app.log --severity ERROR,WARN
    tail -n 500 /var/log/app.log | sre-log-anomaly --stdin
"""

import argparse
import sys
from collections import Counter, deque

from sre_ai_toolkit.common import add_common_args, ask, run

DEFAULT_LINES = 150
# One pathological line (a serialized request body, a stack of base64) should not
# be able to turn a 150-line sample into a megabyte prompt.
MAX_LINE_CHARS = 2000

SYSTEM_PROMPT = """You are an expert SRE log analyst.
You receive a batch of log lines and produce a triage-ready anomaly report.

Identify:
1. Error clusters (repeated errors that likely share a root cause)
2. Anomalous patterns (things that stand out — timing spikes, unexpected states, cascading failures)
3. Likely root causes for each cluster
4. Lines that most urgently need investigation (with exact log line quoted)
5. Lines that are likely noise and can be ignored

Format your response with these exact sections:
## Error Clusters
## Anomalous Patterns
## Root Cause Hypotheses
## Lines Needing Immediate Attention
## Safe to Ignore

Be specific. Quote exact log lines when calling attention to something."""


def _clip(line: str) -> str:
    line = line.rstrip("\n")
    return line if len(line) <= MAX_LINE_CHARS else line[:MAX_LINE_CHARS] + " …[truncated]"


def load_logs(args: argparse.Namespace) -> list[str]:
    if args.lines < 1:
        # `lines[-0:]` is the whole list: --lines 0 used to send the entire file.
        raise ValueError("--lines must be at least 1")
    keywords = (
        [s.strip().upper() for s in args.severity.split(",") if s.strip()]
        if args.severity
        else None
    )

    def keep(line: str) -> bool:
        return bool(line.strip()) and (
            keywords is None or any(k in line.upper() for k in keywords)
        )

    # Stream and keep only the tail, instead of reading a multi-GB log into memory.
    # errors="replace": one non-UTF-8 byte used to abort the whole run.
    if args.stdin:
        source = sys.stdin
        tail = deque((_clip(ln) for ln in source if keep(ln)), maxlen=args.lines)
    else:
        with open(args.log, encoding="utf-8", errors="replace") as f:
            tail = deque((_clip(ln) for ln in f if keep(ln)), maxlen=args.lines)
    return list(tail)


def compute_stats(lines: list[str]) -> str:
    """Quick frequency stats to give Claude extra signal."""
    words = []
    for line in lines:
        words.extend(line.split())
    common = Counter(words).most_common(10)
    return f"Top 10 tokens by frequency: {common}"


def analyze_logs(lines: list[str], args: argparse.Namespace) -> str:
    log_block = "\n".join(lines)
    stats = compute_stats(lines)
    return ask(
        args,
        system=SYSTEM_PROMPT,
        user=(
            f"Analyze these {len(lines)} log lines for anomalies.\n\n"
            f"Stats: {stats}\n\n"
            f"Log lines:\n```\n{log_block}\n```"
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Detect anomalies and error patterns in log files using Claude"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--log", metavar="FILE", help="Path to log file")
    group.add_argument("--stdin", action="store_true", help="Read logs from stdin")
    parser.add_argument(
        "--lines",
        type=int,
        default=DEFAULT_LINES,
        help=f"Number of (tail) lines to analyze (default: {DEFAULT_LINES})",
    )
    parser.add_argument(
        "--severity",
        metavar="LEVELS",
        help="Comma-separated severity filter e.g. ERROR,WARN (case-insensitive)",
    )
    add_common_args(parser)
    args = parser.parse_args()

    lines = load_logs(args)
    if not lines:
        print("No log lines found after filtering.", file=sys.stderr)
        sys.exit(1)

    print(f"Analyzing {len(lines)} log lines...\n", file=sys.stderr)
    report = analyze_logs(lines, args)
    if report:
        print(report)


def cli() -> None:
    run(main)


if __name__ == "__main__":
    cli()
