import argparse
import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from edition.history import get_history
from edition.seal import seal
from storage import Conflict, Missing, connect
from web.app import initialize, open_workbench


def prepare(db):
    initialize(db, sample=True)
    editions = []
    for number, proof in (("EA", "A"), ("EB", "B")):
        try:
            edition = get_history(db, number)
        except Missing:
            edition = seal(db, number, proof)
        if edition.proof != proof or edition.notes:
            raise Conflict(f"样例定稿号已被占用：{number}")
        editions.append(edition)
    return tuple(editions)


def prepare_path(path):
    with closing(connect(path)) as db:
        return prepare(db)


def main():
    parser = argparse.ArgumentParser(description="准备桥湾馆导览练习用的普通定稿")
    commands = parser.add_subparsers(dest="command", required=True)
    seed = commands.add_parser("seed")
    seed.add_argument("--db", type=Path, required=True)
    serve = commands.add_parser("serve")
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

    with TemporaryDirectory(prefix="bay-guide-") as directory:
        path = Path(directory) / "bay.sqlite"
        prepare_path(path)
        with open_workbench(path, reader=None, port=args.port) as server:
            print(f"http://{args.host}:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
