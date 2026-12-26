# Ticket 012: Use exact microsecond TTL comparison and enforce allowedTargets (r6.4)

- **ID**: ticket-012
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION

## Goal and scope

Close the exact `r6.4` review findings on `wellmanifest/gesture-control` `#10/#11`: eliminate sub-millisecond float TTL rounding quantization in `standard/slow_path.py` and `standard/fast_path.py`, and support explicit `allowed_targets` allowlisting in `route_slow_path`.

`SESSION_EXECUTION_AUTHORIZATION`: Authorized continuation (`"kontynuuj"`) executing `Scope-Ecosystem-Atlas-r6.4` hardening. Protected publication only.

## Acceptance criteria

- [x] AC-01: Both `slow_path.py` and `fast_path.py` compare exact integer microsecond deltas (`age_us > ttl_ms * 1000`), dropping `120.4 ms` against `maxAgeMs=120` and `1000.4 ms` against `ttlMs=1000` without rounding.
- [x] AC-02: `route_slow_path(..., allowed_targets=...)` refuses any `outboundTarget` not in the allowlist (`refused_target_not_allowed`, `transmit: false`).
- [x] AC-03: `python3 -m unittest discover -s tests -v` and `./project/governance-check.sh` pass.

## Evidence

- Base SHA: `413d603` (`ticket-011`, PR `#11`).
- Source finding: `Scope-Ecosystem-Atlas-r6.4-full/development/walidacja/r64-update.md`.
