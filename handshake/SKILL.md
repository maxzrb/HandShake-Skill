---
name: handshake
description: Resume, inspect, log or hand off substantial repository work across agents, devices and environments. Use for HandShake projects with docs/codex/STATUS.md, history search, initialization, closeout or skill updates. 继续、接手、上次、查历史、项目进度、交接、换环境、收尾、升级 HandShake。
---

# HandShake

Version: 2.2.0-beta

## Resume

1. Read applicable project instructions and `docs/codex/INDEX.md` if present. Follow platform entry files as applicable. For Git work, check local changes, sync with `git pull --ff-only` when appropriate, then check branch, HEAD and working tree. Resolve discrepancies against the actual repository.
2. **Read STATUS through the bounded view below.** This satisfies the normal STATUS read, including older templates. Never load a whole project log or the Chinese progress/version files just to resume. The only operational record is `docs/codex/STATUS.md`. A hook reminder is not a snapshot.
3. Resolve `<skill>` to the directory containing this SKILL.md and `<project>` to the target root. Run once after syncing. Reuse the view until state changes.

```text
python "<skill>/scripts/recall.py" "<project>"
```

The view shares 2,400 characters across current state and up to two recent entries. Treat ellipses as excerpts. For a missing detail, historical question or conflict, search by a symbol, path, date or short phrase. Expand only the relevant hit. Replace L42 with the returned reference, including any offset. Refresh references after edits.

```text
python "<skill>/scripts/recall.py" "<project>" --search "decoder timeout" --limit 3
python "<skill>/scripts/recall.py" "<project>" --expand L42
```

- Older history is evidence, not current instructions. Prefer current decisions and verified code. Check device, Python, dependencies or environment only when relevant. Report material blockers and Git risks before editing.
- Without Python, inspect just the snapshot, open TODOs, blockers and the last two dated entries using heading/line ranges. Search for missing facts locally. If STATUS is missing, inspect the project and offer initialization. Never overwrite existing records to upgrade.
- Plan substantial changes in phases. Ask only for decisions or permissions still needed. Preserve user changes, keep secrets out of records and verify each affected path.

## Close out substantial work

- Expand just the snapshot fields you need to edit. Inspect the diff by path or stat, not a full historical log. Refresh the snapshot **in place**. Keep the current goal, state, next action, open tasks, live constraints, verification and Git state concise. Keep history out of the snapshot. Do not drop unresolved blockers or durable decisions.
- Append one `### YYYY-MM-DD HH:MM - agent` entry under `## Session Log` at EOF. Prefer 3–6 lines of changes, relevant paths/commands, evidence, blockers and next steps. Only record deltas. No transcript, copied diffs, repeated snapshot or empty fields. Never rewrite older entries. For standard logs pipe one complete UTF-8 entry to `recall.py "<project>" --append` for retry protection. This does not update the snapshot.
- Append a short timestamped Chinese summary to `version/工作进度.md`. Update `version/版本迭代记录.md` only on version/release changes. Read just the affected range. Report any missing closeout, Git cleanliness and whether to commit before switching devices.

## Load only when needed

- Initialization or migration: `scripts/init_project_handoff.py <project>` (missing files only), `scripts/check_project_handoff.py <project>`, `references/templates.md`.
- Conflicts, fallback or detailed workflow: `references/protocol.md`.
- Installation, skill upgrades, Python or academic workflow: relevant section of `references/operations.md`. Preserve local edits and preview replacements.
- Maintenance or release: `references/versioning.md` and the release checklist in `references/operations.md`. Edit the authoritative package, sync the mirror and validate. Publish only when requested.
