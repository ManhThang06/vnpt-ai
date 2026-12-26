"""SHA-256 hash-chained audit trail helpers for SafePay Enterprise."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

GENESIS_HASH = "GENESIS_00000000000000000000000000000000000000000000000000000000"


def _compute_hash(
    prev_hash: str, action: str, entity_type: str, entity_id: str, diff_json: str, created_at: str
) -> str:
    payload = f"{prev_hash}|{action}|{entity_type}|{entity_id}|{diff_json}|{created_at}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_audit_log(
    conn: sqlite3.Connection,
    org_id: str,
    actor_id: str,
    actor_role: str,
    action: str,
    entity_type: str,
    entity_id: str,
    diff_obj: dict[str, Any] | None = None,
) -> dict[str, Any]:
    row = conn.execute(
        "SELECT entry_hash FROM audit_logs WHERE org_id = ? ORDER BY log_id DESC LIMIT 1",
        (org_id,),
    ).fetchone()
    prev_hash = row["entry_hash"] if row else GENESIS_HASH
    created_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    diff_json = json.dumps(diff_obj or {}, ensure_ascii=False, sort_keys=True)
    entry_hash = _compute_hash(prev_hash, action, entity_type, entity_id, diff_json, created_at)
    cur = conn.execute(
        """
        INSERT INTO audit_logs (
            org_id, actor_id, actor_role, action, entity_type, entity_id,
            diff_json, prev_hash, entry_hash, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (org_id, actor_id, actor_role, action, entity_type, entity_id, diff_json, prev_hash, entry_hash, created_at),
    )
    return {
        "log_id": cur.lastrowid,
        "org_id": org_id,
        "actor_id": actor_id,
        "actor_role": actor_role,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "diff_json": diff_json,
        "prev_hash": prev_hash,
        "entry_hash": entry_hash,
        "created_at": created_at,
    }


def verify_audit_chain(conn: sqlite3.Connection, org_id: str) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT log_id, action, entity_type, entity_id, diff_json, prev_hash, entry_hash, created_at
        FROM audit_logs
        WHERE org_id = ?
        ORDER BY log_id ASC
        """,
        (org_id,),
    ).fetchall()
    expected_prev = GENESIS_HASH
    verified = 0
    for row in rows:
        actual = _compute_hash(
            row["prev_hash"],
            row["action"],
            row["entity_type"],
            row["entity_id"],
            row["diff_json"],
            row["created_at"],
        )
        if row["prev_hash"] != expected_prev or row["entry_hash"] != actual:
            return {
                "chain_valid": False,
                "total_entries": len(rows),
                "verified_entries": verified,
                "broken_log_id": row["log_id"],
                "head_hash": expected_prev,
                "message_vi": f"Phát hiện sai lệch chuỗi kiểm toán tại bản ghi #{row['log_id']}.",
            }
        expected_prev = row["entry_hash"]
        verified += 1
    return {
        "chain_valid": True,
        "total_entries": len(rows),
        "verified_entries": verified,
        "broken_log_id": None,
        "head_hash": expected_prev if rows else GENESIS_HASH,
        "message_vi": f"Chuỗi kiểm toán SHA-256 hợp lệ 100% ({verified}/{len(rows)} bản ghi đã xác minh).",
    }
