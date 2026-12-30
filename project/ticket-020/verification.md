# Verification: ticket-020

- `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p test_dockuri_manifest.py -q`: `Ran 2 tests in 0.019s OK` (zero skips).
- `ruff check tests/test_dockuri_manifest.py`: `All checks passed!`.
- CoTutorial `29eb3cb` `_classify_output_schema` over `standard/dockuri.json`: `4` operations, `nonClosed: []`.
- `PYTHONDONTWRITEBYTECODE=1 ./project/governance-check.sh`: `GOV-PASS: passed (0 errors, 0 warnings)`.
- Secret/host-path leak scan: `LEAK_HITS: []`; zero edits to `standard/reference.py`; `grants_execution_authority: false`.
