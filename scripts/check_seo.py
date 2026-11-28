"""Verificări SEO / GEO pe site-ul din dist/ (rulează după scripts/build.py; oprește publicarea la erori)."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
import json
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seo import DIST, BASE, page_url, pages  # noqa: E402
from image_info import image_size  # noqa: E402


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.ids = set()

    def handle_starttag(self, t, a):
        a = dict(a)
        self.tags.append((t, a))
        if 'id' in a:
            self.ids.add(a['id'])


def meta(p, attr, key):
    return [a.get('content') for t, a in p.tags if t == 'meta' and a.get(attr) == key]


def check():
    parsed, titles, descriptions, redirects = {}, [], [], {}
    site = pages(DIST)
    assert site, 'dist/ nu conține pagini — a rulat scripts/build.py?'
    for name, f, indexable in site:
        s = f.read_text(encoding='utf8')
        # Adresă mutată (_src/seo.py REDIRECTS): doar trimitere spre pagina nouă, cu canonical spre ea
        refresh = re.search(r'<meta http-equiv="refresh" content="0; url=/?([\w-]+)">', s)
        if refresh:
            target = refresh.group(1) + '.html'
            assert (DIST / target).is_file() and target != name, (f, 'trimitere spre o pagină inexistentă')
            assert f'<link rel="canonical" href="{page_url(target)}">' in s, (f, 'trimiterea are canonical spre pagina nouă')
            assert not f.with_suffix('.md').exists(), (f, 'trimiterea nu are versiune Markdown')
            redirects[f.resolve()] = name
            continue
        p = Page()
        p.feed(s)
        parsed[f.resolve()] = p
        assert '{{' not in s, (f, 'variabile necompletate')
        assert '<html lang="ro">' in s, f
        assert len(re.findall(r'<h1[\s>]', s)) == 1, (f, 'trebuie exact un <h1>')
        title = re.findall(r'<title>(.*?)</title>', s, re.S)
        assert len(title) == 1 and 0 < len(title[0]) <= 60, (f, 'title lipsă sau > 60 caractere')
        titles += title
        desc = meta(p, 'name', 'description')
        assert len(desc) == 1 and desc[0] and len(desc[0]) <= 160, (f, 'descriere lipsă sau > 160 caractere')
        descriptions += desc
        canonical = [a['href'] for t, a in p.tags if t == 'link' and a.get('rel') == 'canonical']
        assert canonical == [page_url(name)], (f, canonical, page_url(name))
        if not indexable:
            assert name == 'cerere.html', (f, 'noindex permis doar pe cerere.html')
        listed = indexable and name != '404.html'  # 404.html: fără sitemap, llms.txt și Markdown
        if name == '404.html':
            assert 'document.createElement("base")' in s, (f, '404.html trebuie să își calculeze <base> spre rădăcina site-ului')
        md = f.with_suffix('.md')
        alternate = [a.get('href') for t, a in p.tags if t == 'link' and a.get('type') == 'text/markdown']
        if listed:
            assert alternate == [md.name] and md.is_file(), (f, 'lipsește versiunea Markdown')
            text = md.read_text(encoding='utf8')
            assert text.startswith('# ') and f'Pagina: {page_url(name)}' in text, (md, 'Markdown invalid')
            assert len(text) > 400, (md, 'Markdown prea scurt')
        else:
            assert not alternate and not md.exists(), (f, 'pagina nelistată nu are versiune Markdown')
        for key in ('og:title', 'og:description', 'og:url', 'og:image'):
            values = meta(p, 'property', key)
            assert len(values) == 1 and values[0], (f, key)
        assert meta(p, 'property', 'og:url') == canonical, f
        schema = re.findall(r'<script type="application/ld\+json">(.*?)</script>', s, re.S)
        assert len(schema) == 1, (f, 'trebuie un singur bloc JSON-LD')
        graph = json.loads(schema[0].replace('<\\/', '</'))['@graph']
        types = {x['@type'] for x in graph}
        assert 'Organization' in types, f
        assert ('WebSite' in types) if name == 'index.html' else ('BreadcrumbList' in types), (f, types)
        if '<details><summary>' in s:
            assert 'FAQPage' in types, (f, 'întrebările frecvente trebuie să aibă FAQPage')
        for t, a in p.tags:
            if t == 'img' and a.get('src'):
                assert 'alt' in a and a.get('width') and a.get('height'), (f, a.get('src'), 'img fără alt/width/height')
                src = urlsplit(a['src'])
                if not src.scheme:
                    image = (f.parent / unquote(src.path)).resolve()
                    assert image.is_file(), (f, a['src'])
                    w, h = image_size(image)
                    assert abs(int(a['width']) / int(a['height']) - w / h) < 0.02, (f, a['src'], 'width/height nu respectă proporția imaginii')

    for f, p in parsed.items():
        for t, a in p.tags:
            for k in ('href', 'src'):
                u = urlsplit(a.get(k, ''))
                if not a.get(k) or u.scheme or u.netloc:
                    continue
                path = unquote(u.path)
                if t == 'a':
                    assert not path.endswith('.html'), (f, a[k], 'link intern cu .html: folosește adresa fără extensie')
                # adrese ca pe GitHub Pages: / → index.html, /albume sau albume → albume.html, fișierele rămân fișiere
                base = DIST if path.startswith('/') else f.parent
                rel = path.lstrip('/')
                if not path:
                    target = f
                elif not rel or rel.endswith('/'):
                    target = base / rel / 'index.html'
                elif '.' in rel.rsplit('/', 1)[-1]:
                    target = base / rel
                else:
                    target = base / (rel + '.html')
                target = target.resolve()
                assert target.exists(), (f, a[k])
                assert target not in redirects, (f, a[k], 'link spre o adresă mutată: folosește adresa nouă')
                if u.fragment and target in parsed and not u.fragment.startswith('promo-'):
                    assert u.fragment in parsed[target].ids, (f, a[k])

    site = [x for x in site if x[1].resolve() not in redirects]
    for stub in DIST.glob('*/index.html'):  # varianta cu „/” final a fiecărei trimiteri
        s = stub.read_text(encoding='utf8')
        assert (DIST / (stub.parent.name + '.html')).resolve() in redirects, (stub, 'folder fără trimiterea pereche')
        target = re.search(r'<meta http-equiv="refresh" content="0; url=/([\w-]+)">', s)
        assert target and (DIST / (target.group(1) + '.html')).is_file(), (stub, 'trimitere spre o pagină inexistentă')
    assert len(set(titles)) == len(site) and len(set(descriptions)) == len(site), 'titluri sau descrieri duplicate'
    urls = [x.text for x in ET.parse(DIST / 'sitemap.xml').findall('.//{*}loc')]
    assert set(urls) == {page_url(name) for name, _, idx in site if idx and name != '404.html'}, 'sitemap.xml nu corespunde paginilor indexabile'
    robots = (DIST / 'robots.txt').read_text(encoding='utf8')
    assert 'Allow: /' in robots and 'Sitemap: ' + BASE + 'sitemap.xml' in robots, 'robots.txt'
    llms = (DIST / 'llms.txt').read_text(encoding='utf8')
    for name, _, idx in site:
        if idx and name not in ('index.html', '404.html') and not name.startswith(('termeni', 'politica')):
            assert f'({BASE}{name[:-5]}.md)' in llms, (name, 'lipsește din llms.txt')
    print(f'SEO checks passed: {len(site)} pages + {len(redirects)} redirects, unique metadata, canonical/Open Graph, schema, links, images, sitemap, robots, llms.txt and Markdown pages.')


if __name__ == '__main__':
    check()
