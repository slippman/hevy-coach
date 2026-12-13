# Contributor instructions

## Local user instructions

- Before user-specific coaching, equipment, or plan work, read
  `data/user/AGENTS.md` if it exists and follow its references to private config,
  preferences, equipment notes, and other user context.
- Keep user-specific facts, instructions, source material, and audit reports under
  the ignored `data/` directory. Public instructions and documentation must remain
  generic; do not add personal paths, repository names, gym locations, or health notes.
- The private plan configs own executable rules; synced workout history owns logged
  performance. Keep reference notes, proposed changes, and applied changes distinct.
- Never stage files from `data/`, including with `git add -f`. Check tracked files
  and commit history for personal data before publishing.

## Running gym cards

- Use the existing `uv run hevy-coach` CLI for workout syncs, gym cards, and saved
  routine updates. These are operational tasks; they do not require source changes.
- When asked to sync and generate a card, run `sync` first, then
  `gym-card --workout "<title>" --explain`.
- If a partial title matches multiple stored titles, use `workout list` to inspect
  their dates. Choose the most recently used title when the alternatives are clearly
  spacing or punctuation variants of the same routine, then pass its exact title.
  Ask only when the matches represent genuinely different routines.
- Generating a card does not authorize updating Hevy. An explicit follow-up such as
  "Update Hevy" authorizes applying the card just shown to that saved routine.
- For an authorized update, run `gym-card --workout "<exact title>" --update-hevy`
  in an interactive terminal. Check that the preview matches the approved card, then
  answer the CLI confirmation with `y`. If the targets have changed, show the new
  preview and obtain approval before applying them.
- After updating, run the same gym-card command without `--update-hevy` and verify
  that Hevy reports the saved routine matches. If already updated and verified in
  the current exchange, acknowledge that result without repeating the write.
- If sandbox restrictions block uv's cache or API access, request the required
  command escalation. User authorization for a routine update does not bypass tool
  permissions. Report a rejected action accurately; never claim success without it.
- Keep personal titles and generated cards out of tracked files. Use generic
  placeholders in instructions and examples.

## Validation

Before finishing a change, run:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Pytest enforces a minimum 70% coverage threshold. Add meaningful tests for changed behavior;
do not add tests solely to increase coverage.

## Personal data

Never commit personal Hevy exports, SQLite databases, import archives, reports, backups, or
other workout data. Keep mutable local data under `data/`, which is ignored by Git. Use clearly
synthetic fixtures for tests.

- Keep personal workout titles and routine definitions only in `data/config.toml` or another
  ignored local configuration file.
- Tracked defaults, documentation, and tests must use clearly generic routine names and synthetic
  workout data.
- Do not add tracked aliases or special cases for one person's workout titles. Handle harmless
  spacing and punctuation differences generically.
- Before pushing, inspect both the final files and every commit added by the branch for personal
  data or credentials.
- If personal data entered an unmerged branch's history, rewrite the branch before review.

## Writing style

- Write changelog entries and pull-request descriptions in plain, conversational language.
- Explain what changed and why it matters to the person using the project.
- Avoid dense feature inventories, implementation jargon, and internal class or schema names unless
  they are necessary to understand the change.
- Never mention personal workout or routine names in commits, changelogs, pull-request titles, or
  pull-request descriptions.

## Versions and documentation

- Follow Semantic Versioning for releases.
- Add user-facing changes to the `[Unreleased]` section of `CHANGELOG.md`.
- When releasing, move entries into a dated version section and update `version` in
  `pyproject.toml`.
- After committing a release, create and push an annotated `vMAJOR.MINOR.PATCH` tag that points
  to the release commit.
- Keep `README.md` accurate for setup, commands, and validation workflow.
- Add planned work and ideas to `ROADMAP.md`; move completed user-facing work to the changelog.
