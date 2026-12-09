# Changelog

## 0.2.0b1 — local controls preview

- Treat status codes 7 and 77 as offline; preserve overcurrent status 32 (see upstream PR #2 by nitogel).
- Local telemetry with no cloud credentials, five sensors, 30-second polling by default.
- Optional charging switch and target-current number; absent unless controls are explicitly enabled.
- A separate control confirmation form and user-specified maximum current.
- No automatic charging at startup, polling or reconnect; no command retries.
- Target-current changes while idle do not start charging. While charging they use the firmware's `start` message with the new current.
- Options flow for interval and control configuration, keeping the same host/device identity.
- Command confirmation from subsequent telemetry; ambiguous outcomes surface an error.
- Existing 0.1.0 entries stay read-only and preserve sensor unique IDs.
- Offline protocol and coordinator-policy tests, CI and publication preparation script.

**Validation:** 0.1.0 monitoring has been tested on one real ElectroS and HA Core 2026.11.2. The 0.2.0b1 control path is tested against a simulated station only. Neither the new HA control entities nor the complete 0.2.0b1 integration have been exercised in a full HA runtime or on a real charger. This is a preview, not a stable control release.

## 0.1.0 — monitoring baseline

- Five local telemetry sensors, tested on a real station.
- No charging controls.
