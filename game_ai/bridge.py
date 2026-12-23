"""JSON-lines transport: one UTF-8 JSON request and one response per line on stdio.

Run as a trusted child process of a game or bot server written in any language. All
behaviour lives in service.Service; this file only frames lines.
"""

import argparse
import json
import sys

from .pack import parse_spec
from .service import LIMIT, Service, ServiceError, failure, plan

# Older names kept for hosts written against the first release.
Session = Service
BridgeError = ServiceError
__all__ = ["Session", "BridgeError", "plan", "serve_lines", "main", "failure"]


def serve_lines(service, instream, outstream):
    """Answer every line of instream on outstream until EOF."""
    while True:
        line = instream.readline(LIMIT + 1)
        if not line:
            return
        if len(line) > LIMIT and not line.endswith(b"\n"):
            # Drop the rest of an oversized line without holding it in memory.
            while True:
                rest = instream.readline(LIMIT)
                if not rest or rest.endswith(b"\n"):
                    break
            reply = failure("too_large")
        else:
            reply = service.call_json(line)
        outstream.write(json.dumps(reply, ensure_ascii=True).encode() + b"\n")
        outstream.flush()


def main(service=None, argv=None):
    """--pack name=folder (repeatable) names a folder game_ai.convert wrote for "pack" requests."""
    if service is None:
        parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
        parser.add_argument("--pack", action="append", default=[], metavar="NAME=FOLDER")
        parser.add_argument("--db", default=":memory:", help="SQLite path for approved notes")
        args = parser.parse_args(argv)
        service = Service(args.db)
        try:
            for spec in args.pack:
                service.add_pack(*parse_spec(spec))
        except ValueError as e:
            service.close()
            parser.error(str(e))
    try:
        serve_lines(service, sys.stdin.buffer, sys.stdout.buffer)
    finally:
        service.close()


if __name__ == "__main__":
    main()
