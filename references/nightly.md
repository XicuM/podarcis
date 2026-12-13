# Nightly maintenance

Run an agent unattended once a night to synthesize new sources and keep a wiki clean. The wiki's `AGENTS.md` holds what to do; a scheduler runs one command; a Git hook makes sure nothing that fails `check` is pushed.

## Pieces

1. **The command.** Any agent CLI in headless mode, with auto-approved permissions and a JSON trace:
   ```bash
   $AGENT "Run the Nightly maintenance section of AGENTS.md"
   ```
   | Agent | `AGENT=` |
   |---|---|
   | OpenCode | `opencode run --auto --archived --format json -m <provider>/<model>` |
   | Claude Code | `claude -p --permission-mode bypassPermissions --output-format stream-json --verbose` |
   | Codex | `codex exec --json --dangerously-bypass-approvals-and-sandbox` (it needs network to fetch sources and push) |

2. **A `## Nightly maintenance` section in the wiki's `AGENTS.md`,** written by the team (example below). It lists the enabled tasks, the sources, limits, and the publish rule.

3. **A pre-push hook committed in the wiki** as `.githooks/pre-push`, the deterministic guard:
   ```sh
   #!/bin/sh
   exec uv run "${PODARCIS:-$HOME/.agents/skills/podarcis}/scripts/podarcis.py" check --errors-only
   ```
   `check` exits 1 on errors, so Git refuses the push. Each runner enables it with `git config core.hooksPath .githooks`.

## Example `AGENTS.md` section

```markdown
## Nightly maintenance

Run the enabled tasks in this order, then publish.

Enabled tasks: synthesize, refresh, simplify, garden

- **synthesize:** List the saved sources in this file with their recorded fetch method. A file is new if no page cites its URL. Read new files and integrate them into existing pages, or create pages. At most 5 files per night; leave the rest for the next run.
- **refresh:** For pages with `stale_after_expired`, re-read the cited upstream source and update the page and its `stale_after` date.
- **simplify:** Step 4 of the Garden workflow: Summary style, merge duplicates, rewrite dense text. Do not touch pages under `decisions/`.
- **garden:** Steps 1–3 of the Garden workflow: fix what `podarcis.py check` reports.

Before publishing, run `podarcis.py check` and fix until it passes. Never discard work to make it pass.

Publish:
- Only `garden` changed files: commit on `main` with a one-line message and push.
- Otherwise: push a branch `nightly/<date>` and open a merge request. Its description is the report: per task, what changed and why, what was skipped and why, and the number of check rounds.
- No changes: do nothing.
```

`garden` runs last so it also fixes what the earlier tasks introduced.

## Scheduling

**Cron or systemd (default, no vendor).** In the runner account's crontab (`%` must be escaped):
```cron
AGENT=opencode run --auto --archived --format json -m <provider>/<model>
MAILTO=you@example.org
0 2 * * * flock -n /tmp/nightly-<wiki>.lock timeout 3h sh -c 'cd ~/wikis/<wiki> && git fetch -q && git checkout -qB main origin/main && git clean -fdq && git config core.hooksPath .githooks && $AGENT "Run the Nightly maintenance section of AGENTS.md"' >> ~/nightly-logs/<wiki>-$(date +\%F).jsonl 2>&1 || echo "nightly <wiki> failed, see ~/nightly-logs"
```
The trace goes to the log, so cron mails `MAILTO` only the failure line (the machine needs working mail). The reset to `origin/main` drops leftovers from an interrupted run; nobody edits this copy by hand. Delete old traces now and then (`find ~/nightly-logs -mtime +30 -delete`).

**GitLab scheduled pipeline (optional).** Add to the wiki's `.gitlab-ci.yml`, then create a schedule under *Build → Pipeline schedules*. Set `AGENT` and `WIKI_TOKEN` (project access token, `write_repository` + `api`) as masked CI/CD variables; the job image needs the tools in step 3 of the Setup protocol.
```yaml
nightly:
  rules: [{ if: '$CI_PIPELINE_SOURCE == "schedule"' }]
  timeout: 3h
  script:
    - git checkout -B "$CI_COMMIT_BRANCH" && git config core.hooksPath .githooks
    - git remote set-url origin "https://oauth2:${WIKI_TOKEN}@${CI_SERVER_HOST}/${CI_PROJECT_PATH}.git"
    - $AGENT "Run the Nightly maintenance section of AGENTS.md" > trace.jsonl
  artifacts: { paths: [trace.jsonl], when: always, expire_in: 30 days }
```

**GitHub Actions (optional).** `.github/workflows/nightly.yml`, with `AGENT` as a repository variable:
```yaml
on: { schedule: [{ cron: '0 2 * * *' }], workflow_dispatch: {} }
permissions: { contents: write, pull-requests: write }
jobs:
  nightly:
    runs-on: self-hosted
    timeout-minutes: 180
    env: { AGENT: '${{ vars.AGENT }}', GH_TOKEN: '${{ github.token }}' }
    steps:
      - uses: actions/checkout@v4
      - run: git config core.hooksPath .githooks && $AGENT "Run the Nightly maintenance section of AGENTS.md" > trace.jsonl
      - if: always()
        uses: actions/upload-artifact@v4
        with: { name: trace, path: trace.jsonl, retention-days: 30 }
```

## Setup protocol

When asked to set up nightly maintenance for a wiki, follow these steps on the runner. Ask the user only where a step says so; never ask them to paste a secret into the chat.

1. **Ask once:** which wiki, which runner (a dedicated account: the agent will run with auto-approved permissions), which agent and model, and which scheduler (cron by default, or GitLab/GitHub CI).
2. **Check the network:** the runner must reach the model endpoint and the wiki remote. For an internal LLM, test this first; if it fails, stop and tell the user (it needs a VPN, a route, or a machine inside the network).
3. **Install:** `git`, `uv`, the agent CLI, `glab` or `gh`, and Podarcis from a release tag (so a skill update never changes a night's behavior unannounced). Also install the CLI or MCP server each saved source in `AGENTS.md` needs.
4. **Logins (user):** ask the user to log in on the runner, in a terminal they control: the model credentials in the agent's own config, `glab auth login` / `gh auth login` (or a CI token), and each source's access. Prefer read-only access to sources. Then verify headless access: list one source folder, `git push --dry-run`.
5. **Write the wiki files:** `.githooks/pre-push` (make it executable) and a draft `## Nightly maintenance` section in `AGENTS.md` from the example. Ask the user to review the section, especially the publish rule; if `main` is protected, it must say "always open a merge request".
6. **First run by hand:** clone the wiki to the runner's working copy, run the command, and show the user the diff, the merge request or commit, and the end of the trace. If they want to compare models, repeat per model and report: does `check` pass, how many rounds, wall time.
7. **Schedule (user approves):** add the cron lines or CI file, and confirm the first scheduled run produced a log.

## Logs

The merge request description tells you what the agent decided; the JSON trace tells you what it actually did. With OpenCode, `opencode session export <id>` dumps a run and `opencode -s <id>` reopens it to ask about a decision. Keep traces out of the wiki repo: they contain raw source text.
