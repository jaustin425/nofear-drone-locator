# AetherLink Scout Mobile — Orin source archive

This is the sanitized checkpoint of the headless Wi-Fi Remote ID receiver
prepared for retirement from the ALPR Orin in December 2026. It preserves the
mobile implementation for review or deliberate future reuse. It does not
disable or replace desktop AetherLink Scout, and it does not remove other
Scout publishers from Team Awareness.

The Orin is returning to ALPR and surveillance-video duties. Archiving these
files does **not** certify that device removal or server-side credential
revocation has finished; record those results in the private retirement log.

## Contents and provenance

- `detector.py` and `c5_transport.py`: unchanged deployed decoder/publisher
  sources. The duplicate copies in `headless/` match them byte for byte.
- `test_detector.py`: five original synthetic tests; no field recordings.
- `bench_panda.py.example`: sanitized reference for the original manual radio
  and ALPR performance benchmark. It changes radio/network state when configured
  and run; it is not part of the offline checks or a ready-to-run script.
- `headless/*.example`: sanitized service, timer, radio ownership and installer
  templates requiring deliberate configuration before installation.
- The three Python deployment/benchmark templates refuse command-line execution
  before imports. Reviewing and removing that guard is an explicit staging step.
- `headless/test_radio_service.py`: the five original Linux lifecycle tests.
- `source-manifest.json`: original source SHA256 values, sanitized file hashes,
  transformations, and seven verified development/installed-source matches.
- [Dependencies](DEPENDENCIES.md), [retirement and recovery](RETIREMENT.md),
  and [headless template notes](headless/README.md).

Private credentials, endpoint configuration, radio identifiers, captures,
history, virtual environments, bench results and the bundled `tcpdump` binary
are not included. The device's full private backup is the recovery authority.
Original device-specific documentation is replaced by these notes. The original
installer checksum file is intentionally excluded because it does not validate
the sanitized templates. Every source-snapshot file is accounted for by hash.

## Behavior preserved

The receiver decodes supported Open Drone ID Wi-Fi Beacon and NAN broadcasts
from classic radiotap PCAP or an explicitly prepared Panda receiver. It dwells
three seconds on channels 6, 1, 11 and 149, then holds a decoded sender's channel
for 120 seconds since its last report. Other senders on that channel can still
appear. The supported radio/channel combination must be rechecked on a future
deployment; no fresh hardware test is implied by this archive.

Current aircraft positions expire after 30 seconds. Ground positions can stay
until 330 seconds after the last contact. Track memory is bounded to 128 entries.
The separate publisher retains the latest snapshot, uses verified HTTPS, and
sends only when live mode is explicitly given a private configuration. Replay
does not publish or configure a radio. The payload's source identity is assigned
by the server's scoped credential, not supplied by the decoder.

## Offline checks

From this directory, using Python 3.10 or newer:

```console
python -B -m unittest -v test_detector test_archive_contract
python -B detector.py replay /path/to/authorized-radiotap.pcap
```

The tests generate synthetic frames in temporary files. Replay prints aggregate
counts, not real transmitter identifiers or coordinates. No field PCAP is in
Git. `python -B check_headless.py` runs the original five mocked lifecycle tests
in a temporary directory on Linux; it requires Linux `fcntl` locking and exits
with an explicit unavailable message on other platforms. It never installs the
templates or starts capture.

The 2026-12-07 checkpoint was checked on Windows: ten decoder/archive tests
passed, Python sources/templates compiled, and source hashes matched. Before
archiving, the exact original files also passed five decoder and five mocked
radio-lifecycle tests on the Orin (Linux). The sanitized lifecycle template has
not been rerun on Linux; `fcntl` semantics are not emulated on Windows. No radio,
service, network, live publishing or field-performance test was performed for
this archival checkpoint. See [validation evidence](VALIDATION.md).

Remote ID reports are observations, not verified ownership or personal identity.
The decoder follows the [OpenDroneID reference protocol implementation](https://github.com/opendroneid/opendroneid-core-c).

## Deliberate reuse only

There is no setup command that enables this archived receiver automatically.
Consult the recovery notes before changing any hardware. Configure and review
the `.example` templates, create a new private source credential, validate radio
ownership/recovery, and measure ALPR performance before any future deployment.
Do not use this archive to remove the shared Odyssey location server, the ALPR
hotspot, or other Scout support.
