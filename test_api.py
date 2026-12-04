"""
API tests for app.py, using Flask's built-in test client
(no browser and no extra library needed).

Run from the project folder:
    py -m unittest discover -s tests -v
"""

import unittest

import app as app_module
from browser_engine import BrowserHistoryEngine


class ApiTestCase(unittest.TestCase):

    def setUp(self):
        # Give every test a brand-new engine so tests do not affect each other.
        app_module.engine = BrowserHistoryEngine()
        self.client = app_module.app.test_client()

    def post(self, path, body=None):
        if body is None:
            return self.client.post(path)
        return self.client.post(path, json=body)

    def active(self, data):
        state = data["state"]
        return state["tabs"][state["active_tab_id"]]


class TestApi(ApiTestCase):

    def test_index_page_loads(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Simulation only", response.data)

    def test_get_state(self):
        response = self.client.get("/api/state")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["state"]["tab_order"], ["tab-1"])
        self.assertEqual(data["state"]["consistency"], {"ok": True, "errors": []})

    def test_visit_back_forward(self):
        for url in ("https://google.com", "https://youtube.com", "https://github.com"):
            self.assertEqual(self.post("/api/visit", {"url": url}).status_code, 200)
        response = self.post("/api/back")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["message"], "Moved back to https://youtube.com")
        self.post("/api/back")
        data = self.post("/api/forward").get_json()
        tab = self.active(data)
        self.assertEqual(tab["back_stack"], ["https://google.com"])
        self.assertEqual(tab["current_page"], "https://youtube.com")
        self.assertEqual(tab["forward_stack"], ["https://github.com"])
        self.assertTrue(tab["can_go_back"])
        self.assertTrue(tab["can_go_forward"])

    def test_back_boundary_is_200_with_message(self):
        response = self.post("/api/back")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertFalse(data["ok"])
        self.assertEqual(data["outcome"], "boundary")
        self.assertEqual(data["message"], "No previous page")
        self.assertEqual(len(data["state"]["action_log"]), 1)

    def test_forward_boundary(self):
        data = self.post("/api/forward").get_json()
        self.assertEqual(data["message"], "No next page")

    def test_invalid_url_is_400_and_logged(self):
        for body in ({"url": ""}, {"url": "   "}, {"url": "javascript:alert(1)"},
                     {"url": 123}, {}):
            response = self.post("/api/visit", body)
            self.assertEqual(response.status_code, 400, body)
            data = response.get_json()
            self.assertFalse(data["ok"])
            self.assertEqual(data["state"]["action_log"][-1]["action"], "VISIT")
        self.assertEqual(len(data["state"]["action_log"]), 5)
        self.assertTrue(data["state"]["consistency"]["ok"])

    def test_malformed_json_is_400(self):
        response = self.client.post("/api/visit", data="{not json",
                                    content_type="application/json")
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertEqual(data["message"], "Request body must be a JSON object.")
        self.assertIn("state", data)

    def test_json_that_is_not_an_object_is_400(self):
        response = self.post("/api/tabs/switch", ["tab-1"])
        self.assertEqual(response.status_code, 400)

    def test_open_and_switch_tabs(self):
        self.post("/api/visit", {"url": "https://a.test"})
        data = self.post("/api/tabs").get_json()
        self.assertEqual(data["state"]["active_tab_id"], "tab-2")
        self.assertIsNone(self.active(data)["current_page"])

        data = self.post("/api/tabs/switch", {"tab_id": "tab-1"}).get_json()
        self.assertEqual(data["state"]["active_tab_id"], "tab-1")
        self.assertEqual(self.active(data)["current_page"], "https://a.test")

    def test_switch_unknown_tab_is_404(self):
        response = self.post("/api/tabs/switch", {"tab_id": "tab-99"})
        self.assertEqual(response.status_code, 404)
        data = response.get_json()
        self.assertEqual(data["state"]["active_tab_id"], "tab-1")

    def test_switch_missing_tab_id_is_400(self):
        response = self.post("/api/tabs/switch", {})
        self.assertEqual(response.status_code, 400)

    # ----- Close Tab -----

    def test_close_inactive_tab(self):
        self.post("/api/tabs")                                  # tab-2 active
        response = self.post("/api/tabs/close", {"tab_id": "tab-1"})
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["outcome"], "success")
        self.assertEqual(data["message"], "Closed tab-1")
        self.assertEqual(data["state"]["tab_order"], ["tab-2"])
        self.assertNotIn("tab-1", data["state"]["tabs"])
        self.assertEqual(data["state"]["active_tab_id"], "tab-2")
        self.assertTrue(data["state"]["consistency"]["ok"])

    def test_close_active_tab_picks_neighbour(self):
        self.post("/api/visit", {"url": "https://a.test"})     # tab-1 has history
        self.post("/api/tabs")
        self.post("/api/tabs")                                  # tab-1, tab-2, tab-3
        self.post("/api/tabs/switch", {"tab_id": "tab-2"})
        data = self.post("/api/tabs/close", {"tab_id": "tab-2"}).get_json()
        self.assertEqual(data["state"]["active_tab_id"], "tab-3")   # right
        data = self.post("/api/tabs/close", {"tab_id": "tab-3"}).get_json()
        self.assertEqual(data["state"]["active_tab_id"], "tab-1")   # left
        self.assertEqual(self.active(data)["current_page"], "https://a.test")

    def test_close_last_tab_is_refused(self):
        response = self.post("/api/tabs/close", {"tab_id": "tab-1"})
        self.assertEqual(response.status_code, 200)  # a normal limit, like Back at the start
        data = response.get_json()
        self.assertFalse(data["ok"])
        self.assertEqual(data["outcome"], "boundary")
        self.assertEqual(data["message"], "Cannot close the last remaining tab")
        self.assertEqual(data["state"]["tab_order"], ["tab-1"])
        self.assertEqual(data["state"]["action_log"][-1]["action"], "CLOSE_TAB")

    def test_close_unknown_tab_is_404(self):
        self.post("/api/tabs")
        response = self.post("/api/tabs/close", {"tab_id": "tab-99"})
        self.assertEqual(response.status_code, 404)
        data = response.get_json()
        self.assertFalse(data["ok"])
        self.assertEqual(data["state"]["tab_order"], ["tab-1", "tab-2"])
        self.assertTrue(data["state"]["consistency"]["ok"])

    def test_close_missing_or_bad_tab_id_is_400_and_logged(self):
        for body in ({}, {"tab_id": ""}, {"tab_id": 7}):
            response = self.post("/api/tabs/close", body)
            self.assertEqual(response.status_code, 400, body)
            self.assertEqual(response.get_json()["state"]["action_log"][-1]["action"],
                             "CLOSE_TAB")

    def test_close_malformed_body_is_400(self):
        response = self.client.post("/api/tabs/close", data="{not json",
                                    content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["message"], "Request body must be a JSON object.")
        response = self.post("/api/tabs/close", ["tab-1"])
        self.assertEqual(response.status_code, 400)

    def test_close_requires_post(self):
        response = self.client.get("/api/tabs/close")
        self.assertEqual(response.status_code, 405)
        self.assertFalse(response.get_json()["ok"])

    def test_unknown_route_and_wrong_method_return_json(self):
        response = self.client.get("/api/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.get_json()["ok"])

        response = self.client.get("/api/back")  # Back must be POST
        self.assertEqual(response.status_code, 405)
        self.assertFalse(response.get_json()["ok"])


if __name__ == "__main__":
    unittest.main()
