"""Parsing and sealing-time checks for guided-tour specifications."""
from dataclasses import dataclass

from storage import Conflict, identifier


class GuideConflict(Conflict):
    """A specification that passes field checks but cannot be read to an end."""


@dataclass(frozen=True)
class GuideReference:
    identifier: str
    label: str
    target: str
    overrides: dict


@dataclass(frozen=True)
class GuideCard:
    identifier: str
    edition: str
    line: int
    references: tuple


@dataclass(frozen=True)
class GuideChapter:
    identifier: str
    entry: str
    bindings: dict


@dataclass(frozen=True)
class GuideSpec:
    chapters: tuple
    cards: tuple


def _object(value, label):
    if not isinstance(value, dict):
        raise ValueError(f'{label}须为对象')
    return value


def _array(value, label):
    if not isinstance(value, list):
        raise ValueError(f'{label}须为数组')
    return value


def _required(item, key, label):
    if key not in item:
        raise ValueError(f'{label}缺少字段 {key}')
    return item[key]


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{label}须为非空文字')
    return value


def _bindings(value, label):
    value = _object(value, label)
    prepared = {}
    for name, card in value.items():
        identifier(name, f'{label}的短名')
        identifier(card, f'{label}的卡号')
        prepared[name] = card
    return prepared


def _reference(item, label):
    item = _object(item, f'{label}引用')
    reference = GuideReference(
        identifier(_required(item, 'id', f'{label}引用'), f'{label}的引用号'),
        _text(_required(item, 'label', f'{label}引用'), f'{label}的链接文字'),
        identifier(_required(item, 'target', f'{label}引用'), f'{label}的目标短名'),
        _bindings(_required(item, 'overrides', f'{label}引用'), f'{label}的覆盖表'),
    )
    return reference


def _card(item, index):
    label = f'第 {index} 张卡'
    item = _object(item, label)
    card_id = identifier(_required(item, 'id', label), f'{label}的卡号')
    edition = identifier(_required(item, 'edition', label), f'卡 {card_id} 的定稿号')
    line = _required(item, 'line', label)
    if type(line) is not int or line < 1:
        raise ValueError(f'卡 {card_id} 的行号须为正整数')
    entries = _array(_required(item, 'references', label), f'卡 {card_id} 的引用表')
    references = []
    seen = set()
    for number, entry in enumerate(entries, 1):
        reference = _reference(entry, f'卡 {card_id} 第 {number} 个')
        if reference.identifier in seen:
            raise ValueError(f'卡 {card_id} 的引用号重复：{reference.identifier}')
        seen.add(reference.identifier)
        references.append(reference)
    return GuideCard(card_id, edition, line, tuple(references))


def _chapter(item, index):
    label = f'第 {index} 章'
    item = _object(item, label)
    chapter_id = identifier(_required(item, 'id', label), f'{label}的章节号')
    entry = identifier(_required(item, 'entry', label), f'章节 {chapter_id} 的入口卡')
    bindings = _bindings(_required(item, 'bindings', label), f'章节 {chapter_id} 的绑定表')
    return GuideChapter(chapter_id, entry, bindings)


def parse_spec(data):
    data = _object(data, 'spec')
    raw_chapters = _array(_required(data, 'chapters', 'spec'), 'spec 的 chapters')
    raw_cards = _array(_required(data, 'cards', 'spec'), 'spec 的 cards')
    if not raw_chapters:
        raise ValueError('spec 至少需要一章')
    chapters = []
    seen_chapters = set()
    for index, item in enumerate(raw_chapters, 1):
        chapter = _chapter(item, index)
        if chapter.identifier in seen_chapters:
            raise ValueError(f'章节号重复：{chapter.identifier}')
        seen_chapters.add(chapter.identifier)
        chapters.append(chapter)
    cards = []
    seen_cards = set()
    for index, item in enumerate(raw_cards, 1):
        card = _card(item, index)
        if card.identifier in seen_cards:
            raise ValueError(f'卡号重复：{card.identifier}')
        seen_cards.add(card.identifier)
        cards.append(card)
    return GuideSpec(tuple(chapters), tuple(cards))


def spec_payload(spec):
    return {
        'chapters': [
            {'id': chapter.identifier, 'entry': chapter.entry, 'bindings': dict(chapter.bindings)}
            for chapter in spec.chapters
        ],
        'cards': [
            {
                'id': card.identifier,
                'edition': card.edition,
                'line': card.line,
                'references': [
                    {
                        'id': reference.identifier,
                        'label': reference.label,
                        'target': reference.target,
                        'overrides': dict(reference.overrides),
                    }
                    for reference in card.references
                ],
            }
            for card in spec.cards
        ],
    }


def _walk(chapter, cards, card, bindings, chain, stack, done):
    signature = (card.identifier, tuple(sorted(bindings.items())))
    if signature in stack:
        raise GuideConflict(
            f'章节 {chapter.identifier} 的引用链 {chain} 成环：'
            f'卡 {card.identifier} 以相同有效绑定在当前调用链上再次进入'
        )
    if signature in done:
        # Already proven to end; later references see the same state.
        return
    stack.append(signature)
    for reference in card.references:
        path = f'{chain}.{reference.identifier}'
        if reference.target not in bindings:
            raise GuideConflict(
                f'章节 {chapter.identifier} 的引用链 {path} 缺绑定：'
                f'卡 {card.identifier} 的短名 {reference.target} 没有绑定'
            )
        target = cards.get(bindings[reference.target])
        if target is None:
            raise GuideConflict(
                f'章节 {chapter.identifier} 的引用链 {path} 无目标：'
                f'卡 {card.identifier} 的短名 {reference.target} 绑定的卡 '
                f'{bindings[reference.target]} 不存在'
            )
        _walk(chapter, cards, target, {**bindings, **reference.overrides},
              path, stack, done)
    stack.pop()
    done.add(signature)


def validate_reachable(spec):
    """Check every reference reachable from every chapter entry.

    Raises GuideConflict naming the chapter and reference chain when a binding
    is missing, a bound card does not exist, or a card is re-entered on the same
    call chain with the same effective bindings.
    """
    cards = {card.identifier: card for card in spec.cards}
    for chapter in spec.chapters:
        entry = cards.get(chapter.entry)
        if entry is None:
            raise GuideConflict(f'章节 {chapter.identifier} 的入口卡 {chapter.entry} 不存在')
        _walk(chapter, cards, entry, dict(chapter.bindings), chapter.entry, [], set())
