"""
Unit tests for browser_engine.py (the engine only - no Flask, no browser).

Run from the project folder (the one containing app.py):
    py -m unittest discover -s tests -v
"""

import json
import unittest
from unittest import mock  # part of unittest (standard library), not an extra package

from browser_engine import BrowserHistoryEngine, BrowserTab, normalize_url

A = "https://a.test"
B = "https://b.test"
C = "https://c.test"
D = "https://d.test"


class EngineTestCase(unittest.TestCase):
    """Base class: fresh engine for each test, plus shared helpers."""

    def setUp(self):
        # setUp runs before EVERY test, so each test gets a fresh engine.
        self.engine = BrowserHistoryEngine()

    def tab(self, tab_id=None):
        return self.engine.tabs[tab_id or self.engine.active_tab_id]

    def assert_tab(self, back, current, forward, tab_id=None):
        tab = self.tab(tab_id)
        self.assertEqual(tab.back_stack, back)
        self.assertEqual(tab.current_page, current)
        self.assertEqual(tab.forward_stack, forward)

    def assert_consistent(self):
        result = self.engine.check_consistency()
        self.assertTrue(result["ok"], result["errors"])  # test fails on any invariant violation
        self.assertEqual(result["errors"], [])


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

class TestBrowserTab(unittest.TestCase):

    def test_new_tab_is_blank(self):
        tab = BrowserTab("tab-1")
        self.assertEqual(tab.tab_id, "tab-1")
        self.assertIsNone(tab.current_page)  # blank tab uses None, not ""
        self.assertEqual(tab.back_stack, [])
        self.assertEqual(tab.forward_stack, [])
        self.assertFalse(tab.can_go_back())
        self.assertFalse(tab.can_go_forward())

    def test_list_works_as_stack_lifo(self):
        stack = BrowserTab("tab-1").back_stack
        stack.append(A)
        stack.append(B)
        self.assertEqual(stack.pop(), B)  # last in, first out
        self.assertEqual(stack.pop(), A)

    def test_each_tab_has_its_own_lists(self):
        tab1, tab2 = BrowserTab("tab-1"), BrowserTab("tab-2")
        self.assertIsNot(tab1.back_stack, tab2.back_stack)
        self.assertIsNot(tab1.forward_stack, tab2.forward_stack)

    def test_to_dict_returns_copies(self):
        tab = BrowserTab("tab-1")
        data = tab.to_dict()
        data["back_stack"].append(A)  # changing the copy...
        self.assertEqual(tab.back_stack, [])  # ...must not change the real stack


class TestInitialState(EngineTestCase):

    def test_one_blank_active_tab(self):
        self.assertEqual(list(self.engine.tabs.keys()), ["tab-1"])
        self.assertEqual(self.engine.tab_order, ["tab-1"])
        self.assertEqual(self.engine.active_tab_id, "tab-1")
        self.assertIsInstance(self.tab(), BrowserTab)
        self.assert_tab([], None, [])

    def test_log_empty_and_counter(self):
        self.assertEqual(self.engine.action_log, [])
        self.assertEqual(self.engine.next_tab_number, 2)

    def test_initial_state_is_consistent(self):
        self.assert_consistent()

    def test_get_active_tab(self):
        self.assertIs(self.engine.get_active_tab(), self.engine.tabs["tab-1"])

    def test_two_engines_do_not_share_state(self):
        other = BrowserHistoryEngine()
        self.engine.open_tab()
        self.assertEqual(other.tab_order, ["tab-1"])


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------

class TestVisit(EngineTestCase):

    def test_first_visit(self):
        result = self.engine.visit(A)
        self.assertTrue(result["success"])
        self.assertEqual(result["outcome"], "success")
        self.assert_tab([], A, [])
        self.assert_consistent()

    def test_sequential_visits(self):
        for url in (A, B, C):
            self.engine.visit(url)
        self.assert_tab([A, B], C, [])
        self.assert_consistent()

    def test_repeated_url_is_allowed(self):
        for url in (A, B, A):
            self.engine.visit(url)
        self.assert_tab([A, B], A, [])
        self.engine.go_back()
        self.engine.go_back()
        self.assert_tab([], A, [A, B])  # the full sequence is preserved
        self.assert_consistent()

    def test_same_url_twice_in_a_row(self):
        self.engine.visit(A)
        self.engine.visit(A)
        self.assert_tab([A], A, [])
        self.assert_consistent()

    def test_url_is_normalized_before_storing(self):
        self.engine.visit("  Example.COM  ")
        self.assert_tab([], "https://example.com", [])


class TestBackForward(EngineTestCase):

    def test_back(self):
        self.engine.visit(A)
        self.engine.visit(B)
        result = self.engine.go_back()
        self.assertTrue(result["success"])
        self.assert_tab([], A, [B])
        self.assert_consistent()

    def test_forward(self):
        self.engine.visit(A)
        self.engine.visit(B)
        self.engine.go_back()
        result = self.engine.go_forward()
        self.assertTrue(result["success"])
        self.assert_tab([A], B, [])
        self.assert_consistent()

    def test_spec_example_sequence(self):
        """The 8-step table from section 6.1 of the specification."""
        e = self.engine
        e.visit(A);      self.assert_tab([], A, [])
        e.visit(B);      self.assert_tab([A], B, [])
        e.visit(C);      self.assert_tab([A, B], C, [])
        e.go_back();     self.assert_tab([A], B, [C])
        e.go_back();     self.assert_tab([], A, [C, B])
        e.go_forward();  self.assert_tab([A], B, [C])
        e.visit(D);      self.assert_tab([A, B], D, [])
        result = e.go_forward()
        self.assertFalse(result["success"])
        self.assert_tab([A, B], D, [])  # C is NOT restored
        self.assert_consistent()

    def test_forward_branch_cleared(self):
        """Visit A, B, C; Back; Visit D; Forward -> stays on D."""
        for url in (A, B, C):
            self.engine.visit(url)
        self.engine.go_back()
        self.assertEqual(self.tab().forward_stack, [C])
        self.engine.visit(D)
        self.assertEqual(self.tab().forward_stack, [])  # cleared completely
        self.engine.go_forward()
        self.assert_tab([A, B], D, [])
        self.assert_consistent()

    def test_forward_branch_cleared_with_several_entries(self):
        for url in (A, B, C, D):
            self.engine.visit(url)
        self.engine.go_back()
        self.engine.go_back()
        self.engine.go_back()
        self.assertEqual(self.tab().forward_stack, [D, C, B])
        self.engine.visit("https://e.test")
        self.assert_tab([A], "https://e.test", [])

    def test_scenario_a_google_youtube_github(self):
        """Scenario A: visit 3 sites, Back twice, Forward once."""
        g, y, h = "https://google.com", "https://youtube.com", "https://github.com"
        for url in ("google.com", "youtube.com", "github.com"):
            self.assertTrue(self.engine.visit(url)["success"])
        self.assert_tab([g, y], h, [])
        self.engine.go_back()
        self.assert_tab([g], y, [h])
        self.engine.go_back()
        self.assert_tab([], g, [h, y])
        self.engine.go_forward()
        self.assert_tab([g], y, [h])
        self.assertEqual(len(self.engine.action_log), 6)
        self.assert_consistent()


class TestBoundaries(EngineTestCase):

    def test_back_on_blank_tab(self):
        result = self.engine.go_back()
        self.assertFalse(result["success"])
        self.assertEqual(result["outcome"], "boundary")
        self.assertEqual(result["message"], "No previous page")
        self.assert_tab([], None, [])
        self.assertEqual(len(self.engine.action_log), 1)  # still logged
        self.assert_consistent()

    def test_forward_on_blank_tab(self):
        result = self.engine.go_forward()
        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "No next page")
        self.assert_tab([], None, [])
        self.assertEqual(len(self.engine.action_log), 1)
        self.assert_consistent()

    def test_back_at_oldest_page(self):
        self.engine.visit(A)
        result = self.engine.go_back()
        self.assertEqual(result["outcome"], "boundary")
        self.assert_tab([], A, [])
        self.assertEqual(self.engine.action_log[-1]["result"], "No previous page")

    def test_forward_at_newest_page(self):
        self.engine.visit(A)
        self.engine.visit(B)
        result = self.engine.go_forward()
        self.assertEqual(result["outcome"], "boundary")
        self.assert_tab([A], B, [])
        self.assertEqual(self.engine.action_log[-1]["action"], "FORWARD")

    def test_back_then_forward_to_the_end(self):
        self.engine.visit(A)
        self.engine.visit(B)
        self.engine.go_back()
        self.engine.go_back()  # blocked
        self.engine.go_forward()
        self.engine.go_forward()  # blocked
        self.assert_tab([A], B, [])
        self.assert_consistent()


# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------

class TestTabs(EngineTestCase):

    def test_open_tab_creates_blank_active_tab(self):
        result = self.engine.open_tab()
        self.assertTrue(result["success"])
        self.assertEqual(self.engine.active_tab_id, "tab-2")
        self.assertEqual(self.engine.tab_order, ["tab-1", "tab-2"])
        self.assert_tab([], None, [], "tab-2")
        self.assert_consistent()

    def test_tab_ids_are_unique_and_sequential(self):
        self.engine.open_tab()
        self.engine.open_tab()
        self.assertEqual(self.engine.tab_order, ["tab-1", "tab-2", "tab-3"])
        self.assertEqual(set(self.engine.tab_order), set(self.engine.tabs))

    def test_new_tab_isolation(self):
        """Scenario C: tab 2's history is independent of tab 1."""
        self.engine.visit(A)
        self.engine.visit(B)
        self.engine.open_tab()
        self.assert_tab([], None, [], "tab-2")
        self.assert_tab([A], B, [], "tab-1")

        self.engine.visit(C)  # goes to tab-2 only
        self.engine.go_back()  # blocked in tab-2; must not use tab-1's stack
        self.assert_tab([], C, [], "tab-2")
        self.assert_tab([A], B, [], "tab-1")
        self.assert_consistent()

    def test_switch_tabs_restores_each_history(self):
        """Scenario D: each tab keeps its own current page and stacks."""
        self.engine.visit(A)
        self.engine.visit(B)
        self.engine.go_back()                # tab-1: [] A [B]
        self.engine.open_tab()
        self.engine.visit(C)
        self.engine.visit(D)                 # tab-2: [C] D []

        result = self.engine.switch_tab("tab-1")
        self.assertTrue(result["success"])
        self.assertEqual(self.engine.active_tab_id, "tab-1")
        self.assert_tab([], A, [B])
        self.engine.go_forward()             # acts on tab-1 only
        self.assert_tab([A], B, [])

        self.engine.switch_tab("tab-2")
        self.assert_tab([C], D, [])
        self.assert_consistent()

    def test_switch_to_already_active_tab(self):
        result = self.engine.switch_tab("tab-1")
        self.assertTrue(result["success"])
        self.assertEqual(self.engine.active_tab_id, "tab-1")

    def test_switch_to_unknown_tab(self):
        self.engine.visit(A)
        result = self.engine.switch_tab("tab-99")
        self.assertFalse(result["success"])
        self.assertEqual(result["outcome"], "not_found")
        self.assertEqual(self.engine.active_tab_id, "tab-1")  # unchanged
        self.assert_tab([], A, [])
        self.assertEqual(self.engine.action_log[-1]["action"], "SWITCH_TAB")
        self.assert_consistent()

    def test_switch_with_invalid_tab_id_types(self):
        for bad in (None, "", "   ", 5, ["tab-1"]):
            result = self.engine.switch_tab(bad)
            self.assertFalse(result["success"], bad)
            self.assertEqual(result["outcome"], "invalid")
            self.assertEqual(self.engine.active_tab_id, "tab-1")
        self.assertEqual(len(self.engine.action_log), 5)
        self.assert_consistent()


# ---------------------------------------------------------------------------
# Close Tab
# ---------------------------------------------------------------------------

class TestCloseTab(EngineTestCase):
    """Scenarios A-H for the Close Tab feature."""

    def open_tabs(self, count):
        """Open `count` extra tabs, so the order is tab-1 ... tab-(count+1).
        The last one opened is active (open_tab always activates the new tab)."""
        for _ in range(count):
            self.engine.open_tab()

    def assert_structures_match(self):
        """The dictionary and the list must describe exactly the same tabs."""
        self.assertEqual(set(self.engine.tabs), set(self.engine.tab_order))
        self.assertEqual(len(self.engine.tabs), len(self.engine.tab_order))
        self.assertIn(self.engine.active_tab_id, self.engine.tabs)
        self.assert_consistent()

    # --- A. Close an inactive tab -----------------------------------------

    def test_a_close_inactive_tab_keeps_active_tab(self):
        self.open_tabs(2)                        # tab-1, tab-2, tab-3 (active)
        result = self.engine.close_tab("tab-1")
        self.assertTrue(result["success"])
        self.assertEqual(result["outcome"], "success")
        self.assertEqual(result["message"], "Closed tab-1")
        self.assertEqual(self.engine.active_tab_id, "tab-3")  # unchanged
        self.assertNotIn("tab-1", self.engine.tabs)            # removed from dict
        self.assertEqual(self.engine.tab_order, ["tab-2", "tab-3"])  # and from list
        self.assert_structures_match()

    def test_a_close_inactive_tab_in_the_middle(self):
        self.open_tabs(2)
        self.engine.switch_tab("tab-1")
        self.engine.close_tab("tab-2")
        self.assertEqual(self.engine.active_tab_id, "tab-1")
        self.assertEqual(self.engine.tab_order, ["tab-1", "tab-3"])
        self.assert_structures_match()

    # --- B. Close the active tab ------------------------------------------

    def test_b_close_active_tab_activates_right_neighbour(self):
        self.open_tabs(2)                        # tab-1, tab-2, tab-3
        self.engine.switch_tab("tab-2")
        result = self.engine.close_tab("tab-2")
        self.assertTrue(result["success"])
        self.assertEqual(self.engine.active_tab_id, "tab-3")  # the tab on the right
        self.assertEqual(result["message"], "Closed tab-2; tab-3 is now active")
        self.assertEqual(self.engine.tab_order, ["tab-1", "tab-3"])
        self.assert_structures_match()

    def test_b_close_first_tab_when_active_activates_right_neighbour(self):
        self.open_tabs(1)
        self.engine.switch_tab("tab-1")
        self.engine.close_tab("tab-1")
        self.assertEqual(self.engine.active_tab_id, "tab-2")
        self.assert_structures_match()

    def test_b_close_rightmost_active_tab_activates_left_neighbour(self):
        self.open_tabs(2)                        # tab-3 is active and rightmost
        self.engine.close_tab("tab-3")
        self.assertEqual(self.engine.active_tab_id, "tab-2")  # no right tab -> left
        self.assertEqual(self.engine.tab_order, ["tab-1", "tab-2"])
        self.assert_structures_match()

    def test_b_new_active_tab_receives_navigation(self):
        self.engine.visit(A)                     # tab-1: [] A []
        self.open_tabs(1)                        # tab-2 active
        self.engine.close_tab("tab-2")           # tab-1 becomes active
        self.engine.visit(B)                     # must go to tab-1
        self.assert_tab([A], B, [], "tab-1")
        self.assert_consistent()

    # --- C. Close the last remaining tab ----------------------------------

    def test_c_cannot_close_last_tab(self):
        self.engine.visit(A)
        self.engine.visit(B)
        result = self.engine.close_tab("tab-1")
        self.assertFalse(result["success"])
        self.assertEqual(result["outcome"], "boundary")
        self.assertEqual(result["message"], "Cannot close the last remaining tab")
        # The original tab is fully preserved.
        self.assertEqual(self.engine.tab_order, ["tab-1"])
        self.assertEqual(list(self.engine.tabs), ["tab-1"])
        self.assertEqual(self.engine.active_tab_id, "tab-1")
        self.assert_tab([A], B, [])
        self.assert_consistent()

    def test_c_last_tab_after_closing_others(self):
        self.open_tabs(2)
        self.engine.close_tab("tab-1")
        self.engine.close_tab("tab-2")
        result = self.engine.close_tab("tab-3")
        self.assertEqual(result["outcome"], "boundary")
        self.assertEqual(self.engine.tab_order, ["tab-3"])
        self.assertEqual(self.engine.active_tab_id, "tab-3")
        self.assert_consistent()

    # --- D. Unknown or invalid tab ID -------------------------------------

    def test_d_close_unknown_tab(self):
        self.engine.visit(A)
        self.open_tabs(1)
        before = self.engine.get_state()
        result = self.engine.close_tab("tab-99")
        self.assertFalse(result["success"])
        self.assertEqual(result["outcome"], "not_found")
        self.assertEqual(result["message"], "Tab 'tab-99' does not exist")
        after = self.engine.get_state()
        # Nothing changed except the new log entry.
        for key in ("active_tab_id", "tab_order", "tabs"):
            self.assertEqual(after[key], before[key], key)
        self.assert_consistent()

    def test_d_close_already_closed_tab(self):
        self.open_tabs(1)
        self.engine.close_tab("tab-1")
        result = self.engine.close_tab("tab-1")  # closing it a second time
        self.assertEqual(result["outcome"], "not_found")
        self.assertEqual(self.engine.tab_order, ["tab-2"])
        self.assert_consistent()

    def test_d_close_with_invalid_tab_id_types(self):
        self.open_tabs(1)
        for bad in (None, "", "   ", 5, ["tab-1"]):
            result = self.engine.close_tab(bad)
            self.assertFalse(result["success"], bad)
            self.assertEqual(result["outcome"], "invalid")
        self.assertEqual(self.engine.tab_order, ["tab-1", "tab-2"])
        self.assertEqual(self.engine.active_tab_id, "tab-2")
        self.assert_consistent()

    # --- E. Other tabs keep their own history -----------------------------

    def test_e_closing_tab_with_history_preserves_other_histories(self):
        e = self.engine
        e.visit(A); e.visit(B); e.go_back()          # tab-1: [] A [B]
        e.open_tab(); e.visit(C); e.visit(D)         # tab-2: [C] D []
        e.open_tab(); e.visit(A); e.visit(C); e.go_back()  # tab-3: [] A [C]

        e.switch_tab("tab-2")
        result = e.close_tab("tab-2")                # close the tab WITH history
        self.assertTrue(result["success"])
        self.assertNotIn("tab-2", e.tabs)
        self.assertEqual(e.active_tab_id, "tab-3")

        self.assert_tab([], A, [B], "tab-1")         # untouched
        self.assert_tab([], A, [C], "tab-3")         # untouched
        e.go_forward()                               # acts on tab-3 only
        self.assert_tab([A], C, [], "tab-3")
        self.assert_tab([], A, [B], "tab-1")
        self.assert_consistent()

    def test_e_closed_tab_id_is_never_reused(self):
        self.open_tabs(1)
        self.engine.close_tab("tab-2")
        self.engine.open_tab()
        self.assertEqual(self.engine.tab_order, ["tab-1", "tab-3"])
        self.assert_tab([], None, [], "tab-3")       # a brand-new blank tab

    # --- F. Repeated closing ---------------------------------------------

    def test_f_close_tabs_repeatedly(self):
        self.open_tabs(5)                            # tab-1 ... tab-6, tab-6 active
        self.engine.switch_tab("tab-3")
        expected_active = ["tab-4", "tab-5", "tab-6", "tab-2", "tab-1", "tab-1"]
        for expected in expected_active:
            self.engine.close_tab(self.engine.active_tab_id)
            self.assertEqual(self.engine.active_tab_id, expected)
            self.assert_structures_match()
        self.assertEqual(self.engine.tab_order, ["tab-1"])  # last close was refused

    def test_f_mixed_open_close_switch(self):
        e = self.engine
        steps = [
            (e.open_tab, ()), (e.open_tab, ()), (e.close_tab, ("tab-1",)),
            (e.open_tab, ()), (e.switch_tab, ("tab-2",)), (e.close_tab, ("tab-2",)),
            (e.close_tab, ("tab-4",)), (e.open_tab, ()), (e.close_tab, ("tab-3",)),
            (e.close_tab, ("tab-5",)),
        ]
        for method, args in steps:
            method(*args)
            self.assert_structures_match()
        self.assertEqual(e.tab_order, ["tab-5"])
        self.assertEqual(e.active_tab_id, "tab-5")

    # --- G. Action logging ------------------------------------------------

    def test_g_every_close_attempt_is_logged(self):
        self.open_tabs(1)
        self.engine.close_tab("tab-2")    # success
        self.engine.close_tab("tab-1")    # refused: last tab
        self.engine.close_tab("tab-99")   # unknown
        self.engine.close_tab("")         # invalid
        log = self.engine.action_log[-4:]
        self.assertEqual([entry["action"] for entry in log], ["CLOSE_TAB"] * 4)
        self.assertEqual([entry["success"] for entry in log], [True, False, False, False])
        self.assertEqual([entry["tab_id"] for entry in log], ["tab-2", "tab-1", "tab-99", None])
        self.assertEqual([entry["input"] for entry in log], ["tab-2", "tab-1", "tab-99", ""])
        self.assertEqual(log[0]["result"], "Closed tab-2; tab-1 is now active")
        self.assertEqual(log[1]["result"], "Cannot close the last remaining tab")
        sequences = [entry["sequence"] for entry in self.engine.action_log]
        self.assertEqual(sequences, list(range(1, len(sequences) + 1)))

    # --- H. Consistency checking -----------------------------------------

    def test_h_consistency_checked_after_every_close_attempt(self):
        self.open_tabs(2)
        attempts = ["tab-1", "tab-3", "tab-99", None, "tab-2"]  # 2 ok, 3 rejected
        real_check = self.engine.check_consistency
        with mock.patch.object(self.engine, "check_consistency",
                               side_effect=real_check) as spy:
            for tab_id in attempts:
                self.engine.close_tab(tab_id)
        self.assertEqual(spy.call_count, len(attempts))  # once per attempt
        for entry in self.engine.action_log[-len(attempts):]:
            self.assertTrue(entry["consistency_ok"], entry)
            self.assertEqual(entry["consistency_errors"], [])

    def test_h_corruption_is_reported_in_close_log_entry(self):
        self.open_tabs(1)
        self.engine.tab_order.append("ghost")    # deliberately corrupt the list
        self.engine.close_tab("tab-99")
        entry = self.engine.action_log[-1]
        self.assertFalse(entry["consistency_ok"])
        self.assertTrue(any("ghost" in err for err in entry["consistency_errors"]))


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------

class TestUrlValidation(unittest.TestCase):

    def test_valid_and_normalized(self):
        cases = {
            "https://example.com": "https://example.com",
            "http://example.com": "http://example.com",
            "  https://a.test  ": "https://a.test",
            "google.com": "https://google.com",
            "HTTPS://Example.COM/Path?q=1": "https://example.com/Path?q=1",
            "localhost:5000": "https://localhost:5000",
            "example.com:8080/x": "https://example.com:8080/x",
            "https://example.com/a:b": "https://example.com/a:b",
        }
        for raw, expected in cases.items():
            self.assertEqual(normalize_url(raw), (expected, None), raw)

    def test_invalid(self):
        bad_inputs = [
            None, 5, "", "   ", "\t\n",
            "javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,hi",
            "mailto:me@a.test", "ftp://a.test", "file:///etc/passwd",
            "https://", "http://", "http:example.com", "https:///path",
            "https://a b.com", "https://exa_mple.com", "https://a..b",
            "https://a.test:abc", "https://a.test:99999",
            "https://user:pw@a.test",
            "https://" + "a" * 3000 + ".com",
        ]
        for raw in bad_inputs:
            url, error = normalize_url(raw)
            self.assertIsNone(url, raw)
            self.assertIsInstance(error, str, raw)


class TestInvalidVisits(EngineTestCase):

    def test_invalid_visit_is_rejected_logged_and_harmless(self):
        self.engine.visit(A)
        self.engine.visit(B)
        self.engine.go_back()  # state: [] A [B]
        for bad in ("", "   ", "javascript:alert(1)", "data:x", "https://", None, 42):
            result = self.engine.visit(bad)
            self.assertFalse(result["success"], bad)
            self.assertEqual(result["outcome"], "invalid")
            self.assert_tab([], A, [B])  # forward stack NOT cleared by a rejected visit
            self.assertEqual(self.engine.action_log[-1]["action"], "VISIT")
            self.assertFalse(self.engine.action_log[-1]["success"])
            self.assert_consistent()

    def test_empty_visit_on_blank_tab(self):
        result = self.engine.visit("")
        self.assertEqual(result["message"], "Please enter a URL.")
        self.assert_tab([], None, [])
        self.assertEqual(self.engine.action_log[0]["input"], "")

    def test_invalid_visit_does_not_touch_other_tabs(self):
        self.engine.visit(A)
        self.engine.open_tab()
        self.engine.visit("javascript:alert(1)")
        self.assert_tab([], A, [], "tab-1")
        self.assert_tab([], None, [], "tab-2")

    def test_long_input_is_shortened_in_log(self):
        self.engine.visit("x" * 5000)
        logged = self.engine.action_log[-1]["input"]
        self.assertLessEqual(len(logged), 203)


# ---------------------------------------------------------------------------
# Action log and consistency
# ---------------------------------------------------------------------------

class TestActionLog(EngineTestCase):

    def run_mixed_actions(self):
        e = self.engine
        e.go_back()               # 1 blocked
        e.visit(A)                # 2
        e.visit("")               # 3 rejected
        e.visit(B)                # 4
        e.go_back()               # 5
        e.go_forward()            # 6
        e.go_forward()            # 7 blocked
        e.open_tab()              # 8
        e.switch_tab("tab-1")     # 9
        e.switch_tab("missing")   # 10 rejected

    def test_every_action_is_logged_in_order(self):
        """Scenario G: every action is logged with an increasing sequence."""
        self.run_mixed_actions()
        log = self.engine.action_log
        self.assertEqual(len(log), 10)
        self.assertEqual([entry["sequence"] for entry in log], list(range(1, 11)))
        self.assertEqual(
            [entry["action"] for entry in log],
            ["BACK", "VISIT", "VISIT", "VISIT", "BACK", "FORWARD", "FORWARD",
             "OPEN_TAB", "SWITCH_TAB", "SWITCH_TAB"],
        )
        self.assertEqual(
            [entry["success"] for entry in log],
            [False, True, False, True, True, True, False, True, True, False],
        )

    def test_log_entry_fields(self):
        self.engine.visit(A)
        entry = self.engine.action_log[0]
        self.assertEqual(
            set(entry),
            {"sequence", "action", "tab_id", "input", "result", "success",
             "consistency_ok", "consistency_errors"},
        )
        self.assertEqual(entry["tab_id"], "tab-1")
        self.assertEqual(entry["input"], A)
        self.assertEqual(entry["result"], "Visited " + A)

    def test_consistency_checked_after_every_action(self):
        """Scenario G: each log entry carries a consistency result."""
        self.run_mixed_actions()
        for entry in self.engine.action_log:
            self.assertTrue(entry["consistency_ok"], entry)
            self.assertEqual(entry["consistency_errors"], [])

    def test_open_tab_logged_with_new_tab_id(self):
        self.engine.open_tab()
        self.assertEqual(self.engine.action_log[-1]["tab_id"], "tab-2")
        self.assertEqual(self.engine.action_log[-1]["action"], "OPEN_TAB")


class TestConsistencyChecker(EngineTestCase):
    """Deliberately break the state and confirm the checker REPORTS it."""

    def assert_detects(self, fragment):
        result = self.engine.check_consistency()
        self.assertFalse(result["ok"])
        self.assertTrue(any(fragment in err for err in result["errors"]), result["errors"])

    def test_missing_active_tab(self):
        self.engine.active_tab_id = "tab-99"
        self.assert_detects("Active tab")

    def test_duplicate_in_tab_order(self):
        self.engine.tab_order.append("tab-1")
        self.assert_detects("duplicate")

    def test_unknown_id_in_tab_order(self):
        self.engine.tab_order.append("tab-7")
        self.assert_detects("unknown tab ID")

    def test_tab_missing_from_order(self):
        self.engine.tab_order.clear()
        self.assert_detects("missing from tab_order")

    def test_no_tabs_at_all(self):
        self.engine.tabs.clear()
        self.engine.tab_order.clear()
        self.assert_detects("no tabs")

    def test_non_tab_object(self):
        self.engine.tabs["tab-1"] = "not a tab"
        self.assert_detects("not a BrowserTab")

    def test_stack_not_a_list(self):
        self.engine.visit(A)
        self.tab().back_stack = "oops"
        self.assert_detects("not a list")

    def test_empty_string_entry(self):
        self.engine.visit(A)
        self.tab().back_stack.append("")
        self.assert_detects("invalid entry")

    def test_invalid_current_page(self):
        self.tab().current_page = "javascript:alert(1)"
        self.assert_detects("not a valid URL")

    def test_blank_tab_with_history(self):
        self.tab().back_stack.append(A)
        self.assert_detects("blank tab")

    def test_repeated_urls_are_not_an_error(self):
        for url in (A, A, A, B, A):
            self.engine.visit(url)
        self.assert_consistent()

    def test_failed_check_is_recorded_in_log(self):
        self.tab().back_stack.append(A)  # corrupt: blank tab with history
        self.engine.go_forward()
        entry = self.engine.action_log[-1]
        self.assertFalse(entry["consistency_ok"])
        self.assertTrue(entry["consistency_errors"])
        # The checker reports but does not silently repair.
        self.assertEqual(self.tab().back_stack, [A])


class TestGetState(EngineTestCase):

    def test_state_shape_and_json(self):
        self.engine.visit(A)
        self.engine.visit(B)
        state = self.engine.get_state()
        json.dumps(state)  # must be JSON-serializable
        self.assertEqual(state["active_tab_id"], "tab-1")
        self.assertEqual(state["tab_order"], ["tab-1"])
        self.assertEqual(state["tabs"]["tab-1"], {
            "tab_id": "tab-1",
            "back_stack": [A],
            "current_page": B,
            "forward_stack": [],
            "can_go_back": True,
            "can_go_forward": False,
        })
        self.assertEqual(len(state["action_log"]), 2)
        self.assertEqual(state["consistency"], {"ok": True, "errors": []})

    def test_state_is_a_copy(self):
        self.engine.visit(A)
        state = self.engine.get_state()
        state["tabs"]["tab-1"]["back_stack"].append("x")
        state["tab_order"].append("x")
        self.assert_consistent()


if __name__ == "__main__":
    unittest.main()
