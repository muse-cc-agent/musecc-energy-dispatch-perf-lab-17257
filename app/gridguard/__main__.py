"""Command line entrypoint: bench and process subcommands."""

import argparse
import json
import sys

from .engine import bench, process_orders


def main(argv=None):
    parser = argparse.ArgumentParser(prog="gridguard")
    sub = parser.add_subparsers(dest="command", required=True)
    bench_parser = sub.add_parser("bench")
    bench_parser.add_argument("--records", type=int, default=20000)
    bench_parser.add_argument("--seed", type=int, default=17257)
    process_parser = sub.add_parser("process")
    process_parser.add_argument("--config", required=True)
    process_parser.add_argument("--orders", required=True)
    args = parser.parse_args(argv)
    if args.command == "bench":
        print(json.dumps(bench(args.records, args.seed), sort_keys=True))
        return 0
    with open(args.config, encoding="utf-8") as handle:
        config = json.load(handle)
    orders = []
    with open(args.orders, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                orders.append(json.loads(line))
    print(json.dumps(process_orders(orders, config), sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
