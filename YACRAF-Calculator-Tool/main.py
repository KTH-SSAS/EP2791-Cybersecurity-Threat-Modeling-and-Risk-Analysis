import tkinter as tk
import argparse
import sys
import os

# Use the folder of this file, so the program can be started from any working directory
TOOL_PATH = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(TOOL_PATH, "config"))
from program_paths import *

# Set up the paths for modules that are imported elsewhere in the program
for path in IMPORT_PATHS:
    sys.path.append(path)

from settings import Settings, SAVE_NAME_OVERRIDE_ENVIRONMENT_VARIABLE

DEFAULT_SAVE_NAME = "example_distribution"


def get_save_names():
    saves_path = os.path.join(BASE_PATH, SAVES_DIRECTORY)
    return sorted(name for name in os.listdir(saves_path)
                  if os.path.isdir(os.path.join(saves_path, name)))


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(
        prog=os.path.basename(arguments[0]),
        description="Yacraf calculator. Without --calculate it opens the save in the graphical editor.",
    )
    parser.add_argument("save_name", nargs="?", default=DEFAULT_SAVE_NAME,
                        help=f"save folder in saves/ (default: {DEFAULT_SAVE_NAME})")
    parser.add_argument("--list", action="store_true", help="list the saves and exit")
    parser.add_argument("--calculate", action="store_true",
                        help="calculate the save without opening the editor, print a summary and exit; "
                             "never changes the save or config/settings.txt")
    parser.add_argument("--output", metavar="FILE",
                        help="with --calculate: also write every value to FILE (.csv or .json)")
    parser.add_argument("--seed", type=int, metavar="N",
                        help="with --calculate: random seed, for repeatable results")
    parser.add_argument("--samples", type=int, metavar="N",
                        help="with --calculate: number of Monte Carlo samples")
    return parser.parse_args(arguments[1:])


def get_save_name(arguments):
    """Return the requested save, using the distribution example by default (None for --list)."""
    options = parse_arguments(arguments)
    return None if options.list else options.save_name


def calculate_without_editor(options):
    """
    Loads the save in a hidden window, calculates it and prints a summary. Neither the save nor
    settings.txt is written.
    """
    # config.py reads the save name when it is first imported
    os.environ[SAVE_NAME_OVERRIDE_ENVIRONMENT_VARIABLE] = options.save_name

    import config
    from model import Model
    from results_export import collect_results, write_results

    if options.samples is not None:
        config.settings.set_num_samples(options.samples)

    if options.seed is not None:
        config.settings.set_random_seed(options.seed)

    root = tk.Tk()
    root.withdraw()

    try:
        model = Model(root)
        model.calculate_values()
        results = collect_results(model)
    finally:
        root.destroy()

    print(f"Save: {results['save']}  samples: {results['samples']}  "
          f"seed: {'random' if results['random_seed'] is None else results['random_seed']}")

    for view in results["views"]:
        if view["excluded"]:
            continue

        for block in view["blocks"]:
            if block["class"] not in ("Actor", "Loss event", "Abuse case"):
                continue

            values = []

            for attribute in block["attributes"]:
                if attribute["p50"] is not None:
                    values.append(f"{attribute['attribute']} P50 {attribute['p50']:.4g}")
                elif attribute["number"] is not None and not attribute["entered"]:
                    values.append(f"{attribute['attribute']} {attribute['number']:.4g}")

            print(f"  [{view['view']}] {block['class']} '{block['block']}': {'; '.join(values)}")

    for warning in results["warnings"]:
        print(f"Warning: {warning}")

    if options.output:
        write_results(results, options.output)
        print(f"Wrote {options.output}")

    return results


def main(arguments=None):
    options = parse_arguments(sys.argv if arguments is None else arguments)

    if options.list:
        print(f"Existing saves: {get_save_names()}")
        return

    if options.calculate:
        if options.save_name not in get_save_names():
            print(f"No save named '{options.save_name}'. Existing saves: {get_save_names()}")
            sys.exit(1)

        calculate_without_editor(options)
        return

    if options.output or options.seed is not None or options.samples is not None:
        print("--output, --seed and --samples are used with --calculate; "
              "in the editor, set the seed and samples under Settings.")
        sys.exit(2)

    save_name = options.save_name
    settings = Settings(save_name)
    settings.save()

    from model import Model

    root = tk.Tk()
    model = Model(root)

    # The default launch is an example rather than an editing workspace, so
    # show its system view immediately instead of the metamodel definition.
    if save_name == DEFAULT_SAVE_NAME and model.get_setup_views():
        model.change_view(model.get_setup_views()[0])

    root.mainloop()

if __name__ == "__main__":
    main()
