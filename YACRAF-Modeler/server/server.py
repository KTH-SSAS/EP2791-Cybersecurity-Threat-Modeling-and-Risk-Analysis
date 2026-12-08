"""
YACRAF Modeler local service: serves the drag-and-drop app and a REST (HTTP + JSON) API
that third-party agents can call. Calculations use the YACRAF Calculator Tool's Python code.

Start it (from anywhere):
    YACRAF-Calculator-Tool/.venv/bin/python YACRAF-Modeler/server/server.py [--port 8765]

Then open http://127.0.0.1:8765/ for the app, or http://127.0.0.1:8765/openapi.json for the API.

It listens on 127.0.0.1 only, so only programs on this computer can reach it. Requests whose
Host header is not this computer are refused (protection against DNS rebinding), and POST
requests must be application/json, so web pages on other sites cannot call it from a browser.
"""
import argparse
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yacraf_core as core  # noqa: E402

VERSION = "1.0.0"
MAX_BODY_BYTES = 5 * 1024 * 1024
WORKER_SLOTS = threading.BoundedSemaphore(2)  # at most two calculations at a time
INDEX_HTML = os.path.join(core.APP_DIR, "index.html")


def openapi(port):
    node_schema = {
        "type": "object", "required": ["id", "type"],
        "properties": {
            "id": {"type": "string", "example": "n1"},
            "type": {"type": "string", "enum": list(core.NODE_TYPES)},
            "x": {"type": "number"}, "y": {"type": "number"},
            "f": {"type": "object", "description": (
                "Field values. attacker: name, skill, resources, sponsorship (0-10). "
                "abuse: name, useTC (true = Accessibility to Attack Surface comes from the attacker's Threat Capability), "
                "atas, woo, peoa, pbos, rt, atr, pd, cfcd (0-10), effort (distribution, days). "
                "event: name, gate (ROOT, OR or AND), ld (Local Difficulty distribution, days). "
                "defense: name, dmi (Defense Mechanism Impact distribution), dmc (Defense Mechanism Cost). "
                "loss: name, lm (Loss Magnitude distribution). actor: name. "
                "Distributions: 'a / m / b' (triangular), 'a / b' (uniform), 'triangular / a / m / b', "
                "'uniform / a / b', 'normal / mean / sd', 'lognormal / median / gsd', 'exponential / mean', "
                "'offset + lognormal / median / gsd', or a single number.")},
        }}
    model_schema = {
        "type": "object", "required": ["nodes"],
        "description": "The app's model format, the same JSON the app's Save button writes. "
                       "Allowed edges: " + ", ".join(f"{a}→{b}" for a, b in sorted(core.ALLOWED_EDGES)) + ".",
        "properties": {
            "nodes": {"type": "array", "items": {"$ref": "#/components/schemas/Node"}},
            "edges": {"type": "array", "items": {"type": "object", "required": ["from", "to"],
                                                 "properties": {"from": {"type": "string"}, "to": {"type": "string"}}}},
            "source_save": {"type": "string", "description": "Save whose metamodel is used; default example_distribution"},
        }}
    calc_params = [
        {"name": "samples", "in": "query", "schema": {"type": "integer", "minimum": 100, "maximum": core.MAX_SAMPLES},
         "description": "Monte Carlo samples (default: the tool's setting, normally 10000)"},
        {"name": "seed", "in": "query", "schema": {"type": "integer"}, "description": "Random seed for repeatable results"},
    ]
    save_param = {"name": "name", "in": "path", "required": True, "schema": {"type": "string"},
                  "description": "Save folder name, for example example_single"}
    json_ok = lambda description: {"200": {"description": description, "content": {"application/json": {}}},
                                   "400": {"description": "Invalid request; the body has an 'error' message"}}
    return {
        "openapi": "3.1.0",
        "info": {"title": "YACRAF Modeler API", "version": VERSION, "description": (
            "Risk calculations with the YACRAF (Yet Another Cybersecurity Risk Assessment Framework) "
            "Calculator Tool. Abbreviations: TC Threat Capability, PoC Probability of Contact, PoA Probability "
            "of Action, TEP Threat Event Probability, PoS Probability of Success, GD Global Difficulty, "
            "LP Loss Probability, LR Loss Risk, LM Loss Magnitude, AR Actor Risk, DMI Defense Mechanism Impact, "
            "DMC Defense Mechanism Cost, P5/P50/P95 5th percentile/median/95th percentile.")},
        "servers": [{"url": f"http://127.0.0.1:{port}"}],
        "paths": {
            "/api/health": {"get": {"operationId": "health", "summary": "Check that the service is running",
                                    "responses": json_ok("Service status")}},
            "/api/saves": {"get": {"operationId": "listSaves", "summary": "List the calculator tool's saved projects",
                                   "responses": json_ok("Saves with their Metamodel and System Views")}},
            "/api/saves/{name}/import": {"get": {
                "operationId": "importSave", "summary": "Convert a saved project into the app's model format, with results",
                "description": "Linked copies across System Views become one node. Results are calculated by the tool.",
                "parameters": [save_param] + calc_params, "responses": json_ok("{model, results, warnings}")}},
            "/api/saves/{name}/results": {"get": {
                "operationId": "calculateSave", "summary": "Calculate a saved project exactly as the tool does",
                "description": "Returns every block's values, view by view, and a summary of actor and loss-event risk.",
                "parameters": [save_param] + calc_params, "responses": json_ok("{summary, views}")}},
            "/api/validate": {"post": {
                "operationId": "validateModel", "summary": "Check an app model without calculating it",
                "requestBody": {"required": True, "content": {"application/json": {"schema": {
                    "type": "object", "required": ["model"],
                    "properties": {"model": {"$ref": "#/components/schemas/Model"}}}}}},
                "responses": json_ok("{valid, problems}")}},
            "/api/calculate": {"post": {
                "operationId": "calculateModel", "summary": "Calculate an app model with the calculator tool",
                "requestBody": {"required": True, "content": {"application/json": {"schema": {
                    "type": "object", "required": ["model"],
                    "properties": {"model": {"$ref": "#/components/schemas/Model"},
                                   "base_save": {"type": "string"},
                                   "samples": {"type": "integer"}, "seed": {"type": "integer"}}}}}},
                "responses": json_ok("{results: {node id: values}, warnings}")}},
        },
        "components": {"schemas": {"Node": node_schema, "Model": model_schema}},
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "YacrafModeler/" + VERSION

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

    # --- helpers ---
    def send_json(self, status, payload):
        body = json.dumps(core.json_safe(payload), allow_nan=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def host_allowed(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        if host in ("127.0.0.1", "localhost", "::1"):
            return True
        self.send_json(403, {"error": "This service only answers requests addressed to this computer"})
        return False

    def query(self):
        q = parse_qs(urlparse(self.path).query)
        return {k: v[-1] for k, v in q.items()}

    def read_json(self):
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            raise core.YacrafError("Send the request body as JSON with Content-Type: application/json")
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            raise core.YacrafError("The request body is empty")
        if length > MAX_BODY_BYTES:
            raise core.YacrafError("The request body is larger than 5 MB")
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise core.YacrafError(f"The request body is not valid JSON: {error}")

    def run(self, function, *args, **kwargs):
        with WORKER_SLOTS:
            return function(*args, **kwargs)

    # --- routes ---
    def do_GET(self):
        if not self.host_allowed():
            return
        path = urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                with open(INDEX_HTML, "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            elif path == "/openapi.json":
                self.send_json(200, openapi(self.server.server_address[1]))
            elif path == "/api/health":
                self.send_json(200, {"ok": True, "version": VERSION, "engine": "YACRAF Calculator Tool (Python)",
                                     "tool_dir": core.TOOL_DIR, "python": core.tool_python()})
            elif path == "/api/saves":
                self.send_json(200, {"saves": core.list_saves()})
            elif path.startswith("/api/saves/") and path.count("/") == 4:
                _, _, _, name, action = path.split("/")
                name, q = unquote(name), self.query()
                if action == "import":
                    self.send_json(200, self.run(core.import_save, name, q.get("samples"), q.get("seed")))
                elif action == "results":
                    self.send_json(200, self.run(core.calculate_save, name, q.get("samples"), q.get("seed")))
                else:
                    self.send_json(404, {"error": f"Unknown action '{action}'; use import or results"})
            else:
                self.send_json(404, {"error": "Not found. See /openapi.json for the API."})
        except core.YacrafError as error:
            self.send_json(400, {"error": str(error)})
        except Exception as error:  # report, don't crash the server
            self.send_json(500, {"error": f"Internal error: {error}"})

    def do_POST(self):
        if not self.host_allowed():
            return
        path = urlparse(self.path).path
        try:
            body = self.read_json()
            if not isinstance(body, dict) or "model" not in body:
                raise core.YacrafError("The body must be a JSON object with a 'model'")
            if path == "/api/validate":
                problems = core.validate_model(body["model"])
                self.send_json(200, {"valid": not problems, "problems": problems})
            elif path == "/api/calculate":
                self.send_json(200, self.run(core.calculate_model, body["model"], body.get("base_save"),
                                             body.get("samples"), body.get("seed")))
            else:
                self.send_json(404, {"error": "Not found. See /openapi.json for the API."})
        except core.YacrafError as error:
            self.send_json(400, {"error": str(error)})
        except Exception as error:
            self.send_json(500, {"error": f"Internal error: {error}"})


def main():
    parser = argparse.ArgumentParser(description="YACRAF Modeler local service (app + REST API)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("YACRAF_PORT", 8765)))
    args = parser.parse_args()
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"YACRAF Modeler running on http://127.0.0.1:{args.port}/  (API: /openapi.json; stop with Ctrl+C)")
    print(f"Calculator tool: {core.TOOL_DIR}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
