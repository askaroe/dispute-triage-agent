from contextlib import asynccontextmanager
from datetime import UTC, datetime

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from pydantic_ai.models import Model, infer_model
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from . import sample_data, service
from .agent import Category
from .config import Settings
from .db import Base, DisputeRecord
from .rules import REPLIES, NextStep


class DisputeIn(BaseModel):
    # A real service would take the customer from the login, not from the body.
    customer_id: str = Field(min_length=1, max_length=20)
    message: str = Field(min_length=1, max_length=2000)


class DisputeOut(BaseModel):
    id: int
    category: Category
    transaction_ids: list[str]
    next_step: NextStep
    why: str
    summary: str
    reply: str


def _out(record: DisputeRecord) -> DisputeOut:
    return DisputeOut(
        id=record.id,
        category=record.category,
        transaction_ids=record.transaction_ids,
        next_step=record.next_step,
        why=record.why,
        summary=record.summary,
        reply=REPLIES[NextStep(record.next_step)],
    )


def create_app(settings: Settings | None = None, model: Model | None = None) -> FastAPI:
    load_dotenv()  # the provider reads its key from the environment
    settings = settings or Settings()
    # Built once, here, so a missing key stops the service at start and not on the first request.
    model = model or infer_model(settings.model)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_async_engine(settings.database_url)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
        await sample_data.load(app.state.sessions, datetime.now(UTC))
        yield
        await engine.dispose()

    app = FastAPI(title="Dispute triage agent", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/disputes", status_code=201)
    async def create_dispute(body: DisputeIn, request: Request) -> DisputeOut:
        sessions, now = request.app.state.sessions, datetime.now(UTC)
        finding, decision = await service.triage(
            sessions, model, body.customer_id, body.message, now
        )
        record = await service.save(
            sessions, body.customer_id, body.message, finding, decision, now
        )
        return _out(record)

    @app.get("/disputes/{dispute_id}")
    async def get_dispute(dispute_id: int, request: Request) -> DisputeOut:
        async with request.app.state.sessions() as session:
            record = await session.get(DisputeRecord, dispute_id)
        if record is None:
            raise HTTPException(404, "No such dispute")
        return _out(record)

    return app
