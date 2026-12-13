from __future__ import annotations

import tomllib
from dataclasses import replace
from datetime import date
from importlib.resources import files
from pathlib import Path

from .models import ExercisePolicy, RoutinePolicy, SupersetPolicy

VALID_CATEGORIES = {"compound", "isolation", "core"}
VALID_PROGRESSIONS = {"weighted_reps", "bodyweight_reps", "duration"}


def plan_paths(path: str | Path | None = None) -> tuple[str | None, dict[str, Path]]:
    source = Path(path) if path else default_config_path()
    with source.open("rb") as handle:
        data = tomllib.load(handle)
    registry = data.get("plans")
    if registry is None:
        return None, {}
    entries = registry.get("files", {})
    default = registry.get("default")
    if not entries or default not in entries:
        raise ValueError("plans.default must name an entry in plans.files")
    return default, {
        name: (source.parent / filename).resolve() for name, filename in entries.items()
    }


def resolve_plan_path(path: str | Path | None = None, plan: str | None = None) -> Path:
    default, paths = plan_paths(path)
    if not paths:
        if plan is not None:
            raise ValueError("--plan requires a config with plans.default and plans.files")
        return Path(path) if path else default_config_path()
    selected = plan if plan is not None else default
    if selected not in paths:
        raise ValueError(f"Unknown plan {selected!r}; choose from {', '.join(paths)}")
    target = paths[selected]
    if not target.is_file():
        raise ValueError(f"Plan {selected!r} config does not exist: {target}")
    with target.open("rb") as handle:
        if "plans" in tomllib.load(handle):
            raise ValueError(
                "Plan files must contain rules and routines, not another plan registry"
            )
    return target


def load_history_routines(path: str | Path | None = None) -> list[RoutinePolicy]:
    """Retain source warm-up rules when sharing performance across plans."""
    _, paths = plan_paths(path)
    if not paths:
        return load_routine_policies(path)
    routines = []
    for name in paths:
        for routine in load_routine_policies(path, name):
            existing = resolve_routine(routine.title, routines)
            if existing is not None and existing != routine:
                raise ValueError(f"Conflicting history rules for routine {routine.title!r}")
            if existing is None:
                routines.append(routine)
    return routines


def load_history_policies(path: str | Path | None = None) -> list[ExercisePolicy]:
    """Keep historical aliases available after selecting another default plan."""
    default, paths = plan_paths(path)
    if not paths:
        return load_config(path)[1]
    policies: list[ExercisePolicy] = []
    for plan in [default, *(name for name in paths if name != default)]:
        for policy in load_config(path, plan)[1]:
            names = {name.casefold() for name in (policy.name, *policy.aliases)}
            existing = next(
                (
                    item
                    for item in policies
                    if names & {name.casefold() for name in (item.name, *item.aliases)}
                ),
                None,
            )
            if existing is None:
                policies.append(policy)
            else:
                aliases = tuple(dict.fromkeys((*existing.aliases, policy.name, *policy.aliases)))
                policies[policies.index(existing)] = replace(
                    existing, aliases=tuple(name for name in aliases if name != existing.name)
                )
    return policies


def _positive_int(value: object, label: str) -> int:
    number = int(value)
    if number <= 0:
        raise ValueError(f"{label} must be positive")
    return number


def _rep_range(values: dict, label: str) -> tuple[int, int]:
    minimum = _positive_int(values["min_reps"], f"{label}.min_reps")
    maximum = _positive_int(values["max_reps"], f"{label}.max_reps")
    if minimum > maximum:
        raise ValueError(f"{label} has min_reps greater than max_reps")
    return minimum, maximum


def default_config_path() -> Path:
    return Path(str(files("hevy_coach").joinpath("default_config.toml")))


def load_config(
    path: str | Path | None = None, plan: str | None = None
) -> tuple[list[str], list[ExercisePolicy]]:
    """Use selected rules while retaining aliases from registered plans."""
    routines, policies = _load_plan_config(path, plan)
    _, paths = plan_paths(path)
    for name in paths:
        for historical in _load_plan_config(path, name)[1]:
            historical_names = {n.casefold() for n in (historical.name, *historical.aliases)}
            for index, policy in enumerate(policies):
                if historical_names & {n.casefold() for n in (policy.name, *policy.aliases)}:
                    aliases = list(policy.aliases)
                    known = {n.casefold() for n in (policy.name, *aliases)}
                    for alias in (historical.name, *historical.aliases):
                        if alias.casefold() not in known:
                            aliases.append(alias)
                            known.add(alias.casefold())
                    policies[index] = replace(policy, aliases=tuple(aliases))
    return routines, policies


def _load_plan_config(
    path: str | Path | None = None, plan: str | None = None
) -> tuple[list[str], list[ExercisePolicy]]:
    source = resolve_plan_path(path, plan)
    with source.open("rb") as handle:
        data = tomllib.load(handle)

    routines = [str(item) for item in data.get("routines", {}).get("names", [])]
    defaults = data.get("defaults", {})
    global_default = defaults.get("global", {})
    categories = defaults.get("categories", {})
    equipment_defaults = defaults.get("equipment", {})
    plan_type = data.get("plan", {}).get("type", "self_made")
    if plan_type not in {"self_made", "bls"}:
        raise ValueError(f"Unknown plan type {plan_type!r}")
    policies = []
    for name, values in data.get("exercises", {}).items():
        category = str(values.get("category", "global"))
        if category != "global" and category not in VALID_CATEGORIES:
            raise ValueError(f"exercise {name!r} has unknown category {category!r}")
        equipment = str(values["equipment"]) if "equipment" in values else None
        role = values.get("role")
        if role is not None and role not in {"primary", "accessory"}:
            raise ValueError(f"exercise {name!r} has unknown role {role!r}")
        if plan_type == "bls" and role is None:
            raise ValueError(f"BLS exercise {name!r} requires an explicit primary/accessory role")
        if equipment and equipment not in equipment_defaults:
            raise ValueError(f"exercise {name!r} has unknown equipment {equipment!r}")
        inherited = {
            **global_default,
            **categories.get(category, {}),
            **defaults.get("roles", {}).get(role, {}),
            **equipment_defaults.get(equipment, {}),
            **values,
        }
        progression = str(values.get("progression", "weighted_reps"))
        if progression not in VALID_PROGRESSIONS:
            raise ValueError(f"exercise {name!r} has unknown progression {progression!r}")
        rep_min, rep_max = _rep_range(inherited, f"exercise {name!r}")
        increment = float(inherited["increment_lbs"])
        if increment <= 0:
            raise ValueError(f"exercise {name!r}.increment_lbs must be positive")
        sets = int(inherited["sets"])
        if sets <= 0:
            raise ValueError(f"exercise {name!r}.sets must be positive")
        available_weights = tuple(
            sorted({float(weight) for weight in inherited.get("available_weights_lbs", [])})
        )
        if any(weight <= 0 for weight in available_weights):
            raise ValueError(f"exercise {name!r}.available_weights_lbs must be positive")
        max_increase_percent = (
            float(inherited["max_increase_percent"])
            if "max_increase_percent" in inherited
            else None
        )
        if max_increase_percent is not None and max_increase_percent <= 0:
            raise ValueError(f"exercise {name!r}.max_increase_percent must be positive")
        policies.append(
            ExercisePolicy(
                name=name,
                aliases=tuple(str(alias) for alias in values.get("aliases", [])),
                sets=sets,
                rep_min=rep_min,
                rep_max=rep_max,
                increment=increment,
                category=category,
                large_increment=bool(inherited.get("large_increment", False)),
                starting_weight=(
                    float(values["starting_weight"]) if "starting_weight" in values else None
                ),
                increase_requires_confirmation=bool(
                    values.get("increase_requires_confirmation", False)
                ),
                display_name=str(values["display_name"]) if "display_name" in values else None,
                progression=progression,
                duration_min_seconds=(
                    _positive_int(values["min_seconds"], f"exercise {name!r}.min_seconds")
                    if "min_seconds" in values
                    else None
                ),
                duration_max_seconds=(
                    _positive_int(values["max_seconds"], f"exercise {name!r}.max_seconds")
                    if "max_seconds" in values
                    else None
                ),
                duration_increment_seconds=(
                    _positive_int(
                        values["increment_seconds"], f"exercise {name!r}.increment_seconds"
                    )
                    if "increment_seconds" in values
                    else None
                ),
                equipment=equipment,
                available_weights=available_weights,
                max_increase_percent=max_increase_percent,
                plan_type=plan_type,
                role=role,
                progression_max_rpe=float(inherited.get("progression_max_rpe", 8.5)),
                effort_min_rpe=(
                    float(inherited["effort_min_rpe"]) if "effort_min_rpe" in inherited else None
                ),
                rest_seconds=(
                    tuple(int(v) for v in inherited["rest_seconds"])
                    if "rest_seconds" in inherited
                    else None
                ),
                load_multiplier=float(inherited.get("load_multiplier", 1)),
                reps_per_10_lbs=float(inherited.get("reps_per_10_lbs", 2)),
                minimum_weight=float(inherited.get("minimum_weight_lbs", 0)),
                warmup_increment=float(inherited.get("warmup_increment_lbs", 5)),
                history_since=date.fromisoformat(str(values["history_since"]))
                if "history_since" in values
                else None,
            )
        )
        policy = policies[-1]
        if not 0 < policy.progression_max_rpe <= 10:
            raise ValueError(f"exercise {name!r} progression_max_rpe must be in (0, 10]")
        if (
            policy.effort_min_rpe is not None
            and not 0 < policy.effort_min_rpe <= policy.progression_max_rpe
        ):
            raise ValueError(f"exercise {name!r} has an invalid effort RPE range")
        if policy.rest_seconds is not None and (
            len(policy.rest_seconds) != 2
            or not 0 < policy.rest_seconds[0] <= policy.rest_seconds[1]
        ):
            raise ValueError(f"exercise {name!r} requires a positive ordered rest_seconds pair")
        if (
            policy.load_multiplier <= 0
            or policy.reps_per_10_lbs <= 0
            or policy.warmup_increment <= 0
            or policy.minimum_weight < 0
        ):
            raise ValueError(f"exercise {name!r} has invalid load or warm-up settings")
        if plan_type == "bls" and progression != "weighted_reps":
            raise ValueError("BLS currently requires weighted_reps progression")
        if progression == "duration":
            durations = (
                policy.duration_min_seconds,
                policy.duration_max_seconds,
                policy.duration_increment_seconds,
            )
            if None in durations:
                raise ValueError(
                    f"exercise {name!r} duration progression requires min_seconds, "
                    "max_seconds, and increment_seconds"
                )
            if policy.duration_min_seconds > policy.duration_max_seconds:  # type: ignore[operator]
                raise ValueError(f"exercise {name!r} has min_seconds greater than max_seconds")
    return routines, policies


def load_routine_policies(
    path: str | Path | None = None, plan: str | None = None
) -> list[RoutinePolicy]:
    source = resolve_plan_path(path, plan)
    with source.open("rb") as handle:
        data = tomllib.load(handle)
    protocol = data.get("plan", {}).get("warmup_sets", [])
    for item in protocol:
        if not 0 < float(item["fraction"]) <= 1 or int(item["reps"]) <= 0:
            raise ValueError("Warm-ups require fraction in (0, 1] and positive reps")
    return [
        RoutinePolicy(
            title=title,
            display_title=str(values.get("display_name", title)),
            exercises=tuple(str(name) for name in values.get("exercise_order", [])),
            warmup_exercises=tuple(str(name) for name in values.get("warmup_exercises", [])),
            aliases=tuple(str(alias) for alias in values.get("aliases", [])),
            warmup_set_counts=tuple(
                (str(name), int(count))
                for name, count in values.get("warmup_set_counts", {}).items()
            ),
            working_set_counts=tuple(
                (
                    str(name),
                    _positive_int(count, f"workout {title!r}.working_set_counts.{name}"),
                )
                for name, count in values.get("working_set_counts", {}).items()
            ),
            supersets=tuple(
                SupersetPolicy(
                    exercises=tuple(str(name) for name in superset.get("exercises", [])),
                    rest_min_seconds=int(superset.get("rest_seconds", [0, 0])[0]),
                    rest_max_seconds=int(superset.get("rest_seconds", [0, 0])[1]),
                )
                for superset in values.get("supersets", [])
            ),
            warmup_protocol=tuple(
                (float(item["fraction"]), int(item["reps"])) for item in protocol
            ),
            warmup_rest_seconds=_positive_int(
                data.get("plan", {}).get("warmup_rest_seconds", 60), "warmup_rest_seconds"
            ),
        )
        for title, values in data.get("workouts", {}).items()
    ]


def resolve_routine(title: str, routines: list[RoutinePolicy]) -> RoutinePolicy | None:
    normalized = "".join(character.casefold() for character in title if character.isalnum())
    return next(
        (
            routine
            for routine in routines
            if normalized
            in {
                "".join(character.casefold() for character in candidate if character.isalnum())
                for candidate in (routine.title, *routine.aliases)
            }
        ),
        None,
    )
