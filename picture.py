import argparse
import html
import json
import os
import pathlib
import re
import time
import urllib.parse
import urllib.request

COMMONS = os.environ.get('COMMONS', 'https://commons.wikimedia.org/w/api.php')
WAIT = float(os.environ.get('WAIT', 6))
FREE = {'public domain', 'cc0'}
WIDTH = 1280
PREVIEW = 500


def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'notes-picture-finder/1.0'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def ask(width, **query):
    url = COMMONS + '?' + urllib.parse.urlencode({
        'action': 'query', 'format': 'json', 'prop': 'imageinfo', 'iiprop': 'url|size|extmetadata', 'iiurlwidth': width, **query,
    })
    problem = ''
    for attempt in range(6):
        time.sleep(WAIT * attempt)
        try:
            answer = json.loads(fetch(url))
        except OSError as error:
            problem = str(error)
            continue
        if 'error' not in answer:
            return sorted(answer.get('query', {}).get('pages', {}).values(), key=lambda page: page.get('index', 0))
        problem = answer['error']['info']
    raise SystemExit(f'Wikimedia Commons gave no answer: {problem}')


def usable(page):
    info = page.get('imageinfo', [{}])[0]
    licence = info.get('extmetadata', {}).get('LicenseShortName', {}).get('value', '')
    return licence.lower() in FREE and info['width'] >= WIDTH


def caption(page):
    meta = page['imageinfo'][0]['extmetadata']

    def field(name):
        text = html.unescape(re.sub(r'<[^>]+>', ' ', meta.get(name, {}).get('value', '')))
        return ' '.join(re.split(r'date QS|label QS|title QS', text)[0].split())

    title = field('ObjectName') or pathlib.Path(page['title'].removeprefix('File:')).stem
    licence = field('LicenseShortName')
    parts = ', '.join(part for part in (title, field('Artist'), field('DateTimeOriginal')) if part)
    return re.sub(r'[\[\]]', '', f'{parts}. {licence}, Wikimedia Commons')


def search(terms, out):
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    for term in terms:
        for page in filter(usable, ask(PREVIEW, generator='search', gsrsearch=f'{term} filetype:bitmap', gsrnamespace=6, gsrlimit=8)):
            count += 1
            target = out / f'{count}.jpg'
            target.write_bytes(fetch(page['imageinfo'][0]['thumburl']))
            print(f'{target}\n  {page["title"]}\n  {caption(page)}')
    if not count:
        raise SystemExit('Commons has no free picture for these terms. Try the name of a painter and a painting.')


def use(title):
    page = ask(WIDTH, titles=title)[0]
    if not usable(page):
        raise SystemExit(f'{title} is too small or is not in the public domain')
    print(f'![{caption(page)}]({page["imageinfo"][0]["thumburl"]})')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Find a free picture on Wikimedia Commons for a note')
    parser.add_argument('terms', nargs='*', help='searches, each in quotes')
    parser.add_argument('--out', type=pathlib.Path, default=pathlib.Path('pictures-found'))
    parser.add_argument('--use', metavar='FILE', help='print the line to paste at the top of the note')
    options = parser.parse_args()
    if options.use:
        use(options.use)
    elif options.terms:
        search(options.terms, options.out)
    else:
        parser.error('give a search or --use')
