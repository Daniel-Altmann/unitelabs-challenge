"""Verify the actual bundle sources against the reviewed plan before a platform run."""
import ast
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from compiler import ROOT, generate, validate


def syntax(source):
    return ast.dump(ast.parse(source))


def verify_sources(workflow, baseline=None):
    if baseline is None:
        baseline = subprocess.run(["git", "rev-parse", "--verify", "event/main"], cwd=ROOT, capture_output=True).stdout.strip().decode() or "HEAD"
    for name in ("AGENTS.md", "shared/src/shared/devices.py", "scripts/deploy.py"):
        original = subprocess.check_output(["git", "show", f"{baseline}:{name}"], cwd=ROOT)
        if (ROOT / name).read_bytes() != original:
            raise ValueError(f"{name} differs from published checkout")
    plan = json.loads((workflow / "plan.json").read_text())
    validate(plan)
    level = int(workflow.name[1:3]) - 1
    with tempfile.TemporaryDirectory() as temp:
        if workflow.name == "w09-wash-check":
            expected = generate(plan, 1, Path(temp), slug=workflow.name, display_name="Wash Check Demo")
        else:
            expected = generate(plan, level, Path(temp))
        def sources(directory):
            return {p.relative_to(directory): syntax(p.read_text()) for p in (directory / "src").rglob("*.py")}
        if sources(workflow) != sources(expected) or (workflow / "pyproject.toml").read_bytes() != (expected / "pyproject.toml").read_bytes():
            raise ValueError("Bundle differs from reviewed compiler output. Regenerate and review the plan.")
    for path in (ROOT / "shared/src/shared/steps").rglob("*.py"):
        for func in ast.walk(ast.parse(path.read_text())):
            if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            calls = sorted((n for n in ast.walk(func) if isinstance(n, ast.Call)), key=lambda n: n.lineno)
            checked = False
            for call in calls:
                if isinstance(call.func, ast.Name) and call.func.id == "check_device":
                    checked = True
                if isinstance(call.func, ast.Attribute) and call.func.attr == "get_service" and (path.name != "_helpers.py" or not checked):
                    raise ValueError(f"Unverified service connection in {path.name}:{call.lineno}")
            if any(isinstance(n, ast.Constant) and isinstance(n.value, str) and re.search(r"\bSim\s*\d+\b", n.value, re.I) for n in ast.walk(func)):
                raise ValueError(f"Literal simulator set in {path.name}:{func.lineno}")
    print("Preflight passed: generated bundle, checked connections and published file bytes.")


if __name__ == "__main__":
    verify_sources(Path(sys.argv[1]).resolve())
