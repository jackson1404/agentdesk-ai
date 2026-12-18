"""Minimal local SQLite store for synthetic drafts and confirmed tickets.

Draft IDs are opaque demo capabilities, NOT real-user authentication. Confirmation
uses a single write transaction so retries never create duplicate tickets.
"""
import os
import sqlite3
from contextlib import closing, contextmanager
import time
from pathlib import Path
from uuid import uuid4

from agentdesk.tickets.schemas import TicketPreview, TicketResult

DRAFT_TTL_SECONDS = 30 * 60


class DraftUnavailable(ValueError):
    """Draft is absent, expired, cancelled, or cannot be confirmed."""


class TicketStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS ticket_drafts (
                    draft_id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    customer_message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at INTEGER NOT NULL,
                    ticket_id TEXT
                );
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    draft_id TEXT NOT NULL UNIQUE,
                    order_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    customer_message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at INTEGER NOT NULL
                );
            """)

    @contextmanager
    def _connection(self):
        with closing(sqlite3.connect(self.path, timeout=5.0)) as db:
            db.row_factory = sqlite3.Row
            with db:
                yield db

    def save_draft(self, *, order_id: str, category: str, subject: str,
                   customer_message: str) -> TicketPreview:
        draft_id = str(uuid4())
        with self._connection() as db:
            db.execute(
                """INSERT INTO ticket_drafts
                   (draft_id, order_id, category, subject, customer_message, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (draft_id, order_id, category, subject, customer_message, int(time.time())),
            )
        return TicketPreview(
            draft_id=draft_id, order_id=order_id,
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
                    customer_message, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (ticket_id, draft_id, draft["order_id"], draft["category"],
                 draft["subject"], draft["customer_message"], int(time.time())),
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
            ticket_id=row["ticket_id"], order_id=row["order_id"],
            category=row["category"], subject=row["subject"],
            customer_message=row["customer_message"], status=row["status"],
        )


def default_ticket_store() -> TicketStore:
    return TicketStore(os.getenv("TICKET_DB_PATH", ".runtime/tickets.sqlite3"))
