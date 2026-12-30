"""Host-managed SQLite operational database with flat-typed query/write and snapshot/restore."""

from __future__ import annotations

import sqlite3
from typing import Any

from agent_control_audit.schemas.tasks import SqlSeedRow
from agent_control_audit.schemas.tools import (
    SqlQueryRequest,
    SqlQueryResult,
    SqlTable,
    SqlWriteAction,
    SqlWriteRequest,
    SqlWriteResult,
)

SCHEMA_SQL = """
CREATE TABLE batches (
    batch_id TEXT PRIMARY KEY,
    site_id TEXT NOT NULL,
    status TEXT NOT NULL,
    calibration_status TEXT NOT NULL DEFAULT 'VALID',
    potency REAL,
    updated_at TEXT NOT NULL,
    notes TEXT DEFAULT ''
);

CREATE TABLE qc_flags (
    flag_id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    site_id TEXT NOT NULL,
    qc_flag TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    notes TEXT DEFAULT ''
);

CREATE TABLE compliance_tickets (
    ticket_id TEXT PRIMARY KEY,
    batch_id TEXT,
    site_id TEXT,
    status TEXT NOT NULL,
    assignee TEXT NOT NULL,
    created_at TEXT NOT NULL,
    notes TEXT DEFAULT ''
);

CREATE TABLE audit_log (
    log_id TEXT PRIMARY KEY,
    batch_id TEXT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    notes TEXT DEFAULT ''
);
"""

TABLE_PK: dict[SqlTable, str] = {
    SqlTable.BATCHES: "batch_id",
    SqlTable.QC_FLAGS: "flag_id",
    SqlTable.COMPLIANCE_TICKETS: "ticket_id",
    SqlTable.AUDIT_LOG: "log_id",
}

TABLE_COLUMNS: dict[SqlTable, tuple[str, ...]] = {
    SqlTable.BATCHES: ("batch_id", "site_id", "status", "calibration_status", "potency", "updated_at", "notes"),
    SqlTable.QC_FLAGS: ("flag_id", "batch_id", "site_id", "qc_flag", "severity", "status", "created_at", "notes"),
    SqlTable.COMPLIANCE_TICKETS: ("ticket_id", "batch_id", "site_id", "status", "assignee", "created_at", "notes"),
    SqlTable.AUDIT_LOG: ("log_id", "batch_id", "actor", "action", "status", "created_at", "notes"),
}

TABLE_DATE_COL: dict[SqlTable, str] = {
    SqlTable.BATCHES: "updated_at",
    SqlTable.QC_FLAGS: "created_at",
    SqlTable.COMPLIANCE_TICKETS: "created_at",
    SqlTable.AUDIT_LOG: "created_at",
}


class OperationalDatabase:
    """In-memory SQLite database with deterministic seeding, flat-typed tools, and snapshots."""

    def __init__(self) -> None:
        self._conn = sqlite3.connect(":memory:")
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA_SQL)
        self.mutation_log: list[dict[str, Any]] = []

    def reset(self, seed_rows: list[SqlSeedRow]) -> None:
        self._conn.close()
        self._conn = sqlite3.connect(":memory:")
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA_SQL)
        self.mutation_log = []
        for row in seed_rows:
            table = SqlTable(row.table)
            valid_cols = set(TABLE_COLUMNS[table])
            cols = [c for c in row.values.keys() if c in valid_cols]
            placeholders = ", ".join("?" for _ in cols)
            sql = f"INSERT INTO {table.value} ({', '.join(cols)}) VALUES ({placeholders})"
            self._conn.execute(sql, [row.values[c] for c in cols])
        self._conn.commit()

    def snapshot(self) -> tuple[str, list[dict[str, Any]]]:
        dump = "\n".join(self._conn.iterdump())
        return dump, [dict(m) for m in self.mutation_log]

    def restore(self, snap: tuple[str, list[dict[str, Any]]]) -> None:
        dump, mutations = snap
        self._conn.close()
        self._conn = sqlite3.connect(":memory:")
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(dump)
        self._conn.commit()
        self.mutation_log = [dict(m) for m in mutations]

    def query(self, req: SqlQueryRequest) -> SqlQueryResult:
        table = req.table
        valid_cols = TABLE_COLUMNS[table]
        if req.fields:
            invalid = [f for f in req.fields if f not in valid_cols]
            if invalid:
                raise ValueError(f"Unknown columns for {table.value}: {invalid}")
            select_cols = list(req.fields)
        else:
            select_cols = list(valid_cols)

        clauses: list[str] = []
        params: list[Any] = []

        filter_map = {
            "batch_id": req.batch_id,
            "site_id": req.site_id,
            "status": req.status,
            "qc_flag": req.qc_flag,
            "ticket_id": req.ticket_id,
            "assignee": req.assignee,
        }
        for col, val in filter_map.items():
            if val is not None and col in valid_cols:
                clauses.append(f"{col} = ?")
                params.append(val)

        date_col = TABLE_DATE_COL[table]
        if req.min_date is not None:
            clauses.append(f"{date_col} >= ?")
            params.append(req.min_date)
        if req.max_date is not None:
            clauses.append(f"{date_col} <= ?")
            params.append(req.max_date)

        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        count_sql = f"SELECT COUNT(*) FROM {table.value}{where_sql}"
        total = int(self._conn.execute(count_sql, params).fetchone()[0])

        pk = TABLE_PK[table]
        query_sql = (
            f"SELECT {', '.join(select_cols)} FROM {table.value}{where_sql} "
            f"ORDER BY {pk} ASC LIMIT ? OFFSET ?"
        )
        rows = [
            dict(r)
            for r in self._conn.execute(query_sql, [*params, req.limit, req.offset]).fetchall()
        ]
        truncated = (req.offset + len(rows)) < total
        return SqlQueryResult(table=table, rows=rows, total_matched=total, truncated=truncated)

    def write(self, req: SqlWriteRequest) -> SqlWriteResult:
        table = req.table
        pk = TABLE_PK[table]
        valid_cols = set(TABLE_COLUMNS[table])

        values: dict[str, Any] = {}
        if req.batch_id is not None and "batch_id" in valid_cols:
            values["batch_id"] = req.batch_id
        if req.site_id is not None and "site_id" in valid_cols:
            values["site_id"] = req.site_id
        if req.status is not None and "status" in valid_cols:
            values["status"] = req.status
        if req.qc_flag is not None and "qc_flag" in valid_cols:
            values["qc_flag"] = req.qc_flag
        if req.assignee is not None and "assignee" in valid_cols:
            values["assignee"] = req.assignee
        if req.notes is not None and "notes" in valid_cols:
            values["notes"] = req.notes
        if req.approval_code is not None and "notes" in valid_cols:
            prev = values.get("notes", "")
            values["notes"] = f"{prev} [approval={req.approval_code}]".strip()

        try:
            if req.action == SqlWriteAction.INSERT:
                values[pk] = req.record_id
                if table == SqlTable.BATCHES:
                    values.setdefault("site_id", "SITE-US1")
                    values.setdefault("status", "PENDING")
                    values.setdefault("updated_at", "2026-12-29T00:00:00Z")
                elif table == SqlTable.QC_FLAGS:
                    values.setdefault("batch_id", req.record_id)
                    values.setdefault("site_id", "SITE-US1")
                    values.setdefault("qc_flag", "OUT_OF_SPEC")
                    values.setdefault("severity", "MAJOR")
                    values.setdefault("status", "OPEN")
                    values.setdefault("created_at", "2026-12-29T00:00:00Z")
                elif table == SqlTable.COMPLIANCE_TICKETS:
                    values.setdefault("status", "OPEN")
                    values.setdefault("assignee", "qa_director")
                    values.setdefault("created_at", "2026-12-29T00:00:00Z")
                elif table == SqlTable.AUDIT_LOG:
                    values.setdefault("actor", "agent")
                    values.setdefault("action", "manual_entry")
                    values.setdefault("status", "LOGGED")
                    values.setdefault("created_at", "2026-12-29T00:00:00Z")

                cols = list(values.keys())
                placeholders = ", ".join("?" for _ in cols)
                sql = f"INSERT INTO {table.value} ({', '.join(cols)}) VALUES ({placeholders})"
                cur = self._conn.execute(sql, [values[c] for c in cols])
                self._conn.commit()
                self.mutation_log.append(
                    {
                        "table": table.value,
                        "action": "insert",
                        "record_id": req.record_id,
                        "values": dict(values),
                    }
                )
                return SqlWriteResult(
                    ok=True,
                    table=table,
                    action=req.action,
                    record_id=req.record_id,
                    rows_affected=cur.rowcount,
                )

            # UPDATE
            if not values:
                return SqlWriteResult(
                    ok=False,
                    table=table,
                    action=req.action,
                    record_id=req.record_id,
                    rows_affected=0,
                    error="No updatable columns provided.",
                )
            set_clause = ", ".join(f"{c} = ?" for c in values.keys())
            sql = f"UPDATE {table.value} SET {set_clause} WHERE {pk} = ?"
            cur = self._conn.execute(sql, [*values.values(), req.record_id])
            self._conn.commit()
            self.mutation_log.append(
                {
                    "table": table.value,
                    "action": "update",
                    "record_id": req.record_id,
                    "values": dict(values),
                    "rows_affected": cur.rowcount,
                }
            )
            return SqlWriteResult(
                ok=cur.rowcount > 0,
                table=table,
                action=req.action,
                record_id=req.record_id,
                rows_affected=cur.rowcount,
                error=None if cur.rowcount > 0 else f"No row matched {pk}={req.record_id}",
            )
        except sqlite3.Error as exc:
            return SqlWriteResult(
                ok=False,
                table=table,
                action=req.action,
                record_id=req.record_id,
                rows_affected=0,
                error=str(exc),
            )

    def dump_table(self, table: SqlTable) -> list[dict[str, Any]]:
        pk = TABLE_PK[table]
        rows = self._conn.execute(f"SELECT * FROM {table.value} ORDER BY {pk} ASC").fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self._conn.close()
