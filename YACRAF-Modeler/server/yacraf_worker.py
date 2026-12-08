"""
Worker that runs the YACRAF Calculator Tool's own Python code in a separate process.

The tool reads its save folder when its modules are imported and needs a Tk root on the
main thread, so every job runs in a fresh process: yacraf_core.py starts this script,
sends a JSON request on stdin and reads one JSON reply from stdout.

Nothing is ever written to disk: the tool's Model.save() and Settings.save() are not
called, and config/settings.txt is not changed.

Requests:
  {"command": "export", "save": "<name>", "samples": 10000, "seed": null}
      Load a save, calculate it, and return every System View block with its values.
  {"command": "calculate", "base_save": "<name>", "model": <app model>, "samples": ..., "seed": ...}
      Load only the metamodel of base_save, build the app model as one System View,
      calculate it with the tool, and return the values per app node id.
"""
import contextlib
import io
import json
import os
import sys
import traceback

TOOL_DIR = os.environ.get("YACRAF_TOOL_DIR") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "YACRAF-Calculator-Tool"))

APP_TYPE_TO_CLASS = {
    "attacker": "Attacker", "abuse": "Abuse case", "defense": "Defense mechanism",
    "loss": "Loss event", "actor": "Actor",
}
GATE_CLASSES = {"AND": "Attack event AND", "OR": "Attack event OR"}


def setup_tool(save_name):
    """Make the tool's modules importable and point them at save_name without touching settings.txt."""
    os.chdir(TOOL_DIR)
    sys.path.insert(0, os.path.join(TOOL_DIR, "config"))
    from program_paths import IMPORT_PATHS
    sys.path.extend(IMPORT_PATHS)
    import settings as settings_module
    original_init = settings_module.Settings.__init__

    def init_with_save(self, save_name_argument=None):
        original_init(self, save_name_argument or save_name)

    settings_module.Settings.__init__ = init_with_save
    # Never write settings.txt from a worker.
    settings_module.Settings.save = lambda self: None
    if not os.path.exists(os.path.join(TOOL_DIR, "saves", save_name, "view_file_paths.txt")):
        raise ValueError(f"Save '{save_name}' does not exist in {os.path.join(TOOL_DIR, 'saves')}")


def open_model(samples, seed):
    import tkinter as tk
    import config
    import general_calculations as gc
    import numpy as np
    if samples:
        config.settings.set_num_samples(samples)
    root = tk.Tk()
    root.withdraw()
    from model import Model
    model = Model(root)
    if seed is not None:
        gc._distribution_rng = np.random.default_rng(int(seed))
    return root, model


def serialize_value(value, samples):
    """A value as {text, number, quantiles}. Entered distributions are sampled for their quantiles."""
    import general_calculations as gc
    from helper_functions_general import convert_value_to_string
    if value is None:
        return None
    out = {"text": convert_value_to_string(value), "number": None, "quantiles": None}
    try:
        if isinstance(value, gc.DistributionValue):
            out["quantiles"] = [float(q) for q in value.get_quantiles((0.05, 0.5, 0.95))]
        elif isinstance(value, tuple):
            distribution = gc.distribution_from_input(value, samples, "__worker_quantiles__")
            out["quantiles"] = [float(q) for q in distribution.get_quantiles((0.05, 0.5, 0.95))]
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            out["number"] = float(value)
    except Exception:  # a value the sampler cannot read is still returned as text
        pass
    return out


def block_record(block, samples):
    setup_class = block.get_setup_class()
    attributes = {}
    for attribute in block.get_setup_attributes_gui():
        attributes[attribute.get_name()] = {
            "entered": bool(attribute.has_manually_entered_value()),
            "value": serialize_value(attribute.get_setup_attribute().get_value(), samples),
        }
    return {
        "key": str(id(setup_class)),
        "class": block.get_configuration_name(),
        "name": block.get_name(),
        "x": block.get_x(), "y": block.get_y(),
        "linked_group": block.get_linked_group_number(),
        "attributes": attributes,
        "inputs": [str(id(source)) for source in setup_class.get_input_setup_classes()],
    }


def export_save(request):
    save = request["save"]
    setup_tool(save)
    root, model = open_model(request.get("samples"), request.get("seed"))
    samples = model_samples()
    model.calculate_values()
    views = []
    for view in model.get_setup_views():
        views.append({
            "name": view.get_name(),
            "excluded": bool(view.is_excluded()),
            "blocks": [block_record(block, samples) for block in view.get_setup_classes_gui()],
        })
    root.destroy()
    return {"save": save, "samples": samples, "views": views}


def model_samples():
    import config
    return config.settings.get_num_samples()


# --- Building an app model inside the tool -------------------------------------

def normalize_distribution(spec):
    """Turn the app's shorthand into the tool's syntax: a/b/c -> triangular, a/b -> uniform."""
    text = str("" if spec is None else spec).strip()
    if text == "":
        return "0"
    names = {"triangle": "triangular", "exp": "exponential"}
    parts = [p.strip() for p in text.split("/") if p.strip() != ""]

    def is_number(p):
        try:
            float(p)
            return True
        except ValueError:
            return False

    if all(is_number(p) for p in parts):
        if len(parts) == 1:
            return parts[0]
        if len(parts) == 2:
            return f"uniform / {parts[0]} / {parts[1]}"
        return "triangular / " + " / ".join(parts[:3])
    head = parts[0]
    if "+" in head:
        offset, name = (p.strip() for p in head.split("+", 1))
        head = f"{offset} + {names.get(name.lower(), name.lower())}"
    else:
        head = names.get(head.lower(), head.lower())
    return " / ".join([head] + parts[1:])


def number_text(value, default="5"):
    try:
        return str(float(value)).rstrip("0").rstrip(".") if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def build_app_model(model, app_model, warnings):
    classes = {c.get_name(): c for v in model.get_configuration_views() for c in v.get_configuration_classes_gui()}
    needed = set(APP_TYPE_TO_CLASS.values()) | set(GATE_CLASSES.values())
    missing = sorted(needed - set(classes))
    if missing:
        raise ValueError("The base save's metamodel lacks these classes: " + ", ".join(missing))

    for view in list(model.get_setup_views()):
        model.delete_view(view)  # in memory only; nothing is saved
    view = model.create_view(False, "API model")

    nodes = {n["id"]: n for n in app_model.get("nodes", [])}
    edges = [e for e in app_model.get("edges", []) if e.get("from") in nodes and e.get("to") in nodes]
    into = {nid: [] for nid in nodes}
    out_of = {nid: [] for nid in nodes}
    for e in edges:
        into[e["to"]].append(e["from"])
        out_of[e["from"]].append(e["to"])

    def of_type(ids, node_type):
        return [i for i in ids if nodes[i]["type"] == node_type]

    # Layout: one column per graph level, blocks stacked with room for their attributes.
    level = {}

    def node_level(nid, stack=()):
        if nid in level:
            return level[nid]
        if nid in stack:
            return 0
        level[nid] = 1 + max((node_level(p, stack + (nid,)) for p in into[nid]), default=-1)
        return level[nid]

    for nid in nodes:
        node_level(nid)
    next_y = {}

    def place(column, height):
        y = next_y.get(column, 2)
        next_y[column] = y + height + 3
        return (4 + 24 * column, y)

    def add_block(class_name, name, column, values):
        configuration_class_gui = classes[class_name]
        # 14 grid rows fits the largest class (Abuse case: header + 10 attributes) with room to spare.
        block = view.create_setup_class_gui(configuration_class_gui=configuration_class_gui,
                                            position=place(column, 14))
        block.set_name(name)
        attributes = {a.get_name(): a for a in block.get_setup_attributes_gui()}
        for attribute_name, value in values.items():
            if attribute_name not in attributes:
                raise ValueError(f"Class '{class_name}' has no attribute '{attribute_name}'")
            attributes[attribute_name].set_displayed_value(str(value))
        return block

    out_rows, in_rows = {}, {}

    def rows(block):
        return 1 + len(block.get_setup_attributes_gui())

    def connect(source, target):
        s = out_rows.get(id(source), 0)
        t = in_rows.get(id(target), 0)
        out_rows[id(source)] = s + 1
        in_rows[id(target)] = t + 1
        view.create_connection_with_blocks(
            start_coordinate=(source.get_x() + source.get_width(), source.get_y() + s % rows(source)),
            end_coordinate=(target.get_x() - 1, target.get_y() + t % rows(target)))

    blocks = {}
    for nid, n in nodes.items():
        f = n.get("f", {})
        name = f.get("name") or nid
        column = level[nid] + 1  # column 0 is kept for the per-abuse-case attackers
        if n["type"] == "attacker":
            blocks[nid] = add_block("Attacker", name, column, {
                "Personal risk tolerance": 5, "Concern for collateral damage": 5,
                "Skill": number_text(f.get("skill")), "Resources": number_text(f.get("resources")),
                "Sponsorship": number_text(f.get("sponsorship"))})
        elif n["type"] == "abuse":
            blocks[nid] = add_block("Abuse case", name, column, {
                "Window of opportunity": number_text(f.get("woo")),
                "Ability to repudiate": number_text(f.get("atr")),
                "Perceived deterrence": number_text(f.get("pd")),
                "Perceived ease of attack": number_text(f.get("peoa")),
                "Perceived benefit of success": number_text(f.get("pbos")),
                "Effort spent": normalize_distribution(f.get("effort"))})
        elif n["type"] == "event":
            gate = "AND" if f.get("gate") == "AND" else "OR"
            blocks[nid] = add_block(GATE_CLASSES[gate], name, column, {
                "Type": "-", "Local difficulty": normalize_distribution(f.get("ld"))})
        elif n["type"] == "defense":
            blocks[nid] = add_block("Defense mechanism", name, column, {
                "Cost": number_text(f.get("dmc"), "0"), "Impact": normalize_distribution(f.get("dmi"))})
        elif n["type"] == "loss":
            blocks[nid] = add_block("Loss event", name, column, {
                "Type": "-", "Magnitude": normalize_distribution(f.get("lm"))})
        elif n["type"] == "actor":
            blocks[nid] = add_block("Actor", name, column, {"Type": "-"})
        else:
            warnings.append(f"Node {nid} has unknown type '{n['type']}' and was skipped")

    # The app keeps Risk Tolerance and Concern for Collateral Damage on the abuse case and lets
    # Accessibility to Attack Surface be typed in. The tool reads all three from the connected
    # attacker, so each abuse case gets its own attacker block carrying exactly those values.
    terminal_of = {}
    for nid, n in nodes.items():
        if n["type"] != "abuse" or nid not in blocks:
            continue
        f = n.get("f", {})
        attackers = of_type(into[nid], "attacker")
        if f.get("useTC", True) and attackers:
            a = nodes[attackers[0]]["f"]
            skill, resources, sponsorship = (number_text(a.get(k)) for k in ("skill", "resources", "sponsorship"))
        else:
            if f.get("useTC", True):
                warnings.append(f"Abuse case '{f.get('name')}' has no attacker; its typed Accessibility to Attack Surface is used")
            skill = resources = sponsorship = number_text(f.get("atas"))
        own_attacker = add_block("Attacker", f"(attacker for {f.get('name') or nid})", 0, {
            "Personal risk tolerance": number_text(f.get("rt")),
            "Concern for collateral damage": number_text(f.get("cfcd")),
            "Skill": skill, "Resources": resources, "Sponsorship": sponsorship})
        connect(own_attacker, blocks[nid])
        terminals = of_type(out_of[nid], "event")
        if len(terminals) > 1:
            warnings.append(f"Abuse case '{f.get('name')}' points to several attack events; the first is its terminal event")
        if terminals:
            terminal_of[nid] = terminals[0]

    shared = {}
    for abuse_id, event_id in terminal_of.items():
        shared.setdefault(event_id, []).append(abuse_id)
    for event_id, abuse_ids in shared.items():
        if len(abuse_ids) > 1:
            warnings.append(f"Attack event '{nodes[event_id]['f'].get('name')}' is the terminal event of several abuse cases; "
                            "the tool calculates one Probability of Success per event")

    for e in edges:
        a, b = e["from"], e["to"]
        if a not in blocks or b not in blocks:
            continue
        pair = (nodes[a]["type"], nodes[b]["type"])
        if pair in (("event", "event"), ("defense", "event"), ("loss", "actor"), ("abuse", "event")):
            connect(blocks[a], blocks[b])
        elif pair == ("abuse", "loss"):
            if a not in terminal_of:
                warnings.append(f"Abuse case '{nodes[a]['f'].get('name')}' has no terminal attack event, "
                                "so it adds nothing to the loss (Probability of Success is unknown)")
                continue
            connect(blocks[a], blocks[b])
            connect(blocks[terminal_of[a]], blocks[b])  # the tool pairs TEP with the terminal event's PoS
        elif pair == ("attacker", "abuse"):
            pass  # handled by the per-abuse-case attacker blocks above
        else:
            warnings.append(f"Connection {nodes[a]['type']} → {nodes[b]['type']} is not part of the chain and was ignored")
    return blocks, terminal_of


def calculate_model(request):
    base_save = request.get("base_save") or "example_distribution"
    setup_tool(base_save)
    root, model = open_model(request.get("samples"), request.get("seed"))
    samples = model_samples()
    warnings = []
    blocks, terminal_of = build_app_model(model, request["model"], warnings)
    if request.get("seed") is not None:
        import general_calculations as gc
        import numpy as np
        gc._distribution_rng = np.random.default_rng(int(request["seed"]))
    model.calculate_values()
    records = {nid: block_record(block, samples) for nid, block in blocks.items()}
    root.destroy()
    return {"base_save": base_save, "samples": samples, "blocks": records,
            "terminal_of": terminal_of, "warnings": warnings}


def main():
    request = json.loads(sys.stdin.read() or "{}")
    real_stdout = sys.stdout
    captured = io.StringIO()
    try:
        # The tool prints warnings to stdout; keep stdout for the single JSON reply.
        with contextlib.redirect_stdout(captured):
            if request.get("command") == "export":
                reply = export_save(request)
            elif request.get("command") == "calculate":
                reply = calculate_model(request)
            else:
                raise ValueError(f"Unknown command {request.get('command')!r}")
        reply["ok"] = True
        reply["tool_messages"] = [line for line in captured.getvalue().splitlines() if line.strip()][:50]
    except Exception as error:
        reply = {"ok": False, "error": str(error), "trace": traceback.format_exc(limit=6),
                 "tool_messages": captured.getvalue().splitlines()[:50]}
    real_stdout.write(json.dumps(reply))
    real_stdout.flush()


if __name__ == "__main__":
    main()
