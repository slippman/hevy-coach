# Hevy Coach

Hevy Coach keeps a local workout history from the Hevy Pro API or CSV exports and turns the
latest session into a next-workout plan. The SQLite database—not an API response or periodically
overwritten CSV—is the source of truth.

## Releases

The current package version is `0.3.0`. We use [Semantic Versioning](https://semver.org/):
increment MAJOR for breaking command or data-format changes, MINOR for backward-compatible
features, and PATCH for backward-compatible fixes. Add every user-facing change under
`[Unreleased]` in [CHANGELOG.md](CHANGELOG.md); when releasing, move those entries into a dated
version section and update `version` in `pyproject.toml`.

## Setup

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
cd ~/dev/hevy-coach
uv sync --dev
```

## Sync with the Hevy Pro API

Hevy's [public API](https://api.hevyapp.com/docs/) is available to Pro subscribers. Get your key
from [Hevy's developer settings](https://hevy.com/settings?developer), expose it only to the
current terminal, and sync:

```bash
export HEVY_API_KEY="paste-your-key-here"
uv run hevy-coach sync
```

The key is read from the environment and is never written to the database, logs, or repository.
Avoid putting it directly in a Git-tracked file. On the first sync, Hevy Coach requests changes
beginning one day before the newest local workout; an empty database starts with the last 30 days.
Later runs use a saved cursor and retrieve only workout updates and deletions. Stable Hevy workout
IDs keep repeated syncs idempotent, and an equivalent existing CSV workout is reused when it can
be matched unambiguously.

Override the starting point or deliberately backfill the complete account history:

```bash
uv run hevy-coach sync --since 2026-08-01
uv run hevy-coach sync --all
```

`--all` can take longer because Hevy's workout-event pages contain at most ten items. API weights
are converted from kilograms to pounds and distances from meters to miles before storage so they
remain compatible with existing coaching configuration and CSV history. Exercise-template metadata
is cached locally as well. This lets the importer distinguish weighted, bodyweight, and duration
exercises and preserve Hevy's `superset_id` when the API supplies one; unused API zero values are
stored as missing values rather than invented `0 lb` loads or zero reps.

### Time zones

Workout timestamps are stored canonically in UTC. Hevy API timestamps already include an offset;
CSV timestamps do not, so Hevy Coach interprets CSV wall-clock values using `HEVY_TIMEZONE` before
converting them to UTC. Commands, reports, JSON dates, history, and gym-card freshness convert UTC
back to the computer's current local timezone. No configuration is normally required.

`HEVY_TIMEZONE` is an optional IANA-timezone override for imports or fixed-location output:

```bash
export HEVY_TIMEZONE="America/Denver"
```

When set, the override takes precedence over the system timezone. Database migration 3 converts
pre-existing CSV timestamps using the timezone active during migration, records that timezone in
the database, and regenerates workout and set keys while leaving already-correct API timestamps
unchanged.

## Import a Hevy export

```bash
uv run hevy-coach import ~/Downloads/hevy-export.csv
```

The command hashes the source with SHA-256, stores an import record, copies it immutably to
`data/imports/`, and inserts only previously unseen workouts, exercises, and sets. Re-running
the exact file (even under a different name) cleanly skips it. A newer full-history export is
safe: old rows are retained and only new rows are inserted. Imports use one SQLite transaction,
so a parsing or database failure cannot leave a partial data import.

Persistent data lives here:

- `data/hevy.db` — the long-term SQLite history.
- `data/imports/` — immutable source CSV archives.
- `data/reports/` — the newest and date-stamped Markdown reports.

Those mutable data files are ignored by Git by default.

### Local user data and instructions

Use the ignored `data/` directory for personal configuration and workout data.
The optional `data/user/` directory provides a home for local instructions and
user-specific context:

| Local file | Purpose |
| --- | --- |
| `data/user/AGENTS.md` | Private agent instructions and pointers to personal references |
| `data/user/config.toml` | Optional private configuration or plan registry |
| Other files under `data/` | Equipment notes, plan files, source references, history, and reports |

For CLI commands, an explicit `--config` wins. Otherwise the command checks
`user/config.toml` beside the selected database, then the existing `config.toml`
beside that database, then the packaged generic defaults. A malformed selected
config is reported rather than silently falling back to another plan.

The public `AGENTS.md` tells agents to read the optional private instructions;
this is an explicit lookup instruction, not an assumption that every agent tool
automatically discovers ignored files. Personal references can stay anywhere under
`data/` and be linked from those instructions, without duplicating them.

Keep the tracked project instructions, defaults, tests, and examples generic.
Ignoring a directory does not remove anything previously committed: inspect Git's
tracked files and history before pushing. Personal source documents, local paths,
gym details, and credentials must not be copied into public documentation.

## Reports and coaching

```bash
uv run hevy-coach report --latest
uv run hevy-coach report --latest --json
uv run hevy-coach report --latest --clipboard
```

Reports are generated only from the database, saved to `data/reports/latest.md` and a dated
file, and show warm-up/ramp-up sets, working sets, last-set RPE, and rules-based next-session
recommendations. `--clipboard` sends the Markdown to macOS `pbcopy`; `--json` writes the
structured report to standard output.

## Gym card

The terminal card puts the entire workout in one compact `Exercise / Warm-up / Working Sets`
table. Uniform work is collapsed to forms such as `50×6×3`; uneven targets remain explicit, such
as `25×10/10/6`. Bodyweight and timed work use the same compact layout. This keeps the card short
enough to scan on a phone between sets.

Generate a compact phone-friendly prescription from the latest session of a selected routine:

```bash
uv run hevy-coach gym-card
uv run hevy-coach gym-card --workout "Strength A"
uv run hevy-coach gym-card --workout "Strength B"
uv run hevy-coach gym-card --workout "Bodyweight Circuit"
uv run hevy-coach gym-card --workout "Strength A" --clipboard
uv run hevy-coach gym-card --workout "Strength A" --explain
uv run hevy-coach gym-card --workout "Strength A" --update-hevy
uv run hevy-coach gym-card --json
uv run hevy-coach gym-card --all
```

With no workout option, the command presents configured strength routines in most-recent-first
order in an arrow-key selector; press Enter to choose, or Escape/Ctrl-C to cancel cleanly.
`--workout` accepts an exact stored title or a case-insensitive partial title. Multiple partial
matches show the same selector in a terminal, while non-interactive usage fails with a concise
list of matches. `--all` exposes older or unconfigured workout titles.

Default mode prints the card to standard output and never touches the clipboard. `--clipboard`
copies the card with `pbcopy`, prints no card, and confirms only on standard error. `--json`
emits structured JSON only. `--clipboard` cannot be combined with `--stdout` or `--json`.

When `HEVY_API_KEY` is set, `gym-card` also compares the recommended sets with the matching saved
routine in Hevy. Any differences are listed after the card; JSON output includes the same details
under `hevy_routine`. This comparison is read-only by default.

Pass `--update-hevy` when you want to apply the recommendation to the saved routine. Hevy Coach
prints an update preview with every proposed change, confirms that nothing has been changed yet,
and then asks for approval before sending anything. Answering no leaves Hevy unchanged. An
approved update changes only the planned sets for exercises already present in the routine and
preserves its title, notes, exercise order, rest times, supersets, and unrelated exercises. A
configured exercise that is missing from the saved routine is reported for review and is never
added automatically. A configured warm-up is shown as a warm-up in the preview even when Hevy
returns that routine set as `normal`; that label difference alone is not treated as a change, and
the saved set type is preserved. `--update-hevy` cannot be combined with `--json`.
When an exercise has several configured or explicitly logged warm-up sets, the card lists them all
in the Warm-up column and keeps them in the proposed Hevy update.
If a card has fewer working sets than configured, that exercise is flagged for review and its saved
sets are kept unchanged, even when other exercises in the routine are approved for updating.
Saved set types are matched separately within warm-up and working sets. If the card and saved
routine have different warm-up counts, that exercise is also flagged and kept unchanged for review.

Cards use each configured exercise's latest session across routines, retain the configured exercise order,
and include warm-ups only when Hevy labels them or the routine config explicitly provides a
warm-up count. Extra normal sets remain working sets and never rewrite routine configuration. The
tracked
[`src/hevy_coach/default_config.toml`](src/hevy_coach/default_config.toml) contains generic examples.
Keep your real workout titles and routine details in `data/config.toml`; Hevy Coach loads that
private file automatically when using the default database, and Git ignores the entire `data/`
directory. Spacing and punctuation differences in workout titles match automatically, so routine
aliases are normally unnecessary.
For an exercise with only one logged session, cards repeat the logged working-set target as a
conservative baseline; normal double progression begins after the second session. Exercises not
in a known routine configuration are skipped and reported for review rather than added
automatically.

Each card includes the date of the stored workout it is based on. `--explain` adds a concise
`COACH'S SUMMARY` above the table, grouping similar decisions while calling out important reasons
such as high RPE, reaching a rep ceiling, limited history, or confirmation before a large weight
jump. Structured reasoning categories remain available in JSON. A source workout older than seven
calendar days is marked as old, but it is only presented as a possible data problem
when the database has not had a successful API sync in the last 24 hours. An old routine after a
recent sync simply means you have not performed it lately. Warm-ups are excluded only when Hevy
marks them explicitly or when the routine config specifies a warm-up count—load changes alone
never create a warm-up.

For exports that label ramp-up sets `normal`, configure `warmup_set_counts` for the affected
routine. Load changes alone never cause Hevy Coach to guess that a set was a warm-up.

## Workout and exercise history

```bash
uv run hevy-coach workout list
uv run hevy-coach workout history
uv run hevy-coach workout history --limit 15
uv run hevy-coach workout show 42
uv run hevy-coach workout show 42 --normalize-order
uv run hevy-coach workout show 2026-08-28 --json
uv run hevy-coach exercise list
uv run hevy-coach exercise list --search bench
uv run hevy-coach exercise history "Bench Press (Dumbbell)"
uv run hevy-coach exercise history "Bench Press (Dumbbell)" --limit 5
uv run hevy-coach status
```

`workout list` shows each unique workout title with its session count, most-recent date, and total
logged sets. `workout history` shows individual recent sessions with stable IDs, dates, titles,
durations, exercise counts, and set counts. Pass an ID from that list to `workout show` for every
logged set, including warm-up/working classification, RPE, distance, duration, and any superset
identifier.
Workout details default to the exercise order stored in the Hevy export or API workout, with notes
for exercises whose relative order differs from the current local routine configuration. Use
`--normalize-order` to display the configured order instead; unconfigured exercises follow at the
end, and logged positions are retained. Missing exercises in a partial session do not count as
order changes. JSON includes the displayed order, logged/routine positions, and per-exercise order
flags. This is the logged order, not an independent timeline: Hevy does not provide per-exercise
start times here. Normalizing the display never changes SQLite history or the routine in Hevy.
A configured routine is required for `--normalize-order`. Gym cards remain next-session plans in
configured routine order.
A date or title is also accepted; if it matches more than one session, the command asks you to
choose in an interactive terminal or prints the matching IDs in scripts.

`exercise list` shows the exact stored names and accepts a partial `--search`. `exercise history`
also accepts configured aliases and display names, suggests a close name after a typo, and splits
each session into warm-up and working sets. Only working sets contribute to total reps, volume,
estimated 1RM, and trends. Distance- and duration-only work remains stored without invented volume
metrics.

`status` also shows the newest stored workout, most recent successful CSV import, and most recent
API sync, making it a quick check that your local history is current before generating a gym card.

## Backup and restore

Create a backup:

```bash
uv run hevy-coach backup ~/Documents/hevy-coach-backup.db
```

To restore, close any running Hevy Coach command and replace `data/hevy.db` with the backup
copy. Keep backups outside this repository or in your preferred encrypted backup service.

## Progression configuration

### Plans

You can keep several plans with separate, durable rules and choose a default in the
private `data/config.toml`:

```toml
[plans]
default = "bls"

[plans.files]
self_made = "plans/self-made.toml"
bls = "plans/bls.toml"
```

Paths are relative to this top-level file, so changing your working directory does not change
which rules load. Each referenced file contains a complete plan: its defaults, exercises,
and routines. Plan files cannot point to another registry. Existing single-file configs still
work unchanged and use the original coaching method.

Before replacing an existing private config, copy it intact to `data/plans/self-made.toml`.
Use [`src/hevy_coach/plans/bls.toml`](src/hevy_coach/plans/bls.toml) as the BLS template and
edit its generic routine names and starting weights in your private copy. The template's
starting weights are book examples, not tested personal prescriptions. A
[`sample registry`](src/hevy_coach/plans/example.toml) is also included.
Keep all personal plan files under the ignored `data/` directory.

```bash
uv run hevy-coach plans
uv run hevy-coach gym-card --workout "Strength Push" --explain
uv run hevy-coach gym-card --plan self_made --workout "Strength A" --explain
uv run hevy-coach report --plan bls
```

`--plan` overrides the default for that card or report; it does not edit the registry.
`--config` can point to either a registry or an individual plan file. New BLS routines can
produce a card before their first logged session using configured starting weights.
Switching plans never edits workout history. Source routine warm-up rules from all registered
plans remain available when sharing exercise performance. A conflicting definition for the
same routine is rejected rather than silently applying another plan's warm-up classification.

### BLS rules

The BLS plan uses `[plan] type = "bls"`; the original method uses `self_made` (also the default
for older files). Each BLS exercise has an explicit `role = "primary"` or `"accessory"`.
These roles are independent of rep ranges and compound/isolation categories. For example,
a dumbbell bench press remains primary even with a 6–8 rep range.

The included rules follow the supplied *Bigger Leaner Stronger Reference Guide*, page 12:

- Finish one exercise's working sets before moving on. Rest 180–240 seconds for primary
  exercises and 120–180 seconds for accessories. Cards show both the rest range and effort
  target; an approved Hevy update corrects a rest timer only when it falls outside that range.
- Warm up on the first exercise: 6 reps at about 50% of working weight, then 4 reps at about
  70%, resting 60 seconds after each. Warm-up loads follow the recommended working load,
  round to `warmup_increment_lbs`, and respect `minimum_weight_lbs` (such as an empty bar).
  These percentages prescribe future warm-ups; they never reclassify lighter logged sets.
- Increase weight after **one** top-rep working set at the current load meets its role's
  effort limit. The qualifying set needs its own logged RPE; missing effort or RPE logged
  only on a different set cannot justify an increase. This applies even on the first session.
- The guide distinguishes "good reps left" from reps to failure. The template uses its
  conservative failure-reserve targets: RPE 7–8 for primary exercises (2–3 reps from failure)
  and RPE 8–9 for accessories (1–2 reps from failure). Set `effort_min_rpe` and
  `progression_max_rpe` under `[defaults.roles.primary]` and `[defaults.roles.accessory]`
  to change these limits explicitly.
- Below the ceiling, build reps while keeping the load and effort target. Missing effort or
  excessive effort holds the actual logged prescription for review. There is no forced
  increase to the configured rep minimum after a difficult set.
- `reps_per_10_lbs = 2` estimates the rep loss after a load increase. `load_multiplier = 2`
  on dumbbells accounts for two hands when weights are logged per dumbbell; barbell weights
  include the bar and use 1. Available weights and maximum percentage jumps still apply.
  An increment whose estimated reps fall below the range is held for review.

Your latest manually logged load is the baseline, including increases or decreases within a
session. A ceiling reached at an earlier, lower load does not trigger another increase after
you have already raised the weight. An incomplete workout is not filled with invented sets,
and an incomplete prescription cannot shorten a saved routine. Configured starting weights
are used only when no eligible history exists. To deliberately establish a new baseline
without deleting an old or incorrectly logged session, set `history_since = "2026-01-01"`
on that exercise and provide a `starting_weight`; older records remain stored and browsable.

Coaching is advisory. Sync imports the weights and reps you log; cards and reports recommend
the next session. Nothing writes a recommendation to Hevy without `--update-hevy` and the
existing confirmation. Personal starting loads are not automatically reset to book defaults.

### Original progression rules

[`src/hevy_coach/default_config.toml`](src/hevy_coach/default_config.toml) shows the available
routine and exercise settings. Copy it to the ignored `data/config.toml` for everyday use, or pass
another file explicitly:

```bash
cp src/hevy_coach/default_config.toml data/config.toml
uv run hevy-coach report --config my-progression.toml
uv run hevy-coach gym-card --config my-progression.toml
```

Category defaults live under `[defaults.categories]`: compounds are 6–10, isolations are 8–10,
and core work is 8–12. Equipment profiles can supply their own increments, available weights, and
maximum reasonable percentage jump. An exercise inherits the global default, then its category,
then its equipment profile, then any exercise-specific override (highest precedence):

```toml
[defaults.equipment.dumbbell]
increment_lbs = 5
available_weights_lbs = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50]
max_increase_percent = 25
```

An exercise can replace that list when the gym has smaller dumbbells for a particular movement:

```toml
[exercises."Lateral Raise (Dumbbell)"]
category = "isolation"
equipment = "dumbbell"
min_reps = 8
max_reps = 10
available_weights_lbs = [5, 8, 10, 12, 15, 20, 25, 30]
large_increment = true
```

When a weight list is present, the coach selects the next listed load instead of adding an
arbitrary number. `max_increase_percent` blocks a listed weight that would still be too large; if
there is no reasonable next load, the current ceiling prescription is repeated. Without a weight
list, `increment_lbs` keeps its existing behavior, so cable stacks and machines can use their own
increments without pretending every piece of equipment is the same.

You do not need to edit Python to change these preferences. Gym cards never prescribe more than
an exercise’s configured rep maximum. At the top of range, RPE ≤ 8.5 selects the next reasonable
load and resets reps to the range minimum; RPE 9–9.5 repeats the ceiling. For a large percentage
jump, set `large_increment = true`. The engine then requires two consecutive successful ceiling
sessions at the same load (all target reps at last-set RPE ≤ 8.5) before increasing. A missed
ceiling, a weight change, or higher-RPE session resets that confirmation streak. For example, the
configured Lateral Raise repeats 12 lb × 10/10/10 after its first clean ceiling session, then
prescribes 15 lb × 8/8/8 after a second consecutive clean ceiling session. It never invents a
17 lb dumbbell because 17 is not in the configured list. RPE 10 retains the existing hold or
reduce behavior.

An exercise can keep its usual set count in most routines while using an explicit override in one
routine. This is a deliberate programming choice; Hevy Coach never changes it merely because an
extra set appeared in workout history:

```toml
[workouts."Strength A"]
working_set_counts = { "Crunch (Machine)" = 4 }
```

Progression mode is exercise-specific. `weighted_reps` is the default; `bodyweight_reps` advances
reps without interpreting bodyweight as a zero-pound load. `duration` uses configurable seconds:

```toml
[exercises."Push Up"]
sets = 3
min_reps = 8
max_reps = 15
progression = "bodyweight_reps"

[exercises."Plank"]
sets = 3
progression = "duration"
min_seconds = 45
max_seconds = 60
increment_seconds = 5
```

The sample bodyweight routine coaches Push-Up, Pull-Up, and Plank while leaving cardio outside the
progression engine. It also shows how to configure a three-round superset with a rest window. On the
first logged session, the card repeats the actual baseline; normal progression starts only when
later history exists.

## Partial workouts

Every Hevy workout event remains a separate session, even when you do two parts of the same
routine on one day. A partial session updates progression only for exercises you actually logged;
skipped exercises are neither treated as failures nor reset. Gym cards retain the configured
routine order and use each exercise's most recent logged session, so a partial workout never makes
previously completed exercises disappear from the next card.

An exercise shared by several routines uses its latest matching performance from any routine,
including configured exercise aliases. The selected routine still determines which exercises appear
and how many working sets to target. Warm-ups are classified using the routine where the performance
was logged; another routine's warm-up rules are never applied to those source sets. Reports use the
same shared history for recommendations while keeping the logged workout details unchanged.
When a complete source routine prescribes fewer sets, the destination keeps its configured set
count and uses the lowest calculated rep or duration target for added sets. Incomplete source
sessions are not padded. Unconfigured cards also use the same latest source for their targets,
warm-ups, and freshness date.

## Development

Install the development tools once:

```bash
uv sync --dev
```

Run the normal validation suite:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

`pytest` includes a terminal coverage report and fails below 70% coverage. To run the coverage
command explicitly:

```bash
uv run pytest --cov=hevy_coach --cov-report=term-missing --cov-fail-under=70
```

### Release checklist

- [ ] Sync the Hevy API or import the latest Hevy export locally.
- [ ] Run `uv run pytest` and verify coverage is at least 70%.
- [ ] Run `uv run ruff check .`.
- [ ] Run `uv run ruff format --check .`.
- [ ] Verify `uv run hevy-coach gym-card --workout "Strength A" --no-clipboard`.
- [ ] Verify `uv run hevy-coach gym-card --workout "Strength A" --clipboard` and confirm the clipboard.
- [ ] Move completed user-facing changes from `[Unreleased]` to a dated version in
  [CHANGELOG.md](CHANGELOG.md), then update `pyproject.toml` with the next semantic version.
