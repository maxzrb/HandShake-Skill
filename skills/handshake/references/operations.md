# HandShake operations

## Initialize a Project

When the user asks to initialize HandShake records in a target project, run the bundled script from this skill:

```text
python scripts/init_project_handoff.py <target-project>
```

Use options as needed:

- `--dry-run`: preview changes.
- `--force`: overwrite existing target files only when the user explicitly asks.

Default behavior creates only missing required files and skips existing files.

The initializer creates `CLAUDE.md` by default. The template imports `AGENTS.md` with `@AGENTS.md` and adds Claude Code-specific reminders without duplicating the whole rule set.

For old projects with previous HandShake files, migrate the useful content from `HANDOFF.md`, `TODO.md`, `DECISIONS.md`, `ENVIRONMENT.md`, `PROGRESS.zh-CN.md`, `PYTHON.md`, and `PAPER.md` into the appropriate sections of `docs/codex/STATUS.md`. Do not keep the old split-file structure as the default workflow.

## Global Use

This skill is self-contained and can be installed into a global Codex skills directory. Keep the full `handshake/` folder together, including:

- `SKILL.md`
- `agents/openai.yaml`
- `scripts/init_project_handoff.py`
- `scripts/check_project_handoff.py`
- `scripts/recall.py`
- `scripts/install_claude_skill.py`
- `scripts/update_installed_skill.py`
- `assets/project-template/`
- `references/`

For Claude Code and Cursor plugin use, keep the repository root plugin manifests with the repository-level `skills/handshake/` directory and `hooks/` directory.

After global installation, use this skill in any project that needs cross-session continuity, then run the initialization script against the target project when repository-local records are missing.

## Update Installed Skill

Canonical repository:

```text
https://github.com/maxzrb/HandShake-Skill
```

Codex can update directly from GitHub with the root-level package path:

```text
python <CODEX_HOME>\skills\.system\skill-installer\scripts\install-skill-from-github.py --repo maxzrb/HandShake-Skill --path handshake
```

When working from any computer, an agent can update installed copies from the remote repository:

```text
python skills\handshake\scripts\update_installed_skill.py --latest --all --force
```

`--latest` uses the canonical repository `https://github.com/maxzrb/HandShake-Skill.git`.

If the repository has already been cloned on that computer, update the clone, then copy the package into installed skill directories:

```text
git pull --ff-only
python skills\handshake\scripts\update_installed_skill.py --all --force
```

If the user downloaded a GitHub zip archive instead of cloning the repository, install from that archive:

```text
python skills\handshake\scripts\update_installed_skill.py --zip C:\Downloads\HandShake-Skill-main.zip --all --force
```

If the archive has already been extracted, install from the extracted repository folder or from a package folder:

```text
python skills\handshake\scripts\update_installed_skill.py --source C:\Downloads\HandShake-Skill-main --all --force
python skills\handshake\scripts\update_installed_skill.py --source C:\Downloads\HandShake-Skill-main\handshake --all --force
```

Use narrower targets when needed:

```text
python skills\handshake\scripts\update_installed_skill.py --codex --force
python skills\handshake\scripts\update_installed_skill.py --claude --force
python skills\handshake\scripts\update_installed_skill.py --target <CODEX_HOME>\skills\handshake --force
```

Always preview destructive updates when uncertain:

```text
python skills\handshake\scripts\update_installed_skill.py --all --dry-run
```

The update script validates that the source contains a HandShake skill package before copying. With `--repo`, it clones or pulls into `~/.codex/skill-sources/HandShake-Skill` by default, then updates installed copies from that cache.

## Repository Install Paths

This repository intentionally exposes the same skill package in two locations:

1. `handshake/`: root-level mirror for Codex GitHub installers or agents that check the repository root and `<repo>/handshake/` first.
2. `skills/handshake/`: authoritative development package and plugin skill path for Claude Code, Cursor, and similar runtimes.

Keep these two directories synchronized for every release. If an installer reports that the skill is not in the repository root or `handshake/`, treat that as a packaging regression and restore the root-level `handshake/` mirror before release.

The repository root may also contain a compatibility `SKILL.md` for platforms that inspect the root first. Do not install that wrapper as the package source; use `handshake/` or `skills/handshake/`.

## Multi-Platform Use

HandShake uses the Agent Skills `SKILL.md` layout and exposes platform entry files:

- Codex: install the root-level `handshake/` package from GitHub.
- Claude Code: use standalone `~/.claude/skills/handshake/` or load the repository with `.claude-plugin/plugin.json`.
- Cursor: load the repository with `.cursor-plugin/plugin.json` when plugin support is available.
- Gemini CLI: read `GEMINI.md`, which routes to `skills/handshake/SKILL.md`.
- OpenCode: read `.opencode/INSTALL.md` and route to `skills/handshake/SKILL.md`.

Claude Code can use HandShake in three ways:

1. Standalone personal skill: copy the full `skills/handshake/` directory to `~/.claude/skills/handshake/`, then invoke it with `/handshake`.
2. Standalone project skill: copy the full `skills/handshake/` directory to `<project>/.claude/skills/handshake/`, then invoke it with `/handshake` inside that project.
3. Plugin during development: from this repository root, start Claude Code with `claude --plugin-dir .`, then invoke it with `/handshake-skill:handshake`.

The plugin manifests point to:

```text
skills: ./skills/
hooks: ./hooks/hooks.json or ./hooks/hooks-cursor.json
```

The session-start hook calls `hooks/session_start.py` and injects only lightweight routing context. Agents should still read the current `SKILL.md`, `AGENTS.md`, and the bounded project STATUS view when the workflow requires them.

The helper installer can create a standalone Claude Code skill:

```text
python scripts/install_claude_skill.py --dry-run
python scripts/install_claude_skill.py --force
python scripts/install_claude_skill.py --project <target-project> --force
```

When Claude Code needs to run the bundled project initializer from an installed skill, use the skill directory path rather than assuming the current working directory is the skill directory:

```text
python "${CLAUDE_SKILL_DIR}/scripts/init_project_handoff.py" <target-project>
```

After initializing a target project, Claude Code users can run `/memory` in that project to confirm whether project memory includes `CLAUDE.md`. The generated `CLAUDE.md` imports `AGENTS.md`, so both Codex-style and Claude-style entrypoints point to the same repository-local status record.

## Domain Handling

For Python projects, record Python version, dependency manager, setup commands, test commands, lint/type-check commands, entry points, and data requirements in the relevant sections of `STATUS.md`.

For academic writing projects, record paper title, target format, chapter status, citation rules, source verification, figures/tables, data dependencies, writing preferences, and unsupported claims in `STATUS.md`.

When the task is paper writing, teaching design, coursework, literature review, curriculum-standard analysis, or other formal Chinese academic writing, prefer Simplified Chinese in user-facing communication. Keep writing natural, readable, and suitable for a graduate student or teacher-training student. Avoid stiff AI-style prose, repetitive phrasing, excessive frameworks, overuse of bullet points, hollow academic wording, and fabricated citations. References, policy files, curriculum standards, journal information, data, DOI, URL, author names, titles, years, volumes, issues, and pages must be verifiable. Mark unverifiable details as `待人工复核` or state uncertainty clearly. Verify online-checkable and time-sensitive information when available before making factual claims.

For mixed projects, keep code state and writing state as separate sections inside `STATUS.md` when one depends on the other.

## Version Discipline

Management workflow skills must be released by explicit version number and follow version control principles.

Use semantic versioning unless a project selects a stricter scheme:

- Increment `MAJOR` for breaking workflow changes.
- Increment `MINOR` for backward-compatible workflow additions.
- Increment `PATCH` for clarifications, typo fixes, and non-behavioral edits.

Every release must record the version, release date, changes, compatibility notes, and any migration notes. Released versions must not be silently rewritten; publish a new version for corrections.

## Release Push Checklist

When releasing this skill repository, do not stop after `git push`. Complete the branch push and tag push as one release flow:

1. Update the version in `SKILL.md`, `.claude-plugin/plugin.json` when present, `README.md`, `skills/README.md`, and `references/versioning.md` (both `skills/handshake/references/versioning.md` and the root `handshake/references/versioning.md` mirror).
2. Update both install path copies: `skills/handshake/` and the root-level `handshake/` mirror.
3. Move the previous current release entry in `references/versioning.md` under Previous Releases.
4. Run validation:
   - `python <CODEX_HOME>\skills\.system\skill-creator\scripts\quick_validate.py skills\handshake`
   - `python <CODEX_HOME>\skills\.system\skill-creator\scripts\quick_validate.py handshake`
   - `python -m json.tool .claude-plugin\plugin.json`
   - `python skills\handshake\scripts\init_project_handoff.py tmp\handshake-init-test-<version> --dry-run`
   - `python skills\handshake\scripts\install_claude_skill.py --dry-run`
   - `python skills\handshake\scripts\update_installed_skill.py --latest --all --dry-run`
   - `python -m py_compile skills\handshake\scripts\init_project_handoff.py skills\handshake\scripts\check_project_handoff.py skills\handshake\scripts\install_claude_skill.py skills\handshake\scripts\update_installed_skill.py`
   - `git diff --check`
5. Commit the release changes with a versioned message.
6. Push the branch, usually with `git push`.
7. Create an annotated release tag on the release commit: `git tag -a v<version> -m "Release HandShake <version>"`.
8. Push the tag: `git push origin v<version>`.
9. Verify the remote branch and tag:
   - `git status --short --branch`
   - `git log -1 --oneline --decorate`
   - `git ls-remote --tags origin v<version>`

If a release commit was pushed without a tag, immediately add the missing annotated tag to that exact release commit and push the tag before making the next release commit.

See `references/versioning.md` before changing this skill's workflow.
