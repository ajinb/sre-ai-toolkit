# Changelog

## Unreleased

### Added
- `sre-tf-plan-summary --offline` builds the brief from the plan alone, with no model call,
  and gates on the deterministic risk floor. A CI gate then needs no API key and can't be
  failed by an API outage.

### Security
- **Prompts are now redacted locally before they're sent.** Logs, Slack threads, alert payloads
  and Kubernetes events used to go to the API verbatim, including any tokens, keys or
  credentialed connection strings they contained. Every tool now replaces cloud, VCS, Slack,
  Stripe and npm tokens, JWTs, private keys, `user:pass@` URLs, `Bearer`/`Basic` credentials and
  `*_PASSWORD=` / `client_secret:`-style values with stable placeholders. A one-line count goes to
  stderr. `--no-redact` opts out. `--dry-run` shows the redacted request.

### Fixed
- `sre-log-anomaly --lines 0` (or a negative value) sent the entire file, because `lines[-0:]`
  is the whole list. Values below 1 are now rejected.
- `sre-log-anomaly` streams the file and keeps only the tail instead of reading it all into
  memory. It no longer aborts on non-UTF-8 bytes, and it clips a single line to 2,000
  characters.
- A malformed `$SRE_AI_MAX_TOKENS`, `$SRE_AI_TIMEOUT` or `$SRE_AI_EFFORT` printed a traceback
  while the parser was being built. It's now a one-line error. An invalid effort used to reach
  the API, because argparse doesn't check defaults against `choices`.

## 0.2.0 — 2026-11

### Fixed
- Response text was read from `content[0]`; on current models that is a thinking block and the
  scripts crashed with `AttributeError`.
- The README credited the scripts with Circuit Breaker, Priority Queue and Event Sourcing, which
  they do not implement. That table is gone.

### Added
- Installable package with console scripts: `sre-alert-explain`, `sre-slack-to-incident`,
  `sre-log-anomaly`, `sre-tf-plan-summary`, `sre-k8s-event-triage` (#2). The original script paths
  still run from a clone.
- Shared model controls on every command: `--model`, `--effort`, `--max-tokens`, `--timeout`,
  `--dry-run` (#1).
- End-of-run token and cost summary on stderr (#3).
- `sre-tf-plan-summary`: Terraform plan reviewer brief with a deterministic risk floor and a
  `--fail-on` CI gate; attribute values are never sent (#4).
- `sre-k8s-event-triage`: Warning events grouped, ranked and triaged (#5).
- Structured outputs for JSON mode; refusal fallback; truncation detection; exit codes.

### Changed
- Default model `claude-opus-4-8` → `claude-opus-5-5`; `anthropic>=2.4,<3`.
