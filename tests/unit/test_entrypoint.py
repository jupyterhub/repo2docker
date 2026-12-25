"""
Test the entrypoint that wraps the container's command
"""

import os
import subprocess
import sys

import repo2docker

ENTRYPOINT = os.path.join(
    os.path.dirname(repo2docker.__file__), "buildpacks", "repo2docker-entrypoint"
)


def test_entrypoint_output(tmp_path):
    """Output and exit code are passed on, with nothing added by the entrypoint"""
    result = subprocess.run(
        [sys.executable, ENTRYPOINT, "sh", "-c", "echo hello; exit 3"],
        env={**os.environ, "REPO_DIR": str(tmp_path)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 3
    assert result.stdout == "hello\n"
    assert result.stderr == ""
    assert (tmp_path / ".jupyter-server-log.txt").read_text() == "hello\n"
