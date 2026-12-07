"""
YACRAF Modeler MCP (Model Context Protocol) server: lets AI agents use the YACRAF
Calculator Tool as tools. It talks MCP over stdio, so the agent starts it as a local process;
nothing listens on the network.

Register it in an MCP client as a stdio server:
    command: <repo>/YACRAF-Calculator-Tool/.venv/bin/python
    args:    <repo>/YACRAF-Modeler/server/mcp_server.py

It needs the 'mcp' package (version 2) in the tool's .venv: .venv/bin/python -m pip install mcp
"""
import os
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yacraf_core as core  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

MODEL_FORMAT = """App model format (JSON), the same the YACRAF Modeler app saves:
{"nodes": [{"id": "n1", "type": "<type>", "x": 0, "y": 0, "f": {<fields>}}], "edges": [{"from": "n1", "to": "n2"}]}

Node types and fields (factor scores are 0-10):
- attacker: name, skill, resources, sponsorship. Threat Capability (TC) = (skill + resources + sponsorship) / 3.
- abuse (abuse case): name, useTC (true: Accessibility to Attack Surface (AtAS) = connected attacker's TC), atas,
  woo (Window of Opportunity), peoa (Perceived Ease of Attack), pbos (Perceived Benefit of Success),
  rt (Risk Tolerance), atr (Ability to Repudiate), pd (Perceived Deterrence), cfcd (Concern for Collateral Damage),
  effort (Effort Spent, distribution in days).
- event (attack event): name, gate (ROOT, OR or AND), ld (Local Difficulty, distribution in days).
- defense: name, dmi (Defense Mechanism Impact, distribution added to the event's difficulty), dmc (Defense Mechanism Cost).
- loss (loss event): name, lm (Loss Magnitude distribution).
- actor: name.

Allowed edges: attacker→abuse, abuse→event (the abuse case's terminal attack event), abuse→loss,
event→event (predecessor step), defense→event, loss→actor.

Distributions: 'a / m / b' (triangular), 'a / b' (uniform), 'triangular / a / m / b', 'uniform / a / b',
'normal / mean / sd', 'lognormal / median / gsd', 'exponential / mean', 'offset + lognormal / median / gsd', or one number.

Results per node: attacker TC; abuse PoC (Probability of Contact), PoA (Probability of Action),
TEP (Threat Event Probability), PoS (Probability of Success at its terminal event); event GD5/GD50/GD95
(Global Difficulty 5th percentile/median/95th percentile); defense DMI50, DMC; loss LP (Loss Probability),
LR5/LR50/LR95 (Loss Risk); actor AR5/AR50/AR95 (Actor Risk)."""

mcp = MCPServer(
    name="yacraf",
    title="YACRAF risk calculator",
    instructions=(
        "Cybersecurity risk calculations with the YACRAF (Yet Another Cybersecurity Risk Assessment Framework) "
        "Calculator Tool. Use list_saves and calculate_save for existing projects; import_save to get a project as "
        "an editable model; calculate_model to calculate a model you built or changed (call describe_model_format "
        "first). Results are Monte Carlo estimates; pass a seed for repeatable numbers."),
    version="1.0.0",
)


def _call(function, *args):
    try:
        return core.json_safe(function(*args))
    except core.YacrafError as error:
        raise ToolError(str(error)) from None  # reported to the agent as a tool error, not a crash


@mcp.tool()
def describe_model_format() -> str:
    """Explain the model JSON that calculate_model and validate_model take, and the result fields they return."""
    return MODEL_FORMAT


@mcp.tool()
def list_saves() -> list[dict[str, Any]]:
    """List the calculator tool's saved projects with their Metamodel Views and System Views."""
    return _call(core.list_saves)


@mcp.tool()
def calculate_save(save: str, samples: int | None = None, seed: int | None = None) -> dict[str, Any]:
    """Calculate a saved project exactly as the calculator tool does. Returns a summary of actor and
    loss-event risk plus every block's values view by view. samples: Monte Carlo samples (100-200000);
    seed: for repeatable results."""
    return _call(core.calculate_save, save, samples, seed)


@mcp.tool()
def import_save(save: str, samples: int | None = None, seed: int | None = None) -> dict[str, Any]:
    """Convert a saved project into the app's editable model format, with the tool's results per node.
    Edit the returned 'model' and pass it to calculate_model to test changes."""
    return _call(core.import_save, save, samples, seed)


@mcp.tool()
def validate_model(model: dict[str, Any]) -> dict[str, Any]:
    """Check a model's structure without calculating it. Returns {valid, problems}."""
    problems = core.validate_model(model)
    return {"valid": not problems, "problems": problems}


@mcp.tool()
def calculate_model(model: dict[str, Any], base_save: str | None = None, samples: int | None = None,
                    seed: int | None = None) -> dict[str, Any]:
    """Calculate a model (see describe_model_format) with the calculator tool. base_save picks whose metamodel
    to use (default: the model's source_save, else example_distribution). Returns results per node id and warnings."""
    return _call(core.calculate_model, model, base_save, samples, seed)


if __name__ == "__main__":
    mcp.run("stdio")
