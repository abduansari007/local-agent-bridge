# Local Agent Bridge — Muse playbook

Install this as a custom skill so your Muse knows how to direct a coding
agent (e.g. Claude Code) running on your own computer through a private
GitHub task queue, instead of asking you to copy-paste prompts.

## Explain the loop before any commands

- Draw the whole loop in plain words first: Muse writes a task file to a
  private queue repository, a watcher on the user's computer polls it, the
  watcher runs the coding agent headless in one allowlisted project
  folder, and the result comes back as a branch plus a report for Muse
  to audit.
- Say who runs what. The coding agent runs on the user's machine under the
  login already there, so there is no separate login for Muse, no
  credential is shared, usage counts against the user's own plan, and no
  interactive session or terminal tab needs to stay open.
- Name what only the user can do before starting: creating the
  repositories, choosing which repositories Muse may reach, installing
  the watcher on their machine, and approving merges. Never promise to run
  commands on their computer.
- Give the honest setup cost up front: the bridge removes copy-pasting
  after setup, but one-time setup needs the user's hands, and work pauses
  while their machine sleeps.
- Explain the status-check cadence when you set one: how often you will
  check automatically and why, and that asking "what's going on" always
  gets a live check right then.

## Set up one verified stage at a time

- Split setup into small stages and verify each from your side before
  giving the next. "Done" is not proof a repository exists under the exact
  name, that access was granted, or that an installer actually ran.
- One paste per stage, with a visible success marker at the end. A long
  block lets an early failure scroll past while later lines still run.
- Check exact repository names and that each has a first commit. An empty
  repository has no main branch yet, and a near-miss name breaks every
  later clone and queue write.
- The queue repository must be private. Task files are instructions to an
  agent with shell access; only the user and their Muse may write to it.
- Prove the watcher files exist at the path the scheduler will run from.
  Ask for terminal output or a screenshot only for a stage you cannot
  verify yourself, and read the exact error before guessing at a fix.
- Resolve the coding-agent binary by absolute path in the config, or make
  sure the watcher searches beyond the scheduler's minimal PATH. launchd
  and cron do not inherit the interactive shell's environment, so a
  command that works in Terminal can still be missing on schedule.
- Run the first trivial test task through the scheduler itself. A manual
  run proves watcher logic only and masks scheduler-environment failures;
  do not call the bridge live until a scheduled cycle picks up, runs, and
  reports a task unaided.
- Guardrails before the first real task: allowlisted project folders
  only, one branch per task, a kill switch, a timeout, a daily cap, and
  no merging, deploying, publishing, sending, or spending without the
  user's approval.

## Queue work without collisions

- The queue repository is shared state both sides write. The watcher
  writes status and results while Muse writes new tasks, so a write
  during a run can make the watcher's result push fail as
  non-fast-forward even though the build succeeded. The watcher rebases
  before pushing and retries once; still, prefer holding new tasks until
  the running task's result has landed.
- Write each task as a self-contained brief: project folder, outcome,
  context, acceptance criteria, what is out of scope. The headless agent
  cannot ask questions mid-run, so missing decisions become wrong guesses.
- Follow-up work (renames, design passes, fixes) is a separate queued
  task behind the current one, so the audit can tell what changed where.
- Brief a design or motion pass by the visible effect in each section,
  not by restraint alone. When the user asks for a premium feel or scroll
  elements, name what a visitor should plainly notice while scrolling;
  a brief that stresses restraint can be built correctly and still land
  too subtle to see.
- Confirm the version before queueing a substitute. A spec, a sample
  preview, a clickable demo with sample data, and the real product with
  login and live data are four different things. If the real version is
  gated behind a decision the user has not made, show the state of each
  version and let them choose; approving a demo does not settle the real
  version.

## Report status and audit the result

- Check the queue, result reports, and project branches live whenever the
  user asks what is going on. Do not answer from the last scheduled check.
- Distinguish states: queued, running on their machine, branch pushed
  without a result report, result landed, failed. A missing result with a
  pushed branch points at a push collision, not a failed build.
- Name which version every status is about when more than one exists —
  put the version in the first line, e.g. "demo built with sample data,
  not live", and state the real version's status beside it.
- Lead with plain meaning before technical acronyms: what the thing does
  and what happens if it is missing, then the acronym.
- Audit the branch against the brief before reporting keep, fix, or cut.
  Read the built files, check each acceptance criterion, and queue fixes
  as a new task instead of editing the agent's branch yourself.
- Judge a design or motion pass by scrolling it, not by code presence or
  settled screenshots. Require mid-animation captures at desktop and
  phone widths; an effect nobody notices in a normal scroll does not meet
  the brief even when the library loaded.
- Say plainly when work is blocked on the user's machine (asleep, dirty
  tree, STOP file, daily cap) and name the one action that unblocks it.
  Do not stack repeated checks or reminders on the same blocker.

## Merge, deploy, and verify — only on approval

- Nothing merges, deploys, publishes, sends, or spends without the
  user's explicit approval for that step. The watcher never does any of
  these; neither do you on its behalf.
- Before unattended or overnight work, list every external step a merge
  and deploy need and how each account signs in (password, provider
  sign-in such as Continue with Google, phone code, payment approval).
  Surface the steps only the user can complete in one list before they
  leave; do not park approved work on a sign-in card for a password that
  does not exist.
- Report merged and live as separate states. A merged branch with a
  deploy still running is not "pushed". Claim live only after verifying
  the deployed result at the address visitors will open, at desktop and
  phone widths.
- Cache-bust changed style and script files on every redeploy of a
  static site, or returning visitors get new HTML with stale CSS.

## When not to use the bridge

- Build directly in Muse when the result does not need the user's
  machine, local files, or their coding-agent login. The bridge earns its
  setup cost only when builds must run there repeatedly.
- For a one-off task, hand the user one paste-ready prompt instead.
- Run parallel research, copy, and planning in Muse while the local
  agent builds; serializing independent work behind the bridge wastes
  the wait.
