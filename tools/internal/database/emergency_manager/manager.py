"""Standalone SQLite maintenance helpers for the hotel database."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import sqlite3
import time
import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


APP_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = APP_DIR.parents[3]
DEFAULT_DATABASE_PATH = REPOSITORY_ROOT / "db.sqlite3"
RUNTIME_DIR = APP_DIR / "runtime"
BACKUP_DIR = RUNTIME_DIR / "backups"
AUDIT_PATH = RUNTIME_DIR / "db_manager_audit.sqlite3"

SECRET_SETTING_KEYS = frozenset({"admin_pin_hash", "staff_pin_hash"})
PURGE_ALL_BLOCKED_TABLES = frozenset(
    {"core_hotelsettings", "django_migrations", "django_content_type"}
)


class ManagerError(Exception):
    """An error that is safe to display in the emergency manager."""


class ManagedConnection(sqlite3.Connection):
    """Commit or roll back on context exit, then release the SQLite handle."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


@dataclass(frozen=True)
class TableInfo:
    name: str
    label: str
    group: str
    columns: list[dict[str, Any]]
    primary_key: str
    row_count: int
    hidden_count: int
    can_soft_delete: bool
    can_purge_all: bool


def quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def pin_hash(pin: str) -> str:
    return hashlib.sha256(f"hotel-pin-{pin}".encode()).hexdigest()


def json_value(value: Any) -> Any:
    if isinstance(value, bytes):
        return {
            "__type__": "base64",
            "value": base64.b64encode(value).decode("ascii"),
        }
    if isinstance(value, (str, int, float, bool)) or value is None:
        if isinstance(value, float) and not math.isfinite(value):
            return str(value)
        return value
    return str(value)


class AuditStore:
    def __init__(self, path: Path = AUDIT_PATH):
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, factory=ManagedConnection)
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS emergency_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                action TEXT NOT NULL,
                table_name TEXT NOT NULL,
                record_ids TEXT NOT NULL,
                changed_fields TEXT NOT NULL,
                backup_path TEXT NOT NULL,
                record_count INTEGER NOT NULL
            )
            """
        )
        return connection

    def log(
        self,
        action: str,
        table: str,
        record_ids: list[Any],
        changed_fields: list[str],
        backup_path: Path,
        record_count: int,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO emergency_actions (
                    created_at, action, table_name, record_ids,
                    changed_fields, backup_path, record_count
                ) VALUES (datetime('now'), ?, ?, ?, ?, ?, ?)
                """,
                (
                    action,
                    table,
                    json.dumps(record_ids, ensure_ascii=True),
                    json.dumps(changed_fields, ensure_ascii=True),
                    str(backup_path),
                    record_count,
                ),
            )

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT * FROM emergency_actions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]


class DatabaseManager:
    def __init__(
        self,
        database_path: Path | str = DEFAULT_DATABASE_PATH,
        backup_dir: Path = BACKUP_DIR,
        audit_store: AuditStore | None = None,
    ):
        self.database_path = Path(database_path).expanduser().resolve()
        self.backup_dir = Path(backup_dir).resolve()
        self.audit = audit_store or AuditStore()

    def validate_database(self) -> None:
        if not self.database_path.exists():
            raise ManagerError(f"Database not found: {self.database_path}")
        try:
            with self.connect() as connection:
                connection.execute("SELECT 1").fetchone()
                if not self._table_names(connection):
                    raise ManagerError("The selected SQLite database has no tables.")
        except sqlite3.Error as exc:
            raise ManagerError(f"Unable to open the SQLite database: {exc}") from exc

    def connect(self) -> sqlite3.Connection:
        try:
            connection = sqlite3.connect(
                self.database_path, timeout=20, factory=ManagedConnection
            )
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 20000")
            return connection
        except sqlite3.Error as exc:
            raise ManagerError(f"Unable to connect to the database: {exc}") from exc

    def verify_admin_pin(self, pin: str) -> bool:
        if not pin or len(pin) != 4 or not pin.isdigit():
            return False
        try:
            with self.connect() as connection:
                names = self._table_names(connection)
                if "core_hotelsettings" not in names:
                    return False
                row = connection.execute(
                    "SELECT value FROM core_hotelsettings WHERE key = ?",
                    ("admin_pin_hash",),
                ).fetchone()
        except (ManagerError, sqlite3.Error):
            return False
        stored = row["value"] if row else ""
        return bool(stored) and hmac.compare_digest(stored, pin_hash(pin))

    def _table_names(self, connection: sqlite3.Connection) -> list[str]:
        rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()
        return [row["name"] for row in rows]

    def table_names(self) -> list[str]:
        with self.connect() as connection:
            return self._table_names(connection)

    @staticmethod
    def _table_label(name: str) -> str:
        labels = {
            "core_bill": "GST Bills / Bill History",
            "core_billitem": "Bill Items",
            "core_gstrate": "GST Rates",
            "core_menuitem": "Menu Items",
            "core_menucategory": "Menu Categories",
            "core_hotelsettings": "Hotel Templates & Settings",
        }
        if name in labels:
            return labels[name]
        prefix = "Hotel "
        if name.startswith("core_"):
            name = name.removeprefix("core_")
        elif name.startswith("apps_"):
            prefix = "Assistant "
            name = name.removeprefix("apps_").replace("_", " ")
        elif name.startswith("django_"):
            prefix = "Django "
            name = name.removeprefix("django_")
        elif name.startswith("auth_"):
            prefix = "Django Auth "
            name = name.removeprefix("auth_")
        return prefix + name.replace("_", " ").title()

    @staticmethod
    def _group_for(name: str) -> str:
        if name in {"core_bill", "core_billitem", "core_gstrate"}:
            return "Billing & GST"
        if name.startswith("core_menu"):
            return "Menu"
        if name == "core_hotelsettings":
            return "Templates & Settings"
        if name.startswith("core_room") or name == "core_upcomingbooking":
            return "Rooms"
        if name.startswith("core_party"):
            return "Parties"
        if name.startswith("core_order"):
            return "Restaurant Orders"
        if name.startswith("apps_"):
            return "Assistant"
        if name.startswith(("django_", "auth_")):
            return "Framework"
        if name.startswith("core_"):
            return "Other Hotel Data"
        return "Other SQLite Tables"

    def _columns(self, connection: sqlite3.Connection, table: str) -> list[dict[str, Any]]:
        rows = connection.execute(f"PRAGMA table_info({quote_identifier(table)})").fetchall()
        columns = []
        for row in rows:
            columns.append(
                {
                    "name": row["name"],
                    "type": row["type"] or "",
                    "not_null": bool(row["notnull"]),
                    "default": row["dflt_value"],
                    "primary_key": bool(row["pk"]),
                }
            )
        if not columns:
            raise ManagerError(f"Unknown or empty table: {table}")
        return columns

    def table_schema(self, table: str) -> dict[str, Any]:
        with self.connect() as connection:
            names = self._table_names(connection)
            if table not in names:
                raise ManagerError(f"Unknown table: {table}")
            columns = self._columns(connection, table)
            primary_keys = [column["name"] for column in columns if column["primary_key"]]
            if len(primary_keys) != 1:
                raise ManagerError(f"Table {table} does not have a single-column primary key.")
            foreign_keys = [
                {
                    "from": row["from"],
                    "table": row["table"],
                    "to": row["to"],
                    "on_update": row["on_update"],
                    "on_delete": row["on_delete"],
                }
                for row in connection.execute(
                    f"PRAGMA foreign_key_list({quote_identifier(table)})"
                ).fetchall()
            ]
            indexes = []
            for index in connection.execute(
                f"PRAGMA index_list({quote_identifier(table)})"
            ).fetchall():
                index_columns = [
                    row["name"]
                    for row in connection.execute(
                        f"PRAGMA index_info({quote_identifier(index['name'])})"
                    ).fetchall()
                ]
                indexes.append(
                    {
                        "name": index["name"],
                        "unique": bool(index["unique"]),
                        "origin": index["origin"],
                        "partial": bool(index["partial"]),
                        "columns": index_columns,
                    }
                )
            create_sql = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table,),
            ).fetchone()["sql"]
            row_count = connection.execute(
                f"SELECT COUNT(*) AS total FROM {quote_identifier(table)}"
            ).fetchone()["total"]
            hidden_count = 0
            if any(column["name"] == "is_deleted" for column in columns):
                hidden_count = connection.execute(
                    f"SELECT COUNT(*) AS total FROM {quote_identifier(table)} "
                    "WHERE is_deleted = 1"
                ).fetchone()["total"]
            return {
                "name": table,
                "label": self._table_label(table),
                "group": self._group_for(table),
                "columns": columns,
                "primary_key": primary_keys[0],
                "foreign_keys": foreign_keys,
                "indexes": indexes,
                "create_sql": create_sql or "",
                "row_count": row_count,
                "hidden_count": hidden_count,
                "can_soft_delete": hidden_count >= 0
                and any(column["name"] == "is_deleted" for column in columns),
                "can_purge_all": table not in PURGE_ALL_BLOCKED_TABLES,
            }

    def tables(self) -> list[TableInfo]:
        schemas = [self.table_schema(name) for name in self.table_names()]
        return [
            TableInfo(
                name=schema["name"],
                label=schema["label"],
                group=schema["group"],
                columns=schema["columns"],
                primary_key=schema["primary_key"],
                row_count=schema["row_count"],
                hidden_count=schema["hidden_count"],
                can_soft_delete=schema["can_soft_delete"],
                can_purge_all=schema["can_purge_all"],
            )
            for schema in schemas
        ]

    def records(
        self,
        table: str,
        query: str = "",
        state: str = "all",
        page: int = 1,
        page_size: int = 40,
    ) -> dict[str, Any]:
        schema = self.table_schema(table)
        columns = schema["columns"]
        if page < 1 or not 1 <= page_size <= 100:
            raise ManagerError("Page or page size is invalid.")
        where = []
        parameters: list[Any] = []
        if query:
            text_columns = [
                column["name"]
                for column in columns
                if any(token in column["type"].upper() for token in ("CHAR", "TEXT"))
            ]
            if text_columns:
                where.append(
                    "("
                    + " OR ".join(
                        f"{quote_identifier(column)} LIKE ? ESCAPE '\\'"
                        for column in text_columns
                    )
                    + ")"
                )
                escaped = (
                    query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                )
                parameters.extend(f"%{escaped}%" for _ in text_columns)
        if schema["can_soft_delete"] and state in {"active", "hidden"}:
            where.append("is_deleted = ?")
            parameters.append(1 if state == "hidden" else 0)
        where_sql = " WHERE " + " AND ".join(where) if where else ""
        with self.connect() as connection:
            count = connection.execute(
                f"SELECT COUNT(*) AS total FROM {quote_identifier(table)}{where_sql}",
                parameters,
            ).fetchone()["total"]
            offset = (page - 1) * page_size
            rows = connection.execute(
                f"SELECT * FROM {quote_identifier(table)}{where_sql} "
                f"ORDER BY {quote_identifier(schema['primary_key'])} DESC "
                "LIMIT ? OFFSET ?",
                [*parameters, page_size, offset],
            ).fetchall()
        records = []
        for row in rows:
            record = {key: json_value(row[key]) for key in row.keys()}
            if table == "core_hotelsettings" and record.get("key") in SECRET_SETTING_KEYS:
                record["value"] = "•••• protected ••••"
            records.append(record)
        return {
            "records": records,
            "page": page,
            "page_size": page_size,
            "count": count,
            "pages": max(1, math.ceil(count / page_size)),
            "schema": schema,
        }

    def record(self, table: str, record_id: Any) -> dict[str, Any]:
        schema = self.table_schema(table)
        with self.connect() as connection:
            row = connection.execute(
                f"SELECT * FROM {quote_identifier(table)} "
                f"WHERE {quote_identifier(schema['primary_key'])} = ?",
                (record_id,),
            ).fetchone()
        if row is None:
            raise ManagerError("Record not found.")
        if table == "core_hotelsettings" and row["key"] in SECRET_SETTING_KEYS:
            raise ManagerError("PIN hash settings are protected.")
        return {key: json_value(row[key]) for key in row.keys()}

    def _is_protected_setting(
        self, table: str, connection: sqlite3.Connection, record_id: Any
    ) -> bool:
        if table != "core_hotelsettings" or record_id in (None, ""):
            return False
        row = connection.execute(
            "SELECT key FROM core_hotelsettings WHERE id = ?", (record_id,)
        ).fetchone()
        return bool(row and row["key"] in SECRET_SETTING_KEYS)

    @staticmethod
    def _coerce_value(column: dict[str, Any], value: Any) -> Any:
        if value is None or value == "":
            column_type = column["type"].upper()
            if not column["not_null"]:
                return None
            if any(token in column_type for token in ("CHAR", "TEXT", "CLOB")) or not column_type:
                return ""
            raise ManagerError(f"{column['name']} is required.")
        if isinstance(value, dict) and value.get("__type__") == "base64":
            try:
                return base64.b64decode(value.get("value", ""), validate=True)
            except ValueError as exc:
                raise ManagerError(f"{column['name']} contains invalid base64 data.") from exc
        column_type = column["type"].upper()
        if "INT" in column_type:
            if isinstance(value, bool):
                return int(value)
            try:
                return int(str(value).strip())
            except ValueError as exc:
                raise ManagerError(f"{column['name']} must be an integer.") from exc
        if any(token in column_type for token in ("REAL", "FLOA", "DOUB")):
            try:
                result = float(str(value).strip())
            except ValueError as exc:
                raise ManagerError(f"{column['name']} must be a number.") from exc
            if not math.isfinite(result):
                raise ManagerError(f"{column['name']} must be finite.")
            return result
        if "DECIMAL" in column_type or "NUMERIC" in column_type:
            try:
                result = Decimal(str(value).strip())
            except InvalidOperation as exc:
                raise ManagerError(f"{column['name']} must be a decimal number.") from exc
            if not result.is_finite():
                raise ManagerError(f"{column['name']} must be finite.")
            return str(value)
        return str(value)

    def _create_backup(self, reason: str) -> Path:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        safe_reason = "".join(
            character if character.isalnum() or character in "-_" else "_"
            for character in reason
        )[:40]
        target = self.backup_dir / (
            f"{self.database_path.name}.{stamp}.{uuid.uuid4().hex[:8]}.{safe_reason}.sqlite3"
        )
        source = self.connect()
        destination = None
        complete = False
        try:
            destination = sqlite3.connect(target, factory=ManagedConnection)
            source.backup(destination)
            destination.commit()
            complete = True
        except sqlite3.Error as exc:
            raise ManagerError(f"Unable to create a safety backup: {exc}") from exc
        finally:
            source.close()
            if destination is not None:
                destination.close()
            if not complete and target.exists():
                target.unlink()
        return target

    def save_record(
        self, table: str, record_id: Any, values: dict[str, Any]
    ) -> dict[str, Any]:
        schema = self.table_schema(table)
        if not isinstance(values, dict):
            raise ManagerError("Record values must be an object.")
        editable_columns = {
            column["name"]: column
            for column in schema["columns"]
            if column["name"] != schema["primary_key"]
        }
        unknown = set(values) - set(editable_columns)
        if unknown:
            raise ManagerError(f"Unsupported fields: {', '.join(sorted(unknown))}")
        converted = {
            name: self._coerce_value(editable_columns[name], value)
            for name, value in values.items()
        }
        with self.connect() as connection:
            if self._is_protected_setting(table, connection, record_id):
                raise ManagerError("PIN hashes are managed only from Hotel Settings.")
            if (
                table == "core_hotelsettings"
                and str(converted.get("key", "")).strip() in SECRET_SETTING_KEYS
            ):
                raise ManagerError("PIN hashes cannot be created or changed here.")
            if record_id not in (None, "", 0):
                exists = connection.execute(
                    f"SELECT 1 FROM {quote_identifier(table)} "
                    f"WHERE {quote_identifier(schema['primary_key'])} = ?",
                    (record_id,),
                ).fetchone()
                if not exists:
                    raise ManagerError("Record not found.")
            if not converted:
                raise ManagerError("No fields were supplied.")

        backup = self._create_backup(f"save-{table}")
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            if record_id in (None, "", 0):
                names = list(converted)
                connection.execute(
                    f"INSERT INTO {quote_identifier(table)} "
                    f"({', '.join(quote_identifier(name) for name in names)}) "
                    f"VALUES ({', '.join('?' for _ in names)})",
                    list(converted.values()),
                )
                record_id = connection.execute("SELECT last_insert_rowid()").fetchone()[0]
                action = "create"
            else:
                names = list(converted)
                result = connection.execute(
                    f"UPDATE {quote_identifier(table)} SET "
                    + ", ".join(f"{quote_identifier(name)} = ?" for name in names)
                    + f" WHERE {quote_identifier(schema['primary_key'])} = ?",
                    [*converted.values(), record_id],
                )
                if result.rowcount != 1:
                    raise ManagerError("Record update did not affect exactly one row.")
                action = "update"
            self.audit.log(action, table, [record_id], list(converted), backup, 1)
            connection.commit()
        except (sqlite3.Error, ManagerError) as exc:
            connection.rollback()
            if isinstance(exc, ManagerError):
                raise
            raise ManagerError(f"Database change failed: {exc}") from exc
        finally:
            connection.close()
        return {"record_id": record_id, "backup": str(backup)}

    @staticmethod
    def _record_ids(record_ids: Any) -> list[Any]:
        if record_ids is None:
            return []
        if not isinstance(record_ids, list):
            raise ManagerError("Selected record IDs must be a list.")
        if any(
            isinstance(record_id, bool)
            or not isinstance(record_id, (str, int))
            or str(record_id) == ""
            for record_id in record_ids
        ):
            raise ManagerError("Selected record IDs must be text or integer values.")
        return list(dict.fromkeys(record_ids))

    def delete_impact(self, table: str, record_ids: list[Any]) -> list[dict[str, Any]]:
        record_ids = self._record_ids(record_ids)
        if not record_ids:
            return []
        self.table_schema(table)
        with self.connect() as connection:
            impacts = []
            for other_table in self._table_names(connection):
                for foreign_key in connection.execute(
                    f"PRAGMA foreign_key_list({quote_identifier(other_table)})"
                ).fetchall():
                    if foreign_key["table"] != table:
                        continue
                    referenced_column = foreign_key["to"] or "id"
                    if referenced_column != self.table_schema(table)["primary_key"]:
                        continue
                    placeholders = ", ".join("?" for _ in record_ids)
                    count = connection.execute(
                        f"SELECT COUNT(*) AS total FROM {quote_identifier(other_table)} "
                        f"WHERE {quote_identifier(foreign_key['from'])} IN "
                        f"({placeholders})",
                        record_ids,
                    ).fetchone()["total"]
                    if count:
                        impacts.append(
                            {
                                "table": other_table,
                                "label": self._table_label(other_table),
                                "column": foreign_key["from"],
                                "on_delete": foreign_key["on_delete"],
                                "count": count,
                            }
                        )
        return impacts

    def perform_action(
        self,
        table: str,
        action: str,
        record_ids: list[Any] | None = None,
        pin: str = "",
        confirmation: str = "",
    ) -> dict[str, Any]:
        schema = self.table_schema(table)
        record_ids = self._record_ids(record_ids)
        hidden_actions = {"purge_deleted"}
        destructive_actions = {"hard_delete", "purge_deleted", "purge_all"}
        if action not in {"soft_delete", "restore", *destructive_actions}:
            raise ManagerError("Unsupported emergency action.")
        if action in destructive_actions:
            if not self.verify_admin_pin(pin):
                raise ManagerError("The Admin PIN is invalid.")
            expected = {
                "hard_delete": "DELETE",
                "purge_deleted": "PURGE HIDDEN",
                "purge_all": f"DELETE ALL {table}",
            }[action]
            if confirmation != expected:
                raise ManagerError(f"Type {expected} exactly to continue.")
        if action in {"soft_delete", "restore", "hard_delete"} and not record_ids:
            raise ManagerError("Select at least one record.")
        if action in {"soft_delete", "restore"} and not schema["can_soft_delete"]:
            raise ManagerError("This table does not support hidden/restore operations.")
        if action in hidden_actions and not schema["can_soft_delete"]:
            raise ManagerError("This table does not have hidden records.")
        if action == "purge_all" and not schema["can_purge_all"]:
            raise ManagerError("This table cannot be purged through the manager.")

        if action == "purge_deleted":
            with self.connect() as connection:
                record_ids = [
                    row[0]
                    for row in connection.execute(
                        f"SELECT {quote_identifier(schema['primary_key'])} "
                        f"FROM {quote_identifier(table)} WHERE is_deleted = 1"
                    ).fetchall()
                ]
        elif action == "purge_all":
            with self.connect() as connection:
                record_ids = [
                    row[0]
                    for row in connection.execute(
                        f"SELECT {quote_identifier(schema['primary_key'])} "
                        f"FROM {quote_identifier(table)}"
                    ).fetchall()
                ]
        if not record_ids:
            return {"changed": 0, "ids": [], "backup": ""}

        with self.connect() as connection:
            if table == "core_hotelsettings":
                protected = [
                    record_id
                    for record_id in record_ids
                    if self._is_protected_setting(table, connection, record_id)
                ]
                if protected:
                    raise ManagerError("Admin and staff PIN hash records are protected.")

        impact = self.delete_impact(table, record_ids) if action in destructive_actions else []
        backup = self._create_backup(f"{action}-{table}")
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            placeholders = ", ".join("?" for _ in record_ids)
            if action == "soft_delete":
                result = connection.execute(
                    f"UPDATE {quote_identifier(table)} SET is_deleted = 1 "
                    f"WHERE {quote_identifier(schema['primary_key'])} IN "
                    f"({placeholders})",
                    record_ids,
                )
            elif action == "restore":
                result = connection.execute(
                    f"UPDATE {quote_identifier(table)} SET is_deleted = 0 "
                    f"WHERE {quote_identifier(schema['primary_key'])} IN "
                    f"({placeholders})",
                    record_ids,
                )
            else:
                result = connection.execute(
                    f"DELETE FROM {quote_identifier(table)} "
                    f"WHERE {quote_identifier(schema['primary_key'])} IN "
                    f"({placeholders})",
                    record_ids,
                )
            changed = result.rowcount
            if changed != len(record_ids):
                raise ManagerError(
                    f"Expected {len(record_ids)} matching records; found {changed}."
                )
            self.audit.log(action, table, record_ids, [], backup, changed)
            connection.commit()
        except (sqlite3.Error, ManagerError) as exc:
            connection.rollback()
            if isinstance(exc, ManagerError):
                raise
            raise ManagerError(f"Database action failed: {exc}") from exc
        finally:
            connection.close()
        return {
            "changed": len(record_ids),
            "ids": record_ids,
            "backup": str(backup),
            "impact": impact,
        }
