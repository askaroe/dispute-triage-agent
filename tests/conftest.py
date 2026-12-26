import pytest
from pydantic_ai import models

from evals.run import memory_db

models.ALLOW_MODEL_REQUESTS = False  # no test may call a real provider


@pytest.fixture
async def sessions():
    return await memory_db()
