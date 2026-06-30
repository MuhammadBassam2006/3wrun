# Agent Teams — Master Reference Guide

Source: https://code.claude.com/docs/en/agent-teams (Claude Code v2.1.178+)

Experimental feature. Enabled in this project via `.claude/settings.local.json`:
```json
{ "env": { "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1" } }
```

## What it is

Agent teams coordinate multiple independent Claude Code sessions (teammates) working together under one **team lead** (the main session). Unlike subagents, teammates:
- Have fully independent context windows
- Message each other directly (not just report to the lead)
- Self-coordinate via a shared task list

| | Subagents | Agent teams |
|---|---|---|
| Context | Own window, results return to caller | Own window, fully independent |
| Communication | Report to main agent only | Teammates message each other directly |
| Coordination | Main agent manages all work | Shared task list, self-coordination |
| Best for | Focused tasks, only result matters | Complex collaborative/discussion work |
| Token cost | Lower | Higher (each teammate = full Claude instance) |

## When to use

Good fits:
- **Research/review**: parallel investigation of different angles, then cross-challenge findings
- **New modules/features**: independently owned pieces, no stepping on each other
- **Debugging with competing hypotheses**: parallel theories converge faster, avoids anchoring bias
- **Cross-layer work**: frontend/backend/tests owned by different teammates

Bad fits: sequential tasks, same-file edits, heavily dependent work, anything cheap/routine — use a single session or subagents instead (lower token cost).

## Starting a team

Just describe the task and roles in natural language:

```
I'm designing a CLI tool that helps developers track TODO comments across
their codebase. Spawn three teammates to explore this from different angles:
one on UX, one on technical architecture, one playing devil's advocate.
```

Claude populates a shared task list, spawns teammates, lets them explore, and synthesizes results. The lead's terminal lists all teammates; `Shift+Down` cycles through them to message directly (wraps back to lead after the last one).

Claude may also *propose* spawning teammates itself if it judges the task benefits from parallelism — you must confirm before it proceeds. You're always in control; it won't spawn without approval.

## Display modes

- **in-process** (default fallback): all teammates run in the main terminal; `Shift+Down` to cycle/message, `Enter` to view a teammate's session, `Escape` to interrupt, `Ctrl+T` toggles task list. Works anywhere.
- **split panes**: each teammate gets its own pane, visible simultaneously, click in to interact. Requires `tmux` or iTerm2 (+ [`it2` CLI](https://github.com/mkusaka/it2), Python API enabled in iTerm2 → Settings → General → Magic).

Default `"auto"`: split panes if already in tmux/iTerm2, else in-process.

Set globally in `~/.claude/settings.json`:
```json
{ "teammateMode": "in-process" }
```
Or per-session: `claude --teammate-mode in-process`

Not supported in VS Code integrated terminal, Windows Terminal, or Ghostty (in-process still works there).

## Controlling teammates

**Specify count/model:**
```
Spawn 4 teammates to refactor these modules in parallel. Use Sonnet for each teammate.
```
Teammates don't inherit the lead's `/model` by default — set "Default teammate model" in `/config`, or pick "Default (leader's model)" to follow the lead.

**Require plan approval (for risky/complex work):**
```
Spawn an architect teammate to refactor the authentication module.
Require plan approval before they make any changes.
```
Teammate works in read-only plan mode, submits plan to lead, lead approves/rejects with feedback (loop until approved). Give the lead explicit approval criteria in your prompt (e.g. "only approve plans that include test coverage").

**Talk to teammates directly:** name-based messaging in both display modes (`Shift+Down` in-process, click pane in split mode). Each teammate is a fully independent session.

**Task list:** shared; states are pending / in progress / completed; tasks can depend on others (blocked until dependencies complete). Lead can explicitly assign, or teammates self-claim the next unblocked task. File locking prevents race conditions on claiming.

**Shut down a teammate:**
```
Ask the researcher teammate to shut down
```
Sends a shutdown request; teammate can approve (graceful exit) or reject with explanation. Team directories clean up automatically when the session ends.

**Quality gates via hooks:**
- `TeammateIdle` — fires before a teammate goes idle; exit 2 to send feedback and keep working
- `TaskCreated` — fires on task creation; exit 2 to block + feedback
- `TaskCompleted` — fires on task completion; exit 2 to block + feedback

## How it works (architecture)

| Component | Role |
|---|---|
| Team lead | Main session; spawns teammates, coordinates, synthesizes |
| Teammates | Independent Claude Code instances on assigned tasks |
| Task list | Shared work items teammates claim/complete |
| Mailbox | Inter-agent messaging |

- Team forms when first teammate spawns; main session becomes lead.
- Storage: `~/.claude/teams/{team-name}/config.json` (removed at session end) and `~/.claude/tasks/{team-name}/` (persists locally, never uploaded, survives resume; retention = `cleanupPeriodDays`).
- Team name = `session-` + first 8 chars of session ID. **Don't hand-edit or pre-author the config** — it's overwritten on every state update.
- No project-level team config equivalent — a `.claude/teams/teams.json` in-repo is just an ordinary file, not recognized config.
- `config.json` has a `members` array (name, agent ID, agent type) — teammates can read it to discover each other.

**Reusable roles:** reference any subagent definition (project/user/plugin/CLI-defined) when spawning:
```
Spawn a teammate using the security-reviewer agent type to audit the auth module.
```
Teammate honors that definition's `tools` allowlist and `model`; the definition body is *appended* to the teammate's system prompt (not a replacement). `SendMessage` and task tools are always available regardless of `tools` restrictions. Note: a subagent definition's `skills` and `mcpServers` frontmatter fields do NOT apply to teammates — teammates load skills/MCP servers from project/user settings like a normal session.

**Permissions:** teammates inherit the lead's permission mode at spawn (e.g. `--dangerously-skip-permissions` propagates). Can change individual teammate modes post-spawn, but not at spawn time.

**Context/communication:**
- Teammate loads CLAUDE.md, MCP servers, skills like a normal session, plus the lead's spawn prompt — but NOT the lead's conversation history.
- Messages auto-deliver; lead doesn't poll.
- Teammates auto-notify lead when they finish/go idle.
- To reach multiple teammates, send one message per recipient (no broadcast).
- Lead assigns names at spawn — tell it what names to use if you want predictable references later.

**Token usage:** scales with number of active teammates (each is a full Claude instance). Worth it for research/review/new-feature work; not for routine tasks.

## Use case examples

**Parallel code review** (avoids single-reviewer tunnel vision):
```
Spawn three teammates to review PR #142:
- One focused on security implications
- One checking performance impact
- One validating test coverage
Have them each review and report findings.
```

**Competing-hypothesis debugging** (avoids anchoring bias from sequential investigation):
```
Users report the app exits after one message instead of staying connected.
Spawn 5 agent teammates to investigate different hypotheses. Have them talk to
each other to try to disprove each other's theories, like a scientific
debate. Update the findings doc with whatever consensus emerges.
```

## Best practices

1. **Give teammates enough context in the spawn prompt** — they don't get the lead's history. Be specific: files, focus areas, relevant constraints (e.g. "JWT tokens stored in httpOnly cookies").
2. **Team size**: start with 3–5 teammates. Token cost and coordination overhead scale up; returns diminish. Aim for 5–6 tasks per teammate. 3 focused teammates often beat 5 scattered ones.
3. **Size tasks right**: not so small that coordination overhead dominates, not so large that a teammate runs unchecked for too long. Self-contained deliverable = a function, a test file, a review.
4. **Wait for teammates** — if the lead starts doing the work itself instead of delegating/waiting, say: "Wait for your teammates to complete their tasks before proceeding."
5. **Start with research/review tasks** (no code conflicts) before trying parallel implementation.
6. **Avoid file conflicts** — partition by file ownership; never let two teammates edit the same file.
7. **Monitor and steer** — check in, redirect bad approaches, synthesize as findings arrive. Don't leave a team unattended too long.

## Troubleshooting

- **Teammates not appearing**: in in-process mode they may be running invisibly — `Shift+Down` to cycle. Confirm task was complex enough that Claude chose to spawn. For split panes, verify `tmux` (`which tmux`) or iTerm2 `it2`/Python API setup.
- **Too many permission prompts**: pre-approve common operations in permission settings before spawning — teammate prompts bubble up to the lead.
- **Teammate stops on error**: inspect via `Shift+Down` (in-process) or pane click (split); give it more instructions or spawn a replacement.
- **Lead shuts down early**: tell it to keep going / wait for teammates before proceeding.
- **Orphaned tmux sessions**: `tmux ls` then `tmux kill-session -t <session-name>`.

## Known limitations (experimental feature)

- No session resumption for in-process teammates (`/resume`/`/rewind` don't restore them — lead may try messaging ghosts; tell it to respawn).
- Task status can lag (teammates may fail to mark complete, blocking dependents) — check/update manually or nudge.
- Shutdown can be slow (teammate finishes current tool call/request first).
- One team per session, scoped to that session — no extra named teams, no cross-session sharing.
- No nested teams — only the lead manages the team; teammates can't spawn their own.
- Lead is fixed for the session's lifetime — no promotion/leadership transfer.
- Permissions fixed at spawn time (lead's mode); per-teammate mode changes only possible after spawn.
- Split panes need tmux or iTerm2; not supported in VS Code terminal, Windows Terminal, or Ghostty.
- `CLAUDE.md` works normally for teammates — use it for project-wide guidance to the whole team.

## Related approaches

- **Subagents** (`/en/sub-agents`): lightweight, in-session delegation, no inter-agent coordination needed.
- **Git worktrees** (`/en/worktrees`): manual parallel sessions without automated coordination.
- See `/en/features-overview#compare-similar-features` for a full subagent-vs-team comparison.
