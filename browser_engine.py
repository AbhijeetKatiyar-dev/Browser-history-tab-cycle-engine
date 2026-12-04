"""
browser_engine.py - the core logic of the Browser History and Tab Cycle Engine.

This file is plain Python. It knows nothing about Flask, HTML or JavaScript,
so it can be tested on its own with unittest.

Contents:
  normalize_url()        - validates and cleans a URL typed by the user
  BrowserTab             - one tab: Back stack, current page, Forward stack
  BrowserHistoryEngine   - all tabs, the active tab, the action log and
                           the consistency checker
"""

from urllib.parse import urlparse

ALLOWED_SCHEMES = ("http", "https")
MAX_URL_LENGTH = 2048     # very long input is rejected instead of stored
MAX_LOG_INPUT_LENGTH = 200  # long rejected input is shortened in the log

# "outcome" values returned by every engine action.
# app.py turns these into HTTP status codes.
SUCCESS = "success"       # the state changed as requested
BOUNDARY = "boundary"     # Back/Forward had nowhere to go, or the last tab
                          # cannot be closed (normal limits, not errors)
INVALID = "invalid"       # bad input, e.g. empty or unsafe URL
NOT_FOUND = "not_found"   # switch to / close a tab ID that does not exist


# ---------------------------------------------------------------------------
# URL validation
# ---------------------------------------------------------------------------

def normalize_url(raw):
    """Validate a URL and return it in a clean, standard form.

    Returns a pair (url, error):
      - on success: ("https://example.com", None)
      - on failure: (None, "a friendly error message")

    Nothing is fetched from the internet; we only check the text.
    """
    if raw is None:
        return None, "Please enter a URL."
    if not isinstance(raw, str):
        return None, "URL must be text."

    text = raw.strip()  # remove spaces/newlines at both ends
    if text == "":
        return None, "Please enter a URL."
    if len(text) > MAX_URL_LENGTH:
        return None, f"URL is too long (maximum {MAX_URL_LENGTH} characters)."
    if any(ch.isspace() for ch in text):
        return None, "URL must not contain spaces."

    # Work out whether the user typed a scheme ("https://", "javascript:", ...).
    if "://" not in text:
        before_colon, colon, after_colon = text.partition(":")
        # "javascript:alert(1)", "data:...", "mailto:..." have a scheme but no "://".
        # A scheme is letters only, so "example.com/a:b" is not a scheme.
        # "localhost:5000" is a host followed by a port number,
        # so a colon followed by a digit is NOT treated as a scheme.
        looks_like_scheme = before_colon.isascii() and before_colon.isalpha()
        if colon and looks_like_scheme and not after_colon[:1].isdigit():
            scheme = before_colon.lower()
            if scheme in ALLOWED_SCHEMES:
                return None, f"Malformed URL: expected '{scheme}://' at the start."
            return None, f"Unsupported scheme '{scheme}'. Only http and https are allowed."
        # No scheme typed (e.g. "google.com"): add https:// for convenience.
        text = "https://" + text

    parsed = urlparse(text)

    if parsed.scheme not in ALLOWED_SCHEMES:  # urlparse already lower-cases the scheme
        return None, f"Unsupported scheme '{parsed.scheme}'. Only http and https are allowed."

    hostname = parsed.hostname  # lower-cased by urlparse; None if missing
    if not hostname:
        return None, "Malformed URL: a hostname is required (e.g. example.com)."
    if parsed.username is not None or parsed.password is not None:
        return None, "URLs containing a username or password are not supported."

    # Each part between dots must be non-empty letters/digits/hyphens.
    for label in hostname.split("."):
        if label == "" or not all(ch.isalnum() or ch == "-" for ch in label):
            return None, f"Malformed URL: '{hostname}' is not a valid hostname."

    try:
        parsed.port  # raises ValueError for ports like ":abc" or ":99999"
    except ValueError:
        return None, "Malformed URL: the port number is invalid."

    # Store the host in lower case so "Example.COM" and "example.com" match.
    normalized = parsed._replace(netloc=parsed.netloc.lower()).geturl()
    return normalized, None


def is_valid_stored_url(value):
    """True if value is a URL string that is already in normalized form.

    Used by the consistency checker: anything stored in history must be
    exactly what normalize_url() would have produced.
    """
    if not isinstance(value, str) or value == "":
        return False
    normalized, error = normalize_url(value)
    return error is None and normalized == value


# ---------------------------------------------------------------------------
# One tab
# ---------------------------------------------------------------------------

class BrowserTab:
    """One browser tab with its own, independent navigation history.

    A Python list is used as a stack:
      - append(item) pushes onto the top
      - pop()        removes and returns the top
    The END of the list is the TOP of the stack.
    """

    def __init__(self, tab_id):
        self.tab_id = tab_id

        # Pages behind the current page.
        # The last item is the page you reach by pressing Back once.
        self.back_stack = []

        # The page currently shown in this tab.
        # None means "blank tab" - we never store "" as a fake page.
        self.current_page = None

        # Pages ahead of the current page.
        # The last item is the page you reach by pressing Forward once.
        self.forward_stack = []

    def can_go_back(self):
        return len(self.back_stack) > 0

    def can_go_forward(self):
        return len(self.forward_stack) > 0

    def to_dict(self):
        """Convert the tab into a plain dictionary (for JSON).

        list(...) makes a copy, so code that receives this dictionary
        cannot accidentally change the real stacks.
        """
        return {
            "tab_id": self.tab_id,
            "back_stack": list(self.back_stack),
            "current_page": self.current_page,
            "forward_stack": list(self.forward_stack),
            "can_go_back": self.can_go_back(),
            "can_go_forward": self.can_go_forward(),
        }

    def __repr__(self):
        # Readable description when a tab is printed (useful for debugging).
        return (
            f"BrowserTab({self.tab_id!r}, back={self.back_stack}, "
            f"current={self.current_page!r}, forward={self.forward_stack})"
        )


# ---------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------

class BrowserHistoryEngine:
    """Owns every tab, the active tab, the action log and the invariant checks.

    State:
      tabs            dict  tab ID -> BrowserTab    (fast lookup by ID)
      tab_order       list  tab IDs in display order (left to right)
      active_tab_id   str   ID of the tab receiving navigation actions
      action_log      list  one dictionary per attempted action, in order
      next_tab_number int   counter used to make unique IDs: tab-1, tab-2, ...

    Every public action (visit, go_back, go_forward, open_tab, switch_tab,
    close_tab) returns a result dictionary:
      {"success": bool, "outcome": "...", "message": "...", "log_entry": {...}}
    """

    def __init__(self):
        self.tabs = {}
        self.tab_order = []
        self.action_log = []
        self.next_tab_number = 1

        # A browser always starts with one blank tab, and that tab is active.
        first_tab = self._create_tab()
        self.active_tab_id = first_tab.tab_id

    # ----- helpers -------------------------------------------------------

    def _create_tab(self):
        """Create a new blank tab, register it, and return it.

        Does NOT make the tab active and does NOT log anything; open_tab() does that.
        The leading underscore means "internal helper".
        """
        tab_id = f"tab-{self.next_tab_number}"
        self.next_tab_number += 1  # never reused, so every ID is unique

        tab = BrowserTab(tab_id)
        self.tabs[tab_id] = tab        # dictionary: find the tab by ID later
        self.tab_order.append(tab_id)  # list: remember where it appears
        return tab

    def get_active_tab(self):
        """Return the BrowserTab object that is currently active."""
        return self.tabs[self.active_tab_id]

    def _finish_action(self, action, tab_id, input_value, success, outcome, message):
        """Run the consistency check, write the log entry, build the result.

        EVERY public action ends by calling this - whether it succeeded,
        hit a Back/Forward boundary, or was rejected.
        """
        consistency = self.check_consistency()

        log_entry = {
            "sequence": len(self.action_log) + 1,  # 1, 2, 3 ... (log only grows)
            "action": action,
            "tab_id": tab_id,
            "input": self._input_for_log(input_value),
            "result": message,
            "success": success,
            "consistency_ok": consistency["ok"],
            "consistency_errors": consistency["errors"],
        }
        self.action_log.append(log_entry)

        return {
            "success": success,
            "outcome": outcome,
            "message": message,
            "log_entry": log_entry,
        }

    @staticmethod
    def _input_for_log(value):
        """Turn any input into a short string for the log (None stays None)."""
        if value is None:
            return None
        text = value if isinstance(value, str) else repr(value)
        if len(text) > MAX_LOG_INPUT_LENGTH:
            text = text[:MAX_LOG_INPUT_LENGTH] + "..."
        return text

    # ----- navigation ----------------------------------------------------

    def visit(self, url):
        """Visit a URL in the active tab."""
        tab = self.get_active_tab()

        # 1. Validate BEFORE changing anything.
        normalized, error = normalize_url(url)
        if error:
            return self._finish_action("VISIT", tab.tab_id, url, False, INVALID, error)

        # 2./3. Blank tab: just set the page. Otherwise push current page onto Back.
        if tab.current_page is None:
            tab.current_page = normalized
        else:
            tab.back_stack.append(tab.current_page)
            tab.current_page = normalized

        # 4. A new visit starts a new branch: the old forward path is gone.
        tab.forward_stack.clear()

        # 5. Log and check.
        return self._finish_action("VISIT", tab.tab_id, url, True, SUCCESS,
                                   f"Visited {normalized}")

    def go_back(self):
        """Move one page back in the active tab, if possible."""
        tab = self.get_active_tab()

        if not tab.back_stack:  # empty list is "falsy"
            return self._finish_action("BACK", tab.tab_id, None, False, BOUNDARY,
                                       "No previous page")

        tab.forward_stack.append(tab.current_page)  # current page goes ahead of us
        tab.current_page = tab.back_stack.pop()     # top of Back becomes current
        return self._finish_action("BACK", tab.tab_id, None, True, SUCCESS,
                                   f"Moved back to {tab.current_page}")

    def go_forward(self):
        """Move one page forward in the active tab, if possible."""
        tab = self.get_active_tab()

        if not tab.forward_stack:
            return self._finish_action("FORWARD", tab.tab_id, None, False, BOUNDARY,
                                       "No next page")

        tab.back_stack.append(tab.current_page)     # current page goes behind us
        tab.current_page = tab.forward_stack.pop()  # top of Forward becomes current
        return self._finish_action("FORWARD", tab.tab_id, None, True, SUCCESS,
                                   f"Moved forward to {tab.current_page}")

    # ----- tabs ----------------------------------------------------------

    def open_tab(self):
        """Open a new blank tab and make it active. Other tabs are untouched."""
        tab = self._create_tab()
        self.active_tab_id = tab.tab_id
        return self._finish_action("OPEN_TAB", tab.tab_id, None, True, SUCCESS,
                                   f"Opened {tab.tab_id}")

    def _reject_bad_tab_id(self, action, tab_id):
        """Shared check used by switch_tab() and close_tab().

        If tab_id is missing, not text, or unknown, the attempt is logged
        (via _finish_action) and the rejected result is returned.
        If tab_id is fine, None is returned and the caller carries on.
        Nothing in the state is changed here.
        """
        if not isinstance(tab_id, str) or tab_id.strip() == "":
            return self._finish_action(action, None, tab_id, False, INVALID,
                                       "A tab ID is required.")

        if tab_id not in self.tabs:  # dictionary membership test: O(1) average
            return self._finish_action(action, tab_id, tab_id, False, NOT_FOUND,
                                       f"Tab '{tab_id}' does not exist")
        return None

    def switch_tab(self, tab_id):
        """Make an existing tab active. No history is moved or cleared."""
        rejected = self._reject_bad_tab_id("SWITCH_TAB", tab_id)
        if rejected is not None:
            return rejected  # active_tab_id is NOT changed.

        self.active_tab_id = tab_id
        return self._finish_action("SWITCH_TAB", tab_id, tab_id, True, SUCCESS,
                                   f"Switched to {tab_id}")

    def close_tab(self, tab_id):
        """Close a tab. Other tabs and their histories are untouched.

        If the ACTIVE tab is closed, the tab that was immediately to its
        right becomes active; if there is none, the tab to its left does.
        The last remaining tab can never be closed.
        """
        # 1. Validate BEFORE changing anything (same rules as switch_tab).
        rejected = self._reject_bad_tab_id("CLOSE_TAB", tab_id)
        if rejected is not None:
            return rejected

        # 2. A browser always keeps at least one tab.
        if len(self.tab_order) == 1:
            return self._finish_action("CLOSE_TAB", tab_id, tab_id, False, BOUNDARY,
                                       "Cannot close the last remaining tab")

        # 3. Remember the tab's position, then remove it from BOTH structures.
        position = self.tab_order.index(tab_id)  # e.g. 1 for the 2nd tab
        del self.tabs[tab_id]                    # dictionary: forget the tab object
        self.tab_order.pop(position)             # list: remove the ID at that position

        # 4. Choose a new active tab only if the closed tab was the active one.
        message = f"Closed {tab_id}"
        if tab_id == self.active_tab_id:
            # After pop(), the tab that was on the right has slid into `position`.
            if position < len(self.tab_order):
                self.active_tab_id = self.tab_order[position]      # right neighbour
            else:
                self.active_tab_id = self.tab_order[position - 1]  # left neighbour
            message += f"; {self.active_tab_id} is now active"

        # 5. Log and check.
        return self._finish_action("CLOSE_TAB", tab_id, tab_id, True, SUCCESS, message)

    # ----- consistency ---------------------------------------------------

    def check_consistency(self):
        """Check every invariant. Reports problems; never repairs them.

        Returns {"ok": True/False, "errors": [list of messages]}.
        Note: repeated URLs are allowed, so there is no "duplicate URL" check.
        """
        errors = []

        # Engine-wide: tabs must be a dict and tab_order a list.
        if not isinstance(self.tabs, dict):
            return {"ok": False, "errors": ["tabs is not a dictionary"]}
        if not isinstance(self.tab_order, list):
            return {"ok": False, "errors": ["tab_order is not a list"]}

        # There is always at least one tab (Close Tab must never remove the last one).
        if len(self.tabs) == 0:
            errors.append("Engine has no tabs (at least one tab is required)")

        # Active tab exists.
        if self.active_tab_id not in self.tabs:
            errors.append(f"Active tab '{self.active_tab_id}' does not exist")

        # Unique tab IDs in tab_order.
        if len(self.tab_order) != len(set(self.tab_order)):
            errors.append("tab_order contains duplicate tab IDs")

        # tab_order and tabs contain exactly the same IDs.
        for tab_id in self.tab_order:
            if tab_id not in self.tabs:
                errors.append(f"tab_order contains unknown tab ID '{tab_id}'")
        for tab_id in self.tabs:
            if tab_id not in self.tab_order:
                errors.append(f"Tab '{tab_id}' is missing from tab_order")

        # Every tab individually.
        for tab_id, tab in self.tabs.items():
            errors.extend(self._check_tab(tab_id, tab))

        return {"ok": len(errors) == 0, "errors": errors}

    @staticmethod
    def _check_tab(tab_id, tab):
        """Return a list of problems found in one tab."""
        errors = []

        if not isinstance(tab, BrowserTab):
            return [f"Tab '{tab_id}' is not a BrowserTab object"]
        if tab.tab_id != tab_id:
            errors.append(f"Tab stored under '{tab_id}' has tab_id '{tab.tab_id}'")

        # Stack types.
        stacks_are_lists = True
        for name in ("back_stack", "forward_stack"):
            if not isinstance(getattr(tab, name), list):
                errors.append(f"{tab_id}: {name} is not a list")
                stacks_are_lists = False

        # Current page is None or a valid URL string.
        if tab.current_page is not None and not is_valid_stored_url(tab.current_page):
            errors.append(f"{tab_id}: current_page {tab.current_page!r} is not a valid URL")

        if not stacks_are_lists:
            return errors  # cannot safely look inside non-list stacks

        # Every stored entry is a valid URL string.
        for name in ("back_stack", "forward_stack"):
            for entry in getattr(tab, name):
                if not is_valid_stored_url(entry):
                    errors.append(f"{tab_id}: {name} contains invalid entry {entry!r}")

        # Blank-tab rule.
        if tab.current_page is None and (tab.back_stack or tab.forward_stack):
            errors.append(f"{tab_id}: blank tab (no current page) must have empty stacks")

        return errors

    # ----- output --------------------------------------------------------

    def get_state(self):
        """Return the full state as plain dictionaries/lists (ready for JSON)."""
        return {
            "active_tab_id": self.active_tab_id,
            "tab_order": list(self.tab_order),
            "tabs": {tab_id: self.tabs[tab_id].to_dict()
                     for tab_id in self.tab_order if tab_id in self.tabs},
            "action_log": [dict(entry) for entry in self.action_log],
            "consistency": self.check_consistency(),
        }
