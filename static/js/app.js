// app.js - frontend behaviour.
// JavaScript sends actions to Flask and renders the state returned by Python.
// It does not implement browser-history or tab-management logic.

const tabStrip = document.getElementById("tab-strip");
const newTabBtn = document.getElementById("new-tab-btn");
const navForm = document.getElementById("nav-form");
const urlInput = document.getElementById("url-input");
const backBtn = document.getElementById("back-btn");
const forwardBtn = document.getElementById("forward-btn");
const messageEl = document.getElementById("message");
const activeTabLabel = document.getElementById("active-tab-label");
const currentHostEl = document.getElementById("current-host");
const currentPageEl = document.getElementById("current-page");
const backCountEl = document.getElementById("back-count");
const forwardCountEl = document.getElementById("forward-count");
const consistencyStatus = document.getElementById("consistency-status");
const consistencyErrors = document.getElementById("consistency-errors");
const logBody = document.getElementById("log-body");

const BLANK_TEXT = "Blank tab - enter a URL to visit";
const SVG_NS = "http://www.w3.org/2000/svg";

async function callApi(method, path, body) {
    const options = { method, headers: {} };
    if (body !== undefined) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
    }

    let data;
    try {
        const response = await fetch(path, options);
        data = await response.json();
    } catch (error) {
        showMessage("Could not reach the server. Is Flask running?", "error");
        return null;
    }

    if (data.state) render(data.state);
    if (data.message && path !== "/api/state") showMessage(data.message, data.outcome);
    return data;
}

function render(state) {
    const activeTab = state.tabs[state.active_tab_id];
    renderTabs(state);
    renderCurrentPage(state, activeTab);
    renderHistory(activeTab);
    renderConsistency(state.consistency);
    renderLog(state.action_log);
    renderInspector(state, activeTab);

    backBtn.disabled = !(activeTab && activeTab.can_go_back);
    forwardBtn.disabled = !(activeTab && activeTab.can_go_forward);
}

function renderTabs(state) {
    tabStrip.replaceChildren();

    for (const tabId of state.tab_order) {
        const tab = state.tabs[tabId];
        const button = document.createElement("button");
        button.type = "button";
        button.className = "tab";
        button.setAttribute("role", "tab");
        button.setAttribute("aria-selected", String(tabId === state.active_tab_id));

        const host = tab.current_page ? shortName(tab.current_page) : null;
        button.title = tab.current_page || "Blank tab";

        const icon = document.createElement("span");
        icon.className = "tab-icon";
        icon.setAttribute("aria-hidden", "true");
        icon.textContent = host ? host.replace(/^www\./, "").charAt(0).toUpperCase() : "·";
        if (!host) button.classList.add("blank");

        const title = document.createElement("span");
        title.className = "tab-title";
        title.textContent = host || "Blank tab";

        const idLabel = document.createElement("span");
        idLabel.className = "tab-id";
        idLabel.textContent = tabId;

        button.append(icon, title, idLabel);
        if (tabId === state.active_tab_id) button.classList.add("active");
        button.addEventListener("click", () => callApi("POST", "/api/tabs/switch", { tab_id: tabId }));

        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "tab-close";
        closeBtn.title = "Close tab";
        closeBtn.setAttribute("aria-label", "Close " + tabId);
        closeBtn.textContent = "×";
        closeBtn.addEventListener("click", (event) => {
            event.stopPropagation();
            callApi("POST", "/api/tabs/close", { tab_id: tabId });
        });

        const wrapper = document.createElement("div");
        wrapper.className = "tab-wrap";
        wrapper.setAttribute("role", "presentation");
        wrapper.append(button, closeBtn);
        tabStrip.insertBefore(wrapper, newTabBtn);
    }

    // Keep the new-tab control immediately after the last open tab, like a desktop browser.
    tabStrip.appendChild(newTabBtn);
}

function renderCurrentPage(state, activeTab) {
    activeTabLabel.textContent = "Showing " + state.active_tab_id;
    if (activeTab && activeTab.current_page) {
        currentHostEl.textContent = shortName(activeTab.current_page);
        currentPageEl.textContent = activeTab.current_page;
        currentPageEl.classList.remove("blank");
    } else {
        currentHostEl.textContent = "";
        currentPageEl.textContent = BLANK_TEXT;
        currentPageEl.classList.add("blank");
    }
}

function renderHistory(activeTab) {
    const backStack = activeTab ? activeTab.back_stack : [];
    const forwardStack = activeTab ? activeTab.forward_stack : [];
    fillStackList(document.getElementById("back-stack"), backStack, "back");
    fillStackList(document.getElementById("forward-stack"), forwardStack, "forward");
    backCountEl.textContent = String(backStack.length);
    forwardCountEl.textContent = String(forwardStack.length);

    const historyCurrent = document.getElementById("history-current");
    if (activeTab && activeTab.current_page) {
        historyCurrent.textContent = activeTab.current_page;
        historyCurrent.classList.remove("blank");
    } else {
        historyCurrent.textContent = "None (blank tab)";
        historyCurrent.classList.add("blank");
    }
}

function fillStackList(listEl, items, direction) {
    listEl.replaceChildren();
    if (items.length === 0) {
        const li = document.createElement("li");
        li.className = "empty-note";
        li.textContent = "EMPTY STACK";
        listEl.appendChild(li);
        return;
    }
    items.forEach((url, index) => {
        const li = document.createElement("li");
        li.className = "stack-item";
        const indexEl = document.createElement("span");
        indexEl.className = "index";
        indexEl.textContent = "#" + (index + 1);
        const urlEl = document.createElement("span");
        urlEl.className = "url";
        urlEl.textContent = shortName(url);
        li.append(indexEl, urlEl);
        if (index === items.length - 1) {
            li.classList.add("top");
            const badge = document.createElement("span");
            badge.className = "top-badge";
            badge.textContent = "TOP";
            li.appendChild(badge);
        }
        listEl.appendChild(li);
    });
}

function renderConsistency(consistency) {
    consistencyErrors.replaceChildren();
    const topStatus = document.getElementById("top-consistency");
    if (consistency.ok) {
        consistencyStatus.textContent = "✓ CONSISTENT";
        consistencyStatus.title = "All invariants hold";
        consistencyStatus.className = "status status-ok";
        topStatus.replaceChildren();
        const dot = document.createElement("span");
        dot.className = "pill-dot";
        topStatus.append(dot, document.createTextNode("CONSISTENT"));
        topStatus.className = "top-pill";
    } else {
        consistencyStatus.textContent = "⚠ INCONSISTENT";
        consistencyStatus.title = "The engine detected a state invariant violation";
        consistencyStatus.className = "status status-bad";
        topStatus.replaceChildren();
        const dot = document.createElement("span");
        dot.className = "pill-dot";
        topStatus.append(dot, document.createTextNode("INCONSISTENT"));
        topStatus.className = "top-pill status-bad";
        for (const err of consistency.errors) {
            const li = document.createElement("li");
            li.textContent = err;
            consistencyErrors.appendChild(li);
        }
    }
}

function renderInspector(state, activeTab) {
    document.getElementById("inspector-tab-count").textContent = String(state.tab_order.length);
    document.getElementById("inspector-active-tab").textContent = state.active_tab_id;
    document.getElementById("inspector-current-page").textContent =
        activeTab && activeTab.current_page ? shortName(activeTab.current_page) : "Blank";
    document.getElementById("inspector-back-count").textContent = String(activeTab ? activeTab.back_stack.length : 0);
    document.getElementById("inspector-forward-count").textContent = String(activeTab ? activeTab.forward_stack.length : 0);
    renderTabMap(state);
}

// A compact visual overview of tab order. The diagram is illustrative;
// the actual tab registry is the Python dictionary + tab_order list.
function renderTabMap(state) {
    const container = document.getElementById("tab-map");
    container.replaceChildren();

    const ids = state.tab_order;
    if (!ids.length) return;

    const width = 280;
    const height = 174;
    const cx = width / 2;
    const cy = height / 2;
    const rx = ids.length === 1 ? 0 : 91;
    const ry = ids.length === 1 ? 0 : 58;
    const visibleIds = ids.length > 7 ? ids.slice(0, 6) : ids;
    const showMore = ids.length > 7;
    const plottedIds = showMore ? [...visibleIds, "__more__"] : visibleIds;
    const positions = plottedIds.map((id, index) => {
        const angle = -Math.PI / 2 + (Math.PI * 2 * index / plottedIds.length);
        return plottedIds.length === 1
            ? { x: cx, y: cy, id }
            : { x: cx + Math.cos(angle) * rx, y: cy + Math.sin(angle) * ry, id };
    });

    if (plottedIds.length > 1) {
        const svg = document.createElementNS(SVG_NS, "svg");
        svg.setAttribute("viewBox", "0 0 280 174");
        svg.setAttribute("class", "map-lines");
        svg.setAttribute("aria-hidden", "true");
        positions.forEach((point, index) => {
            const next = positions[(index + 1) % positions.length];
            const path = document.createElementNS(SVG_NS, "path");
            path.setAttribute("d", `M ${point.x} ${point.y} L ${next.x} ${next.y}`);
            path.setAttribute("stroke-dasharray", "4 5");
            svg.appendChild(path);
        });
        container.appendChild(svg);
        const ring = document.createElement("div");
        ring.className = "map-ring";
        container.appendChild(ring);
    }

    positions.forEach((point) => {
        const node = document.createElement("div");
        node.className = "map-node";
        node.style.left = (point.x / width * 100) + "%";
        node.style.top = (point.y / height * 100) + "%";
        const label = document.createElement("span");
        if (point.id === "__more__") {
            label.textContent = "+" + (ids.length - 6);
            node.title = (ids.length - 6) + " more tabs";
        } else {
            label.textContent = point.id;
            node.title = point.id + (point.id === state.active_tab_id ? " · active" : "");
            if (point.id === state.active_tab_id) node.classList.add("active");
        }
        node.appendChild(label);
        container.appendChild(node);
    });
}

function renderLog(actionLog) {
    logBody.replaceChildren();
    for (let i = actionLog.length - 1; i >= 0; i--) {
        const entry = actionLog[i];
        const row = document.createElement("tr");
        addCell(row, String(entry.sequence));

        const actionCell = addCell(row, "");
        const badge = document.createElement("span");
        badge.className = "badge badge-" + entry.action;
        badge.textContent = entry.action;
        actionCell.appendChild(badge);

        addCell(row, entry.tab_id === null ? "-" : entry.tab_id);
        addCell(row, entry.input === null ? "-" : (entry.input === "" ? '""' : entry.input));
        addCell(row, entry.result);
        addCell(row, entry.success ? "Yes" : "No", entry.success ? "yes" : "no");

        const consistencyText = entry.consistency_ok
            ? "Passed"
            : "Failed: " + entry.consistency_errors.join("; ");
        addCell(row, consistencyText, entry.consistency_ok ? "yes" : "no");
        logBody.appendChild(row);
    }
    if (actionLog.length === 0) {
        const row = document.createElement("tr");
        const cell = addCell(row, "No actions yet. Visit a URL to start.");
        cell.colSpan = 7;
        cell.className = "log-empty";
        logBody.appendChild(row);
    }
}

function addCell(row, text, className) {
    const td = document.createElement("td");
    td.textContent = text;
    if (className) td.className = className;
    row.appendChild(td);
    return td;
}

function shortName(url) {
    try { return new URL(url).host; }
    catch (error) { return url; }
}

function showMessage(text, outcome) {
    messageEl.textContent = text;
    if (outcome === "success") messageEl.className = "message msg-success";
    else if (outcome === "boundary") messageEl.className = "message msg-boundary";
    else messageEl.className = "message msg-error";
}

navForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = await callApi("POST", "/api/visit", { url: urlInput.value });
    if (data && data.ok) urlInput.value = "";
});

backBtn.addEventListener("click", () => callApi("POST", "/api/back"));
forwardBtn.addEventListener("click", () => callApi("POST", "/api/forward"));
newTabBtn.addEventListener("click", () => callApi("POST", "/api/tabs"));

// Sidebar links simply navigate to sections already present on this page.
document.querySelectorAll(".side-link").forEach((link) => {
    link.addEventListener("click", () => {
        document.querySelectorAll(".side-link").forEach((item) => item.classList.remove("active"));
        link.classList.add("active");
    });
});

callApi("GET", "/api/state");
