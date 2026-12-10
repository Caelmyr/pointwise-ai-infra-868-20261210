"""Offline command-line entry point for the field workbench."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .checks.contracts import Workload
from .checks.service import bench, compare_sizes, fuzz, pairing_checks
from .product import Application, DEMO_TITLE, PORT, build_inputs, demo, engine, reorder
from .workbench.service import serve


def parser():
    root = argparse.ArgumentParser(description=DEMO_TITLE)
    sub = root.add_subparsers(dest="command", required=True)
    start = sub.add_parser("demo", help="run the field example")
    start.add_argument("--state")
    server = sub.add_parser("serve", help="listen for JSON requests")
    server.add_argument("--state", required=True)
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=PORT)
    for name in ("bench", "fuzz", "compare-cuts", "compare-sizes"):
        probe = sub.add_parser(name)
        probe.add_argument("--size", type=int, default=120)
        probe.add_argument("--batch-size", type=int, default=13)
        probe.add_argument("--seed", type=int, default=37)
        probe.add_argument("--repeat", type=int, default=10)
    sub.choices["compare-cuts"].add_argument("cuts", nargs="+", type=int)
    sub.choices["compare-sizes"].add_argument("sizes", nargs="+", type=int)
    for operation in Application.operations:
        command = sub.add_parser(operation.name, help=operation.description)
        command.add_argument("--state", required=True)
        source = command.add_mutually_exclusive_group()
        source.add_argument("--input", type=Path)
        source.add_argument("--json", default="{}")
    return root


def execute(args):
    if args.command == "demo":
        if args.state:
            return demo(Application(args.state))
        with TemporaryDirectory() as directory:
            return demo(Application(Path(directory) / "workbench.sqlite"))
    if args.command in {"fuzz", "bench", "compare-cuts", "compare-sizes"}:
        load = Workload(args.size, args.batch_size, args.seed, args.repeat)
        if args.command == "bench":
            return bench(load, build_inputs, engine)
        if args.command == "compare-cuts":
            return pairing_checks(load, build_inputs, engine, args.cuts)
        if args.command == "compare-sizes":
            return compare_sizes(load, build_inputs, engine, args.sizes)
        return fuzz(load, build_inputs, engine, reorder=reorder)
    app = Application(args.state)
    if args.command == "serve":
        return serve(app, args.host, args.port)
    text = args.input.read_text(encoding="utf-8") if args.input else args.json
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("command payload must be an object")
    return app.run(args.command, payload)


def main():
    try:
        result = execute(parser().parse_args())
    except (OSError, ValueError, TypeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    if result is not None:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
