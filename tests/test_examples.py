from pathlib import Path

import pytest

from data.project_file import load_project
from logic.codegen import generate
from logic.interpreter import Interpreter

EXAMPLE_IDS = {"квадрат": "square", "отскок_от_края": "bounce",
               "управление_стрелками": "arrow-keys"}
EXAMPLES = sorted((Path(__file__).parent.parent / "examples").glob("*.json"))


def test_examples_exist():
    assert len(EXAMPLES) >= 3


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: EXAMPLE_IDS.get(p.stem, p.stem))
def test_example_loads_runs_and_translates(path):
    project = load_project(path)
    it = Interpreter(project)
    it.start(0)
    for i in range(300):
        it.tick(i * 0.05)
    code = generate(project)
    compile(code, path.name, "exec")
    assert "def on_start():" in code
