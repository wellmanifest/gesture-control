---
{
  "schema": "wellmanifest.docs/document/v2",
  "id": "gesture-sources",
  "kind": "analysis",
  "version": 1,
  "title": "Existing gesture and HID sources and the missing contract",
  "status": "proposed",
  "owner": "wellmanifest/gesture-control",
  "scope": "repository",
  "updated": "2026-12-25",
  "source_revision": "0f07547c29e1959d3355dfaba353377654573b1d",
  "priority": "P1",
  "evidence": [
    "github://tellmesh/uriscreen/commit/9641c4c82b08d92cc345b26de7dba3a4a962a573",
    "github://tellmesh/uriimg2nl/commit/6d54f0c6ce2452581bbdad7c37cc3c35031d5538",
    "github://wronai/img2nl/commit/10d455060114dbab4f507638dab58bb946a51e65",
    "github://tellmesh/urihim/commit/2ded098342f79eeebb38e900227aad498ad2137f",
    "github://wellmanifest/policy-dsl/commit/40acee201df1e69a42f9130d198212cd65e08101",
    "github://pagevm/lab/commit/0772df2bd206e5114aa902ba19b9f11d5df5ce14"
  ]
}
---

# Existing gesture and HID sources and the missing contract

<!-- docs:section summary -->
## Goal and result

Find who already owns observation, target detection and input, so that this standard
repeats none of it (`gc-01`). All these parts exist. What is missing is a rule that ties
an action to the frame it was planned on.

<!-- docs:section details -->
## Sources and boundary

| Part | Owner | Use here |
| --- | --- | --- |
| Capture | `tellmesh/uriscreen` | Observation source |
| Target detection | `tellmesh/uriimg2nl`, `wronai/img2nl` | Proposes a target |
| Input on a computer | `tellmesh/urihim`, `tellmesh/urikvm` | Executor |
| Input through a USB device | CyberMysz, HID.OnMyKey (private sources) | Executor |
| Action vocabulary | [KVM action schema](https://kvmouse.com/schemas/kvm-action.schema.json) | Reference, do not copy |
| Device permission | `wellmanifest/policy-dsl`, device profile | Covers BLE and configuration, not gestures |
| Gaps and evidence | `wellmanifest/urg` | Reference |
| Events | `uritime/uribus` | Transport for `gc-03` |

PageVM is not a gesture executor. `pagevm/pagevm` runs documents and speech in the
browser; `pagevm/lab` has a model adapter that picks one listed choice or abstains.

Findings:

1. `uriimg2nl` `click_latest` analyses the newest stored screenshot and clicks. Neither it
   nor the `img2nl` function it calls checks the age of that image.
2. `uriscreen` puts the capture time in the file name only, in local time, without a digest.
3. The KVM action schema has no frame reference, expiry or plan identifier.
4. The executors do not share one action format; not all of them use the KVM schema.

This standard should therefore define only the plan (frame digest, capture time, expiry,
target, action reference, consent) and the result (executed, refused as stale, or
unknown, with a second observation). It should not define a new action vocabulary.

<!-- docs:section validation -->
## Verification

Read from source at the listed revisions on 2026-12-24 and 2026-12-25. The published KVM
schema was downloaded (SHA-256 starts with `4023b3a7a950`). Nothing was executed: no
click, screen capture or hardware test. Private sources were read, but they cannot be
checked by an outside reader.

<!-- docs:section risks -->
## Risks and next step

- GitHub recognises no license for `uriscreen` and `uriimg2nl`, and the KVM schema file
  states none. Refer to them; do not copy them.
- Findings 1 and 2 belong to the `tellmesh` owners. A contract here does not fix them.
- Next: `gc-02` defines the plan and result with synthetic fixtures, including a stale frame.
