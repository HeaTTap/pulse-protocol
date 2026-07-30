"""Unit tests for agent-pulse CLI installation logic and stale entry repair."""
import json
import sys
from pathlib import Path
from agent_pulse import cli


def test_is_entry_stale_nonexistent_interpreter(tmp_path):
    stale_cmd = '"/nonexistent/path/to/python" "/path/to/hook_client.py"'
    entry = {"hooks": [{"type": "command", "command": stale_cmd}]}
    assert cli._is_entry_stale(entry, "hook_client.py", cli._hook_command()) is True


def test_is_entry_stale_different_command(tmp_path):
    fake_python = tmp_path / "python"
    fake_python.touch()
    diff_cmd = f'"{fake_python.as_posix()}" "/path/to/hook_client.py"'
    entry = {"hooks": [{"type": "command", "command": diff_cmd}]}
    # Differs from cli._hook_command()
    assert cli._is_entry_stale(entry, "hook_client.py", cli._hook_command()) is True


def test_is_entry_stale_valid_entry():
    valid_cmd = cli._hook_command()
    entry = {"hooks": [{"type": "command", "command": valid_cmd}]}
    assert cli._is_entry_stale(entry, "hook_client.py", valid_cmd) is False


def test_install_claude_code_fresh_and_stale_repair(tmp_path, monkeypatch):
    # Setup tmp workspace and redirect home / cwd
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    settings_file = claude_dir / "settings.json"

    monkeypatch.setattr(Path, "cwd", lambda: tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    # 1. Install fresh into empty directory
    rc = cli.install_claude_code(project=True, yes=True)
    assert rc == 0
    assert settings_file.exists()

    data = json.loads(settings_file.read_text())
    assert "SessionStart" in data["hooks"]
    current_cmd = cli._hook_command()
    assert data["hooks"]["SessionStart"][0]["hooks"][0]["command"] == current_cmd

    # 2. Running install again when up to date should report already installed (no-op)
    rc2 = cli.install_claude_code(project=True, yes=True)
    assert rc2 == 0

    # 3. Simulate stale interpreter path in settings.json
    stale_cmd = '"/missing/venv/python" "/path/to/hook_client.py"'
    data["hooks"]["SessionStart"][0]["hooks"][0]["command"] = stale_cmd
    settings_file.write_text(json.dumps(data, indent=2))

    # Re-running install should detect stale entry and repair it
    rc3 = cli.install_claude_code(project=True, yes=True)
    assert rc3 == 0

    data_after = json.loads(settings_file.read_text())
    assert data_after["hooks"]["SessionStart"][0]["hooks"][0]["command"] == current_cmd


def test_install_cursor_stale_repair(tmp_path, monkeypatch):
    cursor_dir = tmp_path / ".cursor"
    cursor_dir.mkdir()
    hooks_file = cursor_dir / "hooks.json"

    monkeypatch.setattr(Path, "cwd", lambda: tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    # Put a stale entry
    stale_config = {
        "version": 1,
        "hooks": {
            "stop": [{"command": '"/invalid/python" "/path/to/cursor_hook.py"'}]
        }
    }
    hooks_file.write_text(json.dumps(stale_config, indent=2))

    rc = cli.install_cursor(project=True, yes=True)
    assert rc == 0

    data_after = json.loads(hooks_file.read_text())
    python = Path(sys.executable).as_posix()
    script = (cli.ADAPTERS / "cursor_hook.py").as_posix()
    expected_cmd = f'"{python}" "{script}"'
    assert data_after["hooks"]["stop"][0]["command"] == expected_cmd
