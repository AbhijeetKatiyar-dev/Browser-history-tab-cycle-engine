# TabPilot — Browser History Simulator

**TabPilot** is a browser-state simulator that **models** navigation: visiting pages, Back, Forward,
opening tabs, switching tabs and closing tabs. Every action is logged, and the state is checked for
consistency after every action.

> **Simulation only:** URLs are stored as text in this app; websites are not loaded.
> No network requests are made.

---

## 1. TabPilot in one minute

Each tab stores its own **current page**, **Back stack** and **Forward stack**.
When the user visits a new page, the current page is pushed onto the Back stack and the
Forward stack is cleared. Back and Forward move pages between the two stacks using
LIFO (Last In, First Out) behaviour. A **dictionary** stores tabs by ID, a **list**
preserves tab order, and an **active-tab ID** selects the tab being displayed. Closing a tab
removes it from both the dictionary and the list; if it was the active tab, its right-hand
neighbour (or else its left-hand neighbour) becomes active, and the last tab can never be
closed. Every action
is recorded in an **action log**, and the engine checks **invariants** after each action to
detect an inconsistent state.

---

## 2. Technologies

| Technology | Used for |
|---|---|
| Python | All data structures and logic (`browser_engine.py`) |
| Flask | Thin bridge: serves the page and a small JSON API (`app.py`) |
| HTML / CSS | Page structure and simple styling |
| JavaScript | Sends actions to Flask with `fetch()` and draws the returned state |
| Python standard library | `urllib.parse` (URL parsing), `unittest` (tests), `json` (in tests) |

Only one external package is installed: **Flask** (see `requirements.txt`).
There is no database, no frontend framework, and no other library.

---

## 3. Folder structure

```
browser-history-tab-cycle-engine/
|-- app.py                     Flask app: routes, JSON responses, error handlers
|-- browser_engine.py          BrowserTab, BrowserHistoryEngine, URL validation
|-- requirements.txt           Flask
|-- README.md                  This file
|
|-- templates/
|   `-- index.html             Page layout: tabs, address bar, panels, log
|
|-- static/
|   |-- css/
|   |   `-- style.css          Simple responsive styling
|   `-- js/
|       `-- app.js             fetch() calls + safe rendering of the state
|
`-- tests/
    |-- test_browser_engine.py Engine tests (no Flask needed)
    `-- test_api.py            API tests using Flask's built-in test client
```

`tests/test_api.py` is the one file added beyond the original brief. It checks the HTTP
status codes and the JSON shape automatically, using Flask's own test client (no extra
library). Deleting it would not affect the app.

---

## 4. Setup and running (Windows PowerShell)

```powershell
cd browser-history-tab-cycle-engine
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py app.py
```

Flask prints:

```
 * Running on http://127.0.0.1:5000
```

Open **http://127.0.0.1:5000** in your browser. Stop the server with **Ctrl+C**.

**If PowerShell blocks `Activate.ps1`**, do not change system security settings. Use the
virtual environment's Python directly instead:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

**macOS / Linux:** `python3 -m venv .venv`, `source .venv/bin/activate`,
`pip install -r requirements.txt`, `python3 app.py`.

**Important:** all state lives in memory. Restarting the server resets the tabs and the
log. After editing a `.py` file, restart the server to see the change.

---

## 5. Running the tests

From the project folder (the one containing `app.py`):

```powershell
py -m unittest discover -s tests -v
```

Expected ending:

```
Ran 93 tests in 0.0XXs

OK
```

(`-s tests` means "look for tests in the tests folder"; `-v` prints each test name.)

| Test group | What it proves |
|---|---|
| `TestBrowserTab` | A new tab is blank; lists behave as LIFO stacks; tabs never share lists |
| `TestInitialState` | One blank active tab `tab-1`, empty log, consistent |
| `TestVisit` | First visit, sequential visits, repeated URLs, normalization |
| `TestBackForward` | Back, Forward, the spec's 8-step table, **forward branch cleared**, scenario A |
| `TestBoundaries` | Back/Forward with nowhere to go: no crash, state unchanged, still logged |
| `TestTabs` | New tab isolation, switching restores each tab, unknown/invalid tab IDs |
| `TestCloseTab` | Close Tab scenarios A-H: inactive/active tab, right-then-left neighbour rule, last tab refused, unknown/invalid IDs, other histories untouched, repeated closing, logging, consistency after every attempt |
| `TestUrlValidation` | Valid inputs are normalized; empty/unsafe/malformed inputs rejected |
| `TestInvalidVisits` | Rejected visits are logged and change nothing |
| `TestActionLog` | Every action logged, sequence 1, 2, 3..., consistency recorded each time |
| `TestConsistencyChecker` | Deliberately broken states (including "no tabs at all") are **reported** (not repaired) |
| `TestGetState` | JSON-ready state shape, returned as a copy |
| `TestApi` | Routes (including `/api/tabs/close`), status codes 200/400/404/405, JSON errors, state always returned |

---

## 6. Using the app

| Control | What it does |
|---|---|
| Tab buttons | Click to switch to that tab. The active tab is white and joins the toolbar, like a real browser; it shows the site name and tab ID. |
| **×** on a tab | Closes that tab (tooltip "Close tab"). If it was the active tab, the tab to its right becomes active, or the tab to its left if there is none. Clicking × on the only tab shows "Cannot close the last remaining tab" and changes nothing. |
| **+ New Tab** | Opens a blank tab and makes it active. |
| Address box + **Visit** (or Enter) | Visits the URL in the active tab. `google.com` becomes `https://google.com`. |
| **Back / Forward** | Move through the active tab's history. Disabled when the stack is empty. |
| Message bar | Green = success, yellow = boundary (nowhere to go, or last tab cannot close), red = rejected input. |
| Current page | The active tab's page, or "Blank tab - enter a URL to visit". |
| Current tab history | Back stack (indigo), current page, Forward stack (teal), drawn as piles: the **top of each stack is at the top**, highlighted and labelled "top". `[0]`, `[1]`... are the Python list indexes (index 0 = bottom). |
| Consistency status | "Consistent" or a red warning with the list of broken invariants. |
| Action log | Every action, newest first: sequence, action, tab, input, result, success, consistency. |

### Demonstrating Back/Forward at a boundary

The Back/Forward buttons are disabled when there is nowhere to go (a UI convenience),
but **Python still handles the boundary itself**. To show this during a demo:

1. Open the browser's developer console (F12 -> Console).
2. Type `fetch('/api/back', {method: 'POST'})` and press Enter.
3. Refresh the page. The top log row shows `BACK ... No previous page ... No ... Passed`.

Or from PowerShell while the server is running:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:5000/api/back
```

---

## 7. Manual demonstration sequence (verified)

| Step | Action | Tab | Back stack (bottom -> top) | Current page | Forward stack (bottom -> top) |
|---|---|---|---|---|---|
| 1 | Start app | tab-1 | [] | Blank | [] |
| 2 | Visit https://example.com | tab-1 | [] | example.com | [] |
| 3 | Visit https://openai.com | tab-1 | [example.com] | openai.com | [] |
| 4 | Visit https://python.org | tab-1 | [example.com, openai.com] | python.org | [] |
| 5 | Back | tab-1 | [example.com] | openai.com | [python.org] |
| 5 | Back | tab-1 | [] | example.com | [python.org, openai.com] |
| 6 | Forward | tab-1 | [example.com] | openai.com | [python.org] |
| 7 | Visit https://developer.mozilla.org | tab-1 | [example.com, openai.com] | developer.mozilla.org | **[] (cleared)** |
| 8 | Forward | tab-1 | unchanged | developer.mozilla.org | [] -> "No next page" |
| 9 | New Tab | tab-2 | [] | Blank | [] |
| 10 | Visit https://flask.palletsprojects.com | tab-2 | [] | flask.palletsprojects.com | [] |
| 11 | Switch to tab-1 | tab-1 | [example.com, openai.com] | developer.mozilla.org | [] |
| 12 | Switch to tab-2 | tab-2 | [] | flask.palletsprojects.com | [] |
| 13 | Inspect log | - | 12 entries, sequence 1..12, every one "Passed" | | |

At step 8 the Forward button is already disabled, so use the console command from
section 6 to show the blocked attempt being logged.

### Demonstrating Close Tab (continue from step 12 above)

| Step | Action | Tabs after (left -> right) | Active tab | Message |
|---|---|---|---|---|
| 14 | New Tab | tab-1, tab-2, tab-3 | tab-3 | Opened tab-3 |
| 15 | Click × on **tab-1** (inactive) | tab-2, tab-3 | tab-3 (unchanged) | Closed tab-1 |
| 16 | Click tab-2, then × on **tab-2** (active) | tab-3 | tab-3 (right neighbour) | Closed tab-2; tab-3 is now active |
| 17 | New Tab, then × on **tab-4** (active, rightmost) | tab-3 | tab-3 (left neighbour) | Closed tab-4; tab-3 is now active |
| 18 | Click × on **tab-3** (the only tab) | tab-3 | tab-3 | Cannot close the last remaining tab (amber) |
| 19 | Inspect log | - | - | Four `CLOSE_TAB` rows (three "Yes", one "No"), every one "Passed" |

---

## 8. Architecture

```
User clicks "Back"
   -> app.js sends POST /api/back            (JavaScript, fetch)
   -> Flask route back() calls engine.go_back()   (app.py)
   -> engine moves pages between the stacks  (browser_engine.py)
   -> engine runs check_consistency() and appends a log entry
   -> Flask returns {"ok", "outcome", "message", "state"} as JSON
   -> app.js redraws tabs, current page, stacks, log and status
```

| Layer | Responsibility | Must not do |
|---|---|---|
| `app.js` | Read input, call API, draw the returned state | Keep its own copy of the history algorithm |
| `app.py` | Check the request shape, call the engine, choose the HTTP status | Contain stack logic |
| `browser_engine.py` | Tabs, stacks, active tab, log, invariants, validation | Know about HTML or Flask |
| `tests/` | Check everything automatically | Need manual clicking |

---

## 9. Implementation guide: `browser_engine.py`

### Constants

- `ALLOWED_SCHEMES = ("http", "https")`: the only accepted URL types.
- `MAX_URL_LENGTH = 2048`: longer input is rejected.
- `SUCCESS`, `BOUNDARY`, `INVALID`, `NOT_FOUND`: the possible **outcomes** of an action.
  `app.py` maps them to HTTP status codes 200, 200, 400 and 404. `BOUNDARY` is used both for
  Back/Forward with nowhere to go and for trying to close the last remaining tab.

### `normalize_url(raw)` -> `(url, error)`

Validates the user's text **without** contacting the internet. It returns a pair: either
`("https://example.com", None)` or `(None, "error message")`. Steps:

1. `None` or empty -> "Please enter a URL."; non-text -> "URL must be text."
2. `strip()` removes outer whitespace, so whitespace-only input counts as empty.
3. Too long, or containing spaces inside -> rejected.
4. If there is no `://`:
   - letters followed by `:` (like `javascript:`, `data:`, `mailto:`) is a scheme -> rejected
     (`http:example.com` gets a "malformed" message);
   - otherwise `https://` is added (`google.com` -> `https://google.com`,
     `localhost:5000` -> `https://localhost:5000`).
5. `urlparse()` (standard library) splits the URL into parts.
6. Checks: scheme must be http/https; a hostname must exist; no `user:password@`; each
   hostname part contains only letters, digits or hyphens; the port must be valid.
7. The host is lower-cased, so `Example.COM` is stored as `example.com`.

`is_valid_stored_url(value)` is used by the consistency checker. A stored value is valid
only if it is a non-empty string that `normalize_url` would return **unchanged**.

### `class BrowserTab`

| Member | Explanation |
|---|---|
| `tab_id` | e.g. `"tab-1"` |
| `back_stack` | list; **last item = top** = page reached by one Back |
| `current_page` | URL string, or `None` for a blank tab (never `""`) |
| `forward_stack` | list; last item = page reached by one Forward |
| `can_go_back()` / `can_go_forward()` | `True` if the stack is non-empty; used by the UI to enable buttons |
| `to_dict()` | Converts the tab to a dictionary for JSON. `list(...)` makes **copies**, so outside code cannot change the real stacks |
| `__repr__()` | Readable text when printed, for debugging |

The stacks are created inside `__init__`, so **every tab object gets brand-new lists**.
That is why tab histories are independent.

### `class BrowserHistoryEngine`

**State**

| Variable | Type | Why |
|---|---|---|
| `tabs` | dict `{tab_id: BrowserTab}` | Find a tab by ID in O(1) average time |
| `tab_order` | list of IDs | Remember display order (left to right) |
| `active_tab_id` | str | Which tab receives Visit/Back/Forward |
| `action_log` | list of dicts | Ordered record of every attempted action |
| `next_tab_number` | int | Makes unique IDs; only ever increases |

**Methods**

| Method | What it does |
|---|---|
| `__init__()` | Empty state, then creates `tab-1` and makes it active |
| `_create_tab()` | Builds `tab-N`, adds it to `tabs` and `tab_order`, increments the counter. Does not activate or log. |
| `get_active_tab()` | `self.tabs[self.active_tab_id]` |
| `visit(url)` | See below |
| `go_back()` | If `back_stack` is empty: boundary "No previous page". Else push current onto `forward_stack`, pop `back_stack` into current. |
| `go_forward()` | If `forward_stack` is empty: boundary "No next page". Else push current onto `back_stack`, pop `forward_stack` into current. |
| `open_tab()` | `_create_tab()`, make it active, log `OPEN_TAB`. Other tabs are untouched. |
| `switch_tab(tab_id)` | Not text/empty -> invalid. Not in `tabs` -> not_found (active tab unchanged). Otherwise set `active_tab_id`. **No history is moved.** |
| `close_tab(tab_id)` | Same ID checks as `switch_tab`. Only one tab -> boundary "Cannot close the last remaining tab". Otherwise removes the tab from `tabs` and `tab_order`; if it was active, activates the right neighbour, else the left one. Logs `CLOSE_TAB`. See section 16. |
| `_reject_bad_tab_id(action, tab_id)` | Shared by `switch_tab` and `close_tab`: returns a logged invalid/not_found result for a bad ID, or `None` if the ID is fine |
| `_finish_action(...)` | Called at the end of **every** action: runs `check_consistency()`, appends a log entry, returns the result dict |
| `_input_for_log(value)` | Turns input into a short string for the log |
| `check_consistency()` | Checks every invariant and returns `{"ok": bool, "errors": [...]}` |
| `_check_tab(tab_id, tab)` | Invariants for one tab |
| `get_state()` | The whole state as plain dicts/lists, ready for JSON |

**`visit(url)` step by step**

```python
normalized, error = normalize_url(url)       # 1. validate BEFORE changing anything
if error:
    return self._finish_action(...INVALID...)  #    rejected: logged, state unchanged
if tab.current_page is None:                  # 2. blank tab: just set it
    tab.current_page = normalized
else:                                         # 3. remember where we were
    tab.back_stack.append(tab.current_page)
    tab.current_page = normalized
tab.forward_stack.clear()                     # 4. new branch: old forward path is gone
return self._finish_action(...SUCCESS...)     # 5. check + log
```

**Why `forward_stack.clear()` is essential.** After A -> B -> C, Back to B, then Visit D,
the history is now A -> B -> D. If C stayed in the Forward stack, pressing Forward on D
would jump to C, which was never visited after D. That would be wrong. The test
`test_forward_branch_cleared` fails if this line is removed.

**Back example:** back `[A, B]`, current `C`, forward `[]`
-> `forward.append(C)` -> `current = back.pop()` = `B`
-> back `[A]`, current `B`, forward `[C]`.

### Result of every action

```python
{"success": True/False, "outcome": "success|boundary|invalid|not_found",
 "message": "Moved back to https://a.test", "log_entry": {...}}
```

### Log entry

```python
{"sequence": 3, "action": "BACK", "tab_id": "tab-1", "input": None,
 "result": "No previous page", "success": False,
 "consistency_ok": True, "consistency_errors": []}
```

`sequence` is `len(action_log) + 1`. The log only grows, so the numbers always increase.

### Invariants checked after every action

1. There is at least one tab (added with Close Tab).
2. `active_tab_id` exists in `tabs`.
3. `tab_order` has no duplicate IDs.
4. `tab_order` and `tabs` contain exactly the same IDs.
5. Every value in `tabs` is a `BrowserTab` whose `tab_id` matches its key.
6. `back_stack` and `forward_stack` are lists.
7. `current_page` is `None` or a valid URL string.
8. Every stack entry is a valid, non-empty URL string.
9. Blank-tab rule: if `current_page` is `None`, both stacks are empty.

There is deliberately **no** "no repeated URLs" rule, because visiting the same URL twice is
valid history. The checker **reports** problems and never silently repairs them. If a
check fails, the log entry shows `consistency_ok: False` with the errors, and the UI
shows a red warning.

---

## 10. Implementation guide: `app.py`

| Part | Explanation |
|---|---|
| `app = Flask(__name__)` | Creates the web app; `__name__` lets Flask find `templates/` and `static/` |
| `engine = BrowserHistoryEngine()` | One engine in memory for the whole app |
| `STATUS_CODES` | success -> 200, boundary -> 200, invalid -> 400, not_found -> 404 |
| `build_response()` | Every response is `{"ok", "outcome", "message", "state"}`, so the page always stays in sync |
| `read_json_object()` | `request.get_json(silent=True)` returns `None` instead of crashing on bad JSON; we also require a dict |
| `@app.route(...)` | Connects a URL + HTTP method to a Python function |
| Error handlers | Unknown route (404), wrong method (405) and unexpected errors (500) all return **JSON**. The traceback is printed only in the terminal, never sent to the browser |
| `app.run(..., debug=False, threaded=False)` | `debug=False`: no tracebacks in the browser. `threaded=False`: one request at a time, so two fast clicks can't change the engine simultaneously |

### API

| Method & route | Body | Purpose | Status codes |
|---|---|---|---|
| `GET /api/state` | none | Current full state | 200 |
| `POST /api/visit` | `{"url": "https://example.com"}` | Visit in the active tab | 200 / 400 |
| `POST /api/back` | none | Back in the active tab | 200 (also at the boundary) |
| `POST /api/forward` | none | Forward in the active tab | 200 (also at the boundary) |
| `POST /api/tabs` | none | Open and activate a new tab | 200 |
| `POST /api/tabs/switch` | `{"tab_id": "tab-1"}` | Switch tab | 200 / 400 / 404 |
| `POST /api/tabs/close` | `{"tab_id": "tab-2"}` | Close tab | 200 (also when the last tab is refused) / 400 / 404 |

A missing `url` key is passed to the engine as `None`, so the rejected Visit is **logged**.
A body that is not valid JSON at all is rejected by Flask with 400 before it reaches the
engine, so it is not logged. This is the "where they reach the engine" rule from the brief.

---

## 11. Implementation guide: frontend

**`index.html`**: a header, then one "browser window" containing the tab strip, a `<form>`
holding the toolbar and address bar (so the Enter key submits it), the message line, the
page view (big site name + full URL), the consistency panel, and the history panel with
the two stacks. The action-log table sits below the window. `novalidate` and
**no `required` attribute** mean an empty Visit still reaches Python, where it is
rejected and logged.

**`app.js`**

| Function | Explanation |
|---|---|
| `callApi(method, path, body)` | Uses `fetch()`; `await` waits for the reply. Always redraws from `data.state`. Shows a message if the server is unreachable. |
| `render(state)` | Calls all the render functions and enables/disables Back and Forward from `can_go_back` / `can_go_forward` |
| `renderTabs` | One `.tab-wrap` per ID in `tab_order`, holding the tab button (letter icon, site name, tab ID) and a separate × button. The active tab gets class `active`. Clicking the tab calls `/api/tabs/switch`; clicking × calls `/api/tabs/close` |
| `renderCurrentPage` | Big site name plus full URL, or the blank-tab message |
| `renderHistory`, `fillStackList` | Draw both stacks and their sizes. Items are added in Python order (index 0 = bottom); the CSS rule `flex-direction: column-reverse` draws the last item (the top) at the top of the pile, marked "top" |
| `renderConsistency` | Green "Consistent" badge, or a red "Inconsistent" badge plus the error list |
| `renderLog`, `addCell` | Log table, newest first, with a coloured label per action type |
| `showMessage` | Message colour chosen by `outcome` |

**Security:** all user text is inserted with `textContent`, never `innerHTML`. An input
like `<img src=x onerror=alert(1)>` is displayed as plain text and never runs.

**`style.css`**: plain CSS with no framework and no web fonts, so it works offline. Colours
are defined once as CSS variables in `:root` and carry meaning: **indigo = Back stack**,
**teal = Forward stack**, green = success/consistent, amber = boundary, red = rejected or
inconsistent. Flexbox lays out the tab strip and toolbar, CSS grid lays out the panels, the
log box scrolls, and `@media` rules stack everything into one column on narrow screens.
There are no animations (the spec asks for none).

---

## 12. Complexity

| Operation | Complexity | Why |
|---|---|---|
| Back / Forward | O(1) amortized | one `pop()` + one `append()` |
| Switch tab | O(1) average | dictionary lookup |
| Open tab | O(1) average | dictionary insert + list append |
| Close tab | O(T) | `tab_order.index()` and `pop(position)` scan/shift up to T IDs; the dictionary delete is O(1) average |
| Visit | O(1) amortized + O(F) | stack push, plus clearing F forward entries |
| Consistency check | O(T + H) | T tabs and H stored history entries are scanned |
| Render tab strip | O(T) | one button per tab |

---

## 13. Edge cases handled

| Case | Behaviour |
|---|---|
| Empty or whitespace-only URL | "Please enter a URL."; nothing changes; logged |
| Malformed URL / no hostname (`https://`, `a..b`, bad port) | Rejected cleanly; logged |
| `javascript:`, `data:`, `ftp://`, `mailto:`, `file:` | "Unsupported scheme"; logged |
| Back on a blank tab or at the oldest page | "No previous page"; state unchanged; logged |
| Forward with nothing ahead | "No next page"; state unchanged; logged |
| Visit after Back | Forward stack cleared completely |
| Switch to an unknown tab | 404 "Tab 'tab-99' does not exist"; active tab unchanged; logged |
| Missing/blank/non-text tab ID | 400; logged |
| Close an inactive tab | Removed; active tab unchanged |
| Close the active tab | Right neighbour becomes active; left neighbour if it was rightmost |
| Close the last remaining tab | "Cannot close the last remaining tab"; nothing changes; logged |
| Close an unknown or already-closed tab | 404 "Tab 'tab-99' does not exist"; nothing changes; logged |
| Repeated URL | Allowed; stored as another entry |
| Several tabs | Each keeps its own stacks and current page |
| Malformed JSON body | 400 JSON message, latest state returned |
| Wrong route or method | 404/405 JSON message (no traceback) |

---

## 14. Scope and limitations

- Simulation only: no web pages are loaded and no network requests are made.
- State is held in memory; restarting the server resets everything. No database.
- Single user, local use only (Flask's development server).
- Not included, by design: reopening closed tabs, bookmarks, keyboard shortcuts, accounts.
  A closed tab's history is discarded, and its ID is never reused.
- Hostnames are limited to letters, digits, hyphens and dots (no IPv6 literals or
  internationalized-domain special handling).
- The action log grows without limit while the server runs, which is fine for a demo.

---

## 15. Viva questions and answers

**Why are two stacks used instead of one?**
Back and Forward are two separate directions. Back needs the pages behind you, most
recent first; Forward needs the pages ahead of you, nearest first. Each is LIFO, so each
gets its own stack, and Back/Forward simply move the current page between them.

**What does LIFO mean?**
Last In, First Out. The item added most recently is removed first. With a Python list,
`append()` adds to the end (top) and `pop()` removes from the end.

**What exactly happens when the user clicks Back?**
JavaScript sends `POST /api/back`. Flask calls `engine.go_back()`. If `back_stack` is
empty, it returns "No previous page" and changes nothing. Otherwise it pushes
`current_page` onto `forward_stack` and pops the top of `back_stack` into `current_page`.
Then the consistency check runs, a log entry is added, and the new state is returned as
JSON and redrawn.

**Why does visiting a new page after Back clear Forward history?**
Visiting from the middle of the history starts a new branch. The old forward pages
belong to the abandoned branch and are not reachable from the new page, exactly like a
real browser. `tab.forward_stack.clear()` does this.

**How did you test that the Forward stack is cleared correctly?**
`test_forward_branch_cleared` visits A, B, C, goes Back, visits D, then presses Forward
and asserts the tab is still on D with an empty Forward stack. `test_spec_example_sequence`
checks all 8 steps of the spec's table. Removing the `clear()` line makes these tests fail.

**How do you keep histories separate across tabs?**
Each `BrowserTab` object creates its own lists in `__init__`. Navigation always calls
`get_active_tab()` and only touches that tab's lists. Tests check that new tabs are
blank and that switching restores each tab's own page and stacks.

**What is the purpose of the `tabs` dictionary and the `tab_order` list?**
The dictionary finds a tab by its ID in O(1) average time (used by switch). The list
keeps the left-to-right order used to draw the tab strip. The invariants check that both
contain exactly the same IDs.

**What is an invariant? Name three from this project.**
A rule that must always be true about the data. Examples: the active tab exists in
`tabs`; `tab_order` has no duplicates and matches `tabs`; a blank tab (current page
`None`) has empty stacks.

**When is the consistency check run, and what happens if it fails?**
After every action, including blocked and rejected ones, inside `_finish_action()`. If
it fails, the errors are stored in the log entry and the state, the UI shows a red
warning, and tests fail. The checker never silently repairs the state.

**What does the action log record?**
sequence, action, tab_id, input, result, success, consistency_ok and consistency_errors,
for every attempt, including blocked Back/Forward and rejected input.

**What happens if Back is pressed on a blank tab?**
`back_stack` is empty, so the engine returns the boundary message "No previous page".
Nothing changes, the attempt is still logged, and the HTTP status is 200 because it is a
normal outcome, not an error.

**Why is the current page stored separately from the stacks?**
So each stack means exactly one thing (pages behind / pages ahead). It also makes the
blank tab easy to represent: `current_page = None` with empty stacks.

**Why `None` and not `""` for a blank tab?**
`None` clearly means "no page". An empty string could be mistaken for a real entry; the
invariants reject empty strings in history.

**How does JavaScript communicate with Python?**
With `fetch()`: it sends an HTTP request (GET or POST with a JSON body) to a Flask route.
Flask calls the engine and replies with JSON. JavaScript then redraws the page from the
`state` in the reply. `async`/`await` waits for the reply without freezing the page.

**GET vs POST in this app?**
GET `/api/state` only reads the state. POST is used for every action that changes the
state (visit, back, forward, open tab, switch tab).

**Why is Flask used?**
The logic is in Python, but the interface is a web page. Flask is a small framework that
connects them: it serves the page and turns HTTP requests into Python function calls.

**What happens to the history when the Flask server is restarted?**
It is lost. The engine lives only in memory; a restart creates a fresh engine with one
blank tab and an empty log.

**Why are the Back/Forward buttons disabled and still checked in Python?**
Disabling is a convenience for the user. Python is the source of truth and must be safe
even if a request arrives directly (for example from the console). Both layers protect
the boundary.

**Why validate URLs in Python and not only in JavaScript?**
So invalid attempts reach the engine and are logged, and so the rule holds no matter
how the request is sent.

**How are URLs made safe to display?**
JavaScript uses `textContent`, which inserts plain text, so HTML or script in a URL is
never executed. The engine also rejects `javascript:` and `data:` URLs.

**What is the complexity of Visit?**
O(1) amortized for the push, plus O(F) to clear F forward entries.

---

## 16. Close Tab feature

### Files changed

| File | Change |
|---|---|
| `browser_engine.py` | New `close_tab(tab_id)` method; new helper `_reject_bad_tab_id()` now shared by `switch_tab` and `close_tab`; new invariant "at least one tab" in `check_consistency()` |
| `app.py` | New route `POST /api/tabs/close` |
| `static/js/app.js` | `renderTabs()` adds a × button to every tab |
| `static/css/style.css` | Styles for `.tab-wrap` and `.tab-close`, plus a colour for the `CLOSE_TAB` log label |
| `tests/test_browser_engine.py` | `TestCloseTab` (scenarios A-H) and `test_no_tabs_at_all` |
| `tests/test_api.py` | Seven API tests for `/api/tabs/close` |
| `README.md` | This section and the updates above |

`templates/index.html` did not need to change: the tab buttons are created by `app.js`.

### `close_tab(tab_id)` step by step

```python
rejected = self._reject_bad_tab_id("CLOSE_TAB", tab_id)   # 1. bad or unknown ID?
if rejected is not None:
    return rejected                                        #    logged, nothing changed
if len(self.tab_order) == 1:                               # 2. last tab?
    return self._finish_action(...BOUNDARY...)             #    refused, logged
position = self.tab_order.index(tab_id)                    # 3. where is it?
del self.tabs[tab_id]                                      #    remove from the dict
self.tab_order.pop(position)                               #    remove from the list
if tab_id == self.active_tab_id:                           # 4. was it active?
    if position < len(self.tab_order):
        self.active_tab_id = self.tab_order[position]      #    right neighbour
    else:
        self.active_tab_id = self.tab_order[position - 1]  #    left neighbour
return self._finish_action(...SUCCESS...)                  # 5. check + log
```

**How the dictionary and the list are updated.** `del self.tabs[tab_id]` removes the
`BrowserTab` object (with its Back stack, current page and Forward stack) from the
dictionary. `self.tab_order.pop(position)` removes the ID from the list, and every ID to its
right slides one place to the left. No other tab object is touched, so their histories stay
exactly as they were.

**How the new active tab is chosen (worked example).** Tabs `[tab-1, tab-2, tab-3]`, active
`tab-2`, so `position = 1`. After `pop(1)` the list is `[tab-1, tab-3]`. `tab-3` has slid into
index 1, so `tab_order[position]` is exactly the tab that used to be on the right. If instead
`tab-3` (position 2) is closed, the list becomes `[tab-1, tab-2]`; `2 < 2` is false, so there
is no right neighbour and `tab_order[position - 1]` = `tab-2`, the left neighbour.
`position - 1` is always valid here because step 2 guarantees at least one tab remains.

**What the consistency checker verifies afterwards.** `_finish_action()` runs
`check_consistency()` after every close attempt, including refused ones. For Close Tab the
key invariants are: at least one tab remains; the active tab exists in `tabs`; `tabs` and
`tab_order` contain exactly the same IDs with no duplicates. If closing forgot to update
either structure, or left `active_tab_id` pointing at the closed tab, the log row would show
"Failed" and the UI would show a red "Inconsistent" badge.

### Request flow

```
User clicks × on tab-2
   -> app.js sends POST /api/tabs/close  {"tab_id": "tab-2"}
   -> Flask route close_tab() calls engine.close_tab("tab-2")
   -> engine removes the tab, picks the new active tab, checks invariants, logs CLOSE_TAB
   -> Flask returns {"ok", "outcome", "message", "state"} with status 200 / 400 / 404
   -> app.js redraws the tab strip, page view, stacks and log from "state"
```

### Viva questions: Close Tab

**Which method did you add, and where?**
`close_tab(tab_id)` in `BrowserHistoryEngine` (`browser_engine.py`). Flask calls it from the
new route `POST /api/tabs/close`. I also moved the tab-ID checks into a helper,
`_reject_bad_tab_id()`, so `switch_tab` and `close_tab` share them instead of copying them.

**Why must the tab be removed from both `tabs` and `tab_order`?**
They describe the same set of tabs in two ways: the dictionary for fast lookup, the list for
display order. Removing from only one would break the invariant "`tabs` and `tab_order`
contain exactly the same IDs", and the checker would report it.

**Why is the position found before removing the tab?**
After `pop()` the ID is gone, so its position can no longer be looked up. The position is
needed to find the neighbours: after removal, `tab_order[position]` is the old right
neighbour and `tab_order[position - 1]` is the left neighbour.

**What happens when an inactive tab is closed?**
It is removed from both structures and `active_tab_id` is not touched, so the user stays on
the same tab.

**Why prefer the tab on the right?**
That is what real browsers such as Chrome and Firefox do: the tab next to the closed one
slides into its place, so the user's eye stays in the same spot.

**Why can't the last tab be closed?**
A browser window always shows a tab, and the rest of the engine relies on there always
being an active tab (`get_active_tab()`, Visit, Back, Forward). The engine returns
"Cannot close the last remaining tab" and changes nothing.

**Why is closing the last tab a "boundary" (HTTP 200) and not an error?**
It is a normal limit of the app, like pressing Back on the first page, not bad input. The
request was well-formed; the engine just has nowhere to go. An unknown ID is 404 and a
missing ID is 400, exactly like Switch Tab.

**Is the × button hidden or disabled on the last tab?**
No. Every tab shows its × as required. Python is the source of truth, so clicking it on the
last tab reaches the engine, which refuses and logs the attempt. This also makes the rule
easy to demonstrate.

**How do you stop a click on × from also switching to that tab?**
HTML does not allow a `<button>` inside another `<button>`, so the tab button and the ×
button are **siblings** inside a `<div class="tab-wrap">`. A click on × never reaches the
tab button's click handler. `event.stopPropagation()` is added as extra safety.

**Does closing a tab affect other tabs' history?**
No. Each `BrowserTab` owns its own lists, and `close_tab` only deletes one dictionary entry
and one list item. `test_e_closing_tab_with_history_preserves_other_histories` checks that
the other tabs' stacks are unchanged and that Back/Forward still act on the right tab.

**After closing tab-2, can a new tab be called tab-2 again?**
No. `next_tab_number` only increases, so IDs are never reused. This avoids confusion in the
action log, where `tab-2` would otherwise refer to two different tabs.

**Is a failed close attempt logged?**
Yes. Every path through `close_tab` ends in `_finish_action()`, which runs the consistency
check and appends a log entry, whether the close succeeded, was refused (last tab), or was
rejected (unknown or invalid ID).

**How did you test that consistency is checked after every close attempt?**
`test_h_consistency_checked_after_every_close_attempt` wraps `check_consistency` with
`unittest.mock` and counts the calls: five close attempts (two successful, three rejected)
produce exactly five checks. Another test corrupts `tab_order` on purpose and confirms the
next close attempt's log entry reports the problem.

**What is the complexity of closing a tab?**
O(T) for T tabs: `tab_order.index()` scans the list and `pop(position)` shifts the IDs after
it. Deleting from the dictionary is O(1) on average.

**What new invariant did you add, and why?**
"There is at least one tab." Close Tab is the only action that removes tabs, so this rule
guards against a bug that would leave the browser with no tabs at all.


## 17. Deploy online (Render)

This project is configured for a Render Python Web Service. The repository includes a `render.yaml` Blueprint and `gunicorn` in `requirements.txt`.

### Deploy with GitHub

1. Create a new GitHub repository (public or private).
2. Upload the **contents** of this project folder to the repository root (including `app.py`, `browser_engine.py`, `requirements.txt`, `render.yaml`, `templates/`, `static/`, and `tests/`). Do not upload `.venv/`.
3. In Render, connect your GitHub account and choose **New > Blueprint** (or create a Web Service from the repository).
4. If using a Blueprint, Render reads `render.yaml` and proposes the free web service. Review and apply it. If creating a Web Service manually, use:
   - Runtime: Python
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn app:app --workers 1 --threads 1 --bind 0.0.0.0:$PORT`
   - Plan: Free
5. Wait for the deploy to finish, then open the `onrender.com` URL shown by Render.

### Important deployment notes

- `gunicorn` is the production WSGI server. `py app.py` remains the local development command.
- The service runs one Gunicorn worker because this demo keeps one `BrowserHistoryEngine` in memory. Multiple worker processes would each have separate in-memory tabs and action logs.
- The app does not use a database. Tabs and the action log reset whenever the server process restarts or spins down.
- Render Free web services can spin down after 15 minutes without inbound traffic; the first request after that may take about a minute while the service starts. Open the public URL shortly before the demonstration and allow it to wake up.
- This is a demonstration app without user authentication. Anyone with the public URL can use the same shared in-memory demo state while the service is running. Do not enter private information.
