from __future__ import annotations

import shutil
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine.models import QuoteSpec, RateSet, RuleSet
from app.main import create_app
from app.seedload import example_spec, seed_rates, seed_rules

AS_OF = date(2026, 12, 1)


@pytest.fixture(scope="session")
def rules() -> RuleSet:
    return seed_rules()


@pytest.fixture(scope="session")
def rates() -> RateSet:
    return seed_rates()


@pytest.fixture
def spec() -> QuoteSpec:
    return example_spec(AS_OF)


def _settings(tmp: Path, n: int = 200) -> Settings:
    return Settings(db_url=f"sqlite:///{tmp / 'test.db'}", base_path="", static_dir=None, synthetic_count=n,
                    ai_per_hour=10, ai_per_day=40, demo=True)


@pytest.fixture(scope="session")
def seeded_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the seeded database once; each test gets its own copy."""
    tmp = tmp_path_factory.mktemp("seed")
    app = create_app(_settings(tmp), llm=None)
    with TestClient(app):
        pass
    return tmp / "test.db"


class FakeLLM:
    name = "fake-llm"

    def __init__(self, payload: dict | None = None, fail: bool = False):
        self.payload = payload or {}
        self.fail = fail
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str, schema: dict) -> dict:
        from app.services.llm import LLMUnavailable

        self.calls.append((system, user))
        if self.fail:
            raise LLMUnavailable("simulated outage")
        return self.payload

    def complete_text(self, system: str, user: str, max_tokens: int = 400) -> str:
        return ""


def make_client(seeded_db: Path, tmp: Path, llm: object | None = None) -> TestClient:
    shutil.copy(seeded_db, tmp / "test.db")
    app = create_app(_settings(tmp), llm=llm)  # type: ignore[arg-type]
    return TestClient(app)


@pytest.fixture
def client(seeded_db: Path, tmp_path: Path) -> Iterator[TestClient]:
    with make_client(seeded_db, tmp_path) as c:
        yield c


def as_user(user: str) -> dict[str, str]:
    return {"X-Pike-User": user}


DESIGNER = as_user("sam.designer")
ADMIN = as_user("alex.admin")
APPROVER = as_user("jo.approver")
