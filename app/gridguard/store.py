"""Relational persistence for dispatch decisions.

When PGHOST is configured this talks to a real PostgreSQL server
through the pg8000 DB-API driver: one short lived connection per
operation, parameterized SQL throughout, and cursor plus connection
closed in finally blocks. Without a host it falls back to an in
process dictionary with the same interface for offline unit tests
and the bench. The fallback never engages when a host is set; a
failed live connection is an error, not a silent downgrade.
"""

from .errors import StoreError
from .retry import RetryPolicy, call_with_retry
from .serialization import dumps_canonical, loads_json

UPSERT_SQL = """
INSERT INTO dispatch_decisions (
    order_id, feeder_id, status, reason, setpoint_mw, valid_from,
    operator_redacted, payload)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
ON CONFLICT (order_id) DO UPDATE SET
    feeder_id = EXCLUDED.feeder_id,
    status = EXCLUDED.status,
    reason = EXCLUDED.reason,
    setpoint_mw = EXCLUDED.setpoint_mw,
    valid_from = EXCLUDED.valid_from,
    operator_redacted = EXCLUDED.operator_redacted,
    payload = EXCLUDED.payload,
    updated_at = now()
"""

SELECT_SQL = "SELECT payload FROM dispatch_decisions WHERE order_id = %s"
COUNT_SQL = "SELECT count(*) FROM dispatch_decisions"
RUN_SQL = "INSERT INTO dispatch_runs (summary) VALUES (%s::jsonb)"
TABLES_SQL = ("SELECT table_name FROM information_schema.tables "
              "WHERE table_schema = 'public' ORDER BY table_name")


def _merged_rows(decisions, audit):
    """Join decision and audit rows into stored payload rows."""
    audit_by_id = {row.get("order_id"): row for row in audit or []}
    merged = []
    for decision in decisions or []:
        row = dict(decision)
        audit_row = audit_by_id.get(decision.get("order_id")) or {}
        row["operator_redacted"] = audit_row.get("operator_redacted")
        merged.append(row)
    return merged


def _row_params(row):
    return (
        row.get("order_id"), row.get("feeder_id"), row.get("status"),
        row.get("reason"), row.get("setpoint_mw"), row.get("valid_from"),
        row.get("operator_redacted"), dumps_canonical(row),
    )


class PostgresStore:
    """Live store backed by pg8000.dbapi connections."""

    def __init__(self, settings):
        self._settings = settings

    def _connect(self):
        import pg8000.dbapi

        s = self._settings
        return call_with_retry(
            lambda: pg8000.dbapi.connect(
                host=s.pg_host, port=s.pg_port, database=s.pg_database,
                user=s.pg_user, password=s.pg_password),
            RetryPolicy(attempts=5, base_delay_s=0.2))

    def ping(self):
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT 1")
                row = cursor.fetchone()
                return bool(row) and row[0] == 1
            finally:
                cursor.close()
        finally:
            conn.close()

    def upsert_decisions(self, decisions, audit):
        rows = _merged_rows(decisions, audit)
        if not rows:
            return 0
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                for row in rows:
                    cursor.execute(UPSERT_SQL, _row_params(row))
                conn.commit()
            except Exception as exc:
                conn.rollback()
                raise StoreError(str(exc))
            finally:
                cursor.close()
        finally:
            conn.close()
        return len(rows)

    def record_run(self, summary):
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(RUN_SQL, (dumps_canonical(summary),))
                conn.commit()
            except Exception as exc:
                conn.rollback()
                raise StoreError(str(exc))
            finally:
                cursor.close()
        finally:
            conn.close()
        return True

    def get_decision(self, order_id):
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(SELECT_SQL, (order_id,))
                row = cursor.fetchone()
            finally:
                cursor.close()
        finally:
            conn.close()
        if not row:
            return None
        payload = row[0]
        return payload if isinstance(payload, dict) else loads_json(payload)

    def count_decisions(self):
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(COUNT_SQL)
                row = cursor.fetchone()
            finally:
                cursor.close()
        finally:
            conn.close()
        return int(row[0]) if row else 0

    def table_names(self):
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(TABLES_SQL)
                rows = cursor.fetchall()
            finally:
                cursor.close()
        finally:
            conn.close()
        return [row[0] for row in rows]


class MemoryStore:
    """In process store with the live interface, offline only."""

    def __init__(self):
        self._rows = {}
        self._runs = []

    def ping(self):
        return True

    def upsert_decisions(self, decisions, audit):
        rows = _merged_rows(decisions, audit)
        for row in rows:
            self._rows[row.get("order_id")] = row
        return len(rows)

    def record_run(self, summary):
        self._runs.append(dict(summary))
        return True

    def get_decision(self, order_id):
        row = self._rows.get(order_id)
        return dict(row) if row else None

    def count_decisions(self):
        return len(self._rows)

    def table_names(self):
        return ["dispatch_decisions", "dispatch_runs"]


def build_store(settings):
    """Return the live store when a host is set, else the fallback."""
    if settings.live_store:
        return PostgresStore(settings)
    return MemoryStore()
