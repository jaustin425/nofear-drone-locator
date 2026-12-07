# Historical headless deployment templates

These are sanitized reference templates, not an installation package. The
radio helper, installer, units and tmpfiles snippets retain their `.example`
suffix. A hardware-specific `sha256.json` and sensor credential are absent.
The Python templates also refuse command-line execution before imports. Only a
separately reviewed and configured staging copy should have that guard removed.

The original service used this lifecycle:

1. The timer checks the dedicated radio and wired route.
2. A lock and lease coordinate ownership with the ALPR hotspot maintenance job.
3. A privileged helper prepares monitor mode.
4. The low-priority receiver runs as a dynamic service user with bounded network
   capabilities and a systemd-managed credential.
5. Stop or wired-route loss terminates capture; `ExecStopPost` restores the radio
   and requests hotspot maintenance if the saved state calls for it.

The archived constants `CONFIGURE_RADIO`, `CONFIGURE_ETHERNET`,
`CONFIGURE_HOTSPOT_PROFILE` and `CONFIGURE_OPERATOR_GROUP`, and the reserved host
`location.example.invalid`, require deliberate replacement in a separate reviewed
staging directory. They are not recovered device configuration.

The core decoder and HTTPS module copies are unchanged because the historical
isolated Python service imports adjacent files. The original five mocked Linux
lifecycle tests are preserved. Run them without changing hardware using
`python3 -B ../check_headless.py` on Linux. The helper copies only the radio
template and test into a temporary directory before running tests.

See [retirement and recovery](../RETIREMENT.md). Do not grant system Python file
capabilities, disable the ALPR hotspot, or enable this timer as part of archival
validation.
