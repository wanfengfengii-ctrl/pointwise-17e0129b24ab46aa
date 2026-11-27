"""Stored guided-tour issuances and their immutable specification snapshots."""
import json
from dataclasses import dataclass

from storage import Conflict, Missing, atomic, identifier


@dataclass(frozen=True)
class GuideIssuance:
    number: str
    spec: dict  # frozen snapshot, see guide.spec.spec_payload


def init_guides(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS guide_issuances (
            number TEXT PRIMARY KEY,
            spec TEXT NOT NULL
        )
    ''')


def _lookup(db, number):
    row = db.execute('SELECT spec FROM guide_issuances WHERE number = ?', (number,)).fetchone()
    if row is None:
        return None
    return GuideIssuance(number, json.loads(row[0]))


def find_issuance(db, number):
    if not isinstance(number, str):
        return None
    return _lookup(db, number)


def get_issuance(db, number):
    issuance = find_issuance(db, number)
    if issuance is None:
        raise Missing(f'找不到此发行：{number}')
    return issuance


def require_new_number(db, number):
    number = identifier(number, '发行号')
    if _lookup(db, number) is not None:
        raise Conflict(f'发行号已签出：{number}')
    return number


def seal_issuance(db, number, spec_payload):
    number = identifier(number, '发行号')
    with atomic(db):
        if _lookup(db, number) is not None:
            raise Conflict(f'发行号已签出：{number}')
        db.execute('INSERT INTO guide_issuances VALUES (?, ?)', (
            number, json.dumps(spec_payload, ensure_ascii=False),
        ))
    return GuideIssuance(number, spec_payload)
