# Mobile receiver dependencies

This component uses Python's standard library; it does not require the desktop
Scout virtual environment, DroneCOT, PyTAK, a GPU model or third-party pip modules.

| Scope | Required dependency |
|---|---|
| Offline decoder and synthetic tests | Python 3.10+ |
| Headless lifecycle tests | Linux Python 3.10+ with `fcntl` |
| Authorized live capture | Linux `iw`, `ip`, and system-installed `tcpdump`; monitor-mode-capable MediaTek Panda USB adapter (`0e8d:7610`) |
| Historical service arrangement | systemd supporting `LoadCredential`, `DynamicUser`, service capabilities and tmpfiles (originally validated with systemd 249); NetworkManager `nmcli` |
| Radio recovery integration | Existing `alpr-hotspot.service`, `alpr-hotspot.timer` and a verified NetworkManager hotspot profile |
| Optional live publishing | Reachable HTTPS location service, trusted server certificate and a private publish-only sensor credential |
| Historical manual benchmark template | Jetson `tegrastats`, terminal `sudo` authorization, local ALPR status API and configured camera source labels |

The original service bounded capabilities to `CAP_NET_ADMIN` and `CAP_NET_RAW`,
ran the receiver with low CPU priority, and used privileged start/stop helpers
for radio ownership. It did not grant system Python permanent file capabilities.
The timer and hotspot ownership condition were part of that design, not generic
system configuration.

No executables, system package archives, vendor drivers or licenses from bundled
third-party tools are redistributed here. Obtain required system dependencies
through the target operating system's supported package mechanism after an
explicit installation review. Do not uninstall shared tools or drivers merely
because the mobile receiver is retired.

For Ubuntu-based Jetson systems, the relevant distribution package names are
`python3`, `iw`, `iproute2`, `tcpdump`, `network-manager` and `systemd`.
`tegrastats` comes from the Jetson platform installation. The omitted bundled
tool is [tcpdump](https://github.com/the-tcpdump-group/tcpdump), whose upstream
[license](https://github.com/the-tcpdump-group/tcpdump/blob/master/LICENSE) is BSD.
Use the installed package's copyright notices for its exact release and
dependencies; this archive does not redistribute that tool or its libraries.

The compatibility floor above is a source requirement, not a newly tested matrix
of kernel, firmware, adapter or system-package versions. Recover exact deployment
versions from the private device backup/inventory when needed.
