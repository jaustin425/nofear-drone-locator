# Retiring and recovering only the Orin mobile receiver

## Scope

Retire the dedicated mobile receiver from the ALPR Orin. Preserve desktop Scout,
other Scout sources, ordinary Team Awareness locations, Odyssey's shared
services, ALPR evidence, hotspot/network profiles, camera drivers and GPS.
This document is a reviewed checklist; it does not execute removal.

Before deletion, keep a verified private backup of both the development tree and
actual installed files, including private configuration and service state.
Verify a sanitized GitHub checkpoint independently. This repository is not a
replacement for the private backup and contains no usable credential.

## Stop and verify before removing files

After confirming the wired administration connection and the receiver's exact
unit names, the intended privileged stop operations are:

```bash
sudo systemctl disable --now c5-orin-remoteid.timer
sudo systemctl stop c5-orin-remoteid.service
systemctl is-active c5-orin-remoteid.timer c5-orin-remoteid.service
```

Stopping the service runs its `ExecStopPost` radio-release helper. Verify that
the receiver/capture processes have exited and that its radio lease is cleared.
If recovery fails, keep the installed helper and private backup available and
resolve radio ownership before deleting anything. Do not erase a live lease or
restore arbitrary interfaces from guessed names.

The original dedicated installation paths were:

- `/usr/local/lib/c5-orin-remoteid/`
- `/etc/c5-orin-remoteid/`
- `/etc/systemd/system/c5-orin-remoteid.service`
- `/etc/systemd/system/c5-orin-remoteid.timer`
- `/etc/systemd/system/alpr-hotspot.service.d/c5-panda-owner.conf`
- `/etc/tmpfiles.d/c5-orin-remoteid.conf`
- `/run/c5-orin-remoteid/` and `/run/lock/c5-orin-remoteid.lock`

Compare every current path and hash with the backup before acting. Remove only
these dedicated artifacts plus the explicitly backed-up mobile development
tree. Do not remove an entire shared systemd directory, shared service account,
NetworkManager profile, or system package. A service user may be dynamic; check
its actual ownership/references before any account action. Reload systemd after
reviewed unit removal, then verify ALPR, hotspot, wired dashboard, GPS and camera
configuration. A reboot check confirms the retired timer cannot restart.

## Odyssey and Team Awareness

Revoke or disable only this Orin's publish-only source credential on Odyssey.
The mobile transport posts to `/v1/scout/detections`; the server maps the scoped
token to a source. Inspect current configuration to identify that source without
printing tokens. Remove its active state only through a source-scoped path; do
not clear all drone data or disable the shared endpoint. Normal freshness expiry
also retires stale positions.

Keep generic Scout map support for other sources. Replace any Orin-specific
status or instructions in Team Awareness with the current configuration. Record
backend/app deployment separately: archiving source does not deploy Odyssey or
publish an iPhone build.

## Recovery

Use the verified private backup to restore the exact original installed files,
ownership, permissions and matching development source. Review platform changes,
network names and the radio's current purpose first. A revoked token needs a new
scoped credential; do not silently reactivate an old source. Recheck the radio
release path and ALPR performance before deliberately re-enabling the timer.

For a new installation, the public `.example` files require explicit radio,
wired-interface, hotspot-profile, operator-group and HTTPS-host configuration.
Rename templates only in a separate reviewed staging directory. The archived
Python templates also have an explicit command-line refusal guard; remove it
only after reviewing and configuring that staging copy. The historical
installer expects duplicate runtime modules beside it, a newly generated exact
`sha256.json`, an existing private configuration and a private bench lock. Its
`--check` inspects those prerequisites; its normal invocation is privileged and
enables the boot timer. It must not be run from an unreviewed archive checkout.

The public `source-manifest.json` records provenance and sanitization, not an
installer authorization or a deployable checksum manifest. Never commit local
credentials, private restored files, runtime leases or captures created during
recovery.
