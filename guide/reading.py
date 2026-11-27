"""Visitor walk-through of one issued guided tour.

A visitor page is addressed by the chapter and by the chain of references
clicked since the chapter entry.  Replaying that chain against the frozen
issuance reproduces the effective bindings and the card being shown, so a
copied link keeps working across later issuances and service restarts.
"""
from html import escape
from urllib.parse import urlencode

from edition.history import get_edition_line
from guide.store import get_issuance
from storage import Missing


class GuideLinkError(Missing):
    """A link that cannot be located: unknown issuance, chapter, card or reference."""


def _cards(issuance):
    return {card['id']: card for card in issuance.spec['cards']}


def _chapters(issuance):
    return {chapter['id']: chapter for chapter in issuance.spec['chapters']}


def _reference(card, reference_id):
    for reference in card['references']:
        if reference['id'] == reference_id:
            return reference
    return None


def _resolve(issuance, chapter, via):
    """Replay the clicked references, returning (card, effective bindings)."""
    cards = _cards(issuance)
    card = cards.get(chapter['entry'])
    if card is None:
        raise GuideLinkError(f'章节 {chapter["id"]} 的入口卡 {chapter["entry"]} 不存在')
    bindings = dict(chapter['bindings'])
    for reference_id in via:
        reference = _reference(card, reference_id)
        if reference is None:
            raise GuideLinkError(f'卡 {card["id"]} 没有引用 {reference_id}')
        if reference['target'] not in bindings:
            raise GuideLinkError(f'卡 {card["id"]} 的短名 {reference["target"]} 没有绑定')
        target = cards.get(bindings[reference['target']])
        if target is None:
            raise GuideLinkError(f'卡 {card["id"]} 的短名 {reference["target"]} 没有目标卡')
        bindings = {**bindings, **reference['overrides']}
        card = target
    return card, bindings


def _href(number, chapter_id, via):
    params = {'number': number, 'chapter': chapter_id}
    if via:
        params['via'] = ','.join(via)
    return '/guide?' + urlencode(params)


def _line(db, card):
    found = get_edition_line(db, card['edition'], card['line'])
    if found is None:
        # Seal-time checks cover this; failing here guards a corrupted snapshot.
        raise GuideLinkError(f'定稿 {card["edition"]} 没有第 {card["line"]} 行')
    return found


def _parse_via(raw):
    if not raw:
        return ()
    parts = tuple(raw.split(','))
    if any(not part for part in parts):
        raise GuideLinkError('引用链无法定位')
    return parts


def guide_page(db, number, chapter_id, raw_via=''):
    issuance = get_issuance(db, number)
    chapter = _chapters(issuance).get(chapter_id)
    if chapter is None:
        raise GuideLinkError(f'发行 {number} 没有章节 {chapter_id}')
    via = _parse_via(raw_via)
    card, bindings = _resolve(issuance, chapter, via)
    line, citation = _line(db, card)
    links = []
    for reference in card['references']:
        if reference['target'] not in bindings:
            continue
        if bindings[reference['target']] not in _cards(issuance):
            continue
        href = _href(number, chapter_id, (*via, reference['id']))
        links.append(
            f'<li><a id="ref-{escape(reference["id"])}" href="{escape(href)}">'
            f'{escape(reference["label"])}</a></li>'
        )

    back = ''
    if via:
        parent = _href(number, chapter_id, via[:-1]) + '#ref-' + via[-1]
        back = f'<p><a id="back" href="{escape(parent)}">返回上一页的引用处</a></p>'
    return (
        f'<h1>导览 {escape(issuance.number)} · 章节 {escape(chapter_id)}</h1>'
        f'<p data-card="{escape(card["id"])}">卡 {escape(card["id"])}</p>'
        f'<blockquote>{escape(line.text)}</blockquote>'
        f'<p class="provenance">{escape(citation.revision)} · {escape(citation.segment)} · '
        f'原录第 {citation.original_position + 1} 行 · 定稿第 {citation.edition_line} 行</p>'
        f'<ul class="references">{"".join(links)}</ul>{back}'
    )


def new_page():
    return (
        '<h1>签发导览</h1><form id="seal-guide" method="post" action="/guide/seal">'
        '<label>发行号 <input name="number" required maxlength="64"></label>'
        '<label>编排 <textarea name="spec" required></textarea></label>'
        '<button>签发</button></form>'
    )


def sealed_page(issuance):
    chapters = issuance.spec['chapters']
    links = ''.join(
        f'<li><a href="{escape(_href(issuance.number, chapter["id"], ()))}">'
        f'章节 {escape(chapter["id"])}</a></li>'
        for chapter in chapters
    )
    return (
        f'<h1>已签发导览 {escape(issuance.number)}</h1>'
        f'<p>共 {len(chapters)} 章</p><ol class="chapters">{links}</ol>'
    )
