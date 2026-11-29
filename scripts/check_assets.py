"""Fail CI for missing or unused deployed assets, including images chosen in the configurators."""
from pathlib import Path
import json
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seo import DIST  # noqa: E402

root = DIST
html = list(root.glob('*.html'))
css = root / 'assets/css/style.css'
data_js = root / 'assets/js/data.js'
app_js = root / 'assets/js/app.js'
text = '\n'.join(p.read_text(encoding='utf8') for p in html + [data_js, app_js])

referenced = set(re.findall(r'assets/[A-Za-z0-9_./-]+\.[a-z0-9]+', text))
# url(...) din CSS, relative la assets/css/
for ref in re.findall(r'url\("?([^")]+)"?\)', css.read_text(encoding='utf8')):
    if not re.match(r'^(https?:|data:)', ref):
        referenced.add((css.parent / ref).resolve().relative_to(root.resolve()).as_posix())
# fotografiile cocardei se aleg dinamic în configuratoare: assets/img/cocarda-${culoare}.webp
data = data_js.read_text(encoding='utf8')
if 'cocarda-${id}' in app_js.read_text(encoding='utf8'):
    rosettes = data[data.index('scarves:'):data.index('insignaImg')]
    for rid in re.findall(r'\{ id: "([\w-]+)", name:', rosettes):
        referenced.add(f'assets/img/cocarda-{rid}.webp')
# miniaturile <nume>-240.webp pe care app.js le calculează (small()): imaginile albumelor (copertă, opțiuni,
# interior), robele și tocile din butoanele de culoare, cocardele și insigna
site = json.loads(subprocess.check_output(['node', '-e', 'global.window={};require(process.argv[1]);'
                                           'process.stdout.write(JSON.stringify(window.ABS))', str(data_js)]))
thumbs = [a['img'] for a in site['albums']]
thumbs += [x['img'] for a in site['albums'] for k in ('options', 'options2', 'interior') for x in a.get(k) or [] if x.get('img')]
thumbs += [r[k] for r in site['outfit']['robes'] for k in ('img', 'hat', 'hatPers') if r.get(k)]
thumbs += [f'assets/img/cocarda-{s["id"]}.webp' for s in site['outfit']['scarves'] + site['outfit'].get('extraRosettes', [])]
thumbs.append(site['outfit']['insignaImg'])
for img in thumbs:
    variant = img[:-5] + '-240.webp'
    assert (root / variant).is_file(), f'Lipsește miniatura {variant} (python3 scripts/responsive_images.py --no-measure)'
    referenced.add(variant)
# straturile de recolorare (Velvet): app.js le cere în varianta -400…-800 potrivită copertei de pe ecran
for img in [x for a in site['albums'] for x in (a.get('recolor') or {}).values()]:
    for w in (400, 480, 560, 800):
        variant = img[:-5] + f'-{w}.webp'
        assert (root / variant).is_file(), f'Lipsește varianta {variant} (python3 scripts/responsive_images.py --no-measure)'
        referenced.add(variant)
# variantele responsive (-240/-400/-480/-560/-800/-1200) ale unei imagini folosite contează ca folosite
for img in list(referenced):
    for w in (240, 400, 480, 560, 800, 1200):
        variant = re.sub(r'\.webp$', f'-{w}.webp', img)
        if variant != img and (root / variant).is_file() and img.endswith('.webp'):
            referenced.add(variant)
# fișierele de cod sunt incluse de toate paginile
referenced |= {'assets/css/style.css', 'assets/js/data.js', 'assets/js/app.js', 'assets/js/site.min.js'}

actual = {p.relative_to(root).as_posix() for p in (root / 'assets').rglob('*') if p.is_file()}
assert not referenced - actual, f'Missing assets: {sorted(referenced - actual)}'
assert not actual - referenced, f'Unused assets: {sorted(actual - referenced)}'
print(f'Asset checks passed: {len(actual)} referenced files, no missing or unused resources.')
