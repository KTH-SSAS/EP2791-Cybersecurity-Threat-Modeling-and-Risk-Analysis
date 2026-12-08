# Unit tests

**WARNING: Risk of flashing lights as GUI windows are rapidly created and destroyed**

Run the GUI tests by running (from any folder):

```
python3 test.py
```

The unit tests validate basic functionality of the tool, where it would be preferred to add more tests in the future to encompass a larger portion of the program's functionality.

The distribution and attack-plan aggregation tests are headless and can be run separately from the tool directory:

```
python3 -m unittest testing/test_distribution_calculations.py -v
```

The tests for model warnings, results export, random seeds and the command-line calculation are in `test_results_export.py`. The model-warning tests are headless; the others start `main.py --calculate`, which opens a hidden Tk window, so they need a display like the GUI tests:

```
python3 -m unittest testing/test_results_export.py -v
```
