# x32-live

Live sound on a Behringer X32 from a Windows laptop. The user runs the show and makes the sound calls. They aren't a sound engineer, so keep replies short and plain.

- **Never change the desk during a show without the user's explicit yes for that one change** (D-001). Read-only commands are fine.
- Private GitHub remote `origin` (D-004). Push only when the user asks.

## Continuity docs
Start at `PLAN.md` § Current checkpoint, then `DECISIONS.md` / `GOTCHAS.md` as the task needs. Venue connection steps and the X32-Edit download are in `NOTES.md`; practice desk, tests and screenshots (`tools/webmix_shot.py`) in `docs/testing.md`. Each fact has one home; link, don't copy. No `HANDOFF.md`: session handoffs are `/handoff` notes in `~/.claude/handoffs/`. After substantive work, run `/sync-docs`.

## Subagents (usage limits)
Every call re-reads the whole context, so raw tool output here is the main cost. This session plans, decides, talks to the user and integrates; subagents do the heavy reading. Agents in `.claude/agents/`; none of them talks to the real desk.
- **`x32-investigator`** (Opus, read-only): long reads such as `fakedesk.log`, long `watch`/`meters` output, X32 OSC docs, a failing test's cause. One question per run, name the file to start from.
- **`x32-implementer`** (Sonnet, `maxTurns: 60`): settled edits with a unit-test check. Name the files, the exact change and the tests to run; settle every user-visible choice first. Stuck or turned into debugging → investigator, or re-run on `model: "opus"` with `[re-run]` at the start of the description.
- **`x32-ui-checker`** (Haiku, `effort: high`): webmix in the browser pane at iPhone/iPad/laptop sizes, 1–2 views per run, against a bridge you started on `fakedesk.py`; say so in the brief. One run at a time (shared pane). Vague report → one `[re-run]` on `model: "sonnet"`.
- **"Where is X"** → user-level `explorer` (Haiku, read-only; claude-config D-029); `model: "sonnet"` when the answer must explain how the code works.
- Keep each delegation to ~20–40 tool calls; split bigger work into runs one after another. `SendMessage` for a short follow-up to the same agent.
- **Inline**: anything touching the real desk or the user's sound calls (D-001), small edits, commands with small output, continuity docs. Long command output goes to a file, then grep/tail it.
- Each report ends with **Worth recording**; put those items in `GOTCHAS.md` / `NOTES.md` / `DECISIONS.md` before the session ends. Subagents don't edit docs.
