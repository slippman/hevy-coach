import json
from pathlib import Path

from click.testing import CliRunner

from hevy_coach.cli import main
from hevy_coach.config import default_config_path


def _user_config(tmp_path: Path) -> tuple[Path, Path]:
    data = tmp_path / "data"
    user = data / "user"
    user.mkdir(parents=True)
    template = default_config_path().parent / "plans" / "bls.toml"
    config = user / "config.toml"
    config.write_text(template.read_text())
    return data, config


def test_user_config_wins_over_legacy_and_resolves_relative_plan_paths(tmp_path):
    data, config = _user_config(tmp_path)
    (config.parent / "example.toml").write_bytes(config.read_bytes())
    config.write_text('[plans]\ndefault="example"\n[plans.files]\nexample="example.toml"\n')
    (data / "config.toml").write_text("invalid legacy config")
    (config.parent / "AGENTS.md").write_text("PRIVATE_CONTEXT_SENTINEL")
    result = CliRunner().invoke(
        main,
        ["gym-card", "--db", str(data / "hevy.db"), "--workout", "Strength Push", "--json"],
        env={"HEVY_API_KEY": ""},
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["workout"] == "Strength Push"
    assert len(payload["exercises"]) == 4
    assert "PRIVATE_CONTEXT_SENTINEL" not in result.output


def test_explicit_config_wins_over_user_and_legacy_configs(tmp_path):
    data, config = _user_config(tmp_path)
    explicit = tmp_path / "explicit.toml"
    explicit.write_text(config.read_text().replace("Strength Push", "Example Push"))
    config.write_text("invalid user config")
    (data / "config.toml").write_text("invalid legacy config")
    result = CliRunner().invoke(
        main,
        [
            "gym-card",
            "--db",
            str(data / "hevy.db"),
            "--config",
            str(explicit),
            "--workout",
            "Example Push",
            "--json",
        ],
        env={"HEVY_API_KEY": ""},
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["workout"] == "Example Push"


def test_invalid_user_config_does_not_silently_fall_back(tmp_path):
    data, config = _user_config(tmp_path)
    (data / "config.toml").write_bytes(config.read_bytes())
    config.write_text('[plans]\ndefault="missing"\n[plans.files]\nexample="example.toml"\n')
    result = CliRunner().invoke(
        main, ["plans", "--db", str(data / "hevy.db")], env={"HEVY_API_KEY": ""}
    )
    assert result.exit_code == 1
    assert "plans.default must name an entry" in result.output
