"""Sealing an issuance from a submitted specification."""
import json

from edition.history import get_edition_line
from guide.reading import sealed_page
from guide.spec import parse_spec, spec_payload, validate_reachable
from guide.store import require_new_number, seal_issuance
from storage import Missing


def _check_editions(db, spec):
    for card in spec.cards:
        try:
            found = get_edition_line(db, card.edition, card.line)
        except Missing:
            found = None
        if found is None:
            raise ValueError(f'卡 {card.identifier} 所选的定稿行不存在：{card.edition} 第 {card.line} 行')


def seal_guide(db, number, spec_text):
    number = require_new_number(db, number)
    try:
        data = json.loads(spec_text)
    except (TypeError, ValueError) as error:
        raise ValueError(f'编排须为合法 JSON：{error}') from None
    spec = parse_spec(data)
    _check_editions(db, spec)
    validate_reachable(spec)
    issuance = seal_issuance(db, number, spec_payload(spec))
    return sealed_page(issuance)
