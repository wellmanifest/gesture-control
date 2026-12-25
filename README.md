# wellmanifest/gesture-control

A loop of authorized observation, gesture and verification.

Status: experimental. The [gesture plan and result](docs/SPEC.md) have schemas, a reference
implementation and tests. No executor implements them yet, and nothing here captures a screen or clicks.

It does not duplicate local executors and never acts on a stale frame.

- Scope: `scope://github.com/wellmanifest/gesture-control`
- Tasks: [TODO.md](TODO.md)

```bash
python3 -m unittest discover -s tests
```
