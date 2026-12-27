# Local Agent Bridge

Let your Muse direct Claude Code on your own computer — without
copy-pasting prompts between them.

You tell your Muse what to build. Muse writes the brief as a task file
into a private GitHub repository (the "queue"). A small watcher on your Mac
notices the task, runs Claude Code headless inside the project folder,
pushes the work as a branch, and writes a result report back to the queue.
Muse audits the branch against the brief and brings you the verdict.
Nothing merges or deploys without your approval.

## How it works

```
  You ──ask──▶ Muse ──writes task file──▶ private queue repo (GitHub)
                                                  │
                                       watcher polls every 5 min
                                                  ▼
  You ◀──audit── Muse ◀──result report── watcher on your Mac
                                                  │
                                  runs Claude Code headless in the
                                  project folder, on a fresh branch,
                                  commits + pushes the branch
```

Who runs what:

- **You** decide what gets built and approve every merge/deploy.
- **Your Muse** writes self-contained task briefs and audits results.
- **The watcher** (this repo) is dumb plumbing: poll, validate, run, report.
- **Claude Code** runs on your machine, under the login already signed in
  there. There is no separate login for Muse, no credential is shared
  with anyone, and usage counts against your own Claude plan — exactly as
  if you had typed the prompt yourself. No terminal tab needs to stay open.

## Prerequisites

- A Muse you can direct (it needs GitHub access to your queue and project
  repositories — you choose which repos it may reach).
- Claude Code installed on your Mac and signed in with your subscription.
  Verify headless mode works: `claude -p "say hi in one word"`.
- A GitHub account.
- macOS (the installer uses launchd; the watcher itself is portable Python
  and can be scheduled with cron/systemd elsewhere).
- Python 3 and git.

## Setup

One-time setup needs your hands — creating repos and installing the watcher
are things only you can do. After that, the loop runs itself while your Mac
is awake.

1. **Create two private GitHub repositories**, each with an initial commit
   (tick "Add a README" when creating — an empty repo has no main branch):
   - `agent-queue` — the mailbox. **Must be private** (see Security).
   - your project repo, e.g. `my-project`.
2. **Clone both** and set up the project folder:
   ```sh
   git clone git@github.com:<you>/agent-queue.git ~/agent-queue
   mkdir -p ~/projects
   git clone git@github.com:<you>/my-project.git ~/projects/my-project
   ```
3. **Install the watcher** from a clone of this repo:
   ```sh
   ./install.sh
   ```
   This copies `watcher.py` to `~/agent-bridge/`, writes a starter
   `~/agent-bridge/config.json`, and loads a launchd job that runs the
   watcher every 5 minutes. Look for the `AGENT-BRIDGE-INSTALLED` marker.
4. **Edit `~/agent-bridge/config.json`** (fields explained below). At
   minimum set `queue_path` and `project_roots`.
5. **Dry-run check** — confirms config, allowlist, and agent binary without
   executing anything:
   ```sh
   python3 ~/agent-bridge/watcher.py --dry-run
   ```
6. **Queue a trivial test task** (see `task-template.md`), commit and push
   it to the queue repo, then let the *scheduler* pick it up — don't just
   run the watcher by hand. A manual run proves the logic; a scheduled run
   proves the launchd environment (PATH, permissions) too. Watch
   `~/agent-bridge/watcher.log`, and confirm the branch and
   `results/<task-id>.md` appear. Only then queue real work.
7. **Give your Muse the playbook**: install `SKILL.md` from this repo as
   a custom skill so it knows how to brief, queue, and audit.

## Daily use

1. Ask Muse for a build. It writes `tasks/NNN-slug.md` to the queue repo
   (front matter: `id`, `title`, `project`, `status: pending`, then the
   brief — outcome, context, acceptance criteria, out of scope) and pushes.
2. Within ~5 minutes the watcher picks it up, creates branch
   `agent/NNN-slug` in the project, runs the agent, commits, pushes the
   branch, writes `results/NNN-slug.md`, and marks the task `done` or
   `failed`. One task per run; the rest wait their turn.
3. Muse reads the result, audits the branch against the acceptance
   criteria, and reports keep / fix / cut. Fixes are queued as new tasks,
   not edits to the agent's branch.
4. You approve the merge (and any deploy) explicitly. The bridge never
   does either on its own.

Task statuses: `pending` → `running` → `done` / `failed`.

## Configuration

`~/agent-bridge/config.json` (JSON has no comments, so here they are):

| Field | Meaning |
|---|---|
| `queue_path` | Local clone of the private queue repo, e.g. `~/agent-queue`. |
| `project_roots` | Allowlist: project folders must live under one of these, e.g. `["~/projects"]`. Anything outside is rejected, never run. |
| `agent_command` | Argv for the coding agent; the brief is appended as the final argument. Default `["claude", "-p"]`. Use an absolute path for argv[0] if the binary isn't found (see Troubleshooting). |
| `daily_cap` | Max agent runs per day (default 6). A runaway queue can't burn your whole plan. |
| `timeout_seconds` | Per-run timeout (default 1800). |
| `stop_file` | Kill switch path (default `~/agent-bridge/STOP`). If the file exists, the watcher does nothing. `touch` it to pause, delete to resume. |

## Guardrails

- **Allowlisted folders only.** A task pointing outside `project_roots`
  is rejected and reported, never executed.
- **Clean tree required.** If the project has uncommitted changes, the
  task waits. Your in-progress work is never touched.
- **One branch per task** (`agent/<task-id>`), never main.
- **No merge, deploy, publish, send, or spend** — enforced in the prompt
  the watcher gives the agent, and by design: the watcher itself only
  commits and pushes the task branch and the queue result.
- **Kill switch** (`STOP` file), **daily cap**, **per-run timeout**, and a
  **lock file** so overlapping scheduler runs can't collide.
- **Queue collisions handled**: the watcher pulls with `--rebase` before
  pushing results and retries once, because Muse may queue a new task
  while a build is running.

## Security notes

- **The queue repo must be private.** Task files are instructions to an
  agent with shell access on your machine. Anyone who can write to the
  queue can tell that agent what to do. Only you and your Muse should
  have write access; never accept task files from anyone else.
- The agent runs with your user's permissions. The allowlist, clean-tree
  rule, and prompt guardrails reduce risk but are not a sandbox. Keep
  `project_roots` narrow, and review every branch before merging.
- No secrets belong in task files, the queue, or this repo's config. The
  agent uses the login already on your machine; nothing is transmitted
  to Muse.
- Pause everything instantly with `touch ~/agent-bridge/STOP`.

## Honest limits

- Your Mac must be awake and online. Asleep = tasks wait in the queue.
- Builds consume your Claude plan's usage, same as interactive use.
- The agent can't ask questions mid-run; brief quality decides result
  quality. Vague brief, vague build.
- One task at a time, one project folder per task. This is a relay, not
  a parallel build farm.
- macOS-first: scheduling on Linux/Windows means wiring cron/systemd/
  Task Scheduler yourself (the watcher is plain Python 3 stdlib).

## Troubleshooting

- **"agent binary not found" under launchd but fine in Terminal.**
  Schedulers start with a minimal PATH. The watcher already searches
  `~/.npm-global/bin`, `~/.local/bin`, `/opt/homebrew/bin`, and
  `/usr/local/bin`; if your binary lives elsewhere, set an absolute path
  as `agent_command[0]`, e.g. `["/Users/you/.npm-global/bin/claude", "-p"]`.
  Find yours with `which claude`.
- **Queue push rejected / non-fast-forward.** Muse queued a task while a
  build was running. The watcher rebases and retries once; if it still
  fails, the result stays committed locally and the next run pushes it.
  If the queue clone ever gets wedged, `cd ~/agent-queue && git pull
  --rebase` by hand.
- **Task sits at `pending` forever.** Check, in order: Mac awake? STOP
  file present? Daily cap reached? Project tree dirty? Log at
  `~/agent-bridge/watcher.log` says which.
- **Task marked `failed` with "outside the allowlist".** The task's
  `project:` path isn't under `project_roots`. Fix the path or widen the
  allowlist deliberately — don't widen it casually.
- **Nothing in the log at all.** The launchd job isn't loaded:
  `launchctl list | grep agent-bridge`, then re-run `./install.sh`.

## Uninstall

```sh
./install.sh --uninstall   # removes the launchd job
rm -rf ~/agent-bridge      # optional: watcher, config, log, state
```

## License

MIT — see [LICENSE](LICENSE).
