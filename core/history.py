"""Persistencia de historial de conversaciones en SQLite (%APPDATA%\\AutoCAD_AI_Assistant\\historial.db)."""

from __future__ import annotations

import contextlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Iterator

from core.paths import get_history_db_path


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class HistoryStore:
    """Almacén SQLite para conversaciones y mensajes del asistente."""

    def __init__(self) -> None:
        self._db_path = get_history_db_path()
        self._init_db()

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self._db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            try:
                conn.execute("PRAGMA journal_mode = WAL;")
            except Exception:
                pass
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    provider TEXT DEFAULT '',
                    model TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    autolisp TEXT DEFAULT '',
                    executed INTEGER DEFAULT 0,
                    execution_note TEXT DEFAULT '',
                    attachments_json TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conv
                    ON messages(conversation_id, id);
                """
            )

    def list_conversations(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.id, c.title, c.provider, c.model, c.created_at, c.updated_at,
                       (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
                FROM conversations c
                ORDER BY c.updated_at DESC, c.id DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def create_conversation(
        self, title: str = "Nueva conversación", provider: str = "", model: str = ""
    ) -> dict[str, Any]:
        now = _now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO conversations (title, provider, model, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (title.strip() or "Nueva conversación", provider, model, now, now),
            )
            conv_id = int(cur.lastrowid)
            row = conn.execute(
                "SELECT id, title, provider, model, created_at, updated_at FROM conversations WHERE id = ?",
                (conv_id,),
            ).fetchone()
            result = dict(row)
            result["message_count"] = 0
            return result

    def rename_conversation(self, conv_id: int, new_title: str) -> bool:
        clean = new_title.strip()
        if not clean:
            return False
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (clean, _now_iso(), conv_id),
            )
            return cur.rowcount > 0

    def delete_conversation(self, conv_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
            return cur.rowcount > 0

    def add_message(
        self,
        conv_id: int,
        role: str,
        content: str,
        autolisp: str = "",
        executed: bool = False,
        execution_note: str = "",
        attachments: list[dict[str, Any]] | None = None,
        provider: str = "",
        model: str = "",
    ) -> dict[str, Any]:
        now = _now_iso()
        # Guardar versión ligera de adjuntos en SQLite (miniaturas y metadatos, no PDFs crudos gigantes)
        storable_attachments: list[dict[str, Any]] = []
        for att in attachments or []:
            storable_attachments.append(
                {
                    "id": att.get("id", ""),
                    "name": att.get("name", ""),
                    "kind": att.get("kind", ""),
                    "ext": att.get("ext", ""),
                    "path": att.get("path", ""),
                    "size_label": att.get("size_label", ""),
                    "thumbnail_data_url": att.get("thumbnail_data_url", ""),
                    "summary": att.get("summary", ""),
                }
            )

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO messages (
                    conversation_id, role, content, autolisp,
                    executed, execution_note, attachments_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conv_id,
                    role,
                    content,
                    autolisp or "",
                    1 if executed else 0,
                    execution_note or "",
                    json.dumps(storable_attachments, ensure_ascii=False),
                    now,
                ),
            )
            msg_id = int(cur.lastrowid)

            # Actualizar timestamp y metadatos de la conversación
            if provider or model:
                conn.execute(
                    """
                    UPDATE conversations
                    SET updated_at = ?,
                        provider = CASE WHEN ? != '' THEN ? ELSE provider END,
                        model = CASE WHEN ? != '' THEN ? ELSE model END
                    WHERE id = ?
                    """,
                    (now, provider, provider, model, model, conv_id),
                )
            else:
                conn.execute(
                    "UPDATE conversations SET updated_at = ? WHERE id = ?",
                    (now, conv_id),
                )

        return {
            "id": msg_id,
            "conversation_id": conv_id,
            "role": role,
            "content": content,
            "autolisp": autolisp or "",
            "executed": executed,
            "execution_note": execution_note or "",
            "attachments": storable_attachments,
            "created_at": now,
        }

    def mark_message_executed(self, msg_id: int, executed: bool, note: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE messages SET executed = ?, execution_note = ? WHERE id = ?",
                (1 if executed else 0, note, msg_id),
            )

    def get_messages(self, conv_id: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, conversation_id, role, content, autolisp,
                       executed, execution_note, attachments_json, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY id ASC
                """,
                (conv_id,),
            ).fetchall()
            messages: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                item["executed"] = bool(item["executed"])
                try:
                    item["attachments"] = json.loads(item.pop("attachments_json") or "[]")
                except Exception:
                    item["attachments"] = []
                messages.append(item)
            return messages
