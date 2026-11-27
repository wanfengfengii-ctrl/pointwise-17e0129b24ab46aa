"""Runtime verification of sealing and visitor reading over real HTTP.

Run from the repository root.  Prints a JSON summary; a failed business
assertion is reported on stderr and exits non-zero.
"""
import json
import sys
from html.parser import HTMLParser
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode, urlsplit

from guide.sample import prepare_path
from web.app import open_workbench

SAMPLE = Path(__file__).resolve().parent.parent / 'samples' / 'guide.json'


class _Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.anchors = {}
        self.card = None
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == 'a' and 'href' in attrs:
            self.anchors[attrs.get('id', '')] = attrs['href']
        if 'data-card' in attrs:
            self.card = attrs['data-card']


class _Client:
    def __init__(self, port):
        self.port = port

    def _request(self, method, path, fields=None):
        connection = HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            body = None
            headers = {}
            if fields is not None:
                body = urlencode(fields, doseq=True)
                headers = {'Content-Type': 'application/x-www-form-urlencoded'}
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            try:
                return response.status, response.read().decode('utf-8')
            finally:
                response.close()
        finally:
            connection.close()

    def get(self, path):
        return self._request('GET', path)

    def post(self, path, **fields):
        return self._request('POST', path, fields)


class _Server:
    def __init__(self, database):
        self.server = open_workbench(database, reader=None)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01})

    def __enter__(self):
        self.thread.start()
        return _Client(self.server.server_port)

    def __exit__(self, *arguments):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()


def _fail(message):
    raise AssertionError(message)


def _require(condition, message):
    if not condition:
        _fail(message)


def _expect_status(client, path, expected):
    status, body = client.get(path)
    _require(status == expected, f'{path} 返回 {status}，应为 {expected}')
    return body


def _follow(client, href):
    parts = urlsplit(href)
    path = parts.path
    if parts.query:
        path += '?' + parts.query
    return _expect_status(client, path, 200)


def _sample():
    return json.loads(SAMPLE.read_text(encoding='utf-8'))


def _seal(client, number, spec):
    status, body = client.post('/guide/seal', number=number, spec=json.dumps(spec, ensure_ascii=False))
    _require(status == 200, f'签发 {number} 返回 {status}：{body}')
    return body


def _seal_rejected(client, number, spec, tokens):
    status, body = client.post('/guide/seal', number=number, spec=json.dumps(spec, ensure_ascii=False))
    _require(status == 409, f'签发 {number} 返回 {status}，应为 409')
    for token in tokens:
        _require(token in body, f'拒签 {number} 的说明缺少「{token}」：{body}')
    entry = next(iter(spec['chapters']))['id']
    rejected = client.get(f'/guide?number={number}&chapter={entry}')[0]
    _require(rejected == 404, f'被拒的 {number} 章节入口返回 {rejected}，应为 404')


def _quote(client, chapter, entry_href):
    entry = _follow(client, entry_href)
    page = _Page(entry)
    cite_href = page.anchors.get('ref-p') or page.anchors.get('ref-q')
    _require(cite_href is not None, f'章节 {chapter} 的入口没有可点的引用链接')
    explanation = _follow(client, cite_href)
    page = _Page(explanation)
    _require(page.card == 'X', f'章节 {chapter} 的引用未进入卡 X，而是 {page.card}')
    cite = page.anchors.get('ref-cite')
    _require(cite is not None, f'章节 {chapter} 的解释卡没有「当地原话」链接')
    quote = _follow(client, cite)
    page = _Page(quote)
    back = page.anchors.get('back')
    _require(back is not None, f'章节 {chapter} 的原话页没有返回链接')
    return explanation, quote, page.card, back


def _summary(checks):
    print(json.dumps({'runtime': 'guide', 'checks': checks}, ensure_ascii=False, indent=2))


def run():
    checks = {}
    with TemporaryDirectory(prefix='bay-guide-check-') as directory:
        database = Path(directory) / 'bay.sqlite'
        prepare_path(database)
        sample = _sample()
        with _Server(database) as client:
            sealed = _seal(client, 'G1', sample)
            _require('bridge' in sealed and 'wharf' in sealed, '签发页未列出两章入口')

            entries = {
                chapter['id']: f'/guide?number=G1&chapter={chapter["id"]}'
                for chapter in sample['chapters']
            }
            explanation, quote, card, back = _quote(client, 'bridge', entries['bridge'])
            _require('桥下的潮声一直传到巷口。' in quote, 'bridge 未读到桥下原话')
            _require('R7-v1 · r7-bridge · 原录第 3 行' in quote, 'bridge 的固定出处不符')
            bridge_quote, bridge_back = quote, back

            explanation, quote, card, back = _quote(client, 'wharf', entries['wharf'])
            _require('旧码头清晨先挂一盏灯。' in quote, 'wharf 未读到旧码头原话')
            _require('R7-v1 · r7-east · 原录第 1 行' in quote, 'wharf 的固定出处不符')
            wharf_quote, wharf_back = quote, back

            _require(card == 'Wharf', f'wharf 原话落到的卡为 {card}')
            _require('chapter=wharf&via=p#ref-cite' in wharf_back,
                     f'wharf 原话页返回未落在解释卡的点击处：{wharf_back}')
            parent = _Page(_follow(client, wharf_back))
            _require(parent.card == 'X', f'wharf 返回落到的卡为 {parent.card}，应为 X')
            _require(parent.anchors['back'].endswith('chapter=wharf#ref-p'),
                     f'解释卡返回未落回入口引用 p：{parent.anchors["back"]}')

            entry = _Page(_follow(client, entries['wharf']))
            first = _Page(_follow(client, entry.anchors['ref-p'])).anchors['back']
            second = _Page(_follow(client, entry.anchors['ref-q'])).anchors['back']
            _require(first.rstrip('/').endswith('#ref-p') or first.endswith('#ref-p'),
                     f'第一个引用返回落点错误：{first}')
            _require(second.endswith('#ref-q'), f'第二个引用返回落点错误：{second}')
            saved_wharf_link = entry.anchors['ref-q']

            missing = json.loads(json.dumps(sample))
            for chapter in missing['chapters']:
                if chapter['id'] == 'wharf':
                    chapter['bindings'].pop('local')
            _seal_rejected(client, 'GBAD1', missing, ['wharf', 'WharfEntry.p.cite', 'local'])

            absent = json.loads(json.dumps(sample))
            for chapter in absent['chapters']:
                if chapter['id'] == 'wharf':
                    chapter['bindings']['local'] = 'Nope'
            _seal_rejected(client, 'GBAD2', absent, ['wharf', 'WharfEntry.p.cite', 'Nope'])

            loop = json.loads(json.dumps(sample))
            for chapter in loop['chapters']:
                if chapter['id'] == 'bridge':
                    chapter['bindings']['local'] = 'Y'
            for card_spec in loop['cards']:
                if card_spec['id'] == 'Y':
                    card_spec['references'][0]['overrides'] = {}
            _seal_rejected(client, 'GBAD3', loop, ['bridge', 'BridgeEntry.p.cite.back', 'X'])

            rebound = json.loads(json.dumps(sample))
            for chapter in rebound['chapters']:
                if chapter['id'] == 'bridge':
                    chapter['bindings']['local'] = 'Y'
            _seal(client, 'G1b', rebound)

            status, _ = client.post('/guide/seal', number='G1', spec=json.dumps(sample))
            _require(status == 409, f'重复发行号返回 {status}，应为 409')
            _require(_expect_status(client, '/guide?number=absent&chapter=bridge', 404) is not None,
                     '未知发行未返回 404')
            _require(client.get('/guide?number=G1&chapter=absent')[0] == 404, '未知章节未返回 404')
            _require(client.get('/guide?number=G1&chapter=wharf&via=nope')[0] == 404,
                     '无法定位的引用未返回 404')

            checks['sealed'] = 'G1'
            checks['bridge'] = 'R7-v1 r7-bridge 原录第 3 行 桥下的潮声一直传到巷口。'
            checks['wharf'] = 'R7-v1 r7-east 原录第 1 行 旧码头清晨先挂一盏灯。'
            checks['wharf_back'] = wharf_back
            checks['rejected'] = {'missing_binding': 409, 'missing_target': 409, 'cycle': 409}

        with _Server(database) as client:
            page = _Page(_follow(client, saved_wharf_link))
            quote = _Page(_follow(client, page.anchors['ref-cite']))
            _require(quote.card == 'Wharf', f'重开后经 q 的链接原话卡为 {quote.card}')
            _require(page.anchors['back'].endswith('chapter=wharf#ref-q'),
                     f'重开后经 q 的链接返回未落在 q：{page.anchors["back"]}')
            requote_link = page.anchors['ref-cite']
            _require('旧码头清晨先挂一盏灯。' in _follow(client, requote_link),
                     '重开后旧链接未按原发行读旧码头原话')
            checks['after_restart'] = 'G1 wharf 经 q 的链接重开后仍读到 EB 且可返回 q'
            checks['restart_link'] = saved_wharf_link

            exchanged = json.loads(json.dumps(sample))
            exchanged['chapters'][0]['bindings']['local'] = 'Wharf'
            exchanged['chapters'][1]['bindings']['local'] = 'Bridge'
            _seal(client, 'G2', exchanged)
            again = _Page(_follow(client, requote_link))
            _require(again.card == 'Wharf', f'另发新版后 G1 原话页卡为 {again.card}')
            _require('旧码头清晨先挂一盏灯。' in _follow(client, requote_link),
                     '另发新版后 G1 链接改读了别章内容')
            g2_entry = _Page(_follow(client, '/guide?number=G2&chapter=wharf'))
            g2_explanation = _Page(_follow(client, g2_entry.anchors['ref-p']))
            g2_quote = _Page(_follow(client, g2_explanation.anchors['ref-cite']))
            _require(g2_quote.card == 'Bridge', f'G2 wharf 的引用落到 {g2_quote.card}')
            checks['after_new_issuance'] = 'G1 旧链接不变；G2 wharf 改绑到 Bridge'
            checks['g2_back'] = g2_quote.anchors.get('back')
    return checks


def main():
    try:
        checks = run()
    except AssertionError as error:
        print(f'导览运行核验失败：{error}', file=sys.stderr)
        return 1
    _summary(checks)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
