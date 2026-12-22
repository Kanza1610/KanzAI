"""
Lapisan persistensi SQLite untuk riwayat percakapan Chatbot LLM,
riwayat semua skill AI, serta statistik telemetri cloud.
"""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from config import DB_PATH


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn():
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS chat_sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                persona TEXT NOT NULL DEFAULT 'assistant',
                model TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                latency_ms INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS activity_logs (
                id TEXT PRIMARY KEY,
                skill TEXT NOT NULL,
                title TEXT NOT NULL,
                input_preview TEXT NOT NULL DEFAULT '',
                output_preview TEXT NOT NULL DEFAULT '',
                media_url TEXT DEFAULT '',
                meta_json TEXT DEFAULT '{}',
                latency_ms INTEGER DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'success',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS provider_settings (
                provider_id TEXT PRIMARY KEY,
                api_key TEXT NOT NULL DEFAULT '',
                base_url TEXT NOT NULL DEFAULT '',
                llm_model TEXT NOT NULL DEFAULT '',
                vision_model TEXT NOT NULL DEFAULT '',
                enabled INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id);
            CREATE INDEX IF NOT EXISTS idx_activity_skill ON activity_logs(skill);
            CREATE INDEX IF NOT EXISTS idx_activity_created ON activity_logs(created_at DESC);
            """
        )


# ---------------- Chat Sessions ----------------
def create_chat_session(title: str = "Obrolan Baru", persona: str = "assistant", model: str = "") -> dict[str, Any]:
    sid = uuid.uuid4().hex[:12]
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO chat_sessions (id, title, persona, model, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (sid, title[:120], persona, model, now, now),
        )
    return {
        "id": sid,
        "title": title[:120],
        "persona": persona,
        "model": model,
        "created_at": now,
        "updated_at": now,
        "message_count": 0,
    }


def list_chat_sessions(limit: int = 30) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT s.*, COUNT(m.id) AS message_count
            FROM chat_sessions s
            LEFT JOIN chat_messages m ON m.session_id = s.id
            GROUP BY s.id
            ORDER BY s.updated_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_chat_session(session_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM chat_sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        msgs = conn.execute(
            "SELECT id, role, content, latency_ms, created_at FROM chat_messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
    data = dict(row)
    data["messages"] = [dict(m) for m in msgs]
    return data


def append_chat_message(
    session_id: str,
    role: str,
    content: str,
    latency_ms: int = 0,
    new_title: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO chat_messages (session_id, role, content, latency_ms, created_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, role, content, latency_ms, now),
        )
        if new_title:
            conn.execute(
                "UPDATE chat_sessions SET title = ?, updated_at = ? WHERE id = ?",
                (new_title[:80], now, session_id),
            )
        else:
            conn.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = ?", (now, session_id))
        if model:
            conn.execute("UPDATE chat_sessions SET model = ? WHERE id = ?", (model, session_id))
        msg_id = cur.lastrowid
    return {"id": msg_id, "role": role, "content": content, "latency_ms": latency_ms, "created_at": now}


def delete_chat_session(session_id: str) -> bool:
    with get_conn() as conn:
        conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
        cur = conn.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))
        return cur.rowcount > 0


# ---------------- Activity / Telemetry Logs ----------------
def log_activity(
    skill: str,
    title: str,
    input_preview: str = "",
    output_preview: str = "",
    media_url: str = "",
    meta: dict[str, Any] | None = None,
    latency_ms: int = 0,
    status: str = "success",
) -> str:
    lid = uuid.uuid4().hex[:12]
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO activity_logs
            (id, skill, title, input_preview, output_preview, media_url, meta_json, latency_ms, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lid,
                skill,
                title[:140],
                input_preview[:500],
                output_preview[:1000],
                media_url,
                json.dumps(meta or {}, ensure_ascii=False),
                int(latency_ms),
                status,
                now,
            ),
        )
    return lid


def list_activities(skill: str | None = None, limit: int = 40) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if skill and skill != "all":
            rows = conn.execute(
                "SELECT * FROM activity_logs WHERE skill = ? ORDER BY created_at DESC LIMIT ?",
                (skill, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM activity_logs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        try:
            item["meta"] = json.loads(item.pop("meta_json") or "{}")
        except json.JSONDecodeError:
            item["meta"] = {}
        result.append(item)
    return result


def delete_activity(log_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM activity_logs WHERE id = ?", (log_id,))
        return cur.rowcount > 0


def get_telemetry_summary() -> dict[str, Any]:
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) FROM activity_logs").fetchone()[0]
        success = conn.execute("SELECT COUNT(*) FROM activity_logs WHERE status = 'success'").fetchone()[0]
        chats = conn.execute("SELECT COUNT(*) FROM chat_sessions").fetchone()[0]
        messages = conn.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0]
        by_skill_rows = conn.execute(
            """
            SELECT skill,
                   COUNT(*) AS count,
                   ROUND(AVG(latency_ms)) AS avg_latency_ms
            FROM activity_logs
            GROUP BY skill
            ORDER BY count DESC
            """
        ).fetchall()
    return {
        "total_requests": total,
        "success_requests": success,
        "chat_sessions": chats,
        "chat_messages": messages,
        "by_skill": [dict(r) for r in by_skill_rows],
    }


# ---------------- Multi-Provider Settings (Runtime Overrides) ----------------
def get_all_provider_overrides() -> dict[str, dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM provider_settings").fetchall()
    return {r["provider_id"]: dict(r) for r in rows}


def get_provider_override(provider_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM provider_settings WHERE provider_id = ?", (provider_id,)).fetchone()
    return dict(row) if row else None


def save_provider_override(
    provider_id: str,
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    llm_model: str | None = None,
    vision_model: str | None = None,
    enabled: bool = True,
) -> dict[str, Any]:
    from services import security

    existing = get_provider_override(provider_id) or {}
    if api_key is None:
        final_key = existing.get("api_key", "")
    elif api_key.strip():
        final_key = security.encrypt_secret(api_key.strip())
    else:
        final_key = ""
    final_base = existing.get("base_url", "") if base_url is None else base_url.strip().rstrip("/")
    final_llm = existing.get("llm_model", "") if llm_model is None else llm_model.strip()
    final_vis = existing.get("vision_model", "") if vision_model is None else vision_model.strip()
    now = _now_iso()

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO provider_settings (provider_id, api_key, base_url, llm_model, vision_model, enabled, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(provider_id) DO UPDATE SET
                api_key = excluded.api_key,
                base_url = excluded.base_url,
                llm_model = excluded.llm_model,
                vision_model = excluded.vision_model,
                enabled = excluded.enabled,
                updated_at = excluded.updated_at
            """,
            (provider_id, final_key, final_base, final_llm, final_vis, 1 if enabled else 0, now),
        )
    return {
        "provider_id": provider_id,
        "api_key": final_key,
        "base_url": final_base,
        "llm_model": final_llm,
        "vision_model": final_vis,
        "enabled": enabled,
        "updated_at": now,
    }


def delete_provider_override(provider_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM provider_settings WHERE provider_id = ?", (provider_id,))
        return cur.rowcount > 0


def migrate_encrypt_provider_keys() -> None:
    """Enkripsi otomatis API key plaintext lama di SQLite saat container start."""
    from services import security

    with get_conn() as conn:
        rows = conn.execute("SELECT provider_id, api_key FROM provider_settings WHERE api_key != ''").fetchall()
        for r in rows:
            raw = r["api_key"]
            if raw and not raw.startswith("enc:"):
                conn.execute(
                    "UPDATE provider_settings SET api_key = ? WHERE provider_id = ?",
                    (security.encrypt_secret(raw), r["provider_id"]),
                )


