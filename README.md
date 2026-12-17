# Hotel Management Desktop App / होटल प्रबंधन डेस्कटॉप ऐप

Offline desktop hotel management system with bilingual Hindi/English support.
Built with Django + pywebview + SQLite.

## Local hotel assistant

Open **Hotel Assistant** in the sidebar after signing in. The assistant uses live menu,
room, booking, party and bill records. It can prepare menu price/availability and room-type
rate changes for admins. Review the before/after card and approve or reject it; chat text
alone never executes a business-data change. Staff have read-only tools.

Install Ollama separately, then run `ollama pull qwen3:4b-instruct` and ensure Ollama is running.
The first model download requires internet; inference uses the local model afterwards.
No training dataset or cloud API key is required. Model output is not authoritative.

Keep the sibling `hotel-management-backend-main` directory alongside this desktop directory:
its `apps/assistant` package contains the shared engine, migrations, UI assets and tests.
There are no additional Python dependencies for the desktop assistant.
`python main.py` applies its migrations automatically.

Optional PowerShell configuration before starting the application:

```powershell
$env:HOTEL_AI_URL = 'http://127.0.0.1:11434'
$env:HOTEL_AI_MODEL = 'qwen3:4b-instruct'
python manage.py check_hotel_ai
python main.py
```

Proposal approval expires after ten minutes, checks permissions and the current record again,
and is single-use. Conversations, tool events and approval outcomes persist in SQLite.
Desktop conversations are scoped to the signed-in PIN session, not a named employee account;
signing out ends access to that session's history. Protect database backups accordingly.
Aadhaar numbers, phone numbers and addresses are not included in agent tool results.

Run regression tests with `python manage.py test core apps.assistant`.
The automated model tests use controlled responses; use `check_hotel_ai` to verify real inference.
The non-thinking instruct variant is intentional: it was verified with real local tool
calls and approval persistence on Windows. CPU-only requests can take tens of seconds.

---

## 🖥️ Features

### Restaurant Billing / रेस्टोरेंट बिलिंग
- **Manual Billing** — Menu browser with filters, optional customer info, GST toggle, 80mm thermal receipt
- **Kitchen Display** — Full-screen TV display for kitchen orders (auto-refreshes every 3s)
- **Mobile Order App** — Phone browser order-taking → kitchen display → auto-bill on completion
- **Bill History** — Search, filter, view, edit, delete (admin), reprint receipts

### Room Management / कमरा प्रबंधन
- **Room Dashboard** — Visual grid of rooms (Available/Booked/Maintenance)
- **Room Booking** — Check-in with Aadhaar, food orders from restaurant menu during stay
- **Checkout** — Auto-generates bill (room charges + food orders + GST), frees room
- **Upcoming Bookings** — Future reservations with advance payment tracking

### Party Booking / पार्टी बुकिंग
- **3 Types** — Without Hall, With Hall, Customised
- **Hall & Accessories Management** — Projector, Sound, DJ, Decoration, etc.
- **Menu Selection** — Pick items from restaurant menu for party
- **Bill Generation** — Combined bill (hall + menu + accessories + custom charges)

### Admin Features
- PIN-based login (Admin / Staff roles)
- Menu & Category management (Hindi + English names)
- GST Rate management (multiple rates, add/edit/delete)
- Room Type management (AC/Non-AC, pricing)
- Hall & Accessories management
- Hotel Settings (name, address, GSTIN, PIN change)

---

## 📋 Requirements

- **Python 3.10+** (this verification used Python 3.12 on Windows)
- **Windows 10/11** (pywebview uses Edge WebView2)
- No internet needed after setup — fully offline

---

## 🚀 Installation & Setup

### Step 1: Navigate to project folder
```bash
cd C:\Users\ukag\Desktop\personal\htm\hotel-desktop
```

### Step 2: Create virtual environment
```bash
python -m venv venv
```

### Step 3: Activate virtual environment
```bash
# Windows CMD
venv\Scripts\activate

# Windows PowerShell
venv\Scripts\Activate.ps1

# Git Bash
source venv/Scripts/activate
```

### Step 4: Install dependencies
```bash
pip install -r requirements.txt
```

This installs:
- `django==4.2.16` — Web framework
- `pywebview==5.3.2` — Desktop window (uses Edge WebView2)

### Step 5: Run the app
```bash
python main.py
```

**First run will automatically:**
1. Run database migrations (creates `db.sqlite3`)
2. Seed default data (sample menu, GST rates, room types, halls, accessories)
3. Open the desktop window

---

## 🔐 Default Login PINs

| Role | PIN | Access |
|------|-----|--------|
| **Admin** | `1234` | Full access — menu/room/party/GST management, bill edit/delete, settings, PIN change |
| **Staff** | `0000` | Billing, order taking, room booking, party booking, kitchen display, history (view only) |

> Change PINs from **Settings → PIN Management** (admin only)

---

## 🌐 Network Access (Kitchen Display & Mobile Orders)

The app runs a local web server on `http://127.0.0.1:8142/`.

To access from **other devices on the same Wi-Fi** (phone for orders, TV for kitchen display):

### Step 1: Find your laptop's IP
```bash
ipconfig
```
Look for **IPv4 Address** under your Wi-Fi adapter (e.g., `192.168.1.100`)

### Step 2: Update allowed hosts
Edit `hotel/settings.py`:
```python
ALLOWED_HOSTS = ['127.0.0.1', 'localhost', '192.168.1.100', '0.0.0.0']
```

### Step 3: Start a single LAN server instead of the native launcher
Run the desktop app once to initialize the database, then close it. Do not run
two server instances against the same database.
```powershell
python manage.py runserver 0.0.0.0:8142 --noreload --nothreading
```
Open `http://127.0.0.1:8142/` on the desktop browser. Stop this server with Ctrl+C.
The normal `python main.py` launcher deliberately remains loopback-only.
Allow inbound Python access only on a trusted private network, never the public
internet. The built-in PIN system and HTTP server are not a hardened hosted service.
Kitchen viewing is public on that network; changing order status requires login.

### Step 4: Open URLs on other devices

| Device | URL | Purpose |
|--------|-----|---------|
| **TV (Kitchen)** | `http://192.168.1.100:8142/kitchen/display/` | Kitchen display (no login needed) |
| **Phone (Waiter)** | `http://192.168.1.100:8142/kitchen/orders/` | Order taking app |
| **Phone (Billing)** | `http://192.168.1.100:8142/billing/manual/` | Manual billing |

> Replace `192.168.1.100` with your actual IP

---

## 🖨️ Receipt Printing

Receipts are formatted for **80mm thermal printers** (standard POS receipt size).

### Setup:
1. Connect your thermal printer via USB
2. Set it as the default printer in Windows
3. In the receipt page, click **Print** — it opens the browser print dialog
4. Select your thermal printer and print

### Tip:
- Paper width: 80mm (302px)
- No A4 formatting — receipts are compact
- Works with most USB thermal printers (Epson TM series, generic 80mm)

---

## 📁 Project Structure

```
hotel-desktop/
├── main.py                    ← Desktop app launcher (pywebview)
├── manage.py                  ← Django management
├── requirements.txt           ← Python dependencies
├── db.sqlite3                 ← Database (auto-created on first run)
│
├── hotel/                     ← Django project config
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
│
└── core/                      ← Main application
    ├── models.py              ← 18 database models
    ├── views.py               ← Page and workflow views
    ├── billing_api.py         ← Dashboard, bill listing/detail and settings APIs
    ├── validation.py          ← JSON validation and atomic API writes
    ├── tests.py               ← Automated regression tests
    ├── migrations/            ← Versioned schema and upgrade path
    ├── urls.py                ← Page and API routes
    ├── middleware.py           ← PIN-based auth
    ├── setup_defaults.py      ← Default data seeder
    ├── context_processors.py  ← Template context (role, language)
    │
    ├── static/
    │   ├── css/style.css      ← Complete styling
    │   └── js/app.js          ← Core JavaScript
    │
    └── templates/
        ├── login.html         ← PIN login screen
        ├── base.html          ← Layout with sidebar
        ├── dashboard.html     ← Main dashboard
        ├── billing/           ← Manual bill, history, detail, receipt
        ├── kitchen/           ← Kitchen display, order app
        ├── rooms/             ← Room dashboard, types, booking, upcoming
        ├── party/             ← Party list, create, detail, halls, accessories
        └── manage/            ← Menu, GST, settings
```

---

## Database location, backup and upgrades

The default database is `db.sqlite3` beside `manage.py`. Set
`HOTEL_DATABASE_PATH` to an absolute filename to use a different database; its
parent directory must already exist. No cloud account or database service is used.

Emergency raw-database maintenance is available as a **separate local
application**, not as a route or screen in the hotel app. See the
[standalone emergency database manager](tools/internal/database/emergency_manager/README.md)
for the launcher, hidden-bill recovery workflow, backups, audit trail, and
PIN-confirmed deletion controls. Close the hotel app before using it.

Before upgrading or copying the database, close the native app and stop any LAN
server. Copy the database to a private backup location:

```powershell
Copy-Item .\db.sqlite3 .\hotel-backup.sqlite3
```

Keep backups outside the source repository and restrict access: they contain
guest identity information. Back up before every upgrade. Restore only with all
app/server processes stopped, using the matching code/schema version.

The launcher runs `migrate --fake-initial`: migration `0001` describes the
original unversioned desktop tables; later migrations add advance-payment and
reservation links, snapshot the GST percentage, and enforce one active stay per
room. The upgrade is regression-tested using a synthetic unversioned database.
`--fake-initial` is only for the original matching schema; it does not repair
custom/partial tables. If an upgrade fails, stop and retain the backup rather
than deleting data or manually faking later migrations. Duplicate active stays
must be reconciled before the unique-stay constraint can be installed.

To perform an upgrade without opening a native window:

```powershell
python manage.py migrate --fake-initial
```

Existing bills retain their amounts. GST snapshots for old bills use the
currently linked rate because older data contains no rate-change history.
Already-converted historical reservations cannot have their missing advances
reconstructed automatically; reconcile those against the original records.

Sample data is initialized once for a new database, not re-added after each
restart. Existing menus/rooms are preserved. To try a clean database without
destroying the current one:

```powershell
$env:HOTEL_DATABASE_PATH = Join-Path $PWD 'hotel-demo.sqlite3'
python main.py
Remove-Item Env:\HOTEL_DATABASE_PATH
```

Keep or remove that explicitly named demo database only after closing the app.

## Workflow policies and limits

- Room nights use **Asia/Kolkata calendar dates**, minimum one night, not elapsed
  24-hour blocks. The booking screen uses the same server-calculated value.
- Reservation check-out must be after check-in. Assigned-room reservations use
  half-open date ranges: departure on a date permits another arrival that date.
  Type-only reservations remain unallocated requests, not a guarantee of inventory.
  An active stay has no expected checkout date; review ongoing stays when planning
  future availability. Today's assigned reservation must be checked in from that
  reservation rather than created again as a walk-in.
- Hall bookings reserve the entire date, even when an event time is supplied.
  Cancelled bookings do not block that date.
- Reservation advances transfer to the active stay and its checkout bill. Party
  bills also preserve advances. Receipts distinguish invoice total, advance paid,
  balance due, and excess advance/refund due. These are settlement calculations,
  not a payment gateway, refund processor, or complete cash ledger. Process
  cancellations/refunds separately and retain supporting records.
- Repeating order completion, checkout, or party billing returns the same bill.
  Closed-source records cannot be modified. Admins can edit manual bills; linked
  order/room/party bills are immutable after generation.
- Bill deletion is an admin-only soft delete: it hides the bill from history and
  receipts, but does not free a room, cancel a party, refund money or permit a
  second bill for the same source record.
- Menu/category, GST, room/type, hall/accessory management and hotel settings are
  admin-only. An occupied room cannot be modified/deactivated, and a category with
  menu items cannot be deleted. Move/delete its items first.
- Invalid JSON, nonexistent references, nonpositive/fractional quantities,
  negative/nonfinite money and unsupported totals are rejected explicitly. Money
  accepts at most two decimal places. Multi-record API writes roll back on errors.
  Aadhaar validation checks the 12-digit format only, not identity/authenticity.
- The launcher serves requests serially and closes its socket on exit. Use one
  launcher/server per database. SQLite lock/uniqueness conflicts return explicit
  retry errors; this is not a multi-server concurrency solution.
- GST rates are configured by the operator. This app is not a certification of
  applicable tax policy or a statutory accounting/invoicing system.

## Local verification

Run from the desktop project with its virtual environment activated:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test core --noinput
python -m pip check
```

Django tests use a separate disposable test database, not hotel records. Never
point verification at a real database. The suite includes page rendering,
template/API route contracts, admin/staff permissions and PIN login, bill/GST
editing, malformed/nonfinite/overflowing input, transaction rollback, kitchen
auto-billing, room food/checkout, reservation advances/conflicts, party types,
hall conflicts, language persistence, migration upgrades, and server shutdown.

During this repair, **39 automated tests passed**; Django checks and migration
consistency passed. Browser checks loaded all 22 application pages, including
populated bill/stay/party details, without JavaScript errors. An actual native
Edge WebView2 window loaded and closed successfully. All runs used an isolated
temporary environment and synthetic SQLite data.

Interactive browser checks also saved an edited bill with an added item, edited
party members/custom charges, persisted menu availability changes, and retained
Hindi after a page reload.

Physical thermal printing and access from another LAN device were not verified.
Receipt rendering does not guarantee printer-driver/paper setup. The app is a
local internal tool; do not expose it publicly. Dependencies are pinned for
reproducibility, not a claim that those versions remain suitable for hosted use.

---

## 🌍 Language Support

New installations default to **Hindi**. Use **हिन्दी / English** on the login
screen, sidebar or kitchen display to change language. The selection persists in
the session and a one-year cookie, including after logout. Switching reloads the
screen after an unsaved-changes confirmation so labels, placeholders, dropdowns,
validation messages and dynamically loaded content use the same language.

Preference precedence is session, language cookie, hotel's saved default, then
Hindi. Existing explicitly saved English defaults remain valid. Browser
`Accept-Language` does not override this preference. Administrators can set the
hotel default in Settings.

Coverage includes navigation, billing/history, room stays and reservations,
party bookings, kitchen/order screens, management forms, API validation and the
local assistant controls/errors. The assistant is instructed to answer in the
selected language unless the user requests another language; model quality still
depends on the installed local model. Technical identifiers and approval JSON
remain unchanged for safe auditing. This update localizes the desktop app, not
the separate web frontend.

Maintain Hindi menu/category/room/hall/accessory names alongside their English
fields. Missing Hindi names fall back to stored English names. Guest names,
addresses, free-text notes and historical conversation messages are not
automatically translated. Bills default to the selected interface language;
an explicit bill-language selection overrides it. Bill details and edit screens
follow the interface language; printed receipts keep the saved bill language,
saved item names and amounts. The hotel heading uses the configured name for
that language, falling back to the English name when Hindi is missing.
Windows Nirmala UI/Mangal fonts are preferred for Devanagari rendering.

Translations use standard Django gettext catalogs in
`locale/hi/LC_MESSAGES/`: `django.po` for templates/Python and `djangojs.po` for
JavaScript. Their compiled `.mo` files are included for offline runtime use.
After editing catalogs, install GNU gettext development tools, run
`python manage.py compilemessages -l hi`, and restart the app. Do not remove the
compiled catalogs from a distributed desktop installation.

Run `python manage.py test core apps.assistant --noinput` in an isolated
environment to verify localization together with the existing business flows.
Localization tests cover Hindi defaults, preference persistence, both-language
page rendering, translated errors, receipt-language independence, unchanged
wire values, and the desktop assistant's language instructions.

The Hindi integration verification ran 78 tests successfully (3
database/platform-specific skips), with no migration drift or broken dependency
requirements. Browser checks covered 18 desktop screens without JavaScript
syntax/runtime errors, actual Hindi bill creation, persistent English/Hindi
switching through reload/logout/login, and cancellation of a language switch
without losing form entries. A saved Hindi receipt retained Hindi labels, date,
item/guest names and its title while the interface was English. These checks
used only temporary synthetic data; physical printing, a native desktop window
and live model inference were not repeated for this localization update.

A subsequent bilingual re-audit ran **84 tests (3 platform/database skips)** and
checked **22 populated screens in each language** in the browser without
JavaScript syntax/runtime errors. It verified actual bill and party edits in
both languages and independent English/Hindi receipts. Missed edit/delete
labels, required-field/PIN/permission messages, hall/room/event names, dashboard
party status, the room-rate suffix and an apostrophe-truncated English assistant
placeholder were corrected. Regression checks now reject untranslated explicit
gettext references in the compiled catalogs and accidental Hindi UI text in
English screens. Management editors intentionally show both stored name fields;
guest text, technical identifiers and approval payloads remain unchanged.

---

## ⚠️ Troubleshooting

| Issue | Solution |
|-------|----------|
| **Window doesn't open** | Install Edge WebView2 Runtime from [Microsoft](https://developer.microsoft.com/en-us/microsoft-edge/webview2/) |
| **Port 8142 in use** | Change port in `main.py` (search for `8142`) |
| **Can't access from phone** | Check firewall — allow Python through Windows Firewall |
| **Hindi text not showing** | Make sure browser/WebView2 supports Hindi fonts (usually pre-installed on Windows) |
| **Print not working** | Set thermal printer as default, or select it manually in print dialog |

---

## 📝 License

Private project — internal use only.
