from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from click.testing import CliRunner

from hevy_coach.cli import main
from hevy_coach.coach import coaching_history, exercise_decision, recommend_exercise
from hevy_coach.config import (
    default_config_path,
    load_config,
    load_history_policies,
    load_history_routines,
    load_routine_policies,
    resolve_plan_path,
)
from hevy_coach.gym_card import build_card, card_json, render_card
from hevy_coach.models import Action, ExercisePolicy, RoutinePolicy, SetRecord
from hevy_coach.persistent_report import report_payload
from hevy_coach.workout_order import review_order

BLS = default_config_path().parent / "plans" / "bls.toml"


@pytest.fixture
def registry(tmp_path):
    source = tmp_path / "config.toml"
    source.write_text(
        '[plans]\ndefault = "modern"\n[plans.files]\n'
        f'original = "{default_config_path()}"\nmodern = "{BLS}"\n'
    )
    return source


def policy(role="primary", **kwargs):
    return ExercisePolicy(
        "Synthetic Lift",
        (),
        3,
        4,
        6,
        10,
        plan_type="bls",
        role=role,
        progression_max_rpe=8 if role == "primary" else 9,
        **kwargs,
    )


def records(values, name="Synthetic Lift", routine="Synthetic Routine"):
    return [
        SetRecord(routine, datetime(2026, 1, 1, tzinfo=UTC), name, i, "normal", weight, reps, rpe)
        for i, (weight, reps, rpe) in enumerate(values)
    ]


def test_registry_default_override_and_legacy_compatibility(registry):
    assert resolve_plan_path(registry) == BLS
    assert load_config(registry)[1][0].plan_type == "bls"
    assert load_config(registry, "original") == load_config()
    assert load_routine_policies(registry, "original") == load_routine_policies()
    assert len(load_history_routines(registry)) == 6
    assert CliRunner().invoke(main, ["plans", "--config", str(registry)]).exit_code == 0


def test_old_plan_aliases_and_order_remain_available_with_new_default(registry):
    policies = load_history_policies(registry)
    routine = next(r for r in load_history_routines(registry) if r.title == "Strength B")
    order = review_order(
        ["Lat Pulldown (Cable)", "Incline Bench Press (Dumbbell)"], routine, policies
    )
    assert order.expected_positions == (2, 1)
    assert order.out_of_order == (True, True)
    assert len([p for p in policies if "DB Bench" in p.aliases]) == 1


def test_conflicting_historical_routines_are_rejected(tmp_path):
    for name, count in [("first", 1), ("second", 2)]:
        (tmp_path / f"{name}.toml").write_text(
            f'[workouts."Synthetic Routine"]\nexercise_order=["Synthetic Lift"]\nwarmup_set_counts={{"Synthetic Lift"={count}}}\n'
        )
    path = tmp_path / "config.toml"
    path.write_text(
        '[plans]\ndefault="first"\n[plans.files]\nfirst="first.toml"\nsecond="second.toml"\n'
    )
    with pytest.raises(ValueError, match="Conflicting history rules"):
        load_history_routines(path)


def test_relative_paths_resolve_from_registry_not_working_directory(tmp_path, monkeypatch):
    (tmp_path / "plan.toml").write_text(BLS.read_text())
    root = tmp_path / "root.toml"
    root.write_text('[plans]\ndefault="a"\n[plans.files]\na="plan.toml"\n')
    monkeypatch.chdir(tmp_path.parent)
    assert resolve_plan_path(root) == tmp_path / "plan.toml"


@pytest.mark.parametrize(
    "text,match",
    [
        ('[plans]\ndefault="missing"\n[plans.files]\na="a.toml"', "plans.default"),
        ('[plans]\ndefault="a"\n[plans.files]\na="missing.toml"', "does not exist"),
        ('[plans]\ndefault="a"\n[plans.files]\na="root.toml"', "another plan registry"),
    ],
)
def test_invalid_registries_fail_clearly(tmp_path, text, match):
    root = tmp_path / "root.toml"
    root.write_text(text)
    with pytest.raises(ValueError, match=match):
        load_config(root)


def test_unknown_plan_is_a_cli_error(registry, tmp_path):
    result = CliRunner().invoke(
        main,
        [
            "gym-card",
            "--plan",
            "missing",
            "--config",
            str(registry),
            "--db",
            str(tmp_path / "hevy.db"),
        ],
    )
    assert result.exit_code == 1
    assert "Unknown plan" in result.output
    with pytest.raises(ValueError, match="requires a config"):
        load_config(plan="anything")


@pytest.mark.parametrize(
    "replacement,match",
    [
        ('role = "other"', "unknown role"),
        ("# no role", "requires an explicit"),
        ('role = "primary"\nprogression_max_rpe = 11', "progression_max_rpe"),
        ('role = "primary"\nrest_seconds = [240, 180]', "rest_seconds"),
        ('role = "primary"\nload_multiplier = 0', "invalid load"),
    ],
)
def test_bls_config_validation(tmp_path, replacement, match):
    path = tmp_path / "invalid.toml"
    path.write_text(BLS.read_text().replace('role = "primary"', replacement, 1))
    with pytest.raises(ValueError, match=match):
        load_config(path)


def test_one_qualifying_set_can_progress_on_first_session():
    rows = records([(100, 6, 8), (100, 5, 9), (100, 4, 9)])
    decision = exercise_decision(rows, policy())
    assert decision.recommendation.action is Action.INCREASE_WEIGHT
    assert decision.target_weight == 110
    assert decision.target_reps == (4, 4, 4)
    assert recommend_exercise(rows, policy()) == decision.recommendation


@pytest.mark.parametrize(
    "role,rpe,increase",
    [
        ("primary", 8, True),
        ("primary", 8.5, False),
        ("accessory", 9, True),
        ("accessory", 9.5, False),
        ("primary", None, False),
    ],
)
def test_roles_use_the_qualifying_sets_own_effort(role, rpe, increase):
    rows = records([(100, 6, rpe), (100, 5, 7), (100, 4, 7)])
    result = exercise_decision(rows, policy(role))
    assert (result.recommendation.action is Action.INCREASE_WEIGHT) == increase
    if not increase:
        assert result.target_weight == 100


def test_manual_load_change_becomes_baseline_and_old_ceiling_is_not_reused():
    rows = records([(100, 6, 8), (110, 4, 8), (110, 4, 8)])
    result = exercise_decision(rows, policy())
    assert result.target_weight == 110
    assert result.recommendation.action is Action.ADD_REPS
    assert result.target_reps == (5, 4)


def test_incomplete_session_is_not_filled_with_invented_sets():
    result = exercise_decision(records([(100, 6, 8)]), policy())
    assert result.target_weight == 110
    assert result.target_reps == (4,)


def test_dumbbell_increment_accounts_for_both_hands():
    p = replace(policy(), increment=5, load_multiplier=2, available_weights=(40, 45))
    result = exercise_decision(records([(40, 6, 8)] * 3), p)
    assert result.target_weight == 45
    assert result.target_reps == (4, 4, 4)
    oversized = replace(p, available_weights=(40, 50))
    assert exercise_decision(records([(40, 6, 8)] * 3), oversized).target_weight == 40


def test_missing_effort_holds_below_range_without_inventing_minimum_reps():
    result = exercise_decision(records([(100, 2, None)] * 3), policy())
    assert result.target_reps == (2, 2, 2)
    assert result.recommendation.action is Action.HOLD_WEIGHT


def test_history_cutoff_rebaselines_without_mutating_records():
    rows = records([(80, 10, 8)] * 3)
    result = exercise_decision(rows, policy(starting_weight=40, history_since=date(2026, 2, 1)))
    assert result.target_weight == 40
    assert result.target_reps == (4, 4, 4)
    assert rows[0].weight == 80


def test_source_plan_alias_warmups_remain_excluded():
    p = policy()
    p = replace(p, aliases=("Old Name",))
    source = RoutinePolicy(
        "Old Routine", "Old Routine", ("Old Name",), warmup_set_counts=(("Old Name", 1),)
    )
    rows = records([(50, 12, None), (100, 6, 8)], routine="Old Routine")
    normalized = coaching_history(rows, [p], [source])
    assert normalized[0].is_warmup
    assert not rows[0].is_warmup
    assert exercise_decision(normalized, p).target_weight == 110


def test_destination_warmups_follow_new_load_and_only_first_exercise():
    _, policies = load_config(BLS)
    routine = load_routine_policies(BLS)[0]
    rows = records([(100, 6, 8)] * 3, name="Bench Press (Barbell)", routine=routine.title)
    _, items = build_card(routine, routine.title, rows, policies)
    assert items[0].weight == 110
    assert [(s.weight, s.reps) for s in items[0].planned_sets[:2]] == [(55, 6), (75, 4)]
    assert all(item.warmup_count == 0 for item in items[1:])
    assert items[0].rest_seconds == (180, 240)
    assert items[-1].rest_seconds == (120, 180)
    payload = report_payload(rows, policies[:1], routine=routine)
    assert payload["recommendations"][0]["weight"] == items[0].weight
    assert "rest 180–240" in render_card(routine.title, items)


def test_new_routine_card_uses_baselines_and_bar_minimum():
    _, policies = load_config(BLS)
    policies = [
        replace(p, starting_weight=45) if p.name == "Squat (Barbell)" else p for p in policies
    ]
    routine = load_routine_policies(BLS)[2]
    _, items = build_card(routine, routine.title, [], policies)
    assert len(items) == 4
    assert [(s.weight, s.reps) for s in items[0].planned_sets[:2]] == [(45, 6), (45, 4)]
    assert items[0].source_date is None
    assert card_json(routine.title, items)["exercises"][0]["history_status"] == "new"


def test_cli_can_select_unlogged_routine_with_default_or_override(registry, tmp_path, monkeypatch):
    import json

    monkeypatch.delenv("HEVY_API_KEY", raising=False)
    args = [
        "gym-card",
        "--config",
        str(registry),
        "--db",
        str(tmp_path / "hevy.db"),
        "--workout",
        "Strength Push",
        "--json",
    ]
    runner = CliRunner()
    for extra in ([], ["--plan", "modern"]):
        result = runner.invoke(main, args + extra)
        assert result.exit_code == 0, result.output
        payload = json.loads(result.output)
        assert payload["source_workout_date"] is None
        assert len(payload["exercises"]) == 4
        assert len(payload["exercises"][0]["sets"]) == 5
        assert payload["exercises"][0]["plan_type"] == "bls"


@pytest.mark.parametrize("selected", [None, "modern", "original"])
def test_selected_rules_retain_aliases_from_other_registered_plans(registry, selected):
    _, policies = load_config(registry, selected)
    triceps = next(p for p in policies if p.name == "Triceps Pushdown")
    assert "Triceps Rope Pushdown" in triceps.aliases
    assert triceps.plan_type == ("self_made" if selected == "original" else "bls")
    assert triceps.rep_max == (10 if selected == "original" else 8)


@pytest.mark.parametrize("command", ["gym-card", "report"])
def test_coaching_cli_uses_historical_alias_with_selected_rules(
    registry, tmp_path, monkeypatch, command
):
    import json

    monkeypatch.delenv("HEVY_API_KEY", raising=False)
    db = tmp_path / "hevy.db"
    source = tmp_path / "history.csv"
    source.write_text(
        "title,start_time,exercise_title,set_index,set_type,weight_lbs,reps,rpe\n"
        + "".join(
            f"Strength A,2026-01-01 18:00:00,Triceps Rope Pushdown,{i},normal,60,8,9\n"
            for i in range(3)
        )
    )
    runner = CliRunner()
    imported = runner.invoke(main, ["import", str(source), "--db", str(db)])
    assert imported.exit_code == 0, imported.output
    args = [command, "--config", str(registry), "--db", str(db), "--json"]
    if command == "gym-card":
        args += ["--workout", "Strength Push"]
    result = runner.invoke(main, args)
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    if command == "gym-card":
        triceps = next(p for p in payload["exercises"] if p["exercise"] == "Triceps Pushdown")
        assert triceps["weight_lbs"] == 70
        assert triceps["history_status"] != "new"
        assert triceps["plan_type"] == "bls"
    else:
        assert payload["recommendations"][0]["weight"] == 70


def test_report_classifies_old_plan_warmups_without_changing_selected_rules(registry, tmp_path):
    import json

    db = tmp_path / "hevy.db"
    source = tmp_path / "history.csv"
    source.write_text(
        "title,start_time,exercise_title,set_index,set_type,weight_lbs,reps,rpe\n"
        "Strength B,2026-01-01 18:00:00,Lat Pulldown (Cable),0,normal,40,10,5\n"
        + "".join(
            f"Strength B,2026-01-01 18:00:00,Lat Pulldown (Cable),{i},normal,80,8,9\n"
            for i in range(1, 4)
        )
        + "Strength B,2026-01-01 18:00:00,Incline Bench Press (Dumbbell),0,normal,20,10,5\n"
        + "Strength B,2026-01-01 18:00:00,Incline Bench Press (Dumbbell),1,normal,40,8,8\n"
    )
    runner = CliRunner()
    assert runner.invoke(main, ["import", str(source), "--db", str(db)]).exit_code == 0
    result = runner.invoke(main, ["report", "--config", str(registry), "--db", str(db), "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    lat, incline = payload["exercises"]
    assert len(lat["warmup_sets"]) == 1
    assert len(lat["working_sets"]) == 3
    # An old-plan-only exercise still needs its source warm-up classification.
    assert len(incline["warmup_sets"]) == 1
    assert len(incline["working_sets"]) == 1
    assert payload["recommendations"][0]["weight"] == 90


@pytest.mark.parametrize(
    "values,expected_weight,expected_reps",
    [
        ([(100, 6, 8)] * 3, 110, [4, 4, 4]),
        ([(100, 4, 8)] * 3, 100, [5, 4, 4]),
        ([(100, 4, None)] * 2, 100, [4, 4]),
        ([], 95, [4, 4, 4]),
    ],
)
def test_bls_reports_include_actionable_targets(values, expected_weight, expected_reps):
    from hevy_coach.persistent_report import markdown

    rows = records(values) if values else records([(10, 2, 5)], name="Unrelated Lift")
    payload = report_payload(rows, [policy(starting_weight=95)])
    target = payload["recommendations"][0]
    assert target["weight"] == expected_weight
    assert target["target_reps"] == expected_reps
    rendered = markdown(payload)
    assert f"{expected_weight} lb × {'/'.join(map(str, expected_reps))} reps" in rendered
