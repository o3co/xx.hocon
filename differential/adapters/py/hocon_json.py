#!/usr/bin/env python3
"""py.hocon adapter for the cross-impl differential harness (xx.hocon/generate).

Parses + resolves a HOCON file and prints the resolved tree as canonical JSON to
stdout. On any parse/resolve error it prints a single-line
``{"__error__":{"type":..,"message":..,"category":..}}`` record to stdout and
exits 3, so the differential driver can compare error-vs-success behaviour
uniformly across the go / rs / ts / py adapters and the Lightbend oracle.
``category`` is the error category of resolution-model §0 (null when the error
has none); the driver compares it exactly.

Usage: ``python tools/hocon_json.py <conf-file>``

Output is produced by ``Config._render_json_for_test`` — the same canonical
renderer the conformance harness validates against the Lightbend-generated
expected JSON, so the adapter's success output is oracle-aligned by construction.
Unlike rs.hocon's renderer, py's escapes object keys (``json.dumps(k)``), so no
serde-style rebuild is needed — this mirrors ts.hocon's ``_renderJSONForTest``
adapter.

Environment substitutions resolve against the process environment; the
differential driver controls hermeticity by clearing / setting the subprocess
env, so this adapter deliberately does NOT force ``env={}`` (that would break the
env-substitution corpus cases the driver sets variables for).
"""

from __future__ import annotations

import json
import sys

EXIT_USAGE = 2
EXIT_ERROR = 3

# ---- PROVISIONAL: error category (xx.hocon#153) ------------------------------
# The released hocon-parser exposes no error category, so this adapter maps the
# classes and messages of the version it pins (requirements.txt) itself. It is
# provisional: it goes away when the library exposes a public category API
# (xx.hocon#192), and it holds the class/message -> category table and nothing
# else. py.hocon's own mapping for its develop branch is tools/error_category.py.
_LOAD_TIME = ("circular include: ", "include depth limit exceeded", "required include file not found: ")


def _category(exc: BaseException) -> str | None:
    import hocon

    msg = str(exc)
    if msg.startswith("internal:"):
        return None
    if isinstance(exc, getattr(hocon, "ResolutionLimitError", ())):
        return "ResolutionLimit"
    if isinstance(exc, hocon.ParseError):
        return "ParseError"
    if isinstance(exc, getattr(hocon, "NotResolvedError", ())):
        return "NotResolved"
    if isinstance(exc, hocon.ResolveError):
        starts = [0] + [i + 2 for i in range(len(msg)) if msg.startswith(": ", i)]
        for i in starts:
            m = msg[i:]
            if m.startswith("circular substitution: "):
                return "CycleError"
            if m.startswith("could not resolve substitution: "):
                return "ResolveError"
            if m.startswith(("cannot concatenate ", "included file has array at file root")):
                return "TypeError"
            if m.startswith(_LOAD_TIME):
                return "ParseError"
        return None
    if isinstance(exc, (OSError, UnicodeDecodeError)):
        return "ParseError"
    if isinstance(exc, hocon.ConfigError) and "rather than object at file root" in msg:
        return "TypeError"
    return None
# ---- end PROVISIONAL ---------------------------------------------------------


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: hocon-json <conf-file>", file=sys.stderr)
        return EXIT_USAGE
    # Import inside main so even a broken import surfaces as the single-line
    # error record rather than an uncaught module-load traceback (mirrors ts).
    try:
        import hocon

        cfg = hocon.parse_file(argv[1])
        sys.stdout.write(cfg._render_json_for_test() + "\n")
        return 0
    except Exception as exc:  # noqa: BLE001 — adapter must never crash; all errors → record
        try:
            category = _category(exc)
        except Exception as bad:  # noqa: BLE001 — the record must still be written
            print(f"hocon-json: no category, the mapping failed: {bad!r}", file=sys.stderr)
            category = None
        record = {"__error__": {"type": type(exc).__name__, "message": str(exc), "category": category}}
        # Minified single-line record (no spaces), matching the sibling adapters
        # and the success renderer. The driver parses this rather than diffing
        # text, so it's a consistency guard, not a correctness fix.
        sys.stdout.write(json.dumps(record, separators=(",", ":")) + "\n")
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main(sys.argv))
