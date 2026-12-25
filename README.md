# wellmanifest/gesture-control

A loop of authorized observation, gesture and verification.

Status: experimental. The [gesture plan and result](docs/SPEC.md) and the
[log for URI Bus](docs/BUS.md) have schemas, a reference implementation and tests. No executor implements them
yet, and nothing here captures a screen or clicks.

It does not duplicate local executors and never acts on a stale frame.

- Scope: `scope://github.com/wellmanifest/gesture-control`
- Documentation: [docs/README.md](docs/README.md)
- Tasks: [TODO.md](TODO.md)

The URI Bus tests need `pip install uribus`; without it they are skipped.

```bash
python3 -m unittest discover -s tests
```
