"""
Model checks and results export for setup (system) views.

calculation_warnings(model) lists modelling situations in which the calculation silently does
something the analyst may not expect. collect_results(model) gathers every calculated value, and
write_results() saves them as CSV (one row per attribute, for spreadsheets and report tables) or
JSON (nested by view and block, for other programs).
"""
import csv
import datetime
import json
import os

from config import settings
from helper_functions_general import convert_value_to_string

ATTACKER_CLASS = "Attacker"
ABUSE_CASE_CLASS = "Abuse case"
ATTACK_EVENT_CLASS_PREFIX = "Attack event"

# Exported numbers keep 10 significant digits. Sums over sets of attack plans can be added in a
# different order between runs, which changes the last binary digits (about 1e-15); rounding keeps
# seeded exports identical.
EXPORT_SIGNIFICANT_DIGITS = 10

CSV_COLUMNS = ("view", "view_excluded", "class", "block", "attribute", "entered",
               "value", "number", "p_low", "p50", "p_high")


def _unique_setup_classes(model):
    """Each class instance once (linked copies share one SetupClass), from included views only."""
    seen, setup_classes = set(), []

    for setup_view in model.get_setup_views():
        if setup_view.is_excluded():
            continue

        for setup_class_gui in setup_view.get_setup_classes_gui():
            setup_class = setup_class_gui.get_setup_class()

            if setup_class not in seen:
                seen.add(setup_class)
                setup_classes.append(setup_class)

    return setup_classes


def calculation_warnings(model):
    """
    Returns a list of warnings about the model structure. They only apply to models built on the
    bundled YACRAF metamodel (class names Attacker, Abuse case and Attack event ...).
    """
    warnings = []
    setup_classes = _unique_setup_classes(model)

    for setup_class in setup_classes:
        if setup_class.get_configuration_name() != ABUSE_CASE_CLASS:
            continue

        attackers = [input_class for input_class in setup_class.get_input_setup_classes()
                     if input_class.get_configuration_name() == ATTACKER_CLASS]

        if not attackers:
            warnings.append(
                f"Abuse case '{setup_class.get_instance_name()}' has no connected Attacker. Risk Tolerance and "
                "Concern for Collateral Damage are attacker attributes, so they are left out of its Probability "
                "of Action (PoA), which is then the average of the remaining factors only, and Accessibility to "
                "Attack Surface is not taken from a Threat Capability. Connect an Attacker if this is not intended.")

    for setup_class in setup_classes:
        if not setup_class.get_configuration_name().startswith(ATTACK_EVENT_CLASS_PREFIX):
            continue

        abuse_cases = sorted({input_class.get_instance_name() for input_class in setup_class.get_input_setup_classes()
                              if input_class.get_configuration_name() == ABUSE_CASE_CLASS})

        if len(abuse_cases) > 1:
            names = ", ".join(f"'{name}'" for name in abuse_cases)
            warnings.append(
                f"Attack event '{setup_class.get_instance_name()}' is the terminal attack event of several abuse "
                f"cases ({names}). The tool calculates one Probability of Success (PoS) per attack event, so these "
                "abuse cases share it. Give each abuse case its own terminal attack event if their Effort Spent differs.")

    return warnings


def _rounded(number):
    return float(f"{float(number):.{EXPORT_SIGNIFICANT_DIGITS}g}")


def _attribute_record(setup_attribute_gui):
    value = setup_attribute_gui.get_setup_attribute().get_current_value()
    record = {
        "attribute": setup_attribute_gui.get_name(),
        "entered": bool(setup_attribute_gui.has_manually_entered_value()),
        "value": convert_value_to_string(value) if isinstance(value, tuple) else None,
        "number": None,
        "p_low": None,
        "p50": None,
        "p_high": None,
    }

    try:
        if setup_attribute_gui.can_plot_distribution():
            quantiles = setup_attribute_gui.get_distribution_value().get_quantiles(settings.get_distribution_percentiles())
            record["p_low"], record["p50"], record["p_high"] = (_rounded(quantile) for quantile in quantiles)
        elif isinstance(value, tuple) and len(value) == 1 and isinstance(value[0], (int, float)) and not isinstance(value[0], bool):
            record["number"] = _rounded(value[0])
    except Exception:
        pass # A value that cannot be read as a number or a distribution is still exported as text

    return record


def collect_results(model):
    """Returns every setup view's blocks and attribute values, with the calculation settings."""
    lower, _, upper = settings.get_distribution_percentiles()
    views = []

    for setup_view in model.get_setup_views():
        blocks = []

        for setup_class_gui in setup_view.get_setup_classes_gui():
            blocks.append({
                "class": setup_class_gui.get_configuration_name(),
                "block": setup_class_gui.get_name(),
                "linked_group": setup_class_gui.get_linked_group_number(),
                "attributes": [_attribute_record(attribute_gui) for attribute_gui in setup_class_gui.get_setup_attributes_gui()],
            })

        views.append({"view": setup_view.get_name(), "excluded": setup_view.is_excluded(), "blocks": blocks})

    return {
        "save": settings.get_save_name(),
        "exported_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "samples": settings.get_num_samples(),
        "random_seed": settings.get_random_seed(),
        "percentiles": {"p_low": lower, "p50": 0.5, "p_high": upper},
        "pos_calculation_mode": settings.get_pos_calculation_mode(),
        "warnings": calculation_warnings(model),
        "views": views,
    }


def result_rows(results):
    """Flattens collected results into one row per attribute (the CSV layout)."""
    for view in results["views"]:
        for block in view["blocks"]:
            for attribute in block["attributes"]:
                yield {"view": view["view"], "view_excluded": view["excluded"], "class": block["class"],
                       "block": block["block"], **attribute}


def write_results(results, file_path):
    """Writes collected results to file_path; the extension (.csv or .json) chooses the format."""
    extension = os.path.splitext(file_path)[1].lower()

    if extension == ".json":
        with open(file_path, "w", encoding="utf-8") as file_results:
            json.dump(results, file_results, indent=2, ensure_ascii=False)

    elif extension == ".csv":
        with open(file_path, "w", encoding="utf-8", newline="") as file_results:
            writer = csv.DictWriter(file_results, fieldnames=CSV_COLUMNS)
            writer.writeheader()

            for row in result_rows(results):
                writer.writerow({column: "" if row[column] is None else row[column] for column in CSV_COLUMNS})

    else:
        raise ValueError(f"Unknown results format '{extension}': use .csv or .json")
