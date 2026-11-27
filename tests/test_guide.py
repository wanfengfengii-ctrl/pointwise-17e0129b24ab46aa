import json

from guide.sealing import seal_guide
from guide.spec import GuideConflict
from storage import connect
from tests.pages import Page
from tests.workbench import Browser, WorkbenchCase, scenario

from guide_sample import prepare_path

SAMPLE = json.loads(open('samples/guide.json', encoding='utf-8').read())


def sample():
    return json.loads(json.dumps(SAMPLE))


class GuideCase(WorkbenchCase):
    def setUp(self):
        super().setUp()
        self.db.close()
        prepare_path(self.database)
        self.db = connect(self.database)
        self.addCleanup(self.db.close)

    def seal(self, number, spec, browser=None):
        if browser is None:
            seal_guide(self.db, number, json.dumps(spec))
            return
        status, body = browser.post('/guide/seal', number=number, spec=json.dumps(spec))
        self.assertEqual(200, status, body)
        return body

    def get(self, browser, path):
        status, body = browser.get(path)
        self.assertEqual(200, status, body)
        return Page(body)


class SealTests(GuideCase):
    def test_sample_demo_points_at_fixed_line(self):
        self.seal('G1', sample())
        with Browser(self.database, reader=None) as browser:
            bridge = self.get(browser, '/guide?number=G1&chapter=bridge')
            self.assertEqual('BridgeEntry', bridge.card)
            self.assertIn('桥面铺的是邻里凑来的青石。', bridge.raw)
            bridge_cite = self.get(browser, bridge.anchors['ref-p'])
            self.assertEqual('X', bridge_cite.card)
            bridge_quote = self.get(browser, bridge_cite.anchors['ref-cite'])
            self.assertEqual('Bridge', bridge_quote.card)
            self.assertIn('桥下的潮声一直传到巷口。', bridge_quote.raw)
            self.assertIn('R7-v1 · r7-bridge · 原录第 3 行 · 定稿第 1 行', bridge_quote.raw)

            wharf = self.get(browser, '/guide?number=G1&chapter=wharf')
            wharf_cite = self.get(browser, wharf.anchors['ref-p'])
            self.assertEqual('X', wharf_cite.card)
            wharf_quote = self.get(browser, wharf_cite.anchors['ref-cite'])
            self.assertEqual('Wharf', wharf_quote.card)
            self.assertIn('旧码头清晨先挂一盏灯。', wharf_quote.raw)
            self.assertIn('R7-v1 · r7-east · 原录第 1 行 · 定稿第 1 行', wharf_quote.raw)
        scenario('g1', {'spec': 'samples/guide.json', 'chapters': ['bridge', 'wharf']},
                 {'bridge': ['Bridge', 'R7-v1', 'r7-bridge', 3], 'wharf': ['Wharf', 'R7-v1', 'r7-east', 1]},
                 {'bridge': [bridge_quote.card, 'r7-bridge' in bridge_quote.raw, '原录第 3 行' in bridge_quote.raw],
                  'wharf': [wharf_quote.card, 'r7-east' in wharf_quote.raw, '原录第 1 行' in wharf_quote.raw]},
                 {'shared_card': 'X', 'entry_text': '桥面铺的是邻里凑来的青石。'},
                 {'shared_card': [bridge_cite.card, wharf_cite.card], 'entry_text': '桥面铺的是邻里凑来的青石。' in bridge.raw},
                 ['guide/spec.py', 'guide/sealing.py', 'guide/store.py', 'guide/reading.py', 'edition/history.py'],
                 '按 samples/guide.json 手工对齐 EA/EB 定稿行与原录位置')

    def test_missing_binding(self):
        spec = sample()
        for chapter in spec['chapters']:
            if chapter['id'] == 'wharf':
                chapter['bindings'].pop('local')
        with self.assertRaises(GuideConflict) as caught:
            self.seal('BAD', spec)
        self.assertIn('wharf', str(caught.exception))
        self.assertIn('WharfEntry.p.cite', str(caught.exception))
        self.assertIn('local', str(caught.exception))
        with Browser(self.database, reader=None) as desk:
            self.assertEqual(404, desk.get('/guide', number='BAD', chapter='wharf')[0])

    def test_missing_target(self):
        spec = sample()
        for chapter in spec['chapters']:
            if chapter['id'] == 'wharf':
                chapter['bindings']['local'] = 'Nope'
        with self.assertRaises(GuideConflict) as caught:
            self.seal('BAD', spec)
        self.assertIn('wharf', str(caught.exception))
        self.assertIn('WharfEntry.p.cite', str(caught.exception))
        self.assertIn('Nope', str(caught.exception))
        with Browser(self.database, reader=None) as desk:
            self.assertEqual(404, desk.get('/guide', number='BAD', chapter='wharf')[0])

    def test_cycle_with_same_bindings(self):
        spec = sample()
        for chapter in spec['chapters']:
            if chapter['id'] == 'bridge':
                chapter['bindings']['local'] = 'Y'
        for card in spec['cards']:
            if card['id'] == 'Y':
                card['references'][0]['overrides'] = {}
        with self.assertRaises(GuideConflict) as caught:
            self.seal('BAD', spec)
        message = str(caught.exception)
        self.assertIn('bridge', message)
        self.assertIn('BridgeEntry.p.cite.back', message)
        self.assertIn('卡 X', message)
        with Browser(self.database, reader=None) as desk:
            self.assertEqual(404, desk.get('/guide', number='BAD', chapter='bridge')[0])

    def test_missing_entry(self):
        spec = sample()
        spec['chapters'][0]['entry'] = 'Absent'
        with self.assertRaises(GuideConflict) as caught:
            self.seal('BAD', spec)
        self.assertIn('bridge', str(caught.exception))
        self.assertIn('Absent', str(caught.exception))

    def test_rebind_can_end_and_walks(self):
        spec = sample()
        for chapter in spec['chapters']:
            if chapter['id'] == 'bridge':
                chapter['bindings']['local'] = 'Y'
        self.seal('G1b', spec)
        with Browser(self.database, reader=None) as browser:
            entry = self.get(browser, '/guide?number=G1b&chapter=bridge')
            x = self.get(browser, entry.anchors['ref-p'])
            self.assertEqual('X', x.card)
            y = self.get(browser, x.anchors['ref-cite'])
            self.assertEqual('Y', y.card)
            again = self.get(browser, y.anchors['ref-back'])
            self.assertEqual('X', again.card)
            bridge_quote = self.get(browser, again.anchors['ref-cite'])
            self.assertEqual('Bridge', bridge_quote.card)
            bridge = self.get(browser, again.anchors['back'])
            self.assertEqual('Y', bridge.card)
            first_x = self.get(browser, bridge.anchors['back'])
            self.assertEqual('X', first_x.card)
            still_y = self.get(browser, first_x.anchors['ref-cite'])
            self.assertEqual('Y', still_y.card)

    def test_reused_number_and_bad_spec(self):
        with Browser(self.database, reader=None) as desk:
            self.seal('G1', sample(), desk)
            self.assertEqual(409, desk.post('/guide/seal', number='G1', spec=json.dumps(sample()))[0])
            self.assertEqual(400, desk.post('/guide/seal', number='X2', spec='{')[0])
            self.assertEqual(400, desk.post('/guide/seal', number='X3', spec=json.dumps({'chapters': []}))[0])
            bad_line = sample()
            bad_line['cards'][2]['line'] = 99
            self.assertEqual(400, desk.post('/guide/seal', number='X4', spec=json.dumps(bad_line))[0])
            bad_unknown_edition = sample()
            bad_unknown_edition['cards'][2]['edition'] = 'ZZ'
            self.assertEqual(400, desk.post('/guide/seal', number='X6', spec=json.dumps(bad_unknown_edition))[0])
        for number in ('X2', 'X3', 'X4', 'X6'):
            with Browser(self.database, reader=None) as desk:
                self.assertEqual(404, desk.get('/guide', number=number, chapter='bridge')[0])


class WalkTests(GuideCase):
    def setUp(self):
        super().setUp()
        self.seal('G1', sample())

    def test_two_chapters_share_one_card(self):
        with Browser(self.database, reader=None) as browser:
            bridge_entry = self.get(browser, '/guide?number=G1&chapter=bridge')
            bridge_cite = self.get(browser, bridge_entry.anchors['ref-p'])
            self.assertEqual('X', bridge_cite.card)
            bridge_quote = self.get(browser, bridge_cite.anchors['ref-cite'])
            self.assertEqual('Bridge', bridge_quote.card)
            self.assertIn('R7-v1 · r7-bridge · 原录第 3 行 · 定稿第 1 行', bridge_quote.raw)

            wharf_entry = self.get(browser, '/guide?number=G1&chapter=wharf')
            wharf_cite = self.get(browser, wharf_entry.anchors['ref-p'])
            self.assertEqual('X', wharf_cite.card)
            wharf_quote = self.get(browser, wharf_cite.anchors['ref-cite'])
            self.assertEqual('Wharf', wharf_quote.card)
            self.assertIn('R7-v1 · r7-east · 原录第 1 行 · 定稿第 1 行', wharf_quote.raw)

            second_wharf_cite = self.get(browser, wharf_entry.anchors['ref-q'])
            self.assertEqual('X', second_wharf_cite.card)
            self.assertEqual(
                self.get(browser, wharf_cite.anchors['ref-cite']).raw.split('<p><a id="back"')[0],
                self.get(browser, second_wharf_cite.anchors['ref-cite']).raw.split('<p><a id="back"')[0],
            )
        scenario('g2', {'shared': 'X', 'chapters': ['bridge', 'wharf']},
                 {'bridge': ['Bridge', 'r7-bridge'], 'wharf': ['Wharf', 'r7-east']},
                 {'bridge': [bridge_quote.card, 'r7-bridge' in bridge_quote.raw],
                  'wharf': [wharf_quote.card, 'r7-east' in wharf_quote.raw]},
                 {'shared_card': 'X'},
                 {'shared_card': [bridge_cite.card, wharf_cite.card, second_wharf_cite.card]},
                 ['guide/reading.py', 'guide/spec.py', 'guide/store.py'],
                 '同一张解释卡按各章继承的绑定分别落到桥边与旧码头的原话')

    def test_two_references_return_to_their_own_click(self):
        with Browser(self.database, reader=None) as browser:
            wharf_entry = self.get(browser, '/guide?number=G1&chapter=wharf')
            first_href = wharf_entry.anchors['ref-p']
            second_href = wharf_entry.anchors['ref-q']
            first = self.get(browser, first_href)
            second = self.get(browser, second_href)
            self.assertEqual(
                self.get(browser, first.anchors['ref-cite']).raw.split('<p><a id="back"')[0],
                self.get(browser, second.anchors['ref-cite']).raw.split('<p><a id="back"')[0],
            )
            self.assertTrue(first.anchors['back'].endswith('#ref-p'))
            self.assertTrue(second.anchors['back'].endswith('#ref-q'))
            back_first = self.get(browser, first.anchors['back'])
            back_second = self.get(browser, second.anchors['back'])
            self.assertIn('id="ref-p"', back_first.raw)
            self.assertIn('id="ref-q"', back_second.raw)
            self.assertEqual(back_first.links, back_second.links)
            self.assertIn('via=p', Page(back_first.raw).anchors['ref-p'])
            self.assertIn('via=q', Page(back_second.raw).anchors['ref-q'])

    def test_copied_link_in_new_tab(self):
        with Browser(self.database, reader=None) as browser:
            wharf_entry = self.get(browser, '/guide?number=G1&chapter=wharf')
            copied = wharf_entry.anchors['ref-q']
        with Browser(self.database, reader=None) as fresh:
            quoted = self.get(fresh, copied + '#ref-q')
            self.assertEqual('X', quoted.card)
            self.assertTrue(quoted.anchors['back'].endswith('#ref-q'))

    def test_unknown_links(self):
        with Browser(self.database, reader=None) as browser:
            self.assertEqual(404, browser.get('/guide', number='Absent', chapter='bridge')[0])
            self.assertEqual(404, browser.get('/guide', number='G1', chapter='absent')[0])
            self.assertEqual(404, browser.get('/guide', number='G1', chapter='bridge', via='nope')[0])
            self.assertEqual(404, browser.get('/guide', number='G1', chapter='bridge', via='p,nope')[0])
            self.assertEqual(404, browser.get('/guide', number='G1', chapter='bridge', via='p,,cite')[0])
            self.assertEqual(404, browser.get('/guide', number='G1')[0])
            self.assertEqual(404, browser.get('/guide', chapter='wharf')[0])

    def test_other_issuance_and_restart_keep_old_links(self):
        with Browser(self.database, reader=None) as browser:
            wharf_entry = self.get(browser, '/guide?number=G1&chapter=wharf')
            copied = wharf_entry.anchors['ref-q']
            before = browser.get(copied)[1]
        exchanged = sample()
        exchanged['chapters'][0]['bindings']['local'] = 'Wharf'
        exchanged['chapters'][1]['bindings']['local'] = 'Bridge'
        self.seal('G2', exchanged)
        with Browser(self.database, reader=None) as browser:
            self.assertEqual(before, browser.get(copied)[1])
            again = self.get(browser, copied)
            self.assertEqual('X', again.card)
            self.assertIn('旧码头清晨先挂一盏灯。', self.get(browser, again.anchors['ref-cite']).raw)
            self.assertTrue(again.anchors['back'].endswith('chapter=wharf#ref-q'))
            g2_wharf = self.get(browser, '/guide?number=G2&chapter=wharf')
            g2_quote = self.get(browser, g2_wharf.anchors['ref-p'])
            self.assertEqual('X', g2_quote.card)
            g2_quote = self.get(browser, g2_quote.anchors['ref-cite'])
            self.assertEqual('Bridge', g2_quote.card)
            self.assertIn('桥下的潮声一直传到巷口。', g2_quote.raw)
