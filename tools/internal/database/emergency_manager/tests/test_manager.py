from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from manager import (  # noqa: E402
    AuditStore,
    DatabaseManager,
    ManagerError,
    pin_hash,
)


class DatabaseManagerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(self.tempdir.name)
        self.database = root / "hotel.sqlite3"
        self.backups = root / "backups"
        self.audit = root / "audit.sqlite3"
        with closing(sqlite3.connect(self.database)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.executescript(
                """
                CREATE TABLE core_hotelsettings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key VARCHAR(100) NOT NULL UNIQUE,
                    value TEXT NOT NULL
                );
                CREATE TABLE core_bill (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bill_number VARCHAR(20) NOT NULL UNIQUE,
                    customer_name VARCHAR(200) NOT NULL DEFAULT '',
                    total DECIMAL NOT NULL DEFAULT 0,
                    is_deleted INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE core_billitem (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bill_id INTEGER NOT NULL REFERENCES core_bill(id) ON DELETE CASCADE,
                    item_name_en VARCHAR(200) NOT NULL
                );
                CREATE TABLE django_migrations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    app VARCHAR(255) NOT NULL,
                    name VARCHAR(255) NOT NULL,
                    applied DATETIME NOT NULL
                );
                INSERT INTO core_hotelsettings(key, value)
                VALUES ('admin_pin_hash', '%s');
                INSERT INTO core_bill(bill_number, customer_name, total, is_deleted)
                VALUES ('B2601010001', 'Visible', 120, 0);
                INSERT INTO core_bill(bill_number, customer_name, total, is_deleted)
                VALUES ('B2601010002', 'Deleted', 240, 1);
                INSERT INTO core_billitem(bill_id, item_name_en) VALUES (2, 'Dinner');
                """
                % pin_hash("1234")
            )
            connection.commit()
        self.manager = DatabaseManager(
            self.database, self.backups, AuditStore(self.audit)
        )

    def tearDown(self):
        self.tempdir.cleanup()

    def test_schema_discovers_all_tables_and_soft_deleted_bills(self):
        schemas = {table.name: table for table in self.manager.tables()}
        self.assertEqual(
            set(schemas),
            {
                "core_bill",
                "core_billitem",
                "core_hotelsettings",
                "django_migrations",
            },
        )
        self.assertTrue(schemas["core_bill"].can_soft_delete)
        self.assertEqual(schemas["core_bill"].hidden_count, 1)
        self.assertEqual(schemas["core_bill"].label, "GST Bills / Bill History")
        self.assertFalse(schemas["django_migrations"].can_purge_all)
        bill_schema = self.manager.table_schema("core_bill")
        self.assertIn("CREATE TABLE core_bill", bill_schema["create_sql"])
        self.assertTrue(
            any(
                index["unique"] and "bill_number" in index["columns"]
                for index in bill_schema["indexes"]
            )
        )
        item_schema = self.manager.table_schema("core_billitem")
        self.assertEqual(item_schema["foreign_keys"][0]["table"], "core_bill")
        self.assertEqual(item_schema["foreign_keys"][0]["on_delete"], "CASCADE")

    def test_hidden_bill_blocks_number_until_permanent_delete(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with closing(sqlite3.connect(self.database)) as connection:
                connection.execute(
                    "INSERT INTO core_bill(bill_number, customer_name, total, is_deleted) "
                    "VALUES (?, '', 0, 0)",
                    ("B2601010002",),
                )

        impact = self.manager.delete_impact("core_bill", [2])
        self.assertEqual(impact, [{
            "table": "core_billitem",
            "label": "Bill Items",
            "column": "bill_id",
            "on_delete": "CASCADE",
            "count": 1,
        }])
        result = self.manager.perform_action(
            "core_bill", "hard_delete", [2], "1234", "DELETE"
        )
        self.assertEqual(result["changed"], 1)
        self.assertTrue(Path(result["backup"]).exists())

        with self.manager.connect() as connection:
            connection.execute(
                "INSERT INTO core_bill(bill_number, customer_name, total, is_deleted) "
                "VALUES (?, '', 0, 0)",
                ("B2601010002",),
            )
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM core_billitem WHERE bill_id = 2"
                ).fetchone()[0],
                0,
            )

    def test_purge_hidden_requires_pin_and_exact_confirmation(self):
        with self.assertRaisesRegex(ManagerError, "Admin PIN"):
            self.manager.perform_action(
                "core_bill", "purge_deleted", [], "0000", "PURGE HIDDEN"
            )
        with self.assertRaisesRegex(ManagerError, "PURGE HIDDEN"):
            self.manager.perform_action(
                "core_bill", "purge_deleted", [], "1234", "DELETE"
            )
        result = self.manager.perform_action(
            "core_bill", "purge_deleted", [], "1234", "PURGE HIDDEN"
        )
        self.assertEqual(result["changed"], 1)
        with self.manager.connect() as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM core_bill WHERE is_deleted = 1"
                ).fetchone()[0],
                0,
            )

    def test_restore_is_audited_and_does_not_require_destructive_pin(self):
        result = self.manager.perform_action("core_bill", "restore", [2])
        self.assertEqual(result["changed"], 1)
        with self.manager.connect() as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT is_deleted FROM core_bill WHERE id = 2"
                ).fetchone()[0],
                0,
            )
        audit = self.manager.audit.recent()
        self.assertEqual(audit[0]["action"], "restore")
        self.assertEqual(audit[0]["record_ids"], "[2]")

    def test_save_creates_backup_and_validates_values(self):
        result = self.manager.save_record(
            "core_bill",
            1,
            {"customer_name": "Corrected", "total": "199.50"},
        )
        self.assertTrue(Path(result["backup"]).exists())
        with self.manager.connect() as connection:
            row = connection.execute(
                "SELECT customer_name, total FROM core_bill WHERE id = 1"
            ).fetchone()
        self.assertEqual(row["customer_name"], "Corrected")
        self.assertEqual(float(row["total"]), 199.5)
        with self.assertRaisesRegex(ManagerError, "decimal number"):
            self.manager.save_record("core_bill", 1, {"total": "not-money"})
        self.manager.save_record("core_bill", 1, {"customer_name": ""})
        with self.manager.connect() as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT customer_name FROM core_bill WHERE id = 1"
                ).fetchone()[0],
                "",
            )
        with self.assertRaisesRegex(ManagerError, "required"):
            self.manager.save_record("core_bill", 1, {"total": ""})

    def test_pin_hash_settings_are_protected(self):
        records = self.manager.records("core_hotelsettings")["records"]
        self.assertEqual(records[0]["value"], "•••• protected ••••")
        with self.assertRaisesRegex(ManagerError, "protected"):
            self.manager.record("core_hotelsettings", 1)
        with self.assertRaisesRegex(ManagerError, "PIN hashes"):
            self.manager.save_record(
                "core_hotelsettings", 1, {"value": pin_hash("9999")}
            )
        with self.assertRaisesRegex(ManagerError, "PIN hashes"):
            self.manager.save_record(
                "core_hotelsettings",
                None,
                {"key": "admin_pin_hash", "value": pin_hash("9999")},
            )
        with self.assertRaisesRegex(ManagerError, "protected"):
            self.manager.perform_action(
                "core_hotelsettings", "hard_delete", [1], "1234", "DELETE"
            )

    def test_protected_configuration_cannot_be_purged(self):
        with self.assertRaisesRegex(ManagerError, "cannot be purged"):
            self.manager.perform_action(
                "core_hotelsettings",
                "purge_all",
                pin="1234",
                confirmation="DELETE ALL core_hotelsettings",
            )
        with self.assertRaisesRegex(ManagerError, "IDs must be a list"):
            self.manager.perform_action(
                "core_bill", "hard_delete", {"id": 2}, "1234", "DELETE"
            )


if __name__ == "__main__":
    unittest.main()
