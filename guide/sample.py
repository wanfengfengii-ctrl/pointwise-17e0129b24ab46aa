"""Sealed sample editions used by the guided-tour walkthrough."""
from contextlib import closing

from edition.history import get_history
from edition.seal import seal
from storage import Conflict, Missing, connect
from web.app import initialize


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
