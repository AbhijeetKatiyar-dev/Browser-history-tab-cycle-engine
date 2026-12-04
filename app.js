// app.js - frontend behaviour.
//
// JavaScript does NOT implement any history logic.
// It only:
//   1. sends the user's action to Flask with fetch(),
//   2. receives the new state (JSON) calculated by Python,
//   3. redraws the page from that state.
//
// All user-provided text (URLs, log messages) is shown with textContent,
// never innerHTML, so a URL can never be run as HTML/JavaScript.

// ----- references to page elements -----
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
const backStackEl = document.getElementById("back-stack");
const historyCurrentEl = document.getElementById("history-current");
const forwardStackEl = document.getElementById("forward-stack");
const logBody = document.getElementById("log-body");

const BLANK_TEXT = "Blank tab - enter a URL to visit";

// ----- talking to Flask -----

// Send a request and redraw the page from the response.
// method: "GET" or "POST"; body: a JS object, or undefined for no body.
async function callApi(method, path, body) {
    const options = { method: method, headers: {} };
    if (body !== undefined) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
    }

    let data;
    try {
        const response = await fetch(path, options); // wait for the server
        data = await response.json();                // wait for the JSON body
    } catch (error) {
        showMessage("Could not reach the server. Is Flask running?", "error");
        return null;
    }

    // Always redraw from the backend's state (even for errors).
    if (data.state) {
        render(data.state);
    }
    if (data.message && path !== "/api/state") {
        showMessage(data.message, data.outcome);
    }
    return data;
}

// ----- drawing the page -----

function render(state) {
    const activeTab = state.tabs[state.active_tab_id];
    renderTabs(state);
    renderCurrentPage(state, activeTab);
    renderHistory(activeTab);
    renderConsistency(state.consistency);
    renderLog(state.action_log);

    // Disable Back/Forward when there is nowhere to go.
    // (Python still checks this too - see go_back / go_forward.)
    backBtn.disabled = !(activeTab && activeTab.can_go_back);
    forwardBtn.disabled = !(activeTab && activeTab.can_go_forward);
}

function renderTabs(state) {
    tabStrip.replaceChildren(); // remove old tab buttons

    for (const tabId of state.tab_order) {
        const tab = state.tabs[tabId];
        const button = document.createElement("button");
        button.type = "button";
        button.className = "tab";
        button.setAttribute("role", "tab");

        const host = tab.current_page ? shortName(tab.current_page) : null;
        button.title = tab.current_page || "Blank tab";

        // Small round "icon" with the first letter of the site (dashed circle if blank).
        const icon = document.createElement("span");
        icon.className = "tab-icon";
        icon.setAttribute("aria-hidden", "true");
        if (host) {
            icon.textContent = host.replace(/^www\./, "").charAt(0).toUpperCase();
        } else {
            button.classList.add("blank");
        }

        const title = document.createElement("span");
        title.className = "tab-title";
        title.textContent = host || "Blank tab";

        const idLabel = document.createElement("span");
        idLabel.className = "tab-id";
        idLabel.textContent = tabId;

        button.append(icon, title, idLabel);

        if (tabId === state.active_tab_id) {
            button.classList.add("active");
            button.setAttribute("aria-selected", "true");
        } else {
            button.setAttribute("aria-selected", "false");
        }

        button.addEventListener("click", () => {
            callApi("POST", "/api/tabs/switch", { tab_id: tabId });
        });

        // The × button. A <button> may not be placed INSIDE another <button>,
        // so the tab button and the close button sit side by side in a wrapper.
        // Because they are siblings, clicking × never reaches the tab's switch handler.
        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "tab-close";
        closeBtn.title = "Close tab";
        closeBtn.setAttribute("aria-label", "Close " + tabId);
        closeBtn.textContent = "×";
        closeBtn.addEventListener("click", (event) => {
            event.stopPropagation(); // extra safety: never treat this as a tab switch
            // Python decides everything: which tab is removed, which becomes active,
            // and whether the close is allowed at all (the last tab cannot be closed).
            callApi("POST", "/api/tabs/close", { tab_id: tabId });
        });

        const wrapper = document.createElement("div");
        wrapper.className = "tab-wrap";
        wrapper.setAttribute("role", "presentation");
        wrapper.append(button, closeBtn);
        tabStrip.appendChild(wrapper);
    }
}

function renderCurrentPage(state, activeTab) {
    activeTabLabel.textContent = "Showing " + state.active_tab_id;
    if (activeTab && activeTab.current_page) {
        currentHostEl.textContent = shortName(activeTab.current_page); // big site name
        currentPageEl.textContent = activeTab.current_page;            // full URL below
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
    fillStackList(backStackEl, backStack);
    fillStackList(forwardStackEl, forwardStack);
    backCountEl.textContent = String(backStack.length);
    forwardCountEl.textContent = String(forwardStack.length);

    if (activeTab && activeTab.current_page) {
        historyCurrentEl.textContent = activeTab.current_page;
        historyCurrentEl.classList.remove("blank");
    } else {
        historyCurrentEl.textContent = "None (blank tab)";
        historyCurrentEl.classList.add("blank");
    }
}

// Add the stack items in the same order Python stores them (index 0 = bottom).
// The CSS (flex-direction: column-reverse) then draws the last item - the top -
// at the top of the pile, so the picture matches LIFO.
function fillStackList(listEl, items) {
    listEl.replaceChildren();
    if (items.length === 0) {
        const li = document.createElement("li");
        li.className = "empty-note";
        li.textContent = "Empty";
        listEl.appendChild(li);
        return;
    }
    items.forEach((url, index) => {
        const li = document.createElement("li");
        li.className = "stack-item";

        const indexEl = document.createElement("span");
        indexEl.className = "index";
        indexEl.textContent = "[" + index + "]"; // Python list index
        li.appendChild(indexEl);

        const urlEl = document.createElement("span");
        urlEl.className = "url";
        urlEl.textContent = url;
        li.appendChild(urlEl);

        if (index === items.length - 1) {
            li.classList.add("top");
            const badge = document.createElement("span");
            badge.className = "top-badge";
            badge.textContent = "top";
            li.appendChild(badge);
        }
        listEl.appendChild(li);
    });
}

function renderConsistency(consistency) {
    consistencyErrors.replaceChildren();
    if (consistency.ok) {
        consistencyStatus.textContent = "✔ Consistent";
        consistencyStatus.title = "All invariants hold";
        consistencyStatus.className = "status status-ok";
    } else {
        consistencyStatus.textContent = "⚠ Inconsistent";
        consistencyStatus.title = "";
        consistencyStatus.className = "status status-bad";
        for (const err of consistency.errors) {
            const li = document.createElement("li");
            li.textContent = err;
            consistencyErrors.appendChild(li);
        }
    }
}

function renderLog(actionLog) {
    logBody.replaceChildren();
    // Newest first, so the latest action is always visible at the top.
    for (let i = actionLog.length - 1; i >= 0; i--) {
        const entry = actionLog[i];
        const row = document.createElement("tr");

        addCell(row, String(entry.sequence));

        // Action name as a coloured label (colour depends on the action type).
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
    td.textContent = text; // safe: text, not HTML
    if (className) {
        td.className = className;
    }
    row.appendChild(td);
    return td;
}

// "https://www.github.com/x" -> "www.github.com" (for short tab labels)
function shortName(url) {
    try {
        return new URL(url).host;
    } catch (error) {
        return url;
    }
}

function showMessage(text, outcome) {
    messageEl.textContent = text;
    if (outcome === "success") {
        messageEl.className = "message msg-success";
    } else if (outcome === "boundary") {
        messageEl.className = "message msg-boundary";
    } else {
        messageEl.className = "message msg-error";
    }
}

// ----- event listeners -----

// Submitting the form covers both the Visit button and pressing Enter.
navForm.addEventListener("submit", async (event) => {
    event.preventDefault(); // stop the browser from reloading the page
    const data = await callApi("POST", "/api/visit", { url: urlInput.value });
    if (data && data.ok) {
        urlInput.value = ""; // clear the box after a successful visit
    }
});

backBtn.addEventListener("click", () => callApi("POST", "/api/back"));
forwardBtn.addEventListener("click", () => callApi("POST", "/api/forward"));
newTabBtn.addEventListener("click", () => callApi("POST", "/api/tabs"));

// Load the current state when the page first opens (or is refreshed).
callApi("GET", "/api/state");
