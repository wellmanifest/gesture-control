# TODO

Tasks from the Scope Ecosystem r6.1 register. The live status is in the local Planfile;
each ticket carries the identifier given here.

## gc-01: Audyt Cyber-Mysz/HID/PageVM

- [ ] Acceptance: repo i kontrakty potwierdzone, brak duplikacji
- Priority: P1
- Depends on: none

## gc-02: Kontrakt plan/dowód i URG

- [ ] Acceptance: syntetyczne fixture PASS, formalizacja właściwego kontraktu i mapowanie URG
- Priority: P1
- Depends on: `wellmanifest/gesture-control/gc-01`, `wellmanifest/urg/urg-01`

## gc-03: URI Bus/URT monitoring

- [ ] Acceptance: rzeczywisty Bus + idempotency/outbox/seq i URG
- Priority: P1
- Depends on: `uritime/uribus/ub-02`, `wellmanifest/gesture-control/gc-02`

## gc-04: Capture/detect i szybka ścieżka

- [ ] Acceptance: kalibracja, stale, lokalne OCR i metryki
- Priority: P2
- Depends on: `onmykey/hid/hid-01`, `wellmanifest/gesture-control/gc-02`

## gc-05: OqLLM slow path i reaktor

- [ ] Acceptance: routing i stale TTL, bez niejawnej transmisji
- Priority: P2
- Depends on: `oqllm/oqllm/oq-01`, `uritime/urireactor/re-01`, `wellmanifest/gesture-control/gc-03`, `wellmanifest/gesture-control/gc-04`

## gc-06: Atlas Pi UAC+HID, QR/NFC/dial

- [ ] Acceptance: jawne sterowanie, adapter zgodny z telefonem
- Priority: P2
- Depends on: `onmykey/atlas-pi-audio/pi-07`, `wellmanifest/gesture-control/gc-03`, `wellmanifest/gesture-control/gc-04`

## gc-07: PageVM i Cyber-Mysz benchmark

- [ ] Acceptance: 100+ przypadków, 2 środowiska; dowód jakości
- Priority: P2
- Depends on: `wellmanifest/gesture-control/gc-04`, `wellmanifest/gesture-control/gc-05`

## gc-08: Adopcja po dwóch wdrożeniach

- [ ] Acceptance: dwa niezależne rzeczywiste wdrożenia, brak regresji
- Priority: P2
- Depends on: `wellmanifest/gesture-control/gc-06`, `wellmanifest/gesture-control/gc-07`
