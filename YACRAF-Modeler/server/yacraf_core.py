"""
Shared logic for the YACRAF Modeler service: used by server.py (REST API) and mcp_server.py.

All calculations run in the YACRAF Calculator Tool's own Python code, through
yacraf_worker.py in a separate process (see that file for why). This module only
starts workers and converts between the tool's blocks and the app's JSON model.

App model format (what the browser app saves and loads):
  {"nodes": [{"id": "n1", "type": "attacker|abuse|event|defense|loss|actor",
              "x": 40, "y": 60, "f": {...fields...}}],
   "edges": [{"from": "n1", "to": "n2"}], "seq": 3,
   "source_save": "example_single"}          # optional: whose metamodel to calculate with
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(HERE)
TOOL_DIR = os.environ.get("YACRAF_TOOL_DIR") or os.path.abspath(os.path.join(APP_DIR, "..", "YACRAF-Calculator-Tool"))
SAVES_DIR = os.path.join(TOOL_DIR, "saves")
WORKER = os.path.join(HERE, "yacraf_worker.py")
DEFAULT_BASE_SAVE = "example_distribution"
WORKER_TIMEOUT_SECONDS = 600
MAX_SAMPLES = 200000

NODE_TYPES = ("attacker", "abuse", "event", "defense", "loss", "actor")
# Connections the app allows (from type, to type). Same rule as EDGE_OK in index.html.
ALLOWED_EDGES = {("attacker", "abuse"), ("abuse", "event"), ("abuse", "loss"),
                 ("event", "event"), ("defense", "event"), ("loss", "actor")}
CLASS_TO_TYPE = {"Attacker": "attacker", "Abuse case": "abuse", "Attack event AND": "event",
                 "Attack event OR": "event", "Defense mechanism": "defense",
                 "Loss event": "loss", "Actor": "actor"}


def json_safe(value):
    """Replace NaN and infinity (not valid JSON) with None, recursively."""
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else None
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    return value


class YacrafError(Exception):
    """A problem the caller can fix (bad input, unknown save, failed calculation)."""


def tool_python():
    """The Python that runs the tool: YACRAF_PYTHON, else the tool's .venv, else this Python."""
    if os.environ.get("YACRAF_PYTHON"):
        return os.environ["YACRAF_PYTHON"]
    venv = os.path.join(TOOL_DIR, ".venv", "bin", "python")
    return venv if os.path.exists(venv) else sys.executable


def run_worker(request):
    try:
        completed = subprocess.run([tool_python(), WORKER], input=json.dumps(request), capture_output=True,
                                   text=True, timeout=WORKER_TIMEOUT_SECONDS, cwd=TOOL_DIR)
    except subprocess.TimeoutExpired:
        raise YacrafError(f"The calculation took longer than {WORKER_TIMEOUT_SECONDS} seconds")
    try:
        reply = json.loads(completed.stdout)
    except json.JSONDecodeError:
        raise YacrafError("The calculator worker failed: " + (completed.stderr.strip()[-2000:] or "no output"))
    if not reply.get("ok"):
        raise YacrafError(reply.get("error") or "The calculator worker failed")
    return reply


def check_samples(samples):
    if samples is None:
        return None
    try:
        samples = int(samples)
    except (TypeError, ValueError):
        raise YacrafError("samples must be a whole number")
    if not 100 <= samples <= MAX_SAMPLES:
        raise YacrafError(f"samples must be between 100 and {MAX_SAMPLES}")
    return samples


def check_seed(seed):
    if seed is None:
        return None
    try:
        return int(seed)
    except (TypeError, ValueError):
        raise YacrafError("seed must be a whole number")


def check_save_name(save):
    if not isinstance(save, str) or not save or save != os.path.basename(save) or save.startswith("."):
        raise YacrafError("Give a save name such as 'example_single' (a folder name, not a path)")
    if not os.path.exists(os.path.join(SAVES_DIR, save, "view_file_paths.txt")):
        raise YacrafError(f"No save named '{save}'. Available: {', '.join(s['name'] for s in list_saves())}")
    return save


# --- Saves -----------------------------------------------------------------------

def list_saves():
    """The tool's saves (folders under YACRAF-Calculator-Tool/saves with a view list)."""
    saves = []
    if not os.path.isdir(SAVES_DIR):
        return saves
    for name in sorted(os.listdir(SAVES_DIR), key=str.lower):
        paths_file = os.path.join(SAVES_DIR, name, "view_file_paths.txt")
        if not os.path.isfile(paths_file):
            continue
        with open(paths_file, encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
        saves.append({
            "name": name,
            "metamodel_views": [os.path.basename(l)[:-7] for l in lines if l.startswith("configurations")],
            "system_views": [os.path.basename(l)[:-7] for l in lines if l.startswith("setups")],
            "is_backup": "_backup_" in name,
        })
    return saves


# --- Reading values that the worker returns ------------------------------------

def value_number(attribute):
    value = (attribute or {}).get("value")
    if not value:
        return None
    if value.get("number") is not None:
        return value["number"]
    if value.get("quantiles"):
        return value["quantiles"][1]
    try:
        return float(value.get("text"))
    except (TypeError, ValueError):
        return None


def value_quantiles(attribute):
    value = (attribute or {}).get("value")
    if not value:
        return None
    if value.get("quantiles"):
        return value["quantiles"]
    n = value_number(attribute)
    return None if n is None else [n, n, n]


def value_text(attribute, default=""):
    value = (attribute or {}).get("value")
    return value.get("text", default) if value else default


def app_result(node_type, attributes, *, terminal_attributes=None, abuse_inputs=()):
    """Turn one tool block's attribute values into the app's result fields for that node type."""
    a = attributes
    if node_type == "attacker":
        return {"TC": value_number(a.get("Threat capability"))}
    if node_type == "abuse":
        pos = value_number((terminal_attributes or {}).get("Probability of success")) if terminal_attributes else None
        return {"atas": value_number(a.get("Accessability to attack surface")),
                "PoC": value_number(a.get("Probability of contact")),
                "PoA": value_number(a.get("Probability of action")),
                "TEP": value_number(a.get("Threat event probability")), "PoS": pos}
    if node_type == "event":
        q = value_quantiles(a.get("Global difficulty")) or [None] * 3
        return {"GD5": q[0], "GD50": q[1], "GD95": q[2]}
    if node_type == "defense":
        q = value_quantiles(a.get("Impact")) or [None] * 3
        return {"DMI50": q[1], "DMC": value_number(a.get("Cost"))}
    if node_type == "loss":
        q = value_quantiles(a.get("Risk")) or [None] * 3
        m = value_quantiles(a.get("Magnitude")) or [None] * 3
        detail = []
        for name, tep, pos in abuse_inputs:
            detail.append({"name": name, "TEP": tep, "PoS": pos,
                           "pj": None if tep is None or pos is None else tep * pos})
        return {"LP": value_number(a.get("Probability")), "LR5": q[0], "LR50": q[1], "LR95": q[2],
                "LM50": m[1], "detail": detail}
    if node_type == "actor":
        q = value_quantiles(a.get("Risk")) or [None] * 3
        return {"AR5": q[0], "AR50": q[1], "AR95": q[2]}
    return {}


# --- Import: tool save -> app model ----------------------------------------------

def _text_or(attributes, name, default):
    text = value_text(attributes.get(name))
    return text if text not in ("", None) else default


def convert_export(export):
    """Merge the System Views of an exported save into one app model, with results."""
    warnings = []
    merged, order, appearances = {}, [], {}
    for view_index, view in enumerate(export["views"]):
        if view["excluded"]:
            warnings.append(f"System View '{view['name']}' is excluded from calculations in the tool and was not imported")
            continue
        for block in view["blocks"]:
            if block["class"] not in CLASS_TO_TYPE:
                warnings.append(f"Block '{block['name']}' of class '{block['class']}' has no matching app block and was skipped")
                continue
            if block["key"] not in merged:
                merged[block["key"]] = block
                order.append(block["key"])
            appearances.setdefault(block["key"], []).append((view_index, block))

    node_id = {key: f"n{i + 1}" for i, key in enumerate(order)}
    node_type = {key: CLASS_TO_TYPE[merged[key]["class"]] for key in order}

    # Connections, from each block's inputs (the same in every linked copy).
    edges, seen = [], set()
    for key in order:
        for source in merged[key]["inputs"]:
            if source not in node_id:
                continue
            pair = (node_type[source], node_type[key])
            if pair == ("event", "loss"):
                continue  # implied in the app: the abuse case's terminal event feeds its loss events
            if pair not in ALLOWED_EDGES:
                warnings.append(f"Connection '{merged[source]['name']}' → '{merged[key]['name']}' "
                                f"({pair[0]} → {pair[1]}) is not part of the app's chain and was skipped")
                continue
            if (source, key) not in seen:
                seen.add((source, key))
                edges.append({"from": node_id[source], "to": node_id[key]})

    attackers_of = {key: [s for s in merged[key]["inputs"] if s in node_type and node_type[s] == "attacker"] for key in order}
    terminal_of = {}
    for key in order:
        if node_type[key] == "abuse":
            events = [k for k in order if node_type[k] == "event" and key in merged[k]["inputs"]]
            if events:
                terminal_of[key] = events[0]

    nodes, results = [], {}
    for key in order:
        block, t, attrs = merged[key], node_type[key], merged[key]["attributes"]
        f = {"name": block["name"]}
        if t == "attacker":
            f.update(skill=_text_or(attrs, "Skill", "5"), resources=_text_or(attrs, "Resources", "5"),
                     sponsorship=_text_or(attrs, "Sponsorship", "5"))
        elif t == "abuse":
            attackers = attackers_of[key]
            source_attrs = merged[attackers[0]]["attributes"] if attackers else {}
            atas = value_number(attrs.get("Accessability to attack surface"))
            if not attackers:
                warnings.append(
                    f"Abuse case '{block['name']}' has no attacker. Its Accessibility to Attack Surface "
                    f"({'unknown, set to 5' if atas is None else round(atas, 3)}) was kept as a typed value, and Risk Tolerance "
                    "and Concern for Collateral Damage were set to 5. The tool leaves those two out of the Probability of "
                    "Action average when no attacker is connected, so recalculating can give a slightly different value.")
            if len(attackers) > 1:
                warnings.append(f"Abuse case '{block['name']}' has several attackers; the first one's values were used")
            f.update(useTC=bool(attackers), atas=str(round(atas, 3)) if atas is not None else "5",
                     woo=_text_or(attrs, "Window of opportunity", "5"),
                     peoa=_text_or(attrs, "Perceived ease of attack", "5"),
                     pbos=_text_or(attrs, "Perceived benefit of success", "5"),
                     rt=_text_or(source_attrs, "Personal risk tolerance", "5"),
                     atr=_text_or(attrs, "Ability to repudiate", "5"),
                     pd=_text_or(attrs, "Perceived deterrence", "5"),
                     cfcd=_text_or(source_attrs, "Concern for collateral damage", "5"),
                     effort=_text_or(attrs, "Effort spent", "0"))
        elif t == "event":
            has_event_inputs = any(node_type.get(s) == "event" for s in block["inputs"])
            gate = "AND" if block["class"] == "Attack event AND" else "OR"
            f.update(gate=gate if has_event_inputs else "ROOT", ld=_text_or(attrs, "Local difficulty", "0"))
            kind = value_text(attrs.get("Type"))
            if kind and kind != "-":
                f["note"] = kind
        elif t == "defense":
            f.update(dmi=_text_or(attrs, "Impact", "0"), dmc=_text_or(attrs, "Cost", "0"))
        elif t == "loss":
            f.update(lm=_text_or(attrs, "Magnitude", "0"))
            kind = value_text(attrs.get("Type"))
            if kind and kind != "-":
                f["note"] = kind
        elif t == "actor":
            kind = value_text(attrs.get("Type"))
            if kind and kind != "-":
                f["note"] = kind
        nodes.append({"id": node_id[key], "type": t, "f": f})

        terminal_attrs = merged[terminal_of[key]]["attributes"] if key in terminal_of else None
        abuse_inputs = []
        if t == "loss":
            for s in block["inputs"]:
                if node_type.get(s) == "abuse":
                    s_attrs = merged[s]["attributes"]
                    term = merged[terminal_of[s]]["attributes"] if s in terminal_of else {}
                    abuse_inputs.append((merged[s]["name"], value_number(s_attrs.get("Threat event probability")),
                                         value_number(term.get("Probability of success"))))
        results[node_id[key]] = app_result(t, attrs, terminal_attributes=terminal_attrs, abuse_inputs=abuse_inputs)

    _layout(nodes, order, node_id, appearances, merged, export["views"])
    model = {"format": "yacraf-modeler/1", "source_save": export["save"], "nodes": nodes, "edges": edges,
             "seq": len(nodes) + 1}
    return model, results, warnings


def _layout(nodes, order, node_id, appearances, merged, views):
    """Lay the model out left to right: attackers | abuse cases | each abuse case's attack tree
    (one row band per abuse case, steps in order of depth, defenses under the steps) | loss events | actors.
    Each block also notes the System View it came from (the one where it has most connections)."""
    by_key = {key: next(n for n in nodes if n["id"] == node_id[key]) for key in order}
    ntype = {key: by_key[key]["type"] for key in order}
    inputs = {key: [s for s in merged[key]["inputs"] if s in by_key] for key in order}
    outputs = {key: [] for key in order}
    for key in order:
        for s in inputs[key]:
            outputs[s].append(key)

    present = {}
    for key, places in appearances.items():
        for view_index, _ in places:
            present.setdefault(view_index, set()).add(key)
    for key in order:
        def links(view_index):
            others = present.get(view_index, set())
            return sum(1 for s in inputs[key] if s in others) + sum(1 for k in outputs[key] if k in others)
        view_index = max((p[0] for p in appearances[key]), key=lambda v: (links(v), -v))
        by_key[key]["f"]["view"] = views[view_index]["name"]

    COL, ROW, GAP = 240, 150, 60
    position = {}
    taken = {}

    def put(key, col, row_y):
        y = row_y
        while (col, y) in taken:
            y += ROW
        taken[(col, y)] = key
        position[key] = (40 + COL * col, 40 + y)

    def event_depth(key, band, memo, stack=()):
        if key in memo:
            return memo[key]
        preds = [s for s in inputs[key] if ntype[s] == "event" and s in band and s not in stack]
        memo[key] = 0 if not preds else 1 + max(event_depth(s, band, memo, stack + (key,)) for s in preds)
        return memo[key]

    placed_events = set()
    bands = []
    for key in order:
        if ntype[key] != "abuse":
            continue
        terminals = [k for k in outputs[key] if ntype[k] == "event"]
        band, stack = [], list(terminals[:1])
        while stack:
            k = stack.pop()
            if k in band or k in placed_events:
                continue
            band.append(k)
            stack.extend(s for s in inputs[k] if ntype[s] == "event")
        placed_events.update(band)
        bands.append((key, band))
    leftover = [k for k in order if ntype[k] == "event" and k not in placed_events]
    if leftover:
        bands.append((None, leftover))

    max_depth, top = 0, 0
    band_tops = {}
    for abuse, band in bands:
        memo = {}
        depth = {k: event_depth(k, set(band), memo) for k in band}
        max_depth = max([max_depth] + list(depth.values()))
        rows_used = 1
        per_col = {}
        for k in sorted(band, key=lambda k: (depth[k], order.index(k))):
            r = per_col.get(depth[k], 0)
            per_col[depth[k]] = r + 1
            put(k, 2 + depth[k], top + ROW * r)
            rows_used = max(rows_used, r + 1)
        defenses = []
        for k in band:
            for s in inputs[k]:
                if ntype[s] == "defense" and s not in position and s not in defenses:
                    defenses.append(s)
        for i, d in enumerate(defenses):
            put(d, 2 + i % max(1, len(per_col) or 1), top + ROW * (rows_used + i // max(1, len(per_col) or 1)))
        rows_used += -(-len(defenses) // max(1, len(per_col) or 1))
        if abuse is not None:
            put(abuse, 1, top)
            band_tops[abuse] = top
        top += ROW * max(1, rows_used) + GAP

    loss_col, actor_col = 3 + max_depth, 4 + max_depth
    for key in order:
        if ntype[key] == "abuse" and key not in position:
            put(key, 1, top)
            band_tops[key] = top
            top += ROW + GAP
    for key in order:
        if ntype[key] == "loss":
            feeders = [band_tops[s] for s in inputs[key] if s in band_tops]
            put(key, loss_col, min(feeders) if feeders else 0)
    for key in order:
        if ntype[key] == "actor":
            feeders = [position[s][1] - 40 for s in inputs[key] if s in position]
            put(key, actor_col, min(feeders) if feeders else 0)
    for key in order:
        if ntype[key] == "attacker":
            fed = [band_tops[k] for k in outputs[key] if k in band_tops]
            put(key, 0, min(fed) if fed else 0)
    for key in order:  # anything still unplaced (for example a defense on no attack event)
        if key not in position:
            put(key, 0, top)
    for key in order:
        by_key[key]["x"], by_key[key]["y"] = position[key]


def import_save(save, samples=None, seed=None):
    """Load a tool save, calculate it with the tool, and return it as an app model plus results."""
    save = check_save_name(save)
    export = run_worker({"command": "export", "save": save, "samples": check_samples(samples), "seed": check_seed(seed)})
    model, results, warnings = convert_export(export)
    return {"model": model, "results": results, "warnings": warnings, "samples": export["samples"],
            "engine": "YACRAF Calculator Tool (Python)"}


def calculate_save(save, samples=None, seed=None):
    """Calculate a save exactly as the tool does, and return every block's values view by view."""
    save = check_save_name(save)
    export = run_worker({"command": "export", "save": save, "samples": check_samples(samples), "seed": check_seed(seed)})
    views = []
    for view in export["views"]:
        blocks = []
        for block in view["blocks"]:
            values = {}
            for name, attr in block["attributes"].items():
                v = attr.get("value")
                values[name] = None if v is None else {
                    "text": v["text"], "entered": attr["entered"],
                    **({"number": v["number"]} if v.get("number") is not None else {}),
                    **({"p5": v["quantiles"][0], "p50": v["quantiles"][1], "p95": v["quantiles"][2]}
                       if v.get("quantiles") and not attr["entered"] else {})}
            blocks.append({"class": block["class"], "name": block["name"], "values": values})
        views.append({"name": view["name"], "excluded": view["excluded"], "blocks": blocks})
    seen, summary = set(), {"actors": [], "loss_events": []}
    for view in export["views"]:
        for block in view["blocks"]:
            if block["key"] in seen or block["class"] not in ("Actor", "Loss event"):
                continue
            seen.add(block["key"])
            risk = value_quantiles(block["attributes"].get("Risk"))
            entry = {"name": block["name"], "risk_p5": risk and risk[0], "risk_p50": risk and risk[1],
                     "risk_p95": risk and risk[2]}
            if block["class"] == "Loss event":
                entry["probability"] = value_number(block["attributes"].get("Probability"))
                summary["loss_events"].append(entry)
            else:
                summary["actors"].append(entry)
    return {"save": save, "samples": export["samples"], "summary": summary, "views": views,
            "engine": "YACRAF Calculator Tool (Python)"}


# --- Calculate an app model ---------------------------------------------------------

def validate_model(model):
    """Check the shape of an app model; return a list of problems (empty if fine)."""
    problems = []
    if not isinstance(model, dict):
        return ["model must be a JSON object with 'nodes' and 'edges'"]
    nodes, edges = model.get("nodes"), model.get("edges", [])
    if not isinstance(nodes, list) or not nodes:
        problems.append("model.nodes must be a non-empty list")
        return problems
    if not isinstance(edges, list):
        problems.append("model.edges must be a list")
        edges = []
    types, ids = {}, set()
    for i, n in enumerate(nodes):
        if not isinstance(n, dict) or not isinstance(n.get("id"), str):
            problems.append(f"nodes[{i}] needs a string 'id'")
            continue
        if n["id"] in ids:
            problems.append(f"node id '{n['id']}' is used more than once")
        ids.add(n["id"])
        if n.get("type") not in NODE_TYPES:
            problems.append(f"node '{n['id']}' has type {n.get('type')!r}; use one of {', '.join(NODE_TYPES)}")
        if not isinstance(n.get("f", {}), dict):
            problems.append(f"node '{n['id']}'.f must be an object of field values")
        types[n["id"]] = n.get("type")
    for i, e in enumerate(edges):
        if not isinstance(e, dict) or e.get("from") not in ids or e.get("to") not in ids:
            problems.append(f"edges[{i}] must have 'from' and 'to' naming existing node ids")
            continue
        pair = (types[e["from"]], types[e["to"]])
        if pair not in ALLOWED_EDGES:
            problems.append(f"edges[{i}] {pair[0]} → {pair[1]} is not allowed; allowed: "
                            + ", ".join(f"{a}→{b}" for a, b in sorted(ALLOWED_EDGES)))
    return problems


def calculate_model(model, base_save=None, samples=None, seed=None):
    """Calculate an app model with the tool's engine, using base_save's metamodel."""
    problems = validate_model(model)
    if problems:
        raise YacrafError("The model is not valid: " + "; ".join(problems))
    base_save = check_save_name(base_save or model.get("source_save") or DEFAULT_BASE_SAVE)
    reply = run_worker({"command": "calculate", "base_save": base_save, "model": model,
                        "samples": check_samples(samples), "seed": check_seed(seed)})
    nodes = {n["id"]: n for n in model["nodes"]}
    blocks, terminal_of = reply["blocks"], reply["terminal_of"]
    results = {}
    for nid, record in blocks.items():
        t = nodes[nid]["type"]
        terminal_attrs = blocks[terminal_of[nid]]["attributes"] if nid in terminal_of else None
        abuse_inputs = []
        if t == "loss":
            for e in model.get("edges", []):
                if e["to"] == nid and nodes[e["from"]]["type"] == "abuse" and e["from"] in blocks:
                    a = blocks[e["from"]]["attributes"]
                    term = blocks[terminal_of[e["from"]]]["attributes"] if e["from"] in terminal_of else {}
                    abuse_inputs.append((nodes[e["from"]].get("f", {}).get("name") or e["from"],
                                         value_number(a.get("Threat event probability")),
                                         value_number(term.get("Probability of success")) if term else None))
        results[nid] = app_result(t, record["attributes"], terminal_attributes=terminal_attrs, abuse_inputs=abuse_inputs)
    return {"results": results, "warnings": reply["warnings"], "base_save": base_save,
            "samples": reply["samples"], "engine": "YACRAF Calculator Tool (Python)"}
