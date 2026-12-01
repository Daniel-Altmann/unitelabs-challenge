"""Prepare the published starter plus committed team tools for one timed run."""
import argparse
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def prepare(destination):
    destination = destination.resolve()
    if destination.exists() or destination.is_relative_to(ROOT):
        raise ValueError("Choose a new directory outside the team checkout")
    revision = subprocess.check_output(["git", "rev-parse", "event/main"], cwd=ROOT, text=True).strip()
    subprocess.run(["git", "clone", "--no-local", "--no-checkout", "--single-branch", "--branch",
                    "event-v1", str(ROOT), str(destination)], check=True)
    # Fetch only the published commit. Team history could contain prior solutions.
    subprocess.run(["git", "fetch", str(ROOT), revision], cwd=destination, check=True)
    subprocess.run(["git", "switch", "--detach", revision], cwd=destination, check=True)
    subprocess.run(["git", "remote", "remove", "origin"], cwd=destination, check=True)
    paths = subprocess.check_output(["git", "ls-files", "-z", "--", "weekend", "shared/src/shared/steps", "shared/src/shared/library",
                                     "shared/src/shared/utils/bench_confirmation.py",
                                     ".codex/config.toml", ".gitignore"], cwd=ROOT).decode().split("\0")
    for rel in filter(None, paths):
        target = destination / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(subprocess.check_output(["git", "show", f"HEAD:{rel}"], cwd=ROOT))
    if not (destination / "weekend/agent.py").exists():
        raise ValueError("Commit product agent changes before preparing a run")
    shutil.copyfile(destination / "SUBMISSION.template.md", destination / "SUBMISSION.md")
    # Keep one private credentials file. No credentials in Git, prompts or process arguments.
    os.symlink(ROOT / ".env", destination / ".env")
    return destination


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    print(prepare(cli.parse_args().destination))
