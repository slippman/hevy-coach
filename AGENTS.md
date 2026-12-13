# Contributor instructions

## Local user context and privacy

- Before user-specific coaching, equipment, or plan work, read `data/user/AGENTS.md`
  if present and follow its references.
- Private plan configs own executable rules; synced history owns logged performance.
  Keep reference notes, proposed changes, and applied changes distinct.
- Keep personal facts, instructions, source material, audits, and workout data
  (exports, databases, imports, reports, backups, and generated cards) under ignored
  `data/`. Keep personal titles and routine definitions in ignored local configs.
  Never stage `data/`, even with `git add -f`.
- Tracked files must stay generic: no personal paths, repository names, gym locations,
  health notes, or personal workout titles. Use synthetic test data and generic examples.
- Handle spacing and punctuation differences generically; do not add personal
  workout aliases or special cases.
- Before publishing, inspect final files and every commit added by the branch for
  personal data or credentials. If found in an unmerged branch's history, rewrite
  that history before review.

## Running gym cards

- Use `uv run hevy-coach` for syncs, gym cards, and saved routine updates;
  these tasks do not require source changes.
- For a sync and card request, run `sync`, then
  `gym-card --workout "<title>" --explain`.
- For ambiguous partial titles, inspect dates with `workout list`. If matches differ
  only in spacing or punctuation, use the most recently used exact title.
  Ask when they represent different routines.
- Generating a card does not authorize a Hevy update. An explicit follow-up such as
  "Update Hevy" authorizes applying the card just shown to that saved routine.
- Run authorized updates interactively with
  `gym-card --workout "<exact title>" --update-hevy`. Confirm `y` only if the preview
  matches the approved card; otherwise show the changed targets and obtain approval.
- After updating, rerun without `--update-hevy` and verify the saved routine matches.
  Do not repeat an update already verified in the current exchange.
- If sandbox restrictions block cache or API access, request command escalation.
  Routine-update approval does not bypass tool permissions. Report rejected actions
  accurately; claim success only after verification.

## Validation

Before finishing a change, run:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Pytest requires 70% coverage. Add meaningful tests for changed behavior, not solely
for coverage.

## Writing style

- Use plain, conversational language in changelogs and PR descriptions. Explain
  what changed and why it matters; omit dense inventories and unnecessary jargon
  or internal names.
- Keep personal workout and routine names out of commits, changelogs, and PR titles
  and descriptions.

## Versions and documentation

- Follow Semantic Versioning. Add user-facing changes to `CHANGELOG.md` under
  `[Unreleased]`.
- For releases, move entries into a dated version section and update `version` in
  `pyproject.toml`. After committing, create and push an annotated
  `vMAJOR.MINOR.PATCH` tag pointing to the release commit.
- Keep `README.md` accurate for setup, commands, and validation.
- Put planned work in `ROADMAP.md`; move completed user-facing work to the changelog.
