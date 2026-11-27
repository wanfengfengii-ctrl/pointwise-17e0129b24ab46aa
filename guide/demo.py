"""Demo: sign one issuance, then walk both chapters and the return positions."""
import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from guide.reading import guide_page
from guide.sample import prepare_path
from guide.sealing import seal_guide
from guide.store import get_issuance
from storage import connect

SPEC = Path(__file__).resolve().parent.parent / 'samples' / 'guide.json'


def _quotes(db, number, chapter):
    """Follow entry → card X via the first reference → the quote card."""
    issuance = get_issuance(db, number)
    spec = issuance.spec
    cards = {card['id']: card for card in spec['cards']}
    chapter_spec = next(item for item in spec['chapters'] if item['id'] == chapter)
    bindings = dict(chapter_spec['bindings'])
    explanation = cards[bindings['card']]
    reference = explanation['references'][0]
    quote = cards[bindings[reference['target']]]
    return {
        'entry_card': chapter_spec['entry'],
        'explanation_card': explanation['id'],
        'quote_card': quote['id'],
        'quote_edition': quote['edition'],
        'quote_line': quote['line'],
        'quote_text': guide_page(db, number, chapter, 'p,cite').split('<blockquote>')[1].split('</blockquote>')[0],
        'quote_provenance': guide_page(db, number, chapter, 'p,cite').split('class="provenance">')[1].split('</p>')[0],
        'back_to_explanation': guide_page(db, number, chapter, 'p,cite').split('id="back" href="')[1].split('"')[0],
        'back_to_entry': guide_page(db, number, chapter, 'p').split('id="back" href="')[1].split('"')[0],
    }


def demo():
    """Return the guided-tour demonstration payload for one signed issuance."""
    with TemporaryDirectory(prefix='bay-guide-demo-') as directory:
        path = Path(directory) / 'bay.sqlite'
        prepare_path(path)
        spec = json.loads(SPEC.read_text(encoding='utf-8'))
        with closing(connect(path)) as db:
            seal_guide(db, 'G1', json.dumps(spec, ensure_ascii=False))
            return {
                'sealed': 'G1',
                'chapters': [chapter['id'] for chapter in get_issuance(db, 'G1').spec['chapters']],
                'readings': {chapter['id']: _quotes(db, 'G1', chapter['id']) for chapter in spec['chapters']},
            }


def main():
    print(json.dumps(demo(), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
