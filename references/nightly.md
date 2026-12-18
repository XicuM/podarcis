# Nightly maintenance

Run an agent unattended once a night to synthesize new sources and keep a wiki clean. The wiki's `AGENTS.md` holds what to do; a scheduler runs one command; the agent opens a merge request, and a protected `main` with a CI `check` job makes sure nothing unreviewed or failing `check` is merged.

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

3. **The guard: a protected `main` and a `check` job in CI.** The agent reads untrusted source text with every permission approved, so nothing it does or reports is trusted: it only ever pushes a `nightly/<date>` branch and opens a merge request, and a human merges. The host enforces this, not the agent:
   - Delete the source branch when a merge request is merged (GitHub: *Automatically delete head branches*; GitLab: the agent opens it with `glab mr create --remove-source-branch`). The scheduler stops before starting the agent while any `nightly/` branch exists, so nights never redo unmerged work; after closing a request without merging, delete its branch.
   - Protect `main`: no direct pushes, merges only through a merge request with the `check` job passing. On GitLab, give the runner's token the Developer role and set *Allowed to merge* to Maintainers, so it can push branches but never merge. On GitHub, also tick *Do not allow bypassing the above settings*, since the token acts as its owner.
   - Run `check` on every pushed branch, straight from the pinned release (no install). GitLab `.gitlab-ci.yml`:
     ```yaml
     check:
       rules: [{ if: '$CI_PIPELINE_SOURCE != "schedule"' }]
       image: ghcr.io/astral-sh/uv:python3.12-bookworm-slim
       script: uv run https://raw.githubusercontent.com/XicuM/podarcis/<tag>/scripts/podarcis.py check --errors-only
     ```
     GitHub `.github/workflows/check.yml`:
     ```yaml
     on: { pull_request: {}, push: { branches: [main] } }
     jobs:
       check:
         runs-on: ubuntu-latest
         steps:
           - uses: actions/checkout@v4
           - uses: astral-sh/setup-uv@v6
           - run: uv run https://raw.githubusercontent.com/XicuM/podarcis/<tag>/scripts/podarcis.py check --errors-only
     ```

## Example `AGENTS.md` section

Values such as `5 files` and `decisions/` are placeholders: write what the user chose in step 2 of the Setup protocol below.

```markdown
## Nightly maintenance

Run the enabled tasks in this order, then publish.

Enabled tasks: synthesize, refresh, simplify, garden

- **synthesize:** List the saved sources in this file with their recorded fetch method. A file is new if no page cites its URL and `.nightly-skipped` does not list it. Read new files and integrate them into existing pages, or create pages. Append each file you read but do not integrate to `.nightly-skipped` as `<url>  # <reason>`. At most 5 files per night; leave the rest for the next run.
- **refresh:** For pages with `stale_after_expired`, re-read the cited upstream source and update the page and its `stale_after` date.
- **simplify:** The Audit structure task of Gardening in SKILL.md: Summary style, merge duplicates, rewrite dense text. Do not touch pages under `decisions/`.
- **garden:** The Survey, Resolve warnings, and Review drafts tasks of Gardening in SKILL.md: fix what `podarcis.py check` reports, errors and warnings, and review at most 5 drafts per night.

Nobody answers questions at night: where a rule says to ask the user, skip that change and list the question in the merge request.

Before publishing, cold-read and fact-check what `podarcis.py review` lists (as the Method in SKILL.md requires before reporting back), then run `podarcis.py check --errors-only` and fix the errors, at most 5 rounds. Never discard work to make it pass.

Publish: if anything changed, push a branch `nightly/<date>` and open a merge request that deletes its branch on merge; never push to `main`. Title it `🦎 Podarcis nightly <date>: <what changed, in a few words>`. Its description is the report: first any errors `check` still reports, then per task what changed and why, what was skipped and why, what the cold reads and fact checks still flag per page, and the number of check rounds. End it with the footer line `review` prints, counts filled in, followed by ` · [Podarcis](https://github.com/XicuM/podarcis)`.
```

`garden` runs last so it also fixes what the earlier tasks introduced.

## Scheduling

**Cron or systemd (default, no vendor).** In the runner account's crontab (`%` must be escaped; cron's default `PATH` misses `~/.local/bin`, and cron does not expand `~` or `$HOME` in variables):
```cron
PATH=/home/<runner>/.local/bin:/usr/local/bin:/usr/bin:/bin
AGENT=opencode run --auto --archived --format json -m <provider>/<model>
MAILTO=you@example.org
0 2 * * * flock -n /tmp/nightly-<wiki>.lock timeout 3h sh -c 'cd ~/wikis/<wiki> && { [ -z "$(git ls-remote --heads origin "nightly/*")" ] || exit 0; } && git fetch -q && git checkout -qfB main origin/main && git clean -fdq && $AGENT "Run the Nightly maintenance section of AGENTS.md"' >> ~/nightly-logs/<wiki>-$(date +\%F).jsonl 2>&1 || echo "nightly <wiki> failed, see ~/nightly-logs"
```
The first test stops quietly while a `nightly/` branch is still on the remote, before fetching or starting the agent. The trace goes to the log, so cron mails `MAILTO` only the failure line (the machine needs working mail). The forced checkout and clean drop leftovers from an interrupted run, tracked or untracked; nobody edits this copy by hand. Delete old traces now and then (`find ~/nightly-logs -mtime +30 -delete`).

**GitLab scheduled pipeline (optional).** Add to the wiki's `.gitlab-ci.yml`, then create a schedule under *Build → Pipeline schedules*. Set `AGENT` and `GITLAB_TOKEN` (project access token, Developer role, `api` + `write_repository`; `glab` reads it from that name) as masked CI/CD variables; the job image needs the tools in step 4 of the Setup protocol.
```yaml
nightly:
  rules: [{ if: '$CI_PIPELINE_SOURCE == "schedule"' }]
  timeout: 3h
  script:
    - test -z "$(git ls-remote --heads origin 'nightly/*')" || exit 0
    - git checkout -B "$CI_COMMIT_BRANCH"
    - git remote set-url origin "https://oauth2:${GITLAB_TOKEN}@${CI_SERVER_HOST}/${CI_PROJECT_PATH}.git"
    - $AGENT "Run the Nightly maintenance section of AGENTS.md" > trace.jsonl
  artifacts: { paths: [trace.jsonl], when: always, expire_in: 30 days, access: developer }
```

**GitHub Actions (optional).** `.github/workflows/nightly.yml`, with `AGENT` as a repository variable and `WIKI_TOKEN` as a secret: a fine-grained token with *Contents* and *Pull requests* write. Pull requests opened with the built-in `github.token` do not trigger other workflows, so the `check` job would never run on them.
```yaml
on: { schedule: [{ cron: '0 2 * * *' }], workflow_dispatch: {} }
jobs:
  nightly:
    runs-on: self-hosted
    timeout-minutes: 180
    env: { AGENT: '${{ vars.AGENT }}', GH_TOKEN: '${{ secrets.WIKI_TOKEN }}' }
    steps:
      - uses: actions/checkout@v4
        with: { token: '${{ secrets.WIKI_TOKEN }}' }
      - run: test -n "$(git ls-remote --heads origin 'nightly/*')" || $AGENT "Run the Nightly maintenance section of AGENTS.md" > trace.jsonl
      - if: always()
        uses: actions/upload-artifact@v4
        with: { name: trace, path: trace.jsonl, retention-days: 30, if-no-files-found: ignore }
```

## Setup protocol

When asked to set up nightly maintenance for a wiki, follow these steps on the runner. Ask the user only where a step says so; never ask them to paste a secret into the chat.

1. **Ask for the infrastructure:** which wiki, which runner (a dedicated account: the agent will run with auto-approved permissions), which agent and model, and which scheduler (cron by default, or GitLab/GitHub CI).
2. **Ask for the settings,** in one message with these defaults, and use only what the user confirms:
   - Tasks: all four (synthesize, refresh, simplify, garden).
   - Sources to watch: the saved sources in `AGENTS.md`; ask for any missing folder and record it there as for any saved source.
   - Time: 02:00 nightly.
   - Limit: 5 new files per night.
   - Off-limits folders: none.
3. **Check the network:** the runner must reach the model endpoint and the wiki remote. For an internal LLM, test this first; if it fails, stop and tell the user (it needs a VPN, a route, or a machine inside the network).
4. **Install:** `git`, `uv`, the agent CLI, `glab` or `gh`, and Podarcis from a release tag (so a skill update never changes a night's behavior unannounced). Also install the CLI or MCP server each saved source in `AGENTS.md` needs.
5. **Logins (user):** ask the user to log in on the runner, in a terminal they control: the model credentials in the agent's own config, `glab auth login` / `gh auth login` (or a CI token), and each source's access. Prefer read-only access to sources. Then verify headless access: list one source folder, `git push --dry-run`.
6. **Write the wiki files and protect `main`:** the CI `check` job (with the Podarcis tag from step 4) and the `## Nightly maintenance` section in `AGENTS.md`, following the example's shape with the settings from step 2. Show the section to the user before committing. Then ask the user to protect `main` as in Pieces step 3 (it needs a maintainer), and verify: a direct push to `main` from the runner is refused.
7. **First run by hand:** clone the wiki to the runner's working copy, run the command, and show the user the diff, the merge request or commit, and the end of the trace. If they want to compare models, repeat per model and report: does `check` pass, how many rounds, wall time.
8. **Schedule (user approves):** add the cron lines or CI file, and confirm the first scheduled run produced a log.

## Logs

The merge request description tells you what the agent decided; the JSON trace tells you what it actually did. With OpenCode, `opencode session export <id>` dumps a run and `opencode -s <id>` reopens it to ask about a decision. Keep traces out of the wiki repo: they contain raw source text. CI artifacts are visible to project members (on GitLab, `access: developer` hides them from guests and reporters); if some wiki readers must not see the sources, schedule with cron instead.
