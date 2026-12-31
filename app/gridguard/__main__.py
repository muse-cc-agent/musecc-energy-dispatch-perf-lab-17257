"""Command line entrypoint: bench, process, and serve.

Bench runs the seeded synthetic stream. Process reads a config
JSON file and an NDJSON order file, optionally resuming and writing
state checkpoints. Serve starts the real HTTP service with store
and cache wiring from the environment.
"""

import argparse
import json
import sys

from .checkpoint import read_checkpoint, write_checkpoint
from .config import load_settings
from .engine import DispatchEngine, bench
from .http_service import serve
from .serialization import dumps_canonical, read_ndjson
from .service import build_context
from .state import load_state


def build_parser():
    parser = argparse.ArgumentParser(prog="gridguard")
    sub = parser.add_subparsers(dest="command", required=True)
    bench_parser = sub.add_parser("bench")
    bench_parser.add_argument("--records", type=int, default=20000)
    bench_parser.add_argument("--seed", type=int, default=17257)
    process_parser = sub.add_parser("process")
    process_parser.add_argument("--config", required=True)
    process_parser.add_argument("--orders", required=True)
    process_parser.add_argument("--state-in", default=None)
    process_parser.add_argument("--state-out", default=None)
    serve_parser = sub.add_parser("serve")
    serve_parser.add_argument("--host", default=None)
    serve_parser.add_argument("--port", type=int, default=None)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == "bench":
        print(dumps_canonical(bench(args.records, args.seed)))
        return 0
    if args.command == "serve":
        settings = load_settings()
        host = args.host or settings.api_host
        port = args.port or settings.api_port
        return serve(host, port, build_context(settings))
    with open(args.config, encoding="utf-8") as handle:
        config = json.load(handle)
    state = read_checkpoint(args.state_in) if args.state_in else None
    engine = DispatchEngine(config, state)
    result = engine.process(read_ndjson(args.orders))
    if args.state_out:
        write_checkpoint(args.state_out, load_state(result["state"]))
    print(dumps_canonical(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
