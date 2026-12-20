"""Minimal local SQLite store for synthetic drafts and confirmed tickets.

Draft IDs are opaque demo capabilities, NOT real-user authentication. Confirmation
uses a single write transaction so retries never create duplicate tickets.
"""
import json
import os
import sqlite3
from contextlib import closing, contextmanager
import time
from pathlib import Path
from uuid import uuid4

from agentdesk.tickets.schemas import OrderCandidate, OrderSelection, TicketDraftContext, TicketPreview, TicketResult

DRAFT_TTL_SECONDS = 30 * 60


class DraftUnavailable(ValueError):
    """Draft is absent, expired, cancelled, or cannot be confirmed."""


class TicketStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            for table, definition in {
                "ticket_drafts": """draft_id TEXT PRIMARY KEY, order_id TEXT,
                    item_id TEXT, product_name TEXT, category TEXT NOT NULL,
                    subject TEXT NOT NULL, customer_message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending', created_at INTEGER NOT NULL, ticket_id TEXT""",
                "tickets": """ticket_id TEXT PRIMARY KEY, draft_id TEXT NOT NULL UNIQUE,
                    order_id TEXT, item_id TEXT, product_name TEXT, category TEXT NOT NULL,
                    subject TEXT NOT NULL, customer_message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open', created_at INTEGER NOT NULL""",
            }.items():
                columns = db.execute(f"PRAGMA table_info({table})").fetchall()
                if columns and "item_id" not in {c["name"] for c in columns}:
                    # M2 migration: preserve existing rows and make order_id nullable.
                    db.execute(f"ALTER TABLE {table} RENAME TO {table}_m2")
                    db.execute(f"CREATE TABLE {table} ({definition})")
                    names = ", ".join(c["name"] for c in columns)
                    db.execute(f"INSERT INTO {table} ({names}) SELECT {names} FROM {table}_m2")
                    db.execute(f"DROP TABLE {table}_m2")
                else:
                    db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({definition})")
            db.execute("""CREATE TABLE IF NOT EXISTS pending_order_selections (
                selection_id TEXT PRIMARY KEY, message TEXT NOT NULL,
                extraction TEXT NOT NULL, candidates TEXT NOT NULL, created_at INTEGER NOT NULL
            )""")

    def save_selection(self, message: str, extraction: TicketDraftContext,
                       candidates: list[OrderCandidate]) -> OrderSelection:
        selection = OrderSelection(selection_id=str(uuid4()), candidates=candidates)
        with self._connection() as db:
            db.execute("DELETE FROM pending_order_selections WHERE created_at < ?",
                       (int(time.time()) - DRAFT_TTL_SECONDS,))
            db.execute("INSERT INTO pending_order_selections VALUES (?, ?, ?, ?, ?)",
                       (selection.selection_id, message, TicketDraftContext(category=extraction.category, summary=extraction.summary).model_dump_json(),
                        json.dumps([c.model_dump() for c in candidates]), int(time.time())))
        return selection

    def take_selection(self, selection_id: str, item_id: str) -> tuple[str, TicketDraftContext, OrderCandidate]:
        """Consume a valid selection once; reject tampered and expired IDs."""
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM pending_order_selections WHERE selection_id=?",
                             (selection_id,)).fetchone()
            if row is None or int(time.time()) - row["created_at"] > DRAFT_TTL_SECONDS:
                raise DraftUnavailable("Order selection unavailable or expired.")
            candidates = [OrderCandidate.model_validate(c) for c in json.loads(row["candidates"])]
            chosen = next((c for c in candidates if c.item_id == item_id), None)
            if chosen is None:
                raise DraftUnavailable("Choose an item from the displayed orders.")
            db.execute("DELETE FROM pending_order_selections WHERE selection_id=?", (selection_id,))
            return row["message"], TicketDraftContext.model_validate_json(row["extraction"]), chosen

    @contextmanager
    def _connection(self):
        with closing(sqlite3.connect(self.path, timeout=5.0)) as db:
            db.row_factory = sqlite3.Row
            with db:
                yield db

    def save_draft(self, *, order_id: str | None, category: str, subject: str,
                   customer_message: str, item_id: str | None = None, product_name: str | None = None) -> TicketPreview:
        draft_id = str(uuid4())
        with self._connection() as db:
            db.execute(
                """INSERT INTO ticket_drafts
                   (draft_id, order_id, category, subject, customer_message, created_at, item_id, product_name)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (draft_id, order_id, category, subject, customer_message, int(time.time()), item_id, product_name),
            )
        return TicketPreview(
            draft_id=draft_id, order_id=order_id, item_id=item_id, product_name=product_name,
            category=category, subject=subject,
            customer_message=customer_message,
        )

    def confirm(self, draft_id: str) -> TicketResult:
        # BEGIN IMMEDIATE serializes concurrent confirmation attempts.
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            draft = db.execute(
                "SELECT * FROM ticket_drafts WHERE draft_id=?", (draft_id,)
            ).fetchone()
            if draft is None or draft["status"] == "cancelled":
                raise DraftUnavailable("The ticket draft is no longer available.")
            if draft["status"] == "confirmed":
                saved = db.execute(
                    "SELECT * FROM tickets WHERE draft_id=?", (draft_id,)
                ).fetchone()
                if saved is None:
                    raise DraftUnavailable("Confirmed ticket record not found.")
                return self._ticket(saved)

            if int(time.time()) - draft["created_at"] > DRAFT_TTL_SECONDS:
                raise DraftUnavailable("The draft has expired. Please create a new draft.")

            ticket_id = "TKT-" + uuid4().hex[:12].upper()
            db.execute(
                """INSERT INTO tickets
                   (ticket_id, draft_id, order_id, category, subject,
                    customer_message, created_at, item_id, product_name)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (ticket_id, draft_id, draft["order_id"], draft["category"],
                 draft["subject"], draft["customer_message"], int(time.time()), draft["item_id"], draft["product_name"]),
            )
            db.execute(
                "UPDATE ticket_drafts SET status='confirmed', ticket_id=? WHERE draft_id=?",
                (ticket_id, draft_id),
            )
            saved = db.execute(
                "SELECT * FROM tickets WHERE draft_id=?", (draft_id,)
            ).fetchone()
            return self._ticket(saved)

    def cancel(self, draft_id: str) -> bool:
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            record = db.execute(
                "SELECT status FROM ticket_drafts WHERE draft_id=?", (draft_id,)
            ).fetchone()
            if record is None or record["status"] == "confirmed":
                return False
            if record["status"] == "cancelled":
                return True
            db.execute(
                "UPDATE ticket_drafts SET status='cancelled' WHERE draft_id=?", (draft_id,)
            )
            return True

    @staticmethod
    def _ticket(row: sqlite3.Row) -> TicketResult:
        return TicketResult(
            ticket_id=row["ticket_id"], order_id=row["order_id"], item_id=row["item_id"], product_name=row["product_name"],
            category=row["category"], subject=row["subject"],
            customer_message=row["customer_message"], status=row["status"],
        )


def default_ticket_store() -> TicketStore:
    return TicketStore(os.getenv("TICKET_DB_PATH", ".runtime/tickets.sqlite3"))
