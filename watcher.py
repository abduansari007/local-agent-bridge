#!/usr/bin/env python3
"""Local Agent Bridge watcher.

Polls a private GitHub "queue" repository for task briefs, runs a coding
agent (e.g. Claude Code) headless inside one allowlisted project folder,
pushes the result as a branch, and writes a result report back to the queue.

The agent runs on this machine, under the login already signed in here.
No credentials are shared with anyone. The watcher never merges, deploys,
publishes, sends, or spends: a human reviews every branch first.

Standard library only. Normally launched every few minutes by launchd
(see install.sh); each invocation handles at most one task and exits.

Usage:
    watcher.py [--config PATH] [--dry-run]
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

DEFAULT_CONFIG = Path.home() / "agent-bridge" / "config.json"

# Places a scheduler-launched process should look for the agent binary.
# launchd/cron start with a minimal PATH that does not match your shell.
EXTRA_BIN_DIRS = [
    Path.home() / ".npm-global" / "bin",
    Path.home() / ".local" / "bin",
    Path("/opt/homebrew/bin"),
    Path("/usr/local/bin"),
    Path("/usr/bin"),
    Path("/bin"),
]

GUARDRAILS = """\
You are running unattended via the Local Agent Bridge. Hard rules:
- Work only inside this project folder. Do not read or modify files outside it.
- You are on a dedicated branch. Commit nothing yourself; the watcher commits.
- Never merge, deploy, publish, send messages, or spend money.
- Never change credentials, account settings, or anything outside the repo.
- If the brief is ambiguous, make the smallest reasonable choice and note it
  in your final summary instead of guessing big.
- End with a short summary: what changed, what you verified, what is left.

Task brief:
---
"""


def log(message):
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{stamp}] {message}", flush=True)


def run(cmd, cwd=None, timeout=None, check=False):
    """Run a command, return CompletedProcess with captured text output."""
    proc = subprocess.run(
        cmd, cwd=cwd, timeout=timeout, capture_output=True, text=True
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(map(str, cmd))}\n"
            f"{proc.stdout}\n{proc.stderr}"
        )
    return proc


def git(repo, *args, **kwargs):
    return run(["git", "-C", str(repo), *args], **kwargs)


def has_remote(repo):
    proc = git(repo, "remote")
    return proc.returncode == 0 and bool(proc.stdout.strip())


def expand(path_str):
    return Path(os.path.expandvars(os.path.expanduser(str(path_str)))).resolve()


def load_config(config_path):
    if not config_path.exists():
        sys.exit(f"config not found: {config_path} (copy config.example.json)")
    with open(config_path) as fh:
        cfg = json.load(fh)
    cfg["_config_dir"] = str(config_path.parent)
    cfg.setdefault("daily_cap", 6)
    cfg.setdefault("timeout_seconds", 1800)
    cfg.setdefault("agent_command", ["claude", "-p"])
    cfg.setdefault("stop_file", str(Path.home() / "agent-bridge" / "STOP"))
    if "queue_path" not in cfg or "project_roots" not in cfg:
        sys.exit("config must define queue_path and project_roots")
    return cfg


def resolve_agent(agent_command):
    """Resolve argv[0] to an absolute path, searching beyond the bare PATH."""
    argv = [str(a) for a in agent_command]
    head = argv[0]
    if "/" in head:
        candidate = expand(head)
        if candidate.exists() and os.access(candidate, os.X_OK):
            argv[0] = str(candidate)
            return argv
        return None
    found = shutil.which(head)
    if found:
        argv[0] = found
        return argv
    for directory in EXTRA_BIN_DIRS:
        candidate = directory / head
        if candidate.exists() and os.access(candidate, os.X_OK):
            argv[0] = str(candidate)
            return argv
    return None


def parse_task(path):
    """Parse a task file: --- front matter (key: value) --- then the brief."""
    text = path.read_text()
    meta, body = {}, text
    match = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.DOTALL)
    if match:
        for line in match.group(1).splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip().lower()] = value.strip()
        body = match.group(2)
    meta.setdefault("id", path.stem)
    meta.setdefault("status", "pending")
    meta.setdefault("title", meta["id"])
    return meta, body.strip()


def set_task_status(path, status):
    text = path.read_text()
    if re.search(r"^status:.*$", text, re.MULTILINE):
        text = re.sub(r"^status:.*$", f"status: {status}", text, count=1,
                      flags=re.MULTILINE)
    else:
        text = text.replace("---\n", f"---\nstatus: {status}\n", 1)
    path.write_text(text)


def inside_allowlist(project, roots):
    return any(project == root or root in project.parents for root in roots)


def daily_count(state_path):
    try:
        state = json.loads(state_path.read_text())
    except (OSError, ValueError):
        state = {}
    if state.get("date") != date.today().isoformat():
        state = {"date": date.today().isoformat(), "count": 0}
    return state


def bump_daily(state_path, state):
    state["count"] += 1
    state_path.write_text(json.dumps(state))


def sync_queue(queue, dry_run):
    """Pull latest queue state; the queue is shared, so rebase, don't merge."""
    if dry_run:
        log("dry-run: skipping queue pull")
        return
    if not has_remote(queue):
        log("queue has no remote; skipping pull")
        return
    proc = git(queue, "pull", "--rebase")
    if proc.returncode != 0:
        log(f"warning: queue pull failed, continuing with local state\n"
            f"{proc.stderr.strip()}")


def push_queue(queue):
    """Commit queue changes and push, retrying once after a rebase.

    The other side may have queued a new task while the agent was running,
    which makes a plain push fail as non-fast-forward even though the build
    succeeded. Pull --rebase first, and retry once on rejection.
    """
    git(queue, "add", "-A")
    if git(queue, "diff", "--cached", "--quiet").returncode == 0:
        log("queue: nothing to commit")
        return True
    git(queue, "commit", "-m", "bridge: task result", check=True)
    if not has_remote(queue):
        log("queue has no remote; result committed locally only")
        return True
    for attempt in (1, 2):
        git(queue, "pull", "--rebase")
        proc = git(queue, "push")
        if proc.returncode == 0:
            log("queue: result pushed")
            return True
        log(f"queue: push rejected (attempt {attempt}), rebasing and retrying")
    log("queue: push still failing; result is committed locally, will retry "
        "next run")
    return False


def write_result(queue, task_id, lines):
    results = queue / "results"
    results.mkdir(exist_ok=True)
    (results / f"{task_id}.md").write_text("\n".join(lines) + "\n")


def process_task(cfg, queue, task_path, dry_run):
    meta, brief = parse_task(task_path)
    task_id = re.sub(r"[^A-Za-z0-9._-]", "-", meta["id"])
    branch = f"agent/{task_id}"
    roots = [expand(r) for r in cfg["project_roots"]]

    if "project" not in meta:
        log(f"task {task_id}: no project field, skipping")
        return 2
    project = expand(meta["project"])

    if not inside_allowlist(project, roots):
        log(f"task {task_id}: REJECTED, project {project} is outside the "
            f"allowlist {[str(r) for r in roots]}")
        if not dry_run:
            write_result(queue, task_id, [
                f"# {task_id}: rejected",
                "",
                f"Project `{project}` is outside the configured allowlist. "
                "Nothing was run.",
            ])
            set_task_status(task_path, "failed")
            push_queue(queue)
        return 2

    if not (project / ".git").exists():
        log(f"task {task_id}: project {project} is not a git repository")
        return 2

    agent_argv = resolve_agent(cfg["agent_command"])
    if agent_argv is None:
        log(f"task {task_id}: agent binary not found: {cfg['agent_command'][0]} "
            "(set an absolute path in agent_command)")
        return 2

    dirty = git(project, "status", "--porcelain").stdout.strip()
    prompt = GUARDRAILS + brief

    if dry_run:
        log(f"dry-run: task {task_id} ({meta['title']})")
        log(f"dry-run: project {project} is inside the allowlist")
        log(f"dry-run: working tree is {'DIRTY (would skip)' if dirty else 'clean'}")
        log(f"dry-run: would create branch {branch}")
        log(f"dry-run: would run {' '.join(agent_argv)} <brief> "
            f"in {project} (timeout {cfg['timeout_seconds']}s)")
        log("dry-run: would commit + push the branch, write "
            f"results/{task_id}.md, mark the task done, push the queue")
        log("dry-run: nothing was executed or written")
        return 0

    if dirty:
        log(f"task {task_id}: project tree is dirty, skipping until it is "
            "clean (uncommitted work is never touched)")
        return 0

    log(f"task {task_id}: starting in {project} on branch {branch}")
    set_task_status(task_path, "running")

    # Branch from the default branch, not from wherever the last task (or
    # the user) left the checkout, so tasks never stack on each other.
    base = None
    for candidate in ("main", "master"):
        if git(project, "rev-parse", "--verify", "--quiet",
               candidate).returncode == 0:
            base = candidate
            break
    if base:
        git(project, "checkout", base, check=True)
    git(project, "checkout", "-B", branch, check=True)
    started = time.time()
    status, summary = "done", ""
    try:
        proc = run(agent_argv + [prompt], cwd=project,
                   timeout=cfg["timeout_seconds"])
        summary = (proc.stdout or "").strip()[-4000:]
        if proc.returncode != 0:
            status = "failed"
            summary += f"\n\n[agent exited {proc.returncode}]\n" \
                       f"{(proc.stderr or '').strip()[-2000:]}"
    except subprocess.TimeoutExpired:
        status = "failed"
        summary = f"[agent timed out after {cfg['timeout_seconds']}s]"
    elapsed = int(time.time() - started)

    changed = git(project, "status", "--porcelain").stdout.strip()
    pushed = False
    if changed:
        git(project, "add", "-A")
        git(project, "commit", "-m", f"agent: {task_id} {meta['title']}",
            check=True)
        if has_remote(project):
            proc = git(project, "push", "-u", "origin", branch)
            pushed = proc.returncode == 0
            if not pushed:
                log(f"warning: branch push failed\n{proc.stderr.strip()}")
        else:
            log("project has no remote; branch committed locally only")
    else:
        log(f"task {task_id}: agent made no file changes")

    # Leave the folder back on the default branch, as the user left it.
    if base and not git(project, "status", "--porcelain").stdout.strip():
        git(project, "checkout", base)

    write_result(queue, task_id, [
        f"# {task_id}: {status}",
        "",
        f"- Title: {meta['title']}",
        f"- Project: `{project}`",
        f"- Branch: `{branch}` ({'pushed' if pushed else 'local only'})",
        f"- Runtime: {elapsed}s",
        "",
        "## Agent summary",
        "",
        summary or "(no output)",
        "",
        "Review the branch before merging. Nothing was merged or deployed.",
    ])
    set_task_status(task_path, status)
    push_queue(queue)
    log(f"task {task_id}: {status} in {elapsed}s")
    return 0 if status == "done" else 1


def main():
    parser = argparse.ArgumentParser(description="Local Agent Bridge watcher")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--dry-run", action="store_true",
                        help="print what would happen; run and write nothing")
    args = parser.parse_args()

    cfg = load_config(Path(args.config).expanduser())
    config_dir = Path(cfg["_config_dir"])
    queue = expand(cfg["queue_path"])
    stop_file = expand(cfg["stop_file"])

    if stop_file.exists():
        log(f"STOP file present ({stop_file}); doing nothing. "
            "Delete it to resume.")
        return 0

    if not (queue / ".git").exists():
        log(f"queue path {queue} is not a git repository; check config")
        return 2

    # One watcher at a time. A lock older than the run timeout plus slack
    # is treated as stale (crashed run) and replaced.
    lock_path = config_dir / "watcher.lock"
    if lock_path.exists() and not args.dry_run:
        age = time.time() - lock_path.stat().st_mtime
        if age < cfg["timeout_seconds"] + 600:
            log("another watcher run is in progress; exiting")
            return 0
        log("removing stale lock from a crashed run")
        lock_path.unlink()

    state_path = config_dir / "state.json"
    state = daily_count(state_path)
    if state["count"] >= cfg["daily_cap"] and not args.dry_run:
        log(f"daily cap reached ({state['count']}/{cfg['daily_cap']}); "
            "waiting until tomorrow")
        return 0

    if not args.dry_run:
        lock_path.write_text(str(os.getpid()))
    try:
        sync_queue(queue, args.dry_run)
        tasks_dir = queue / "tasks"
        pending = []
        if tasks_dir.is_dir():
            for task_path in sorted(tasks_dir.glob("*.md")):
                meta, _ = parse_task(task_path)
                if meta["status"] == "pending":
                    pending.append(task_path)
        if not pending:
            log("no pending tasks")
            return 0
        log(f"{len(pending)} pending task(s); handling one this run")
        result = process_task(cfg, queue, pending[0], args.dry_run)
        if not args.dry_run and result in (0, 1):
            bump_daily(state_path, state)
        return result
    finally:
        if not args.dry_run and lock_path.exists():
            lock_path.unlink()


if __name__ == "__main__":
    sys.exit(main())
