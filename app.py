"""
app.py - the Flask web server for TabPilot, a browser history simulator.

Flask is only a thin "bridge" layer. It:
  - serves the HTML page,
  - receives JSON requests from JavaScript,
  - calls the matching BrowserHistoryEngine method,
  - sends back {"ok", "outcome", "message", "state"} as JSON.

The history/tab algorithm does NOT live here; it lives in browser_engine.py.
"""

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException  # werkzeug is installed with Flask

from browser_engine import BrowserHistoryEngine

app = Flask(__name__)

# One engine for the whole app, kept in memory.
# Restarting the server creates a new engine, so all tabs and the log reset.
engine = BrowserHistoryEngine()

# Engine outcome -> HTTP status code.
STATUS_CODES = {
    "success": 200,
    "boundary": 200,   # Back/Forward with nowhere to go is a normal outcome
    "invalid": 400,    # bad input
    "not_found": 404,  # unknown tab ID
}


def build_response(ok, outcome, message, status_code):
    """Every API response has the same shape and always includes the latest state."""
    body = {
        "ok": ok,
        "outcome": outcome,
        "message": message,
        "state": engine.get_state(),
    }
    return jsonify(body), status_code


def respond_with_result(result):
    """Turn an engine result dictionary into a JSON HTTP response."""
    return build_response(
        result["success"],
        result["outcome"],
        result["message"],
        STATUS_CODES[result["outcome"]],
    )


def read_json_object():
    """Return the request body as a dict, or None if it is missing/malformed.

    silent=True means "return None instead of raising an error" for bad JSON.
    """
    data = request.get_json(silent=True)
    if isinstance(data, dict):
        return data
    return None


def malformed_body_response():
    return build_response(False, "invalid", "Request body must be a JSON object.", 400)


# ----- pages ----------------------------------------------------------------

@app.route("/")
def welcome():
    """Show the animated introduction before opening the simulator."""
    return render_template("welcome.html")


@app.route("/app")
def index():
    """Serve the interactive browser simulator."""
    return render_template("index.html")


# ----- API ----------------------------------------------------------------

@app.route("/api/state", methods=["GET"])
def get_state():
    return build_response(True, "success", "Current state", 200)


@app.route("/api/visit", methods=["POST"])
def visit():
    data = read_json_object()
    if data is None:
        return malformed_body_response()
    # Pass the value to the engine even if it is missing or empty,
    # so the engine can reject it AND record it in the action log.
    result = engine.visit(data.get("url"))
    return respond_with_result(result)


@app.route("/api/back", methods=["POST"])
def back():
    return respond_with_result(engine.go_back())


@app.route("/api/forward", methods=["POST"])
def forward():
    return respond_with_result(engine.go_forward())


@app.route("/api/tabs", methods=["POST"])
def open_tab():
    return respond_with_result(engine.open_tab())


@app.route("/api/tabs/switch", methods=["POST"])
def switch_tab():
    data = read_json_object()
    if data is None:
        return malformed_body_response()
    result = engine.switch_tab(data.get("tab_id"))
    return respond_with_result(result)


@app.route("/api/tabs/close", methods=["POST"])
def close_tab():
    data = read_json_object()
    if data is None:
        return malformed_body_response()
    # A missing tab_id is passed on as None so the engine rejects AND logs it.
    result = engine.close_tab(data.get("tab_id"))
    return respond_with_result(result)


# ----- error handlers: always JSON, never a Python traceback -----------------

@app.errorhandler(HTTPException)
def handle_http_error(error):
    """Unknown URL (404), wrong method such as GET /api/back (405), etc."""
    return build_response(False, "error", error.description, error.code)


@app.errorhandler(Exception)
def handle_unexpected_error(error):
    """A real bug. The full traceback is printed in the terminal for the developer;
    the browser only receives a short message."""
    app.logger.exception("Unexpected server error")
    body = {"ok": False, "outcome": "error", "message": "Internal server error."}
    return jsonify(body), 500


if __name__ == "__main__":
    # debug=False: Python tracebacks are never shown in the browser.
    # threaded=False: requests are handled one at a time, so two quick clicks
    # can never change the engine at the same moment.
    # After editing a .py file, stop the server (Ctrl+C) and start it again.
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=False)
