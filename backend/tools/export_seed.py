import json
import logging

from sqlalchemy import select

from app.db import Database, JobActual, Quote
from app.services import actuals, learning, quotes, synthetic

logging.disable(logging.INFO)
db = Database("sqlite://")
db.create_all()
with db.session() as s:
    synthetic.bootstrap(s, 200)
    actuals.seed(s)
    s.flush()
    rows = []
    for q in s.scalars(select(Quote).where(Quote.ok.is_(True), Quote.status != "awaiting_approval").order_by(Quote.id)):
        job = s.get(JobActual, q.id)
        delta = round(100 * (job.values_json["labour_min"] / float(q.result["derived"]["worker_minutes"]) - 1), 1) if job else None
        rows.append(
            dict(
                x=learning.features(quotes.spec_of(q), q.as_of),
                price=q.total_pence / 100,
                cost=round(float(q.result["totals"]["base_cost"]) / q.books, 2),
                labour=delta,
            )
        )
    print(json.dumps(rows))
