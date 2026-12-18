from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "set_aws_creds.sh"
INPUT = "AWS_ACCESS_KEY_ID=AKIAEXAMPLE\nAWS_SECRET_ACCESS_KEY=secret\nAWS_SESSION_TOKEN=token\n\n"


def _require_shell(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        pytest.skip(f"{name} is unavailable")
    return path


@pytest.mark.parametrize("shell_name", ["bash", "zsh"])
def test_session_only_requires_sourcing_when_executed(shell_name: str):
    shell = _require_shell(shell_name)
    result = subprocess.run(
        [shell, str(SCRIPT), "--session-only"],
        cwd=ROOT,
        input=INPUT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode != 0
    combined = f"{result.stdout}\n{result.stderr}"
    assert "must be sourced" in combined


@pytest.mark.parametrize("shell_name", ["bash", "zsh"])
def test_session_only_exports_values_when_sourced(shell_name: str):
    shell = _require_shell(shell_name)
    command = f"""
set -e
aws() {{ return 0; }}
source "{SCRIPT}" --session-only <<'EOF'
AWS_ACCESS_KEY_ID=AKIAEXAMPLE
AWS_SECRET_ACCESS_KEY=secret
AWS_SESSION_TOKEN=token

EOF
[ "$AWS_ACCESS_KEY_ID" = "AKIAEXAMPLE" ]
[ "$AWS_SECRET_ACCESS_KEY" = "secret" ]
[ "$AWS_SESSION_TOKEN" = "token" ]
"""
    result = subprocess.run(
        [shell, "-c", command],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
