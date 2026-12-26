import functools
import html
import http.server
import os
import pathlib
import re
import subprocess
import sys
import threading
import urllib.parse
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURE = ROOT / 'tests' / 'fixture'
MADE = ROOT / 'tests' / 'out'


def words(markup):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', markup)).split())


def footnotes(post):
    listed = re.search(r'<div class="footnote">.*</div>', post, re.S)
    if not listed:
        return post, []
    text = re.sub(r'<sup id="fnref[^>]*>.*?</sup>', '', post.replace(listed.group(0), ''))
    return text, [words(note).removesuffix('\u21a9').strip() for note in re.findall(r'<li id="fn:[^>]*>(.*?)</li>', listed.group(0), re.S)]


def sidenotes(page):
    pattern = r'<input class="note-toggle" type="checkbox" id="([^"]+)" aria-label="[^"]+"><label class="note-mark" for="([^"]+)">(\d+)</label><small class="note">(.*?)</small>'
    found = re.findall(pattern, page, re.S)
    joined = len({toggle for toggle, *_ in found}) == len(found) and all(toggle == mark for toggle, mark, *_ in found)
    return re.sub(pattern, '', page, flags=re.S), [(int(number), words(note)) for _, _, number, note in found], joined


def problems(out, source_feed, pictured):
    found = []
    pages = {p.relative_to(out).as_posix(): p.read_text() for p in out.rglob('*.html')}
    channel = ET.fromstring(source_feed).find('channel')
    items = channel.findall('item')
    old_name = urllib.parse.urlparse(channel.findtext('link')).hostname.split('.')[-2]
    home = pages.get('index.html', '')
    listed = re.findall(r'href="(/blog/[^"]+/)"', home)
    wanted = [re.sub(r'^https?://[^/]+', '', i.findtext('link')) for i in items]
    if listed != wanted:
        found.append(f'home lists {len(listed)} posts, the source has {len(wanted)}, or the order differs')
    if '<figure' in home:
        found.append('home shows the newest picture twice')
    intro = re.search(r'<div class="prose">(.*?)</div>', home, re.S)
    if not intro or not 1 <= intro.group(1).count('<p>') <= 2:
        found.append('home does not open with a short introduction')
    address = re.search(r'mailto:[^"?]+', ''.join(pages.values()))
    for name, text in pages.items():
        preview = dict(re.findall(r'<meta property="og:(\w+)" content="([^"]*)">', text))
        if not preview.get('title') or not preview.get('description'):
            found.append(f'{name} has no title or description for a shared link')
        if name == 'index.html' or name.startswith('blog/'):
            picture = urllib.parse.urlparse(preview.get('image', ''))
            if pictured and not (picture.scheme == 'https' and (out / picture.path.strip('/')).is_file()):
                found.append(f'{name} has no picture for a shared link')
            if address and address.group(0) not in text:
                found.append(f'{name} gives no way to write back')
    for item, path in zip(items, wanted):
        page = pages.get(path.strip('/') + '/index.html', '')
        text, notes = footnotes(item.findtext('description'))
        shown, beside, joined = sidenotes(page)
        if words(text) not in words(shown):
            found.append(f'{path} does not carry the whole post')
        if beside != [(number, f'{number} {note}') for number, note in enumerate(notes, 1)]:
            found.append(f'{path} has {len(notes)} footnotes but shows {beside} beside the text')
        if not joined:
            found.append(f'{path} has a note number that opens the wrong note')
        if re.search(r'<img(?![^>]*alt="[^"]+)', re.sub(r'<nav.*?</nav>', '', page, flags=re.S)):
            found.append(f'{path} has a picture without a description')
        credited = re.match(r'\s*<p><img alt="([^"]*)" src="[^"]*" title="([^"]*)"', item.findtext('description'))
        if credited and not re.search(rf'<figure class="lead"><img [^>]*alt="{re.escape(credited.group(1))}"><figcaption>{re.escape(credited.group(2))}</figcaption>', page):
            found.append(f'{path} does not keep the description and the credit of its picture apart')
        lead = re.search(r'<figure class="lead"><img src="([^"]+)" alt="[^"]*"><figcaption>[^<]+</figcaption></figure>', page)
        if not lead:
            if pictured:
                found.append(f'{path} has no credited picture')
        elif lead.group(1) not in home:
            found.append(f'{path} does not show its picture on the home page')
        elif page.count(f'src="{lead.group(1)}"') != 1:
            found.append(f'{path} prints its picture twice')
        if html.escape(item.findtext('title')) not in page:
            found.append(f'{path} does not show its title')
    feed = (out / 'rss' / 'index.xml')
    mirrored = ET.fromstring(feed.read_text()).findall('./channel/item') if feed.exists() else []
    if [i.findtext('title') for i in mirrored] != [i.findtext('title') for i in items]:
        found.append('the feed does not carry every post')
    everything = {**pages, 'rss/index.xml': feed.read_text() if feed.exists() else ''}
    for name, text in everything.items():
        if old_name in text.lower():
            found.append(f'{name} mentions the name of the old address')
    for name, text in pages.items():
        if re.search(r'<(?:img|script|link|iframe)[^>]*(?:src|href)="https?://', text):
            found.append(f'{name} loads a remote asset')
        for link in re.findall(r'(?:href|src)="(/[^"#]*)', text):
            target = out / link.strip('/')
            if not (target.is_file() or (target / 'index.html').exists() or (target / 'index.xml').exists()):
                found.append(f'{name} points at {link}, which does not exist')
        if len(re.findall('<h1', text)) != 1:
            found.append(f'{name} needs exactly one h1')
    return found


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def translate_path(self, path):
        return super().translate_path('/rss/index.xml' if path == '/rss/' else path)


def run(script, *args, **env):
    return subprocess.run([sys.executable, ROOT / script, *args], env={**os.environ, **env}, capture_output=True, text=True)


def build(source, out):
    return run('build.py', out, SOURCE=source, SITE_URL='https://notes.example', PICTURES=str(FIXTURE / 'pictures.json'))


class Commons(http.server.BaseHTTPRequestHandler):
    busy = 1

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = (FIXTURE / 'images/cup.png').read_bytes()
        if self.path.startswith('/api'):
            body = (FIXTURE / 'commons.json').read_bytes().replace(b'HOST', self.headers['Host'].encode())
            if Commons.busy:
                Commons.busy -= 1
                body = b'{"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}}'
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)


def finder():
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Commons)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    api = f'http://127.0.0.1:{server.server_port}/api'
    seen = run('picture.py', 'a cup', '--out', str(MADE.with_name('out-pictures')), COMMONS=api, WAIT='0')
    chosen = run('picture.py', '--use', 'File:Free.jpg', COMMONS=api, WAIT='0')
    server.shutdown()
    server.server_close()
    found = []
    if 'File:Free.jpg' not in seen.stdout:
        found.append(f'the finder does not list the free picture after a busy answer: {seen.stdout}{seen.stderr[-300:]}')
    for name in ('Licensed', 'Tiny'):
        if name in seen.stdout:
            found.append(f'the finder offers {name}, which must not be used')
    if not re.fullmatch(r'!\[A Cup, Ann Painter, 1880\. Public domain, Wikimedia Commons\]\(http://[^)]+/1280px-Free\.jpg\)\n', chosen.stdout):
        found.append(f'the finder prints the wrong line: {chosen.stdout}{chosen.stderr[-300:]}')
    if run('picture.py', '--use', 'File:Licensed.jpg', COMMONS='http://127.0.0.1:9/api', WAIT='0').returncode == 0:
        found.append('the finder passes when Commons cannot be reached')
    return found


def rehearsal():
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=FIXTURE))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    source = f'http://127.0.0.1:{server.server_port}'
    made = build(source, MADE)
    if made.returncode:
        return [f'the build failed on the fixture: {made.stderr[-400:]}']
    found = problems(MADE, (FIXTURE / 'rss/index.xml').read_text(), True)
    before = (MADE / 'index.html').read_text()
    server.shutdown()
    server.server_close()
    if build(source, MADE).returncode == 0:
        found.append('the build passes when the source is down')
    if not (MADE / 'index.html').exists() or (MADE / 'index.html').read_text() != before:
        found.append('a failed build damaged the last good site')
    return found


if __name__ == '__main__':
    found = rehearsal() + finder()
    if len(sys.argv) == 3:
        found += problems(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).read_text(), False)
    for p in found:
        print('FAILED', p)
    print(f'{len(found)} failures')
    sys.exit(1 if found else 0)
