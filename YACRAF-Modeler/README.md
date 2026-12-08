# YACRAF Drag-and-Drop Risk Modeler

A browser-based tool for building a YACRAF (Yet Another Cybersecurity Risk Assessment Framework)
model as a block diagram and calculating its risk: attackers, abuse cases, attack trees with
defenses, loss events and the actors who bear the losses.

It works in two ways:

- **On its own:** double-click `index.html`. It calculates in the browser (JavaScript engine) and works offline.
- **With the local service:** start `server/server.py` and open http://127.0.0.1:8765/. Then:
  - **Calculate** uses the YACRAF Calculator Tool's own Python engine, so results match the course tool;
  - **Import project** opens the tool's saved projects (such as the bundled `example_single`, `example_distribution` or `Cloud`);
  - other programs and AI agents can use it through a REST API (HTTP + JSON) or an MCP (Model Context Protocol) server.

The header shows which engine is in use: **Engine: browser** or **Engine: YACRAF Calculator Tool (Python)**.

## Screenshots

![The modeler with the built-in example](docs/screenshots/01-canvas-example.png)

More in [docs/screenshots/](docs/screenshots/).

## Contents

1. [Screenshots](#screenshots)
2. [Quick start](#quick-start)
3. [Starting the local service](#starting-the-local-service)
4. [The toolbar](#the-toolbar)
5. [Working on the canvas](#working-on-the-canvas)
6. [Attack paths](#attack-paths)
7. [Blocks and their fields](#blocks-and-their-fields)
8. [The two calculation engines](#the-two-calculation-engines)
9. [Importing an existing project](#importing-an-existing-project)
10. [Exporting: PDF report or JSON project file](#exporting-pdf-report-or-json-project-file)
11. [API for third-party agents](#api-for-third-party-agents)
12. [What it calculates](#what-it-calculates)
13. [Input value syntax](#input-value-syntax)
14. [Abbreviations](#abbreviations)
15. [Safety and privacy](#safety-and-privacy)
16. [Known limitations](#known-limitations)
17. [Troubleshooting](#troubleshooting)
18. [How it works](#how-it-works)
19. [Files](#files)
20. [Tests](#tests)

## Quick start

**Without installing anything:** double-click `index.html`. It opens with a worked example (a
ransomware abuse case) already calculated. Click any block to see and edit its values.

**With your existing projects and the course tool's engine:** from the repository folder, run

```bash
bash YACRAF-Modeler/start_server.sh
```

open http://127.0.0.1:8765/, press **Import project** and pick a save such as **example_single**.

## Starting the local service

The service runs the course tool's own code, so it needs a Python environment for the tool at
`YACRAF-Calculator-Tool/.venv` (Python 3.10 or newer, with Tkinter). Create it once, from the repository folder:

```bash
python3 -m venv YACRAF-Calculator-Tool/.venv
YACRAF-Calculator-Tool/.venv/bin/python -m pip install -r YACRAF-Calculator-Tool/requirements.txt
YACRAF-Calculator-Tool/.venv/bin/python -m pip install mcp   # only for the MCP server (version 2)
```

To use another Python instead, set `YACRAF_PYTHON` to its path.

Choose one of these ways to start it. All of them work even though the folder path contains spaces.

**1. The start script (any terminal folder):**

```bash
bash YACRAF-Modeler/start_server.sh             # port 8765
bash YACRAF-Modeler/start_server.sh --port 8766  # another port
```

**2. Directly, from the repository folder** (the one that contains `YACRAF-Calculator-Tool/` and `YACRAF-Modeler/`):

```bash
YACRAF-Calculator-Tool/.venv/bin/python YACRAF-Modeler/server/server.py   # --port 8765 by default
```

If your folder path contains spaces, put each full path in **one** pair of quotes:

```bash
"/path/to/repo/YACRAF-Calculator-Tool/.venv/bin/python" "/path/to/repo/YACRAF-Modeler/server/server.py"
```

When it prints `YACRAF Modeler running on http://127.0.0.1:8765/`, open that address in your browser.
Stop the service with **Ctrl+C** in its terminal. The service reads `index.html` on every page load, so
after a change to the app a browser refresh is enough; a change to the Python files needs a restart.

## The toolbar

| Control | What it does |
| --- | --- |
| **samples** | Number of Monte Carlo samples per calculation (1 000–200 000, in steps of 1 000; default 10 000, the same as the calculator tool). More samples give steadier results and take longer. |
| **Engine: …** | Shows which engine **Calculate** uses (see [The two calculation engines](#the-two-calculation-engines)). |
| **▶ Calculate** | Calculates every block. Each block then shows its key results; the inspector shows the full breakdown. |
| **Import project** | Lists the calculator tool's saved projects and imports the one you pick. Needs the local service. |
| **Load example** | Replaces the canvas with the worked ransomware example. |
| **Attack paths** | Highlights the easiest attack path of every abuse case and lists its steps (see [Attack paths](#attack-paths)). Click again, or × in the list, to turn it off. |
| **Export** | Exports a **PDF report** or a **JSON project file** (see [Exporting](#exporting-pdf-report-or-json-project-file)). |
| **Save** | Downloads the model as `yacraf-model.json` (blocks, connections and values, without results). |
| **Load** | Opens a JSON file made by **Save** or **Export → JSON**. A file from **Export** brings its results back too. |
| **Clear** | Empties the canvas (asks first). |

## Working on the canvas

- **Add a block:** drag it from the **Blocks** palette on the left onto the canvas.
- **Connect two blocks:** drag from a block's right port (● out) to another block's left port (● in).
  The allowed flow is **Attacker → Abuse case → Attack event(s) → Loss event → Actor**, with
  **Defenses** connected into attack events and attack events connected into later attack events.
  Connections that break this chain are refused with a message.
- **Edit a block:** click it. Its values open in the inspector on the right, with every abbreviation
  written out in full, for example "Perceived Ease of Attack (PEoA), 0–10". The inspector is only open while
  a block is selected; click empty canvas to close it and give the canvas the full width.
- **Short labels on blocks:** blocks show compact labels such as PoC or GD P50. Hover over a label to see
  its full name.
- **Block names** are always shown in full: a long name wraps onto more lines and the block's header grows
  taller, on the canvas and in the PDF diagrams.
- **Move a block:** drag it by its coloured header.
- **Move the view (pan):** hold the mouse button on empty canvas and drag. The trackpad or scroll wheel
  scrolls as usual. The canvas grows as you place blocks further out.
- **Delete:** click a connection to delete it. Delete a block with the `×` on its header, or select it and
  press `Del` or Backspace.
- **Arrows route themselves:** connections are right-angled lines that go around blocks, leave a block on
  its right side and enter the next block from the left. When a block has several connections on one
  side, their ends are spread along that side, ordered by where the other block sits, so they do not
  cross next to the block. Lines keep apart instead of running along each other; where two must cross,
  they cross at a right angle. While you drag a block, its own connections are re-routed live; all
  connections are re-routed when you let go.

## Attack paths

**Attack paths** in the toolbar shows how an attacker would most easily reach each abuse case's goal. It is
the app's version of the calculator tool's **Attack Paths** script. If the model has no results yet, it
calculates first.

For each abuse case, the app starts at its terminal attack event and works backwards through the attack tree:

- at an **OR** step it follows the input with the lowest **Global Difficulty**;
- at an **AND** step it follows **every** input, because the attacker needs all of them;
- a **ROOT** step is where the path starts.

Each path gets a colour and a number. Its abuse case, steps, the defenses on those steps, and the connections
between them are outlined in that colour and marked with the number; everything else is faded. A list at the
bottom left shows each path's steps in attack order with their gate and Global Difficulty, the Global
Difficulty at the terminal attack event, the Probability of Success, and the defenses on the path. Choose
whether paths are compared by the **median (P50)**, the **5th percentile (P5)** or the **95th percentile (P95)**
of Global Difficulty. Attack trees whose last event has no abuse case are traced as well.

![Attack paths on example_single](docs/screenshots/09-attack-paths.png)

The highlighting follows your changes: moving blocks, adding connections or recalculating updates it.

*Difference from the calculator tool's script:* the script follows only the cheapest input at AND steps as well,
so it can show an AND step as needing fewer steps than it really does. The app follows every input of an AND
step.

## Blocks and their fields

Factor scores are 0–10. Distributions use the [input value syntax](#input-value-syntax).

| Block | Fields you enter | Results it shows |
| --- | --- | --- |
| **Attacker** | Name; Skill, Resources, Sponsorship | Threat Capability (TC) |
| **Abuse case** | Name; whether Accessibility to Attack Surface (AtAS) comes from the connected attacker's Threat Capability; AtAS (used when not inherited); Window of Opportunity (WoO); Perceived Ease of Attack (PEoA); Perceived Benefit of Success (PBoS); Risk Tolerance (RT); Ability to Repudiate (AtR); Perceived Deterrence (PD); Concern for Collateral Damage (CfCD); Effort Spent (ES) in days, as a distribution | Probability of Contact (PoC), Probability of Action (PoA), Threat Event Probability (TEP), Probability of Success (PoS) at its terminal attack event |
| **Attack event** | Name; gate (ROOT for a first step, OR, or AND); Local Difficulty (LD) in days, as a distribution | Global Difficulty (GD): 5th percentile, median, 95th percentile |
| **Defense** | Name; Defense Mechanism Impact (DMI), the difficulty it adds, as a distribution; Defense Mechanism Cost (DMC) | DMI median, DMC |
| **Loss event** | Name; Loss Magnitude (LM), as a distribution | Loss Probability (LP); Loss Risk (LR): 5th percentile, median, 95th percentile; the abuse cases that contribute |
| **Actor** | Name | Actor Risk (AR): 5th percentile, median, 95th percentile |

An abuse case's **terminal attack event** is the attack event it is connected to; its Probability of
Success is calculated there. Connect the abuse case to its loss events as well.

## The two calculation engines

| | Browser engine | YACRAF Calculator Tool (Python) |
| --- | --- | --- |
| Used when | `index.html` is opened as a file, or the service cannot be reached | the app is opened through the service (http://127.0.0.1:8765/) |
| Code | JavaScript in `index.html`, written from `Course-material/lectures/Yacraf-calculations.md` | the course tool's own Python code, unchanged |
| Matches the course tool | closely, within Monte Carlo noise (checked on the example: Actor Risk median 29.27 against 29.24) | yes; it is the course tool's own code |
| Needs | any browser | the tool's `.venv` and the running service |

If the Python engine fails during **Calculate**, the app says so and calculates in the browser instead.
Calculations with the Python engine use the metamodel of the project the model came from (its
`source_save`), or `example_distribution` for new models.

## Importing an existing project

With the service running, press **Import project** and pick a save (backups are listed separately).
Your current canvas is replaced, so **Save** it first if you need it. The importer:

- merges the save's System Views into one canvas; linked copies of a block (for example an abuse case
  that appears in both the overview and its attack-tree view) become one block;
- lays it out left to right: attackers, abuse cases, each abuse case's attack tree in its own band
  (defenses under the steps), loss events, actors;
- shows the results the tool calculated, and lists anything it could not carry over;
- moves Risk Tolerance and Concern for Collateral Damage from the attacker (where the tool keeps them)
  to each abuse case (where the app keeps them), and drops the tool's extra "terminal attack event →
  loss event" connection, which the app implies;
- skips System Views that are excluded from calculations in the tool, and says so.

The inspector shows which System View a block came from and its "Type" text from the tool (for example
MITRE technique IDs). **Save** and **Export → JSON** keep the source project's name, so later
calculations use its metamodel.

Checked on the bundled `example_single`: its 28 blocks (2 attackers, 2 abuse cases, 15 attack events,
5 defenses, 2 loss events, 2 actors) import with no warnings, and recalculating the imported model gives the
same Threat Event Probability exactly and the same Probability of Success within Monte Carlo noise.

## Exporting: PDF report or JSON project file

Press **Export**, choose the format, check the project name (used for the file name and the PDF titles),
and press **Export**. The file downloads straight away.

**PDF options** (shown when PDF is chosen):

| Option | What it does |
| --- | --- |
| **Abuse cases** | A checklist of every abuse case, all ticked at first; **all** and **none** tick or clear them. Only the ticked ones are exported. At least one is needed. |
| **Files: One PDF** | One file with a cover page and the ticked abuse cases, in model order (the default). |
| **Files: A separate PDF for each selected abuse case** | One file per abuse case, named `<project>_<number>_<abuse case>.pdf`, without a cover page. The browser may ask once whether the page may download several files; allow it. |
| **Add an attack path page after each abuse case** | Ticked by default. Adds the page described below. |
| **Compare paths by Global Difficulty** | Which percentile the attack path compares: median (P50, the default), 5th or 95th percentile. The same choice as in **Attack paths**. |

**PDF report** (A4 landscape):

- **Page 1, the cover:** the export time, the engine and sample count; the actors' risk (5th percentile,
  median, 95th percentile); every loss event's probability, risk and magnitude; and every abuse case with its
  attacker, Threat Event Probability, Probability of Success, their product, and its page number.
- **Then one page per abuse case**, each with:
  - a diagram of that abuse case: its attacker, the abuse case, its whole attack tree with defenses, its loss
    events and actors, laid out left to right with right-angled arrows;
  - **Abuse case values:** every factor and result, written out in full;
  - **Attack steps:** each attack event's gate, Local Difficulty and Global Difficulty;
  - **Defenses**, **Loss events** and **Actors** tables.
- **With the attack path option, a second page per abuse case**, "*abuse case*: attack path":
  - a summary: the number of steps, the Global Difficulty at the terminal attack event (at the chosen
    percentile) and the Probability of Success;
  - the same diagram with the attack path drawn thick in red and everything else faded, including the
    defenses that act on path steps;
  - **Attack path steps, in attack order:** each step's gate, Local Difficulty, Global Difficulty and the
    defenses on it with their Defense Mechanism Impact.

  The path is the one [Attack paths](#attack-paths) shows: at an OR step it follows the input with the lowest
  Global Difficulty, at an AND step every input.

![PDF attack path page for an abuse case of example_single](docs/screenshots/10-pdf-attack-path-page.png)

The PDF is made inside the page, without libraries, so it works offline and with either engine. If any
block has no results yet, Export calculates first. The diagrams are vector graphics, so they stay sharp
when you zoom in.

**JSON project file:** the entire project: every block, connection and value, plus the calculated
results, the project name, the export time, the engine used and the sample count. **Load** opens it again
with its results. It is also the model format the API accepts.

## API for third-party agents

### REST (HTTP + JSON)

Start the service, then see the full description at http://127.0.0.1:8765/openapi.json (OpenAPI 3.1).

| Method and path | What it does |
| --- | --- |
| `GET /api/health` | Service status and which tool folder and Python it uses |
| `GET /api/saves` | The tool's saved projects, with their Metamodel and System Views |
| `GET /api/saves/{name}/results?samples=&seed=` | Calculates a save exactly as the tool does: every block's values per view, plus a summary of actor and loss-event risk |
| `GET /api/saves/{name}/import?samples=&seed=` | The save converted into the app's model format, with results per block |
| `POST /api/validate` `{"model": …}` | Checks a model without calculating it |
| `POST /api/calculate` `{"model": …, "base_save"?, "samples"?, "seed"?}` | Calculates a model with the tool's engine; returns results per node id and any warnings |

`samples` is the number of Monte Carlo samples (100–200 000, default 10 000). `seed` makes results
repeatable. Errors come back as HTTP 400 with an `error` message. At most two calculations run at a time.
Examples:

```bash
curl -s "http://127.0.0.1:8765/api/saves/example_single/results?seed=1"
curl -s -X POST http://127.0.0.1:8765/api/calculate -H 'Content-Type: application/json' \
     -d '{"model": {"nodes": [...], "edges": [...]}, "seed": 1}'
```

The model is the JSON that **Save** or **Export → JSON** writes:

```json
{"nodes": [{"id": "n1", "type": "attacker", "x": 40, "y": 60,
            "f": {"name": "Ransomware affiliate", "skill": 7, "resources": 6, "sponsorship": 5}}],
 "edges": [{"from": "n1", "to": "n2"}],
 "source_save": "example_single"}
```

Node types are `attacker`, `abuse`, `event`, `defense`, `loss` and `actor`; their fields are listed in
[Blocks and their fields](#blocks-and-their-fields) (field keys: `skill`, `resources`, `sponsorship`;
`useTC`, `atas`, `woo`, `peoa`, `pbos`, `rt`, `atr`, `pd`, `cfcd`, `effort`; `gate`, `ld`; `dmi`, `dmc`; `lm`).

### MCP (Model Context Protocol) for AI agents

`server/mcp_server.py` offers the same functions as MCP tools over stdio, so the agent starts it as a
local process: it needs no running service and nothing listens on the network. Register it once in
your MCP client as a stdio server. Most clients accept a configuration like this (use full paths):

```json
{"mcpServers": {"yacraf": {
  "command": "/path/to/repo/YACRAF-Calculator-Tool/.venv/bin/python",
  "args": ["/path/to/repo/YACRAF-Modeler/server/mcp_server.py"]}}}
```

| Tool | What it does |
| --- | --- |
| `describe_model_format` | Explains the model JSON and the result fields |
| `list_saves` | Lists the saved projects |
| `calculate_save` | Calculates a save exactly as the tool does |
| `import_save` | Returns a save as an editable model, with results |
| `validate_model` | Checks a model without calculating it |
| `calculate_model` | Calculates a model with the tool's engine |

A typical what-if: `import_save` a project, change a defense's impact in the returned model (for
example set it to 0 to see what the defense is worth), then `calculate_model` and compare the actors' risk.

## What it calculates

Both engines implement the chain documented in `Course-material/lectures/Yacraf-calculations.md`
(the bundled YACRAF metamodel):

| Block | Computes |
| --- | --- |
| Attacker | Threat Capability `TC = (Skill + Resources + Sponsorship) / 3` |
| Abuse case | Probability of Contact `PoC = 0.1·(AtAS + WoO)/2` · Probability of Action `PoA = 0.1·(PEoA+PBoS+RT+AtR+(10−PD)+(10−CfCD))/6` · Threat Event Probability `TEP = PoC·PoA` · Probability of Success `PoS = Pr(EffortSpent > GlobalDifficulty)` |
| Attack event | **Global Difficulty** via Monte Carlo: OR = cheapest incoming branch per sample; AND = union of required steps (a shared step is charged once); each event adds its Local Difficulty and any connected Defense Mechanism Impact |
| Defense | Adds its Defense Mechanism Impact (DMI) to the event it connects to; Defense Mechanism Cost (DMC) is informational |
| Loss event | Loss Probability `LP = 1 − Π(1 − TEP·PoS)` over connected abuse cases (independent union) · Loss Risk `LR = LM · LP` (LM = Loss Magnitude) |
| Actor | Actor Risk `AR = Σ LR` over connected loss events |

**Ability to Repudiate** counts as entered (it is not reversed as 10−AtR), following the bundled YACRAF 1
metamodel since the `fix-atr-scalar` change. `Yacraf-calculations.md` still shows `(10−AtR)`; if the
metamodel changes again, update `calculateInBrowser()` in `index.html` to match.

Results are empirical Monte Carlo distributions (default 10 000 samples, adjustable in the toolbar),
reported as **P5 / P50 / P95** (5th percentile / median / 95th percentile). This is the "single success
ratio" Probability of Success mode, the paper-compatible default.

## Input value syntax

Difficulty, effort, impact and loss-magnitude fields accept a fixed number **or** a distribution:

- `5`: fixed
- `2 / 8 / 25` or `triangular / 2 / 8 / 25`: triangular (minimum / most likely / maximum)
- `1 / 3` or `uniform / 1 / 3`: uniform (minimum / maximum)
- `normal / mean / sd`: normal (zero-truncated in the browser engine)
- `lognormal / median / gsd`: lognormal (median / geometric standard deviation)
- `exponential / mean`
- `1 + lognormal / 5 / 2`: any of the above with a fixed offset added

Attacker and abuse-case factors (Skill, Window of Opportunity, Perceived Ease of Attack, …) are 0–10 scores.

## Abbreviations

The inspector, the PDF tables and the API description write these out in full. Hover over a short
label on a block to see its full name.

| Abbreviation | Meaning | Abbreviation | Meaning |
| --- | --- | --- | --- |
| TC | Threat Capability | PoC | Probability of Contact |
| AtAS | Accessibility to Attack Surface | PoA | Probability of Action |
| WoO | Window of Opportunity | TEP | Threat Event Probability |
| PEoA | Perceived Ease of Attack | PoS | Probability of Success |
| PBoS | Perceived Benefit of Success | LM | Loss Magnitude |
| RT | Risk Tolerance | LP | Loss Probability |
| AtR | Ability to Repudiate | LR | Loss Risk |
| PD | Perceived Deterrence | AR | Actor Risk |
| CfCD | Concern for Collateral Damage | DMI | Defense Mechanism Impact |
| ES | Effort Spent | DMC | Defense Mechanism Cost |
| LD | Local Difficulty | P5 / P50 / P95 | 5th percentile / median / 95th percentile |
| GD | Global Difficulty | YACRAF | Yet Another Cybersecurity Risk Assessment Framework |
| API | Application Programming Interface | REST | Representational State Transfer (HTTP + JSON) |
| MCP | Model Context Protocol | JSON | JavaScript Object Notation |

## Safety and privacy

- The service listens on **this computer only** (127.0.0.1). Nothing on your network can reach it.
- It refuses requests addressed to any other host name (protection against DNS rebinding) and only
  accepts JSON request bodies, so web pages on other sites cannot use it from your browser.
- Save names cannot be paths, so the API can only read folders inside `YACRAF-Calculator-Tool/saves/`.
- It **never writes** to the tool's saves or to `config/settings.txt`: every request runs the tool in a
  fresh worker process that loads, calculates and discards.
- The MCP server talks only to the agent that started it (stdio); it opens no network port.
- Exports are made in your browser and downloaded directly; nothing is uploaded.

## Known limitations

- **Abuse cases without an attacker:** the tool leaves Risk Tolerance and Concern for Collateral Damage out of
  the Probability of Action average when no attacker is connected; the app always averages all six factors.
  Recalculating such an imported abuse case (for example in `example_distribution`) can give a slightly
  different Probability of Action. The import lists a note when this happens.
- **One terminal event for several abuse cases:** the tool calculates one Probability of Success per attack
  event, so the Python engine warns when an attack event is the terminal event of more than one abuse case.
- **Blocks the app has no type for** (anything other than the six block types) are skipped on import, with a note.
- **Wide attack trees in the PDF:** the whole tree is fitted to the page width, so on trees with many steps
  the diagram text is small. Zoom in; the PDF is vector.
- **Monte Carlo noise:** results change slightly between runs. Use more samples, or a `seed` in the API,
  for steadier or repeatable numbers.

## Troubleshooting

| Message or symptom | Cause and fix |
| --- | --- |
| `can't open file '…/"/Users/…/server.py"'` | The path is in two sets of quotes, for example `'"…"'`, so the quote marks became part of the file name. VS Code's ▶ Run Python File button can do this when the folder path has spaces. Use `start_server.sh`, or one pair of quotes (see [Starting the local service](#starting-the-local-service)). |
| `Address already in use` | Another program, or an earlier copy of the service, is using port 8765. Stop the earlier copy with Ctrl+C in its terminal, or start on another port with `--port 8766` and open http://127.0.0.1:8766/. |
| `No such file or directory` for `.venv/bin/python`, or `Python not found` from the start script | The tool's virtual environment is missing, or you are not in the repository folder. Create the environment (see the tool's README), change to the repository folder with `cd`, or use the full-path command. |
| The header says **Engine: browser** although the service is running | The page was opened as a file. Open http://127.0.0.1:8765/ instead. |
| **Import project** says it needs the local service | Same cause: open the app through http://127.0.0.1:8765/. |
| "The Python engine failed …; calculated in the browser instead" | The tool could not calculate the model; the message gives the reason (often a distribution it cannot read). Fix the value, or check the service's terminal. |
| The MCP tools do not appear in the agent | Check that the `mcp` package (version 2) is installed in the tool's `.venv`, and that both paths in the client's MCP configuration are full paths. |
| Changes to the app do not show | Refresh the browser page. After changing the Python files, restart the service. |

## How it works

- **The app** (`index.html`) is a single page with no build step: the canvas, the edge router, the browser
  engine, the PDF writer and the import/export dialogs are all in it.
- **The service** (`server/server.py`) is a small Python web server (standard library only) that serves the
  app and the REST API. **The MCP server** (`server/mcp_server.py`) offers the same functions to AI agents.
  Both use `server/yacraf_core.py`, which lists saves, checks models and converts between the tool's
  blocks and the app's JSON.
- **Every calculation runs in a fresh worker process** (`server/yacraf_worker.py`) that imports the course
  tool's own code from `YACRAF-Calculator-Tool/`. This is needed because the tool picks its save folder when
  its modules are first imported, and because its calculation model is built on Tkinter windows, which must
  run on a process's main thread. The worker creates a hidden window, loads or builds the model in memory,
  calculates, and exits without saving.
- **Why the app calls the tool instead of copying its code:** only part of the tool is free of the graphical
  interface. The calculation itself (`Model.calculate_values()`) and reading the saves (which are Python
  pickle files restored by the view classes) need the tool's interface code, so a copy would mean most of the
  tool. A copy would also drift from the course version that produced the report numbers. Using the tool
  where it is keeps results identical. Set `YACRAF_TOOL_DIR` to use a tool folder somewhere else, and
  `YACRAF_PYTHON` to use another Python.

## Files

| File | Purpose |
| --- | --- |
| `index.html` | The app (works alone, or served by the service) |
| `start_server.sh` | Starts the service from any folder |
| `server/server.py` | Local service: serves the app and the REST API |
| `server/mcp_server.py` | MCP server for AI agents |
| `server/yacraf_core.py` | Shared logic: lists saves, converts between the tool and the app, runs workers |
| `server/yacraf_worker.py` | Runs the calculator tool's Python code for one request, in its own process |
| `server/test_service.py` | Tests |

## Tests

```bash
YACRAF-Calculator-Tool/.venv/bin/python -m unittest YACRAF-Modeler/server/test_service.py -v
```

The tests check the distribution conversion, model validation and save-name checks; that a small model
matches the formulas exactly; that the bundled `example_single` imports with its structure and results intact; and that the
REST API answers and refuses requests from other host names, non-JSON bodies and path-like save names.
They read the bundled saves but never write to them.
