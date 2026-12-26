import email.utils
import hashlib
import html
import itertools
import json
import os
import pathlib
import re
import shutil
import sys
import textwrap
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent
SOURCE = os.environ['SOURCE'].rstrip('/')
SITE_URL = os.environ.get('SITE_URL', 'http://localhost:8326').rstrip('/')
PICTURES = pathlib.Path(os.environ.get('PICTURES', ROOT / 'pictures.json'))
LEAD = re.compile(r'\s*<p><img alt="([^"]*)" src="([^"]+)"(?: title="([^"]*)")?\s*/?></p>')
FOOTNOTES = re.compile(r'<div class="footnote">.*?<ol>(.*)</ol>\s*</div>', re.S)


def get(path):
    request = urllib.request.Request(urllib.parse.urljoin(SOURCE, path), headers={'User-Agent': 'notes-to-myself'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def between(pattern, page):
    match = re.search(pattern, page, re.S)
    if not match:
        raise SystemExit(f'The blog page has changed shape: nothing matches {pattern}')
    return match.group(1).strip()


def local(markup, own, out):
    markup = own.sub('', markup)
    for address in set(re.findall(r'<img[^>]*src="([^"]+)"', markup)):
        name = hashlib.sha256(address.encode()).hexdigest()[:16] + pathlib.PurePosixPath(urllib.parse.urlparse(address).path).suffix
        target = out / 'images' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(get(html.unescape(address)))
        markup = markup.replace(f'src="{address}"', f'src="/images/{name}"')
    return markup


def illustrated(post, chosen):
    lead = LEAD.match(post['body'])
    if lead:
        return {**post, 'alt': lead.group(1), 'caption': lead.group(3) or lead.group(1), 'src': lead.group(2), 'body': post['body'][lead.end():]}
    picture = chosen.get(post['path'])
    if not picture:
        return {**post, 'src': None}
    caption = html.escape(picture['caption'])
    return {**post, 'alt': caption, 'caption': caption, 'src': picture['src']}


def annotated(body):
    listed = FOOTNOTES.search(body)
    if not listed:
        return body
    notes = {}
    for name, note in re.findall(r'<li id="fn:([^"]+)">(.*?)</li>', listed.group(1), re.S):
        note = re.sub(r'(?:\s|&nbsp;|&#160;)*<a class="footnote-backref".*?</a>', '', note, flags=re.S).strip()
        notes[name] = re.sub(r'</p>\s*<p>', '<br>', note).removeprefix('<p>').removesuffix('</p>')
    marks = itertools.count(1)

    def beside_text(reference):
        name, number = reference.groups()
        toggle = f'note-{next(marks)}'
        return (
            f'<input class="note-toggle" type="checkbox" id="{toggle}" aria-label="Note {number}">'
            f'<label class="note-mark" for="{toggle}">{number}</label>'
            f'<small class="note"><span class="note-number">{number}</span> {notes[name]}</small>'
        )

    return re.sub(r'<sup id="fnref[^>]*><a class="footnote-ref" href="#fn:([^"]+)">(\d+)</a></sup>', beside_text, body.replace(listed.group(0), '').replace('<img ', '<img loading="lazy" '))


def figure(post):
    return f'<figure class="lead"><img src="{post["src"]}" alt="{post["alt"]}"><figcaption>{post["caption"]}</figcaption></figure>' if post['src'] else ''


def day(date):
    return f'<time datetime="{date:%Y-%m-%d}">{date.day} {date:%B %Y}</time>'


def preview(title, body, picture):
    text = textwrap.shorten(html.unescape(re.sub(r'<[^>]+>', ' ', body)), 180, placeholder='...')
    image = f'\n<meta property="og:image" content="{SITE_URL}{picture}">\n<meta name="twitter:card" content="summary_large_image">' if picture else ''
    return f'<meta property="og:title" content="{html.escape(title)}">\n<meta property="og:description" content="{html.escape(text or title)}">{image}'


def reply(address, title):
    return f'<p class="reply"><a href="mailto:{address}?subject={urllib.parse.quote(title)}">Write back</a></p>' if address else ''


def write(out, path, title, name, menu, main, body, picture=None):
    heading = title if title == name else f'{title} | {name}'
    links = ''.join(f'<a href="{href}">{label}</a>' for href, label in menu)
    page = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(heading)}</title>
{preview(title, body, picture)}
<link rel="stylesheet" href="/site.css">
<link rel="alternate" type="application/rss+xml" title="{html.escape(name)}" href="/rss/index.xml">
</head>
<body>
<header><a class="mark" href="/">{html.escape(name)}</a><nav>{links}</nav></header>
<main>
{main}
</main>
<footer><a href="/">All the notes</a><a href="/rss/index.xml">RSS</a></footer>
</body>
</html>
'''
    target = out / path.strip('/') / 'index.html'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page)


def beside(label, post):
    return f'<a href="{post["path"]}"><span>{label}</span>{html.escape(post["title"])}</a>' if post else '<span></span>'


def thumb(post):
    return f'<img src="{post["src"]}" alt="" loading="lazy">' if post['src'] else ''


def build(out):
    channel = ET.fromstring(get('/rss/')).find('channel')
    name = channel.findtext('title')
    own = re.compile(rf'https?://(?:{re.escape(urllib.parse.urlparse(channel.findtext("link")).hostname)}|(?:[a-z0-9-]+\.)?mataroa\.blog)(?=/)')
    chosen = json.loads(PICTURES.read_text())
    home = get('/').decode()
    menu = re.findall(r'<a href="(/[^"]+/)">\s*([^<]+?)\s*</a>', between(r'<nav>(.*?)</nav>', home)) if '<nav>' in home else []
    posts = [
        illustrated({
            'title': item.findtext('title'),
            'path': own.sub('', item.findtext('link')),
            'date': email.utils.parsedate_to_datetime(item.findtext('pubDate')),
            'body': local(item.findtext('description'), own, out),
        }, chosen)
        for item in channel.findall('item')
    ]
    listed = set(re.findall(r'href="(/blog/[^"]+/)"', home))
    if not posts or listed != {post['path'] for post in posts}:
        raise SystemExit(f'The feed has {len(posts)} posts and the blog lists {len(listed)}')

    rows = '\n'.join(f'<li><a href="{p["path"]}">{html.escape(p["title"])}</a>{day(p["date"])}{thumb(p)}</li>' for p in posts)
    byline = local(between(r'<div class="byline"[^>]*>(.*?)</div>', home), own, out)
    intro = '\n'.join(re.findall(r'<p>.*?</p>', byline, re.S)[:2])
    pages = {path: local(between(r'<div class="pages-item-body">(.*?)</div>\s*</main>', get(path).decode()), own, out) for path, _ in menu}
    address = next(iter(re.findall(r'href="mailto:([^"?]+)', ''.join(pages.values()))), None)
    write(out, '/', name, name, menu, f'<h1>{html.escape(name)}</h1>\n<div class="prose">{intro}</div>\n{reply(address, name)}\n<ul class="notes">\n{rows}\n</ul>', intro, posts[0]['src'])

    for i, post in enumerate(posts):
        newer = posts[i - 1] if i else None
        older = posts[i + 1] if i + 1 < len(posts) else None
        body = annotated(post['body'])
        spread = 'spread' if body == post['body'] else 'spread annotated'
        write(out, post['path'], post['title'], name, menu, f'<article>\n<h1>{html.escape(post["title"])}</h1>\n<p class="date">{day(post["date"])}</p>\n<div class="{spread}"><div class="prose">{body}</div>{figure(post)}</div>\n{reply(address, post["title"])}\n</article>\n<nav class="beside">{beside("Older", older)}{beside("Newer", newer)}</nav>', post['body'], post['src'])

    for path, label in menu:
        write(out, path, html.unescape(label), name, menu, f'<h1>{label}</h1>\n<div class="prose page">{pages[path]}</div>', pages[path])

    items = ''.join(
        f'<item><title>{html.escape(p["title"])}</title><link>{SITE_URL}{p["path"]}</link><guid>{SITE_URL}{p["path"]}</guid>'
        f'<pubDate>{email.utils.format_datetime(p["date"])}</pubDate><description>{html.escape(re.sub(chr(34) + "/", chr(34) + SITE_URL + "/", p["body"]))}</description></item>\n'
        for p in posts
    )
    (out / 'rss').mkdir()
    (out / 'rss' / 'index.xml').write_text(f'<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel><title>{html.escape(name)}</title><link>{SITE_URL}</link><description>{html.escape(name)}</description>\n{items}</channel></rss>\n')
    shutil.copytree(ROOT / 'static', out, dirs_exist_ok=True)
    print(f'{len(posts)} posts and {len(menu)} pages')


if __name__ == '__main__':
    final = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / 'out').resolve()
    draft = final.with_name(final.name + '.draft')
    shutil.rmtree(draft, ignore_errors=True)
    draft.mkdir(parents=True)
    try:
        build(draft)
        shutil.rmtree(final, ignore_errors=True)
        draft.rename(final)
    finally:
        shutil.rmtree(draft, ignore_errors=True)
