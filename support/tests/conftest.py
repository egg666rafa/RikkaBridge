"""Create an isolated database per pytest process. No changes to the operator's tickets."""

import pytest

from desk import database
from research.isolated import isolated


@pytest.fixture(scope="session", autouse=True)
def sandbox():
    with isolated():
        yield


@pytest.fixture(autouse=True)
def clear(sandbox):
    with database.connect() as db:
        db.execute(
            "TRUNCATE history,work,operations,revisions,knowledge,tickets,defects,upstream,metadata RESTART IDENTITY"
        )


@pytest.fixture
def db():
    with database.connect() as db:
        yield db
