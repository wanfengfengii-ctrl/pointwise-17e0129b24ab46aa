"""Sample library preparation for the guided-tour walkthrough."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from guide.sample import prepare_path
from web.app import open_workbench


def main():
    parser = argparse.ArgumentParser(description="准备桥湾馆导览练习用的普通定稿")
    commands = parser.add_subparsers(dest="command", required=True)
    seed = commands.add_parser("seed")
    seed.add_argument("--db", type=Path, required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--db", type=Path, default=None)
    serve.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8081)
    args = parser.parse_args()

    if args.command == "seed":
        editions = prepare_path(args.db)
        print(json.dumps([
            {"number": edition.number, "proof": edition.proof, "first_line": edition.lines[0].text,
             "first_source_position": edition.citations[0].original_position}
            for edition in editions
        ], ensure_ascii=False))
        return

    if args.db is None:
        # A plain start still gets a seeded sample library of its own.
        with TemporaryDirectory(prefix="bay-guide-") as directory:
            _serve(Path(directory) / "bay.sqlite", args.host, args.port)
        return
    _serve(args.db, args.host, args.port)


def _serve(database, host, port):
    prepare_path(database)
    with open_workbench(database, reader=None, port=port) as server:
        print(f"http://{host}:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
