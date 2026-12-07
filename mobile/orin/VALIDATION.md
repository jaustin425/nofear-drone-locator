# Archive validation — 2026-12-07

The Windows archive checks passed all ten tests in `test_detector` and
`test_archive_contract`. They use generated synthetic data; the replay test
rejects attempts to invoke capture, configure a radio, read credentials or
publish network snapshots. All Python sources and `.py.example` templates
compiled without importing or executing hardware-dependent code.
The three Python reference templates also refused command-line execution before
hardware imports, credentials, lease access or external commands. The check used
empty temporary working directories and verified no generated files.

The exact original source was tested separately on the Orin before archival:

| Suite | Result | Private test-log SHA256 |
|---|---|---|
| Original detector | 5 passed, 0.003 s | `7a491f4e3bc80b7652e23038f087ff659052da76e27ddcd3ad05f42a155af175` |
| Original headless radio lifecycle | 5 passed, 0.019 s | `bceba716a2c12cafe0876ba29d038d94197ac4efbdb21d27f06cfd4252d89273` |

The lifecycle suite mocks hardware and network commands, while exercising real
Linux file locking. These original-source results are not proof that the
sanitized template or a future deployment works on Linux. The template can be
checked there with `python -B check_headless.py`; no Linux environment is
installed on the archival Windows laptop.

The decoder/publisher copies and original tests were preserved byte for byte.
The manifest records hashes for every first-party source-snapshot file,
including installed equivalents, rewritten documentation and the omitted old
installer checksums. Manual source review and local checks exclude deployment
identifiers, credentials, endpoint configuration, captures and runtime data
from the new archive. Source snapshots remain unchanged.

These are source/archive checks only. No receiver capture, external publication,
live radio transition, service installation or performance benchmark was run
by the archival process. The private retirement log separately records device
and backend actions.
