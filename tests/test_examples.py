from pathlib import Path

import pytest

from data.project_file import load_project
from logic.codegen import generate
from logic.interpreter import Interpreter

EXAMPLES = sorted((Path(__file__).parent.parent / "examples").glob("*.json"))


def test_examples_exist():
    assert len(EXAMPLES) >= 3


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_example_loads_runs_and_translates(path):
    project = load_project(path)
    it = Interpreter(project)
    it.start(0)
    for i in range(300):
        it.tick(i * 0.05)
    code = generate(project)
    compile(code, path.name, "exec")
    assert "def on_start():" in code
