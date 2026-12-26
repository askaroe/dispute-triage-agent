"""Invented customers and payments, used by the demo, the tests and the evaluation."""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .db import PaymentStatus, Transaction

S, P, D = PaymentStatus.SETTLED, PaymentStatus.PENDING, PaymentStatus.DECLINED

# id, customer, merchant, cents, status, days ago
ROWS = [
    ("tx-101", "anna", "Green Basket Market", 42_10, S, 2),
    ("tx-102", "anna", "Green Basket Market", 42_10, S, 2),
    ("tx-103", "anna", "Green Basket Market", 18_75, S, 9),
    ("tx-104", "anna", "Lumo Streaming", 11_99, S, 5),
    ("tx-105", "anna", "Hotel Marisol", 150_00, P, 1),
    ("tx-106", "anna", "Kite & Co Outdoor", 89_00, S, 25),
    ("tx-107", "anna", "Nordlicht Electronics", 749_00, S, 20),
    ("tx-201", "ben", "Volt Scooters", 3_40, S, 1),
    ("tx-202", "ben", "Volt Scooters", 27_80, S, 1),
    ("tx-203", "ben", "Paper Crane Books", 34_50, S, 30),
    ("tx-204", "ben", "Paper Crane Books", 22_00, S, 31),
    ("tx-205", "ben", "Sunrise Fuel", 100_00, P, 0),
    ("tx-206", "ben", "Old Mill Furniture", 160_00, S, 190),
    ("tx-207", "ben", "Bistro Verde", 56_00, S, 3),
    ("tx-208", "ben", "Bistro Verde", 56_00, D, 3),
]


async def load(sessions: async_sessionmaker[AsyncSession], now: datetime) -> None:
    """Add the sample payments, unless there are payments already."""
    async with sessions() as session:
        if await session.scalar(select(Transaction.id).limit(1)):
            return
        session.add_all(
            Transaction(
                id=i,
                customer_id=customer,
                merchant=merchant,
                amount_cents=cents,
                status=status,
                made_at=now - timedelta(days=days, hours=1),
            )
            for i, customer, merchant, cents, status, days in ROWS
        )
        await session.commit()
