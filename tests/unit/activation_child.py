import os
import sys
from collections.abc import Iterator
from pathlib import Path

repository, root, old, new, digest, point = sys.argv[1:]
sys.path.insert(0, repository)

from hub.db import store  # noqa: E402
from hub.db.store import connect  # noqa: E402
from hub.services import generation  # noqa: E402
from hub.services.generation import Generations, stage_data  # noqa: E402
from tests.unit.migration_plans import NEXT  # noqa: E402

KILLED = 9


def kill_at(name: str) -> None:
    if point == name:
        os._exit(KILLED)


original_statements = store.statements


def statements(sql: str) -> Iterator[str]:
    for index, statement in enumerate(original_statements(sql)):
        if sql == NEXT[-1].sql and index == 1:
            kill_at("during_migration")
        yield statement


original_durable_text = generation.durable_text


def durable_text(path: Path, text: str) -> None:
    accepting = '"accepted"' in text
    if accepting:
        kill_at("before_acceptance")
    original_durable_text(path, text)
    if accepting:
        kill_at("after_acceptance")


store.statements = statements
generation.durable_text = durable_text
generations = Generations(Path(root))


def prepare(source: Path, target: Path) -> None:
    kill_at("before_snapshot")
    stage_data(source, target, [digest], NEXT)


def trial(path: Path) -> None:
    candidate = connect(path / "hub.db")
    candidate.execute("UPDATE story SET subtitle='Trial'")
    candidate.close()
    kill_at("after_pointer_switch")


generations.activate(new, prepare, lambda path: None, trial)
