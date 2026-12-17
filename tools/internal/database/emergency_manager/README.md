# Standalone Emergency Database Manager

This utility is deliberately separate from the hotel application. It has no
Django app registration, routes, sidebar entry, or dependency on the hotel web
process. It directly manages the SQLite database from a loopback-only web UI.

## Start it

Close the normal hotel desktop app first, then run:

```powershell
tools\internal\database\emergency_manager\run_db_manager.bat
```

The utility opens `http://127.0.0.1:8157/` and uses the repository's
`db.sqlite3`. To use another database:

```powershell
tools\internal\database\emergency_manager\run_db_manager.bat --database "D:\Hotel Data\hotel.sqlite3"
```

The path in that example is not hardcoded. The manager uses the repository's
`db.sqlite3` by default and resolves all other paths relative to its own
directory. Quote any database path that contains spaces. You can also set
`HOTEL_DATABASE_PATH` instead of passing `--database`.

Sign in with the hotel application's Admin PIN. The manager reads the
`admin_pin_hash` value from `core_hotelsettings`; PIN hashes cannot be changed
or deleted from this utility.

## Included operations

- Dynamically discovers every non-internal SQLite table and its full schema.
- Lists, searches, creates, and edits business records, including bill fields,
  GST, menu, orders, room, party, and hotel template/settings values.
- Shows hidden GST bills and restores, edits, or permanently deletes them.
- Permanently deletes selected records or purges all hidden records.
- Offers an explicit, PIN-confirmed purge-all action where it is safe to expose
  one.
- Previews direct foreign-key impact before selected-record deletion.
- Creates a complete SQLite backup before every save or delete.
- Records every emergency mutation in a separate audit database.

Soft-deleted rows remain part of the database and can continue to reserve
unique values. For the blocked bill-number case, open **GST Bills / Bill
History**, filter **Hidden / deleted records**, select the accidental bill,
and permanently delete it. The delete preview shows its dependent `core_billitem`
rows before the Admin PIN confirmation.

## Runtime files

Generated data is kept out of Git under `runtime/`:

- `runtime\backups\` - automatic full SQLite safety backups
- `runtime\db_manager_audit.sqlite3` - separate emergency-action audit trail

These files contain sensitive hotel data. Keep the utility directory private and
do not copy or commit `runtime`.

## Safety boundaries

- Binds only to `127.0.0.1`; it is not a LAN or internet service.
- Requires the current Admin PIN for login.
- Requires the Admin PIN plus exact typed confirmation for every permanent
  delete and purge.
- Uses SQLite foreign-key enforcement and aborts conflicting changes.
- Protects PIN hash settings and blocks destructive purge-all on database
  configuration/migration tables.
- Does not replace backups, reconciliation, or statutory accounting controls.

The UI is a raw emergency utility. Stop the hotel application before use and
run only one process against a database.
