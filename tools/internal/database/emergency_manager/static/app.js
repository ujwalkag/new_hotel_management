"use strict";

const state = {
    csrf: "",
    tables: [],
    currentTable: null,
    page: 1,
    pages: 1,
    selected: new Set(),
    audit: [],
    database: "",
    action: null,
    editId: null,
};

const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

async function request(path, options = {}) {
    const headers = options.headers || {};
    if (options.body) {
        headers["Content-Type"] = "application/json";
        headers["X-DBM-CSRF"] = state.csrf;
    }
    const response = await fetch(path, {
        credentials: "same-origin",
        ...options,
        headers,
    });
    const data = await response.json();
    if (!response.ok) {
        throw new Error(data.error || `Request failed (${response.status})`);
    }
    return data;
}

function showToast(message, error = false) {
    const toast = $("#toast");
    toast.textContent = message;
    toast.classList.toggle("error", error);
    toast.classList.remove("hidden");
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => toast.classList.add("hidden"), 4500);
}

function showLogin() {
    $("#startup").classList.add("hidden");
    $("#app").classList.add("hidden");
    $("#loginScreen").classList.remove("hidden");
    setTimeout(() => $("#adminPin").focus(), 0);
}

function showApp() {
    $("#startup").classList.add("hidden");
    $("#loginScreen").classList.add("hidden");
    $("#app").classList.remove("hidden");
}

async function loadSchema(preferredTable = state.currentTable) {
    const data = await request("/api/schema");
    state.tables = data.tables;
    state.audit = data.audit;
    state.database = data.database;
    $("#databasePath").textContent = data.database;
    if (!preferredTable || !state.tables.some((table) => table.name === preferredTable)) {
        preferredTable = state.tables.find((table) => table.name === "core_bill")?.name || state.tables[0]?.name;
    }
    renderNavigation();
    renderAudit();
    if (preferredTable) {
        await selectTable(preferredTable);
    }
}

function renderNavigation() {
    const groups = new Map();
    state.tables.forEach((table) => {
        if (!groups.has(table.group)) groups.set(table.group, []);
        groups.get(table.group).push(table);
    });
    $("#tableNav").innerHTML = [...groups].map(([group, tables]) => `
        <div class="nav-group">
            <div class="nav-group-title">${escapeHtml(group)}</div>
            ${tables.map((table) => `
                <button class="nav-table ${table.name === state.currentTable ? "active" : ""}" data-table="${escapeHtml(table.name)}">
                    <span>${escapeHtml(table.label)}</span>
                    <span class="nav-count" title="${table.row_count} rows">${table.row_count}</span>
                </button>
            `).join("")}
        </div>
    `).join("");
    document.querySelectorAll("[data-table]").forEach((button) => {
        button.addEventListener("click", () => selectTable(button.dataset.table));
    });
}

function currentSchema() {
    return state.tables.find((table) => table.name === state.currentTable);
}

async function selectTable(tableName) {
    state.currentTable = tableName;
    state.page = 1;
    state.selected.clear();
    $("#searchInput").value = "";
    $("#stateFilter").value = tableName === "core_bill" ? "hidden" : "all";
    renderNavigation();
    renderTableHeading();
    await loadRecords();
}

function renderTableHeading() {
    const schema = currentSchema();
    if (!schema) return;
    $("#pageTitle").textContent = schema.label;
    $("#pageDescription").textContent = `${schema.name} · ${schema.columns.length} columns`;
    $("#tableCounters").innerHTML = `
        <div class="counter"><strong>${schema.row_count}</strong><small>Total rows</small></div>
        ${schema.can_soft_delete ? `<div class="counter"><strong>${schema.hidden_count}</strong><small>Hidden rows</small></div>` : ""}
        <div class="counter"><strong>${schema.columns.length}</strong><small>Columns</small></div>
    `;
    $("#billNotice").classList.toggle("hidden", schema.name !== "core_bill");
    $("#restoreButton").classList.toggle("hidden", !schema.can_soft_delete);
    $("#softDeleteButton").classList.toggle("hidden", !schema.can_soft_delete);
    $("#purgeHiddenButton").classList.toggle("hidden", !schema.can_soft_delete);
    $("#purgeAllButton").classList.toggle("hidden", !schema.can_purge_all);
    $("#schemaSummary").classList.remove("hidden");
    $("#schemaSummary").innerHTML = schema.columns.map((column) =>
        `<span class="column-chip">${escapeHtml(column.name)}${column.primary_key ? " · PK" : ""}</span>`
    ).join("");
    $("#schemaDetails").innerHTML = schema.columns.map((column) => `
        <div class="schema-row">
            <strong>${escapeHtml(column.name)}</strong>
            <span>${escapeHtml(column.type || "NO TYPE")}${column.not_null ? " · NOT NULL" : ""}${column.primary_key ? " · PK" : ""}</span>
            <span>Default: ${escapeHtml(column.default ?? "none")}</span>
        </div>
    `).join("") + `
        <h3>Foreign keys</h3>
        ${schema.foreign_keys.length ? schema.foreign_keys.map((foreignKey) => `
            <div class="schema-row">
                <strong>${escapeHtml(foreignKey.from)}</strong>
                <span>→ ${escapeHtml(foreignKey.table)}.${escapeHtml(foreignKey.to)}</span>
                <span>ON DELETE ${escapeHtml(foreignKey.on_delete)}</span>
            </div>
        `).join("") : "<p>No foreign keys.</p>"}
        <h3>Indexes</h3>
        ${schema.indexes.length ? schema.indexes.map((index) => `
            <div class="schema-row">
                <strong>${escapeHtml(index.name)}</strong>
                <span>${escapeHtml(index.columns.join(", "))}</span>
                <span>${index.unique ? "UNIQUE · " : ""}${escapeHtml(index.origin)}</span>
            </div>
        `).join("") : "<p>No indexes.</p>"}
        <h3>SQLite DDL</h3>
        <pre class="schema-ddl">${escapeHtml(schema.create_sql)}</pre>
    `;
}

async function loadRecords() {
    if (!state.currentTable) return;
    const params = new URLSearchParams({
        table: state.currentTable,
        q: $("#searchInput").value.trim(),
        state: $("#stateFilter").value,
        page: String(state.page),
    });
    const data = await request(`/api/records?${params}`);
    state.pages = data.pages;
    renderRecords(data.records, data.schema);
    renderPagination(data.count);
}

function isSecretRecord(record) {
    return record.key === "admin_pin_hash" || record.key === "staff_pin_hash";
}

function displayValue(value) {
    if (value === null || value === "") return "—";
    if (value && value.__type__ === "base64") return `[base64 · ${value.value.length} chars]`;
    return String(value);
}

function renderRecords(records, schema) {
    if (!records.length) {
        $("#tableContainer").innerHTML = `<div class="empty">No records match this view.</div>`;
        updateSelection();
        return;
    }
    const displayColumns = schema.columns.slice(0, 9);
    $("#tableContainer").innerHTML = `
        <table>
            <thead>
                <tr>
                    <th><input id="selectAllRows" type="checkbox" aria-label="Select all visible records"></th>
                    ${displayColumns.map((column) => `<th>${escapeHtml(column.name)}</th>`).join("")}
                    <th>Actions</th>
                </tr>
            </thead>
            <tbody>
                ${records.map((record) => {
                    const id = record[schema.primary_key];
                    const hidden = Number(record.is_deleted) === 1;
                    const secret = state.currentTable === "core_hotelsettings" && isSecretRecord(record);
                    const values = displayColumns.map((column) => {
                        let value = record[column.name];
                        if (secret && column.name === "value") value = "•••• protected ••••";
                        return `<td title="${escapeHtml(displayValue(value))}">${escapeHtml(displayValue(value))}</td>`;
                    }).join("");
                    return `<tr class="${hidden ? "hidden-record" : ""}">
                        <td><input class="row-check" type="checkbox" data-id="${escapeHtml(id)}" ${state.selected.has(String(id)) ? "checked" : ""}></td>
                        ${values}
                        <td class="actions"><button data-edit="${escapeHtml(id)}" ${secret ? "disabled" : ""}>Edit</button></td>
                    </tr>`;
                }).join("")}
            </tbody>
        </table>
    `;
    $("#selectAllRows").addEventListener("change", (event) => {
        document.querySelectorAll(".row-check").forEach((checkbox) => {
            checkbox.checked = event.target.checked;
            if (event.target.checked) state.selected.add(checkbox.dataset.id);
            else state.selected.delete(checkbox.dataset.id);
        });
        updateSelection();
    });
    document.querySelectorAll(".row-check").forEach((checkbox) => {
        checkbox.addEventListener("change", () => {
            if (checkbox.checked) state.selected.add(checkbox.dataset.id);
            else state.selected.delete(checkbox.dataset.id);
            updateSelection();
        });
    });
    document.querySelectorAll("[data-edit]").forEach((button) => {
        button.addEventListener("click", () => openRecord(button.dataset.edit));
    });
    updateSelection();
}

function renderPagination(count) {
    $("#pagination").innerHTML = `
        <span>${count} matching rows · page ${state.page} of ${state.pages}</span>
        <div>
            <button class="button" id="previousPage" ${state.page <= 1 ? "disabled" : ""}>Previous</button>
            <button class="button" id="nextPage" ${state.page >= state.pages ? "disabled" : ""}>Next</button>
        </div>
    `;
    $("#previousPage").addEventListener("click", () => {
        state.page -= 1;
        loadRecords().catch(handleError);
    });
    $("#nextPage").addEventListener("click", () => {
        state.page += 1;
        loadRecords().catch(handleError);
    });
}

function updateSelection() {
    $("#selectionSummary").textContent = `${state.selected.size} selected`;
    const selected = state.selected.size > 0;
    $("#deleteButton").disabled = !selected;
    $("#restoreButton").disabled = !selected;
    $("#softDeleteButton").disabled = !selected;
}

function fieldControl(column, value) {
    const name = column.name;
    const label = `${name}${column.not_null ? " *" : ""}`;
    const stringValue = value && value.__type__ === "base64" ? value.value : (value ?? "");
    let control;
    if (name.startsWith("is_") || name.startsWith("has_")) {
        control = `<select name="${escapeHtml(name)}">
            <option value="0" ${Number(stringValue) === 0 ? "selected" : ""}>False (0)</option>
            <option value="1" ${Number(stringValue) === 1 ? "selected" : ""}>True (1)</option>
        </select>`;
    } else if ((column.type || "").toUpperCase().includes("TEXT")) {
        control = `<textarea name="${escapeHtml(name)}">${escapeHtml(stringValue)}</textarea>`;
    } else {
        const type = /INT|REAL|FLOA|DOUB|DECIMAL|NUMERIC/.test((column.type || "").toUpperCase()) ? "number" : "text";
        control = `<input type="${type}" name="${escapeHtml(name)}" value="${escapeHtml(stringValue)}" ${type === "number" ? 'step="any"' : ""}>`;
    }
    return `<div class="field ${(column.type || "").toUpperCase().includes("TEXT") ? "full" : ""}">
        <label>${escapeHtml(label)}</label>
        ${control}
        <div class="field-meta">${escapeHtml(column.type || "NO TYPE")} ${column.primary_key ? "· primary key" : ""} · ${column.not_null ? "required" : "nullable"}</div>
    </div>`;
}

async function openRecord(id = null) {
    const schema = currentSchema();
    state.editId = id;
    let record = {};
    if (id !== null) {
        const data = await request(`/api/record?table=${encodeURIComponent(schema.name)}&id=${encodeURIComponent(id)}`);
        record = data.record;
    }
    if (schema.name === "core_hotelsettings" && id !== null && isSecretRecord(record)) {
        showToast("PIN hashes are intentionally protected.", true);
        return;
    }
    $("#recordDialogTitle").textContent = id === null ? `Create ${schema.label}` : `Edit #${id}`;
    $("#recordFields").innerHTML = schema.columns
        .filter((column) => !column.primary_key)
        .map((column) => fieldControl(column, record[column.name]))
        .join("");
    $("#recordError").textContent = "";
    $("#recordDialog").showModal();
}

async function saveRecord() {
    const values = {};
    $("#recordFields").querySelectorAll("[name]").forEach((input) => {
        values[input.name] = input.value;
    });
    const result = await request("/api/save", {
        method: "POST",
        body: JSON.stringify({
            table: state.currentTable,
            id: state.editId,
            values,
        }),
    });
    $("#recordDialog").close();
    showToast(`Saved record. Safety backup: ${result.backup.split(/[\\/]/).pop()}`);
    await loadSchema(state.currentTable);
}

function confirmationFor(action) {
    if (action === "hard_delete") return "DELETE";
    if (action === "purge_deleted") return "PURGE HIDDEN";
    if (action === "purge_all") return `DELETE ALL ${state.currentTable}`;
    return "";
}

async function openAction(action) {
    const schema = currentSchema();
    const ids = [...state.selected];
    if (["soft_delete", "restore", "hard_delete"].includes(action) && !ids.length) {
        showToast("Select at least one row.", true);
        return;
    }
    state.action = action;
    const destructive = ["hard_delete", "purge_deleted", "purge_all"].includes(action);
    const labels = {
        soft_delete: "Hide selected records",
        restore: "Restore selected records",
        hard_delete: "Permanently delete selected records",
        purge_deleted: "Permanently purge all hidden records",
        purge_all: `Delete every row from ${schema.name}`,
    };
    $("#actionDialogTitle").textContent = labels[action];
    const affected = action === "purge_deleted"
        ? schema.hidden_count
        : action === "purge_all"
            ? schema.row_count
            : ids.length;
    $("#actionDescription").innerHTML = `
        <p>This action affects <strong>${affected}</strong> record(s) in <strong>${escapeHtml(schema.name)}</strong>.</p>
        ${destructive ? "<p>A full SQLite safety backup will be created first. The action is also written to the separate emergency audit database.</p>" : ""}
        ${state.currentTable === "core_bill" && action.includes("delete") ? "<p class=\"notice warning\">Permanently deleting a hidden bill also deletes its bill items and makes its unique bill number available again.</p>" : ""}
    `;
    $("#actionConfirmationFields").classList.toggle("hidden", !destructive);
    $("#actionConfirmationFields label").textContent = destructive
        ? `Type exactly: ${confirmationFor(action)}`
        : "";
    $("#actionPin").required = destructive;
    $("#actionConfirmation").required = destructive;
    $("#actionConfirmation").value = "";
    $("#actionPin").value = "";
    $("#actionError").textContent = "";
    $("#impactList").innerHTML = destructive && action === "hard_delete" && ids.length ? "<p>Checking dependent records…</p>" : "";
    $("#actionDialog").showModal();
    if (destructive && action === "hard_delete" && ids.length) {
        const result = await request("/api/impact", {
            method: "POST",
            body: JSON.stringify({ table: state.currentTable, ids }),
        });
        $("#impactList").innerHTML = result.impact.length
            ? result.impact.map((item) => `
                <div class="impact-item">
                    <span><strong>${escapeHtml(item.label)}</strong> (${escapeHtml(item.on_delete)})</span>
                    <span>${item.count} row(s)</span>
                </div>
            `).join("")
            : "<p>No directly dependent rows were found.</p>";
    }
}

async function performAction() {
    const action = state.action;
    const result = await request("/api/action", {
        method: "POST",
        body: JSON.stringify({
            table: state.currentTable,
            action,
            ids: [...state.selected],
            pin: $("#actionPin").value,
            confirmation: $("#actionConfirmation").value,
        }),
    });
    $("#actionDialog").close();
    showToast(`${result.changed} record(s) changed${result.backup ? `; safety backup created` : ""}.`);
    state.selected.clear();
    await loadSchema(state.currentTable);
}

function renderAudit() {
    $("#auditTrail").innerHTML = state.audit.length
        ? state.audit.map((entry) => `
            <div class="audit-row">
                <strong>${escapeHtml(entry.action)} · ${escapeHtml(entry.table_name)} · ${entry.record_count} row(s)</strong>
                <small>${escapeHtml(entry.created_at)} · backup ${escapeHtml(entry.backup_path)}</small>
            </div>
        `).join("")
        : "<p>No emergency actions recorded yet.</p>";
}

function handleError(error) {
    showToast(error.message || String(error), true);
}

$("#loginForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    $("#loginError").textContent = "";
    try {
        const data = await request("/api/login", {
            method: "POST",
            body: JSON.stringify({ pin: $("#adminPin").value }),
        });
        state.csrf = data.csrf_token;
        showApp();
        await loadSchema();
    } catch (error) {
        $("#loginError").textContent = error.message;
    }
});

$("#logoutButton").addEventListener("click", async () => {
    await request("/api/logout", { method: "POST", body: "{}" });
    state.csrf = "";
    showLogin();
});
$("#refreshButton").addEventListener("click", () => loadSchema(state.currentTable).catch(handleError));
$("#searchForm").addEventListener("submit", (event) => {
    event.preventDefault();
    state.page = 1;
    state.selected.clear();
    loadRecords().catch(handleError);
});
$("#stateFilter").addEventListener("change", () => {
    state.page = 1;
    state.selected.clear();
    loadRecords().catch(handleError);
});
$("#newRecordButton").addEventListener("click", () => openRecord(null).catch(handleError));
$("#restoreButton").addEventListener("click", () => openAction("restore").catch(handleError));
$("#softDeleteButton").addEventListener("click", () => openAction("soft_delete").catch(handleError));
$("#deleteButton").addEventListener("click", () => openAction("hard_delete").catch(handleError));
$("#purgeHiddenButton").addEventListener("click", () => openAction("purge_deleted").catch(handleError));
$("#purgeAllButton").addEventListener("click", () => openAction("purge_all").catch(handleError));
$("#recordForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    $("#recordError").textContent = "";
    try { await saveRecord(); } catch (error) { $("#recordError").textContent = error.message; }
});
$("#actionForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    $("#actionError").textContent = "";
    try { await performAction(); } catch (error) { $("#actionError").textContent = error.message; }
});
document.querySelectorAll("[data-close]").forEach((button) => {
    button.addEventListener("click", () => $(`#${button.dataset.close}`).close());
});

(async () => {
    try {
        const session = await request("/api/session");
        state.database = session.database;
        if (!session.authenticated) {
            showLogin();
            return;
        }
        state.csrf = session.csrf_token;
        showApp();
        await loadSchema();
    } catch (error) {
        $("#startup p").textContent = `Cannot start: ${error.message}`;
    }
})();
