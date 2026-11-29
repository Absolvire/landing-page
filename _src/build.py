#!/usr/bin/env python3
"""Generează site-ul static Absolvire.ro.

- Antetul, subsolul și <head> sunt comune (partials/); fiecare pagină are corpul ei în pages/.
- Paginile de album se generează din pages/_album.html pentru fiecare album din assets/js/data.js.
- Conținutul de catalog (albume, prețuri, servicii, promoții, recomandări) este scris direct în
  HTML, ca să fie citit de motoarele de căutare și de motoarele AI fără JavaScript. app.js îl
  re-randează identic și adaugă interactivitatea.
- SEO / GEO: titluri, descrieri, canonical, Open Graph, date structurate (JSON-LD), întrebări
  frecvente, sitemap.xml, robots.txt și llms.txt — configurate în _src/seo.py.
- Fiecare pagină are și o versiune Markdown (<pagina>.md, din _src/md.py), legată din <head>
  (rel=alternate) și din llms.txt. Se scrie lângă pagina HTML, în rădăcină: site-ul se publică direct
  din ramura main (GitHub Pages, „Deploy from a branch”), deci fișierele generate se păstrează în depozit.

Rulare (din folderul landing-page):  python3 _src/build.py
"""
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
from html import escape

SRC = pathlib.Path(__file__).resolve().parent
ROOT = SRC.parent
sys.path.insert(0, str(SRC))
import seo  # noqa: E402
import minify  # noqa: E402
from md import page_markdown  # noqa: E402

data = json.loads(subprocess.check_output([
    "node", "-e",
    "global.window={};require(process.argv[1]);process.stdout.write(JSON.stringify(window.ABS))",
    str(ROOT / "assets/js/data.js"),
]))
C = data["config"]
TODAY = dt.date.today().isoformat()
NOW = dt.datetime.now(dt.timezone.utc)

partials = {p.stem: p.read_text(encoding="utf8") for p in (SRC / "partials").glob("*.html")}
META_RE = re.compile(r"\A<!--(.*?)-->\s*", re.S)


def e(s):
    return escape(str(s if s is not None else ""), quote=True)


# Dimensiunile reale ale imaginilor (width/height pe fiecare <img>, ca pagina să nu „sară” la încărcare)
try:
    sys.path.insert(0, str(ROOT / "scripts"))
    from image_info import image_size  # noqa: E402
except ImportError:  # pragma: no cover - fără scripts/, dimensiunile rămân cele din șabloane
    image_size = None
_DIMS = {}


# Imagini responsive: variantele <nume>-240/-480/-800.webp și lățimile afișate (sizes) vin din
# scripts/responsive_images.py; fără ele, <img> rămâne doar cu src. Un `sizes` scris în șablon pe un <img>
# are prioritate față de _src/image_sizes.json (care ține lățimea cea mai mare a imaginii pe tot site-ul),
# pentru imaginile afișate mult mai mic într-un loc anume (ex. toca și diploma de pe manechinul ținutei).
VARIANT_WIDTHS = (240, 400, 480, 560, 800, 1200)
_SIZES_FILE = SRC / "image_sizes.json"
IMAGE_SIZES = json.loads(_SIZES_FILE.read_text(encoding="utf8")) if _SIZES_FILE.is_file() else {}


def srcset(src, natural_w):
    """(srcset, sizes) pentru o imagine din assets/img care are variante mai mici, altfel None."""
    path = ROOT / src
    variants = [(w, f"{src[:-5]}-{w}.webp") for w in VARIANT_WIDTHS
                if src.endswith(".webp") and w < natural_w and path.with_name(f"{path.stem}-{w}.webp").is_file()]
    if not variants:
        return None
    candidates = ", ".join(f"{u} {w}w" for w, u in variants) + f", {src} {natural_w}w"
    return candidates, IMAGE_SIZES.get(src, "100vw")


def img_dims(html):
    if not image_size:
        return html

    def repl(m):
        tag = m.group(0)
        src = re.search(r'\ssrc="([^"]+)"', tag)
        if not src or re.match(r"^(https?:|data:|//)", src.group(1)):
            return tag
        path = ROOT / src.group(1)
        if not path.is_file() or path.suffix == ".svg":  # SVG: dimensiunile din HTML rămân cele scrise
            return tag
        if path not in _DIMS:
            _DIMS[path] = image_size(path)
        w, h = _DIMS[path]
        own_sizes = re.search(r'\ssizes="([^"]+)"', tag)
        tag = re.sub(r'\s(?:width|height|srcset|sizes)="[^"]*"', "", tag)
        extra = ""
        rs = srcset(src.group(1), w)
        if rs:
            extra = f' srcset="{rs[0]}" sizes="{own_sizes.group(1) if own_sizes else rs[1]}"'
        return re.sub(r"\s*/?>$", f'{extra} width="{w}" height="{h}">', tag)
    return re.sub(r"<img\b[^>]*>", repl, html)


def fmt(n):
    return f"{int(n):,}".replace(",", ".")


def lei(n):
    return f"{fmt(n)} lei"


def absu(path):
    """Adresa publică a unei pagini, fără „.html” (GitHub Pages servește /albume din albume.html):
    index.html → /, albume.html → /albume."""
    return f"{seo.SITE_URL}/{'' if path == 'index.html' else path.removesuffix('.html')}"


def md_name(path):
    """Numele versiunii Markdown a unei pagini (albume.html → albume.md)."""
    return path.removesuffix(".html") + ".md"


def mdu(path):
    """Adresa versiunii Markdown a unei pagini (index.html → index.md)."""
    return f"{seo.SITE_URL}/{md_name(path)}"


# ------------------------------------------------------------------ prerandare
def album_cards():
    return "".join(f"""
      <article class="album-card">
        <a class="album-card-img" href="album-{e(a['id'])}" tabindex="-1" aria-hidden="true"><img src="{e(a['img'])}" alt="Album de absolvire {e(a['name'])}" loading="lazy"></a>
        <div class="album-card-body">
          <h3><a href="album-{e(a['id'])}">{e(a['name'])}</a></h3>
          <p class="price"><b>{fmt(a['price'])}</b> lei / elev</p>
          <p class="album-card-text">{e(a['short'])}</p>
          <p class="spec-line">{e(a['size'])} · {e(a['photos'])}</p>
          <a class="btn btn-primary btn-sm" href="album-{e(a['id'])}">Vezi detalii <span aria-hidden="true">→</span></a>
        </div>
      </article>""" for a in data["albums"])


def compare_table():
    albums = data["albums"]
    rows = [
        ("Preț de referință*", lambda a: f"<b>{fmt(a['price'])} lei</b> / elev"),
        ("Dimensiune", lambda a: e(a["size"])), ("Copertă", lambda a: e(a["cover"])),
        ("Pagini", lambda a: e(a["binding"])), ("Fotografii", lambda a: e(a["photos"])),
        ("Distribuția elevilor", lambda a: e(a["layout"])),
        ("", lambda a: f'<a class="btn btn-outline btn-sm" href="album-{e(a["id"])}">Configurează</a>'),
    ]
    head = "<tr><th scope=\"col\"><span class=\"sr\">Caracteristică</span></th>" + "".join(
        f'<th scope="col"><img src="{e((a["options"][0].get("img") if a["options"] else None) or a["img"])}" alt="" loading="lazy">{e(a["name"])}</th>'
        for a in albums) + "</tr>"
    body = "".join(f'<tr><th scope="row">{k}</th>' + "".join(f"<td>{f(a)}</td>" for a in albums) + "</tr>" for k, f in rows)
    body += f'<tr class="foot"><td colspan="{len(albums) + 1}">* Pentru minimum {C["albumMinQty"]} albume contra cost. Sub prag, oferta se personalizează pentru cantitatea cerută.</td></tr>'
    return f"<thead>{head}</thead><tbody>{body}</tbody>"


def price_label(it):
    mode = it.get("mode", "fixed")
    if mode == "from":
        return f"de la {lei(it['price'])} / {it['unit']}"
    if mode == "estimate":
        return f"estimativ {lei(it['price'])} / {it['unit']}"
    if mode == "quote":
        return "Preț la cerere"
    return f"{lei(it['price'])} / {it['unit']}"


def price_list(key, ids=None, cards=False):
    out = []
    for it in data[key]:
        if ids and it["id"] not in ids:
            continue
        mode = it.get("mode", "fixed")
        qty = ""
        if mode in ("fixed", "estimate"):
            qty = f'<input type="number" min="1" value="{25 if mode == "estimate" else 1}" aria-label="Cantitate ({e(it.get("unit"))})" data-pl-qty>'
        desc = f'<span class="pl-desc">{e(it["desc"])}</span>' if it.get("desc") else ""
        out.append(f"""<li class="{'svc' if cards else 'pl'}" data-item="{e(key)}:{e(it['id'])}">
        <div class="pl-main"><span class="pl-name">{e(it['name'])}</span>{desc}<span class="pl-price mode-{mode}">{e(price_label(it))}</span></div>
        <div class="pl-act">{qty}<button type="button" class="btn btn-sm {'btn-outline' if cards else 'btn-ghost'}" data-pl-add>Adaugă</button></div>
      </li>""")
    return "".join(out)


def recos(set_id):
    out = []
    first_hex = data["outfit"]["scarves"][0]["hex"]
    for rid in data["recoSets"].get(set_id, []):
        r = data["recos"].get(rid)
        if not r:
            continue
        tint = r.get("tint")
        out.append(f"""
      <article class="reco">
        <div class="reco-img{' tint' if tint else ''}" {f'style="--stole:{first_hex}"' if tint else ''}><img src="{e(r['img'])}" alt="{e(r['title'])}" loading="lazy"></div>
        <h3>{e(r['title'])}</h3>
        <p>{e(r['text'])}</p>
        <a class="btn btn-outline btn-sm" href="{e(r['href'])}">{e(r['cta'])} <span aria-hidden="true">→</span></a>
      </article>""")
    return "".join(out)


MONTHS = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august",
          "septembrie", "octombrie", "noiembrie", "decembrie"]


def ro_date(iso):
    d = dt.datetime.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def live_campaigns():
    def live(c):
        if not c.get("active"):
            return False
        if c.get("start") and dt.datetime.fromisoformat(c["start"]) > NOW:
            return False
        if c.get("end") and dt.datetime.fromisoformat(c["end"]) < NOW:
            return False
        return True
    return sorted([c for c in data["campaigns"] if live(c)], key=lambda c: c.get("priority", 99))


def ended_campaigns():
    """Campanii încheiate păstrate pe pagina de promoții (showEnded), cu mențiunea „s-a încheiat”."""
    return sorted([c for c in data["campaigns"] if c.get("active") and c.get("showEnded") and c.get("end")
                   and dt.datetime.fromisoformat(c["end"]) < NOW], key=lambda c: c.get("priority", 99))


ENDED_BADGE = '<div class="promo-expired"><span>Oferta a expirat</span></div>'


def period(c):
    if c.get("schoolYear"):
        return f"Anul școlar {c['schoolYear']}"
    if c.get("start") and c.get("end"):
        return f"{ro_date(c['start'])} – {ro_date(c['end'])}"
    if c.get("end"):
        return f"până la {ro_date(c['end'])}"
    return "Perioadă de confirmat"


def promo_list():
    ended = ended_campaigns()
    items = live_campaigns() + ended
    if not items:
        return '<p class="empty">Momentan nu sunt promoții active în această categorie.</p>'
    out = []
    for c in items:
        cats = " · ".join(x.capitalize() for x in c["categories"])
        if c in ended:  # ofertă expirată: butoanele rămân vizibile, dar fără link
            btns = "".join(f'<span class="btn {"btn-outline" if i else "btn-primary"} btn-sm" aria-disabled="true">{e(b["label"])} →</span>' for i, b in enumerate(c["buttons"]))
        else:
            btns = "".join(f'<a class="btn {"btn-outline" if i else "btn-primary"} btn-sm" href="{e(b["href"])}">{e(b["label"])} →</a>' for i, b in enumerate(c["buttons"]))
        out.append(f"""
        <article class="promo{' is-ended' if c in ended else ''}" id="promo-{e(c['id'])}">
          {ENDED_BADGE if c in ended else ''}
          <div class="promo-img"><img src="{e(c['img'])}" alt="" loading="lazy"></div>
          <div class="promo-body">
            <p class="eyebrow">{e(cats)} · {e(period(c))}</p>
            <h2>{e(c['title'])}</h2>
            <p class="slogan">{e(c['slogan'])}</p>
            <div class="promo-cols">
              <div><h3>Beneficii</h3><ul>{''.join(f'<li>{e(b)}</li>' for b in c['benefits'])}</ul></div>
              <div><h3>Condiții</h3><ul>{''.join(f'<li>{e(b)}</li>' for b in c['conditions'])}</ul></div>
            </div>
            <div class="promo-btns">{btns}</div>
          </div>
        </article>""")
    return "".join(out)


def model_tabs(current):
    on = ' aria-current="page" class="is-on"'
    return "".join(f'<a href="album-{e(a["id"])}"{on if a["id"] == current else ""}>{e(a["name"])}</a>' for a in data["albums"])


def interior(a):
    return "".join(f'<li><button type="button" data-view="{i}"><img src="{e(it["img"])}" alt="{e(a["name"])} — {e(it["title"])}" loading="lazy"></button><span>{e(it["title"])}</span></li>' for i, it in enumerate(a["interior"]))


def thumb(src):
    """Miniatura de 240 px a unei imagini (ca small() din app.js)."""
    return re.sub(r"\.webp$", "-240.webp", src)


def swatch(o, group, selected):
    """Butonul unei opțiuni (culoare sau model de copertă), ca swatchHtml() din app.js."""
    has_img = not o.get("hex") and o.get("img")
    code = o["code"] if o.get("code") and o["code"] != "—" else ""
    bg = f' style="--sw:{e(o["hex"])}"' if o.get("hex") else ""
    chip = f'<img src="{e(thumb(o["img"]))}" alt="" fetchpriority="low">' if has_img else ""
    return (f'<button type="button" class="sw{" has-img" if has_img else ""}{" is-on" if selected else ""}"{bg} data-sw="{group}"'
            f' data-id="{e(o["id"])}" aria-pressed="{"true" if selected else "false"}" title="{e(o["name"])}{f" · cod {e(code)}" if code else ""}">'
            f'<span class="sw-chip">{chip}</span><span class="sw-name">{e(o["name"])}{f"<small>cod {e(code)}</small>" if code else ""}</span></button>')


def stage_sizes(src):
    """`sizes` pentru coperta din studioul albumului (imaginea principală a paginii), după CSS: imaginea ocupă
    86% din previzualizare, care pe telefon are min(lățimea ecranului − 40 px, 40% din înălțimea lui), iar pe
    desktop ≈ 600 px. Copertele înalte (object-fit: contain) umplu doar raportul lățime/înălțime din pătrat,
    deci și sizes se scalează cu el: browserul alege varianta -400/-560 pe telefon, nu imaginea de 800–900 px."""
    w, h = image_size(ROOT / src)
    r = min(1.0, w / h)
    k = f" * {r:.3f}" if r < 1 else ""
    return (f"(max-width: 1020px) and (min-height: 561px) calc(min(86vw - 34px, 34.4vh){k}), "
            f"(max-width: 1020px) calc(min(86vw - 34px, 533px){k}), {round(518 * r)}px")


def studio(html, a):
    """Studioul albumului în starea inițială (prima opțiune aleasă, coperta afișată), la fel cum îl desenează
    initStudio() din app.js: galeria de miniaturi, legenda, eticheta pozei, opțiunile de copertă și estimarea. Fiind deja
    în HTML, pagina nu se mai rearanjează când rulează scriptul (fără „layout shift” sub galerie). Miniaturile au
    fetchpriority="low": fiind vizibile din HTML, altfel ar primi prioritate mare și ar concura cu imaginea principală."""
    o1 = (a.get("options") or [None])[0]
    o2 = (a.get("options2") or [None])[0]
    thumbs = [{"img": (o1 or {}).get("img") or a["img"], "title": "Coperta"}] + a["interior"]
    gallery = "".join(f'<button type="button" class="{"is-on" if i == 0 else ""}" data-view="{i - 1}" aria-label="{e(t["title"])}">'
                      f'<img src="{e(thumb(t["img"]))}" alt="" loading="lazy" fetchpriority="low"></button>' for i, t in enumerate(thumbs))
    badge = ""
    if a.get("recolor"):
        caption = (f'Previzualizare orientativă pe fotografia reală a albumului: {a["optionLabel"].lower()} {o1["name"].lower()}'
                   + (f', {a["option2Label"].lower()} {o2["name"].lower()}' if o2 else "") + ". Nuanța finală se confirmă pe mostra de material.")
    elif a.get("photographed") and o1:
        sel = f'catifea {o1["name"].lower()}' + (f' cu fundă {o2["name"].lower()}' if o2 else "")
        badge = f'<i style="--a:{e(o1["hex"])};--b:{e((o2 or o1)["hex"])}"></i>Selecția ta: {e(sel)}'
        caption = ("Fotografia prezintă exact combinația aleasă." if sel == a["photographed"]
                   else f'Fotografia prezintă exemplarul real cu {a["photographed"]}; culorile alese apar în mostră.')
    elif o1:
        caption = f'{a["optionLabel"]}: {o1["name"]}' + (f' (cod {o1["code"]})' if o1.get("code") else "")
    else:
        caption = "Model cu aspect unic — se prezintă produsul exact."

    html = html.replace('data-studio-thumbs aria-label="Galeria modelului"></div>', f'data-studio-thumbs aria-label="Galeria modelului">{gallery}</div>')
    stage_img = (o1 or {}).get("img") or a["img"]
    if image_size:
        html = html.replace(f'<img data-studio-img src="{stage_img}"', f'<img data-studio-img src="{stage_img}" sizes="{stage_sizes(stage_img)}"')
    html = html.replace("data-studio-caption></p>", f"data-studio-caption>{e(caption)}</p>")
    if badge:
        html = html.replace("data-studio-badge hidden></span>", f"data-studio-badge>{badge}</span>")
    steps = 1
    for n, opts, label in ((1, a.get("options"), a.get("optionLabel")), (2, a.get("options2"), a.get("option2Label"))):
        if not opts:
            html = html.replace(f"data-studio-opt{n}>", f"data-studio-opt{n} hidden>")
            continue
        steps += 1
        html = html.replace(f"<span data-opt{n}-label></span>", f"<span data-opt{n}-label>{e(label)}</span>")
        html = html.replace(f"<strong data-opt{n}-name></strong>", f"<strong data-opt{n}-name>{e(opts[0]['name'])}</strong>")
        html = html.replace(f"data-opt{n}-list></div>", f"data-opt{n}-list>{''.join(swatch(o, f'opt{n}', i == 0) for i, o in enumerate(opts))}</div>")
    html = html.replace("data-qty-step>3</span>", f"data-qty-step>{steps}</span>")
    qty = int(re.search(r'value="(\d+)" data-album-qty', html).group(1))
    return html.replace("data-album-estimate aria-live=\"polite\"></div>", f'data-album-estimate aria-live="polite">{album_estimate(a, qty)}</div>')


BONUS_ICON = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 11h16v9H4zM3 7h18v4H3zM12 7v13M12 7c-2-4-6-4-6-1s6 1 6 1Zm0 0c2-4 6-4 6-1s-6 1-6 1Z"/></svg>')


def bonus_box(title, sub):
    """Caseta „Bonus pentru diriginte”, ca bonusBox() din app.js."""
    return f'<div class="pb-bonus">{BONUS_ICON}<div><b>{title}</b><small>{sub}</small></div><span>0 lei</span></div>'


def album_estimate(a, qty):
    """Estimarea pentru cantitatea inițială din formular, ca renderEstimate() din app.js."""
    if qty >= C["albumMinQty"]:
        out = (f'<div class="est-row"><span>{qty} albume × {lei(a["price"])}</span><b>{lei(qty * a["price"])}</b></div>'
               '<p class="micro">Valoare estimată, cu ședința foto aferentă modelului inclusă.</p>')
    else:
        out = ('<div class="est-row quote"><span>Ofertă personalizată pentru această cantitate</span><b>Preț de confirmat</b></div>'
               '<p class="micro">Modelul și opțiunile se păstrează; cererea se trimite normal.</p>')
    if qty >= C["albumBonusMinQty"]:
        return out + bonus_box("Bonus: 1 album pentru diriginte", f"{qty} albume plătite + 1 album gratuit")
    return out + f'<p class="pb-hint">Bonus pentru diriginte de la {C["albumBonusMinQty"]} albume plătite.</p>'


def price_box(lines, total_label, qty_label, unit_label, total):
    """Caseta de preț a configuratoarelor, ca priceBox() din app.js."""
    rows = "".join(f"<div><span>{a}</span><span>{b}</span></div>" for a, b in lines)
    return (f'<div class="pb-lines">{rows}</div><div class="pb-total"><span>{total_label} <small>({qty_label})</small></span>'
            f'<span>{f"<em>{unit_label}</em>" if unit_label else ""}<b>{total}</b></span></div>')


# Culorile cu care pornesc configuratoarele tocii și ținutei (aceleași ca în initHat() / initOutfit() din app.js)
DEFAULT_ROBE, DEFAULT_SCARF = "visiniu", "bej"


def by_id(items, id_):
    return next((x for x in items if x["id"] == id_), items[0])


def hat_config(html):
    """Configuratorul tocii (toca.html) în starea inițială, ca initHat() din app.js: toca vișinie, panglica bej,
    fără personalizare. Butoanele de culoare, panglicile, eticheta de pe previzualizare și prețul sunt deja în
    HTML, deci formularul nu se mai rearanjează când rulează scriptul. Implicitele sunt aceleași ca în initHat()."""
    o = data["outfit"]
    color, ribbon = by_id(o["robes"], DEFAULT_ROBE), by_id(o["scarves"], DEFAULT_SCARF)
    picks = "".join(f'<button type="button" class="robe-pick{" is-on" if r is color else ""}" data-hcolor="{e(r["id"])}"'
                    f' aria-pressed="{"true" if r is color else "false"}"><img src="{e(thumb(r["hat"]))}" alt="" loading="lazy"'
                    f' fetchpriority="low"><span>{e(r["name"])}</span></button>' for r in o["robes"])
    qty, price = int(re.search(r'value="(\d+)" data-h-qty', html).group(1)), data["singles"]["palarie"]
    reps = {
        "data-h-colors></div>": f"data-h-colors>{picks}</div>",
        "data-h-ribbons></div>": f"data-h-ribbons>{''.join(swatch(s, 'ribbon', s is ribbon) for s in o['scarves'])}</div>",
        "<strong data-h-color-name></strong>": f"<strong data-h-color-name>{e(color['name'])}</strong>",
        "<strong data-h-ribbon-name></strong>": f"<strong data-h-ribbon-name>{e(ribbon['name'])} · cod {e(ribbon['code'])}</strong>",
        "data-h-ribbon></span>": (f'data-h-ribbon><i style="--a:{e(ribbon["hex"])};--b:{e(ribbon["hex"])}"></i>'
                                  f'Panglică {e(ribbon["name"].lower())} · medalion {C["promoYear"]}</span>'),
        "data-h-year min=": f'data-h-year value="{C["promoYear"]}" min=',
        'data-h-price aria-live="polite"></div>': ('data-h-price aria-live="polite">'
            + price_box([("Tocă cu bentiță și ciucure cu anul", f"{price} lei / buc.")], "Total estimat", f"{qty} bucăți",
                        f"{qty} × {price} lei", lei(qty * price)) + "</div>"),
    }
    for old, new in reps.items():
        assert html.count(old) == 1, old
        html = html.replace(old, new)
    return html


def outfit_config(html):
    """Configuratorul ținutei complete (vestimentatie.html) în starea inițială, ca initOutfit() din app.js: robă
    vișinie, eșarfă bej, insignă, tocă fără personalizare, diplomă A4. Butoanele de robă, culorile de eșarfă și de
    rozetă, textele alese, prețul și rezumatul sunt deja în HTML, deci formularul nu se mai rearanjează când rulează
    scriptul. Miniaturile robelor au fetchpriority="low", ca să nu concureze cu imaginile manechinului."""
    o = data["outfit"]
    robe, scarf = by_id(o["robes"], DEFAULT_ROBE), by_id(o["scarves"], DEFAULT_SCARF)
    rosettes = o["scarves"] + o.get("extraRosettes", [])
    # rozeta recomandată: în culoarea robei; la roba neagră, în culoarea eșarfei
    rosette = scarf if robe["id"] == "negru" else next((r for r in rosettes if r["id"] == robe["id"]), scarf)
    print_word = "albă" if scarf.get("print") == "alb" else "neagră"
    picks = "".join(f'<button type="button" class="robe-pick{" is-on" if r is robe else ""}" data-robe="{e(r["id"])}"'
                    f' aria-pressed="{"true" if r is robe else "false"}"><img src="{e(thumb(r["img"]))}" alt="" loading="lazy"'
                    f' fetchpriority="low"><span>{e(r["name"])}</span></button>' for r in o["robes"])
    qty, unit = int(re.search(r'value="(\d+)" data-o-qty', html).group(1)), o["basePriceInsigna"]
    bonus = C["outfitBonusMinQty"]
    price = (price_box([("Pachet de bază <small>(robă + tocă + eșarfă + insignă + diplomă A4)</small>", f"{unit} lei / pachet")],
                       "Total estimat", f"{qty} pachete plătite", f"{unit} lei / pachet", lei(unit * qty))
             + '<p class="pb-dip">Diploma A4 este inclusă în preț.</p>'
             + (bonus_box("Bonus: 1 pachet pentru diriginte", f"{qty} pachete plătite + 1 pachet gratuit") if qty >= bonus
                else f'<p class="pb-hint">Bonus pentru diriginte de la {bonus} pachete plătite.</p>'))
    reps = {
        "data-o-robes></div>": f"data-o-robes>{picks}</div>",
        "data-o-scarves></div>": f"data-o-scarves>{''.join(swatch(s, 'scarf', s is scarf) for s in o['scarves'])}</div>",
        "data-o-rosettes></div>": f"data-o-rosettes>{''.join(swatch(s, 'rosette', s is rosette) for s in rosettes)}</div>",
        "<strong data-o-robe-name></strong>": f"<strong data-o-robe-name>{e(robe['name'])}</strong>",
        "<strong data-o-scarf-name></strong>": f"<strong data-o-scarf-name>{e(scarf['name'])} · cod {e(scarf['code'])}</strong>",
        "<strong data-o-cap-name></strong>": "<strong data-o-cap-name>fără personalizare</strong>",
        "<strong data-o-rosette-name></strong>": f"<strong data-o-rosette-name>{e(rosette['name'])}</strong>",
        "data-o-rosette-rec></span>": "data-o-rosette-rec>recomandat</span>",
        "data-o-print></p>": (f'data-o-print><i style="--sw:{e(scarf["hex"])}"></i>Imprimare <b>{print_word}</b> pe eșarfa '
                              f'{e(scarf["name"].lower())}. Panglica tocii preia culoarea eșarfei.</p>'),
        "data-o-year min=": f'data-o-year value="{C["promoYear"]}" min=',
        'data-o-price aria-live="polite"></div>': f'data-o-price aria-live="polite">{price}</div>',
        'data-o-summary aria-live="polite"></div>': (
            f'data-o-summary aria-live="polite"><b>Alegerea voastră:</b> Robă {e(robe["name"].lower())} · Eșarfă {e(scarf["name"].lower())}'
            f' (imprimare {print_word}) · Insignă · Tocă {e(robe["name"].lower())} cu panglică {e(scarf["name"].lower())} · Diplomă A4 inclusă</div>'),
    }
    for old, new in reps.items():
        assert html.count(old) == 1, old
        html = html.replace(old, new)
    return html


def prerender(html, album=None):
    html = html.replace("data-album-cards></div>", f"data-album-cards>{album_cards()}</div>")
    html = html.replace("data-compare><thead></thead><tbody></tbody></table>", f"data-compare>{compare_table()}</table>")
    html = html.replace("data-promo-list></div>", f"data-promo-list>{promo_list()}</div>")

    def list_sub(m):
        tag = m.group(1)
        key = re.search(r'data-list="(\w+)"', tag).group(1)
        flt = re.search(r'data-filter="([^"]*)"', tag)
        return tag + price_list(key, flt.group(1).split(",") if flt else None, 'data-style="cards"' in tag) + "</ul>"
    html = re.sub(r'(<ul[^>]*data-list="\w+"[^>]*>)</ul>', list_sub, html)
    html = re.sub(r'(<div class="reco-grid[^"]*" data-recos="([\w-]+)">)</div>', lambda m: m.group(1) + recos(m.group(2)) + "</div>", html)
    if album:
        html = html.replace("data-model-tabs></nav>", f"data-model-tabs>{model_tabs(album['id'])}</nav>")
        html = html.replace("data-interior></ol>", f"data-interior>{interior(album)}</ol>")
        html = studio(html, album)
    if "data-h-colors></div>" in html:
        html = hat_config(html)
    if "data-o-robes></div>" in html:
        html = outfit_config(html)
    return html


# ------------------------------------------------------------------ FAQ + JSON-LD
def faq_section(qa):
    if not qa:
        return ""
    items = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in qa)
    return f"""
<section class="section section-alt faq" aria-labelledby="faq-title">
  <div class="wrap">
    <div class="section-head"><div><p class="eyebrow">Întrebări frecvente</p><h2 id="faq-title">Pe scurt, ce trebuie să știți</h2></div></div>
    <div class="faq-list">{items}</div>
  </div>
</section>"""


ORG = {
    "@type": "Organization", "@id": f"{seo.SITE_URL}/#org", "name": seo.SITE_NAME, "url": f"{seo.SITE_URL}/",
    "logo": f"{seo.SITE_URL}/assets/img/logo-black.webp",
    "foundingDate": str(seo.FOUNDED),
    "areaServed": {"@type": "Country", "name": "România"},
    "description": f"Din {seo.FOUNDED}: albume de absolvire, vestimentație și servicii pentru festivitatea și balul de absolvire.",
}
def tel(p):
    return re.sub(r"[^\d+]", "", p or "")


def contact_html():
    c = C["contact"]
    parts = []
    if c.get("phone"):
        parts.append(f'<a href="tel:{e(tel(c["phone"]))}">{e(c["phone"])}</a>')
    if c.get("email"):
        parts.append(f'<a href="mailto:{e(c["email"])}">{e(c["email"])}</a>')
    if c.get("whatsapp"):
        parts.append(f'<a href="https://wa.me/{e(re.sub(r"[^0-9]", "", c["whatsapp"]))}" rel="noopener">WhatsApp</a>')
    return "<br>".join(parts) or "Datele de contact se completează în <code>assets/js/data.js</code>."


if C["contact"].get("phone") or C["contact"].get("email"):
    ORG["contactPoint"] = {"@type": "ContactPoint", "contactType": "customer service", "areaServed": "RO", "availableLanguage": "ro"}
    if C["contact"].get("phone"):
        ORG["contactPoint"]["telephone"] = tel(C["contact"]["phone"])
    if C["contact"].get("email"):
        ORG["contactPoint"]["email"] = C["contact"]["email"]
if C["contact"].get("email"):
    ORG["email"] = C["contact"]["email"]
_co = C.get("company") or {}
if _co.get("name"):
    ORG["legalName"] = _co["name"]
    ORG["taxID"] = _co.get("cif", "")
    ORG["address"] = {"@type": "PostalAddress", "streetAddress": _co.get("street", ""), "addressLocality": _co.get("city", ""),
                      "addressRegion": _co.get("region", ""), "addressCountry": "RO"}
if C["contact"].get("phone"):
    ORG["telephone"] = tel(C["contact"]["phone"])


# Produsele se personalizează pentru fiecare promoție (nume, siglă, an), deci se fac la comandă.
AVAILABILITY = "https://schema.org/MadeToOrder"


def offer(price, unit=None, min_qty=None, url=None, rental=False, note=None):
    """Oferta unui produs. rental=True: roba se închiriază (businessFunction LeaseOut), nu se vinde;
    disponibilitatea robelor se confirmă pe cerere (LimitedAvailability), nu se fac la comandă."""
    o = {"@type": "Offer", "price": price, "priceCurrency": "RON",
         "availability": "https://schema.org/LimitedAvailability" if rental else AVAILABILITY,
         "seller": {"@id": f"{seo.SITE_URL}/#org"}}
    if url:
        o["url"] = url
    if rental:
        o["businessFunction"] = "http://purl.org/goodrelations/v1#LeaseOut"
    else:
        o["itemCondition"] = "https://schema.org/NewCondition"
    if note:
        o["description"] = note
    if unit:
        o["priceSpecification"] = {"@type": "UnitPriceSpecification", "price": price, "priceCurrency": "RON", "unitText": unit}
    if min_qty:
        o["eligibleQuantity"] = {"@type": "QuantitativeValue", "minValue": min_qty}
    return o


# Identificatorii stabili ai produselor (@id în JSON-LD): aceeași adresă pe orice pagină care pomenește
# produsul, ca motoarele de căutare și asistenții AI să-l poată referi ca entitate. Produsele cu pagină
# proprie au #produs; cele care împart o pagină au ancoră vizibilă în pagină (vestimentatie#roba,
# insigna-cocarda#insigna / #cocarda).
def product_ref(page, frag="produs"):
    return f"{absu(page)}#{frag}"


REF = {
    "tinuta": product_ref("vestimentatie.html", "tinuta"), "roba": product_ref("vestimentatie.html", "roba"),
    "toca": product_ref("toca.html"), "esarfa": product_ref("esarfa.html"),
    "insigna": product_ref("insigna-cocarda.html", "insigna"), "cocarda": product_ref("insigna-cocarda.html", "cocarda"),
}


def product(ref, sku, name, desc, imgs, off, extra=None):
    """Product cu @id stabil; url = adresa la care se vede produsul (cu ancoră, dacă împarte pagina)."""
    page = ref.split("#")[0]
    p = {"@type": "Product", "@id": ref, "sku": sku, "name": name, "description": desc,
         "image": [f"{seo.SITE_URL}/{i}" for i in dict.fromkeys(imgs)],
         "url": page if ref.endswith("#produs") else ref,
         "brand": {"@type": "Brand", "name": seo.SITE_NAME}, "offers": off}
    if extra:
        p.update(extra)
    return p


def props(*pairs):
    return {"additionalProperty": [{"@type": "PropertyValue", "name": k, "value": v} for k, v in pairs if v]}


def album_product(a):
    ref = product_ref(f"album-{a['id']}.html")
    imgs = [a["img"]] + [x["img"] for x in a.get("options") or [] if x.get("img")]
    return product(ref, f"album-{a['id']}", f"Album de absolvire {a['name']}",
                   f"{a['short']} {a['size']}, {a['cover'].lower()}, {a['binding'].lower()}, {a['photos'].lower()}. Ședința foto este inclusă.",
                   imgs, offer(a["price"], "elev", C["albumMinQty"], url=ref.split("#")[0]),
                   dict(props(("Dimensiune", a["size"]), ("Copertă", a["cover"]), ("Pagini", a["binding"]), ("Fotografii", a["photos"])),
                        category="Albume foto de absolvire"))


def page_graph(page, url, meta, qa, album=None):
    g = [ORG]
    if page == "index":
        g.append({"@type": "WebSite", "@id": f"{seo.SITE_URL}/#site", "url": f"{seo.SITE_URL}/", "name": seo.SITE_NAME,
                  "inLanguage": "ro-RO", "publisher": {"@id": f"{seo.SITE_URL}/#org"}})
    crumbs = [seo.HOME] + meta.get("crumbs", [])
    if len(crumbs) > 1:
        g.append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": absu(u)} for i, (n, u) in enumerate(crumbs)]})
    o = data["outfit"]
    s = data["singles"]
    robe_colors = [r["name"] for r in o["robes"]]
    scarf_colors = [x["name"] for x in o["scarves"]]
    in_outfit = {"isRelatedTo": [{"@id": REF["tinuta"]}]}
    if page == "album" and album:
        g.append(album_product(album))
    if page == "albume":
        # pagina de comparație: listă de legături spre fișele albumelor (datele produsului sunt pe fiecare fișă)
        g.append({"@type": "ItemList", "name": "Albume de absolvire", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": absu(f"album-{a['id']}.html"), "name": f"Album de absolvire {a['name']}"}
            for i, a in enumerate(data["albums"])]})
    if page == "vestimentatie":
        g.append(product(REF["tinuta"], "tinuta-completa", "Ținuta completă de absolvire: robă închiriată, tocă, eșarfă, insignă sau cocardă și diplomă",
                         "Robă de absolvire închiriată, tocă, eșarfă personalizată, insignă sau cocardă și diplomă A4 inclusă. Roba se returnează; accesoriile rămân amintire.",
                         ["assets/img/roba-visiniu-pack.webp", "assets/img/roba-negru-pack.webp"],
                         {"@type": "AggregateOffer", "lowPrice": o["basePriceInsigna"], "highPrice": o["basePriceCocarda"], "priceCurrency": "RON", "offerCount": 2,
                          "availability": AVAILABILITY, "url": absu(url)},
                         {"isRelatedTo": [{"@id": REF[k]} for k in ("roba", "toca", "esarfa", "insigna", "cocarda")],
                          "category": "Vestimentație de absolvire"}))
        g.append(product(REF["roba"], "roba", "Robă de absolvire (închiriere)",
                         f"Robă de absolvire din satin, în {seo.or_list(c.lower() for c in robe_colors)}. Se închiriază în ținuta completă "
                         f"({lei(o['basePriceInsigna'])}/elev, cu tocă, eșarfă, insignă și diplomă A4) și se returnează după festivitate.",
                         [r["img"] for r in o["robes"]] + ["assets/img/roba-visiniu-pack.webp"],
                         offer(o["basePriceInsigna"], "elev", url=REF["roba"], rental=True,
                               note="Închiriere în ținuta completă: robă, tocă, eșarfă personalizată, insignă și diplomă A4."),
                         dict(in_outfit, color=robe_colors, material="Satin", category="Vestimentație de absolvire")))
    if page == "toca":
        g.append(product(REF["toca"], "toca", "Toca de absolvire cu bentiță și ciucure cu anul",
                         "Toca de absolvire (pălărie cu capac pătrat), cu panglică în culoarea eșarfei și ciucure cu medalionul anului; culoarea, panglica și personalizarea capacului se aleg separat.",
                         [r["hat"] for r in o["robes"]] + ["assets/img/palarie-visiniu-pers.webp"],
                         offer(s["palarie"], "buc.", url=absu(url)),
                         dict(in_outfit, **props(("Panglică", f"{len(scarf_colors)} culori, asortată eșarfei"), ("Ciucure", "Cu medalionul anului promoției"),
                                                 ("Design comun pe capac", f"+{lei(o['capCommonDesign'])} / buc.")),
                              color=robe_colors, category="Accesorii de absolvire")))
    if page == "esarfa":
        g.append(product(REF["esarfa"], "esarfa", "Eșarfă de absolvire personalizată",
                         "Eșarfă cu denumirea instituției și anul promoției, imprimare albă sau neagră după nuanță.",
                         ["assets/img/esarfa-alba.webp", "assets/img/esarfa-fata.webp"],
                         offer(s["esarfa"], "buc.", url=absu(url)),
                         dict(in_outfit, **props(("Personalizare", "Denumirea instituției și anul promoției"), ("Imprimare", "Albă sau neagră, după nuanță")),
                              color=scarf_colors, category="Accesorii de absolvire")))
    if page == "insigna-cocarda":
        g.append(product(REF["insigna"], "insigna", "Insignă de absolvire personalizată, Ø 6 cm", "Insignă cu denumirea și sigla instituției și anul promoției.",
                         [o["insignaImg"]], offer(s["insigna"], "buc.", url=REF["insigna"]),
                         dict(in_outfit, **props(("Diametru", "6 cm"), ("Personalizare", "Denumirea și sigla instituției, anul promoției")),
                              category="Accesorii de absolvire")))
        g.append(product(REF["cocarda"], "cocarda", "Cocardă de absolvire", "Insignă centrală personalizată, decorată cu rozetă și panglici textile; culoarea rozetei se alege separat.",
                         [f"assets/img/cocarda-{c}.webp" for c in ("visiniu", "albastru", "verde")],
                         offer(s["cocarda"], "buc.", url=REF["cocarda"]),
                         dict(in_outfit, **props(("Insignă centrală", "Denumirea și sigla instituției, anul promoției")),
                              color=scarf_colors + [x["name"] for x in o["extraRosettes"]], category="Accesorii de absolvire")))
    if page in ("premiere", "parade", "foto-video"):
        key = {"premiere": "awards", "parade": "parade", "foto-video": "idPhotos"}[page]
        img = {"premiere": "assets/img/diploma-a4.webp", "parade": "assets/img/photo-wall-2.webp", "foto-video": "assets/img/photo-wall.webp"}[page]
        g.append({"@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "item": product(product_ref(url, x["id"]), x["id"], x["name"], x["name"], [img], offer(x["price"], x["unit"], url=absu(url)))}
            for i, x in enumerate(data[key])]})
    if page in ("festivitati", "banchete", "foto-video"):
        key = "banquetServices" if page == "banchete" else "festivalServices"
        items = data[key] if page != "foto-video" else [x for x in data[key] if x["id"] in ("foto-fest", "video-fest")]
        offers = []
        for x in items:
            of = {"@type": "Offer", "itemOffered": {"@type": "Service", "name": x["name"]}}
            if x.get("mode") == "from":
                of["priceSpecification"] = {"@type": "PriceSpecification", "minPrice": x["price"], "priceCurrency": "RON", "unitText": x["unit"]}
            elif x.get("mode") == "estimate":
                of["priceSpecification"] = {"@type": "UnitPriceSpecification", "price": x["price"], "priceCurrency": "RON", "unitText": x["unit"]}
            offers.append(of)
        g.append({"@type": "Service", "name": meta["h"], "provider": {"@id": f"{seo.SITE_URL}/#org"}, "areaServed": "RO",
                  "hasOfferCatalog": {"@type": "OfferCatalog", "name": meta["h"], "itemListElement": offers}})
    if page in ("despre-noi", "contact"):
        g.append({"@type": "AboutPage" if page == "despre-noi" else "ContactPage", "url": absu(url), "name": meta["h"],
                  "inLanguage": "ro-RO", "about": {"@id": f"{seo.SITE_URL}/#org"}})
    if qa:
        g.append({"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa]})
    doc = json.dumps({"@context": "https://schema.org", "@graph": g}, ensure_ascii=False, indent=1)
    return '<script type="application/ld+json">\n' + doc.replace("</", "<\\/") + "\n</script>"


BASE_SCRIPT = ('<script>(function(){var p=location.pathname.split("/"),b=document.createElement("base");'
               'b.href=/\\.github\\.io$/.test(location.hostname)&&p.length>2?"/"+p[1]+"/":"/";'
               'document.head.appendChild(b)})();</script>')


# Imaginile de share (Facebook, WhatsApp, LinkedIn, X): câte un JPG 1200 × 630 pentru fiecare pagină,
# generat de scripts/og_images.py în assets/og/<pagină>.jpg. Dacă lipsește, rămâne imaginea din seo.PAGES.
OG_DIR = "assets/og"
OG_SIZE = (1200, 630)


def share_image(url, meta):
    card = f"{OG_DIR}/{pathlib.Path(url).stem}.jpg"
    return (card, True) if (ROOT / card).is_file() else (meta["img"], False)


def seo_head(page_key, url, meta, title, desc, robots_noindex):
    img_path, is_card = share_image(url, meta)
    img = f"{seo.SITE_URL}/{img_path}"
    # albumele au în H1 eticheta „Album de absolvire”; numele modelului e ultimul element din breadcrumb
    name = f"Album de absolvire {meta['crumbs'][-1][0]}" if page_key == "album" else (meta.get("h") or title)
    img_alt = name if seo.SITE_NAME in name else f"{name} — {seo.SITE_NAME}"
    # 404.html poate fi afișată la orice adresă (și în subfoldere): <base> spre rădăcina site-ului,
    # calculată în browser — pe github.io e /<depozit>/, pe domeniul propriu e /.
    tags = [BASE_SCRIPT] if meta.get("base") else []
    tags += [
        f'<link rel="canonical" href="{e(absu(url))}">',
        f'<meta name="robots" content="{"noindex, follow" if robots_noindex else "index, follow, max-image-preview:large"}">',
        f'<meta property="og:type" content="{"product" if page_key in ("album", "toca", "esarfa") else "website"}">',
        f'<meta property="og:site_name" content="{seo.SITE_NAME}">',
        f'<meta property="og:locale" content="{seo.LOCALE}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(desc)}">',
        f'<meta property="og:url" content="{e(absu(url))}">',
        f'<meta property="og:image" content="{e(img)}">',
    ]
    if is_card:
        tags += [f'<meta property="og:image:type" content="image/jpeg">',
                 f'<meta property="og:image:width" content="{OG_SIZE[0]}">',
                 f'<meta property="og:image:height" content="{OG_SIZE[1]}">']
    tags += [
        f'<meta property="og:image:alt" content="{e(img_alt)}">',
        f'<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(desc)}">',
        f'<meta name="twitter:image" content="{e(img)}">',
        f'<meta name="twitter:image:alt" content="{e(img_alt)}">',
    ]
    if not robots_noindex and not meta.get("unlisted"):
        tags.append(f'<link rel="alternate" type="text/markdown" href="{e(md_name(url))}" title="Versiunea Markdown">')
    if page_key == "index":
        hero = "assets/img/photo-wall.webp"
        rs = srcset(hero, image_size(ROOT / hero)[0]) if image_size else None
        tags.append(f'<link rel="preload" as="image" href="{hero}" fetchpriority="high"'
                    + (f' imagesrcset="{rs[0]}" imagesizes="{rs[1]}"' if rs else "") + ">")
    return "\n  ".join(tags)


# ------------------------------------------------------------------ randare pagini
def inline_css():
    """assets/css/style.css, fără comentarii și spații de început de rând, cu căile relative la pagină."""
    css = (ROOT / "assets/css/style.css").read_text(encoding="utf8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r'url\((["\']?)\.\./', r'url(\1assets/', css)  # ../img/x → assets/img/x
    css = " ".join(line.strip() for line in css.splitlines() if line.strip())
    assert "</style" not in css
    return css


INLINE_CSS = inline_css()
CSS_MARKER = "/*@inline-css@*/"

# JavaScript: data.js + app.js într-un singur fișier micșorat (o cerere în loc de două). Sursele rămân
# cele de editat; assets/js/site.min.js se regenerează la fiecare build.
DATA_JS = (ROOT / "assets/js/data.js").read_text(encoding="utf8")
APP_JS = (ROOT / "assets/js/app.js").read_text(encoding="utf8")
_data_min = minify.strip_js(DATA_JS)
_check = "global.window={};eval(require('fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(window.ABS))"
assert json.loads(subprocess.check_output(["node", "-e", _check], input=_data_min, text=True)) == data, \
    "data.js micșorat nu dă aceleași date"
(ROOT / "assets/js/site.min.js").write_text(
    "/* Generat de _src/build.py din assets/js/data.js + assets/js/app.js — nu edita aici. */\n"
    + _data_min + ";\n" + minify.strip_js(APP_JS), encoding="utf8")
subprocess.run(["node", "--check", str(ROOT / "assets/js/site.min.js")], check=True)


def parse(text):
    meta = {}
    m = META_RE.match(text)
    if m:
        for line in m.group(1).strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        text = text[m.end():]
    return meta, text


def fill(text, values):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(values.get(m.group(1), m.group(0))), text)


ITALIC_ABOVE_FOLD = {"toca", "esarfa", "insigna-cocarda"}
ITALIC_PRELOAD = '<link rel="preload" href="assets/fonts/playfair-display-italic.woff2" as="font" type="font/woff2" crossorigin>'


def render(front, body, values, page_name, album=None):
    smeta = seo.album_page(album) if album else seo.PAGES[page_name]
    title = smeta["title"]
    desc = fill(front.get("description", ""), values)
    url = f"album-{album['id']}.html" if album else f"{page_name}.html"
    qa = seo.faq("album" if album else page_name, data, album)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
    if h1:  # H1 cu etichetă (<span class="eyebrow">) → numele serviciului e eticheta, nu sloganul
        h1 = re.search(r'<span class="eyebrow">(.*?)</span>', h1.group(1), re.S) or h1
    h_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", " ", h1.group(1)))).strip() if h1 else ""
    smeta = dict(smeta, h=h_text or title)

    values = dict(values)
    values.setdefault("album", "")
    values.update({k: escape(v, quote=True) for k, v in front.items()})
    values["title"] = escape(title, quote=True)
    values["description"] = escape(desc, quote=True)
    values["year"] = C["promoYear"]
    # Playfair italic apare sus pe aceste pagini (H1-ul albumelor, rândul de deasupra titlului la toca,
    # eșarfă, insignă/cocardă): se preîncarcă, ca titlul să nu apară întâi cu fontul de rezervă.
    # Pe celelalte pagini italicul e mai jos sau lipsește și se descarcă doar când e nevoie.
    values["font_preload"] = ("\n  " + ITALIC_PRELOAD) if (album or page_name in ITALIC_ABOVE_FOLD) else ""
    values["contact_html"] = contact_html()
    values["founded"] = seo.FOUNDED
    values["robe_colors"] = seo.or_list(r["name"].lower() for r in data["outfit"]["robes"])
    values["scarf_count"] = len(data["outfit"]["scarves"])
    values["outfit_bonus_min"] = C["outfitBonusMinQty"]
    co = C.get("company", {})
    values.update({
        "company_name": e(co.get("name", seo.SITE_NAME)), "company_cif": e(co.get("cif", "")), "company_reg": e(co.get("regCom", "")),
        "company_address": e(", ".join(x for x in (co.get("city"), co.get("region", "").lower() if co.get("region") else "", co.get("street")) if x)),
        "company_site": e(co.get("site", "absolvire.ro")),
        "contact_email": e(C["contact"].get("email", "")), "contact_phone": e(C["contact"].get("phone", "")),
        "contact_tel": e(tel(C["contact"].get("phone", ""))), "legal_updated": seo.LEGAL_UPDATED,
    })
    values["seo_head"] = seo_head("album" if album else page_name, url, smeta, title, desc, smeta.get("noindex"))
    values["jsonld"] = page_graph("album" if album else page_name, url, smeta, qa, album)

    header = partials["header"]
    nav = front.get("nav", "")
    if nav:
        header = header.replace(f'data-nav="{nav}"', f'data-nav="{nav}" aria-current="page"')
    page = partials["layout"].replace("{{header}}", header).replace("{{footer}}", partials["footer"])
    # CSS-ul e scris direct în pagină: prima afișare nu mai așteaptă o cerere separată pentru style.css
    page = page.replace('<link rel="stylesheet" href="assets/css/style.css">', f"<style>{CSS_MARKER}</style>")
    page = page.replace("{{body}}", body + faq_section(qa))
    for name, html in partials.items():
        if name not in ("layout", "header", "footer"):
            values.setdefault(name, html)
    page = fill(fill(page, values), values)
    html = img_dims(prerender(page, album))
    # CSS-ul paginii: doar regulile care pot folosi clasele din pagină sau din JavaScript
    used, prefixes = minify.used_tokens(html, DATA_JS + APP_JS)
    html = html.replace(CSS_MARKER, minify.purge_css(INLINE_CSS, used, prefixes))
    return html, url, title, desc, smeta, qa


def write_md(html, url, title, desc, smeta):
    """Versiunea Markdown, doar pentru paginile listate (nu și 404.html)."""
    target = ROOT / md_name(url)
    if smeta.get("noindex") or smeta.get("unlisted"):
        target.unlink(missing_ok=True)
        return
    target.write_text(page_markdown(html, absu(url), title, desc, TODAY), encoding="utf8")


written, index_entries = [], []
for path in sorted((SRC / "pages").glob("*.html")):
    front, body = parse(path.read_text(encoding="utf8"))
    if path.name == "_album.html":
        for a in data["albums"]:
            values = {
                "album_id": a["id"], "album_name": e(a["name"]), "album_short": e(a["short"]),
                "album_price": a["price"], "album_size": e(a["size"]), "album_cover": e(a["cover"]),
                "album_binding": e(a["binding"]), "album_photos": e(a["photos"]),
                "album_layout": e(a["layout"]), "album_tagline": e(a["tagline"]),
                "album_img": a["img"], "min_qty": C["albumMinQty"],
                # imaginea cu care pornește studioul (prima opțiune de copertă), aceeași ca în app.js
                "studio_img": (a["options"][0].get("img") if a["options"] else None) or a["img"],
            }
            fm = {k: fill(v, values) for k, v in front.items()}
            html, url, title, desc, smeta, qa = render(fm, fill(body, values), values, "album", a)
            (ROOT / url).write_text(html, encoding="utf8")
            write_md(html, url, title, desc, smeta)
            written.append(url)
            index_entries.append((url, title, desc, smeta, qa))
        continue
    name = path.stem
    html, url, title, desc, smeta, qa = render(front, body, {"min_qty": C["albumMinQty"]}, name)
    (ROOT / url).write_text(html, encoding="utf8")
    write_md(html, url, title, desc, smeta)
    written.append(url)
    index_entries.append((url, title, desc, smeta, qa))

REDIRECT_PAGE = """<!doctype html>
<html lang="ro">
<head>
  <meta charset="utf-8">
  <title>{title}</title>
  <link rel="canonical" href="{canonical}">
  <meta http-equiv="refresh" content="0; url={target}">
</head>
<body>
  <p>Pagina s-a mutat: <a href="{target}">{title}</a>.</p>
</body>
</html>
"""
for old, new in seo.REDIRECTS.items():
    assert not (SRC / "pages" / f"{old}.html").exists(), f"{old}.html are și sursă, și trimitere"
    stub = REDIRECT_PAGE.format(title=e(seo.PAGES[new]["title"]), canonical=e(absu(f"{new}.html")), target=e(f"/{new}"))
    (ROOT / f"{old}.html").write_text(stub, encoding="utf8")
    (ROOT / old).mkdir(exist_ok=True)
    (ROOT / old / "index.html").write_text(stub, encoding="utf8")  # „/veche/”, cu bară la final
    (ROOT / md_name(f"{old}.html")).unlink(missing_ok=True)

# ------------------------------------------------------------------ sitemap, robots, llms.txt
order = ["index.html", "albume.html"] + [f"album-{a['id']}.html" for a in data["albums"]] + [
    "vestimentatie.html", "toca.html", "esarfa.html", "insigna-cocarda.html", "pachete.html",
    "foto-video.html", "festivitati.html", "banchete.html", "premiere.html", "parade.html", "promotii.html",
    "despre-noi.html", "contact.html", "termeni-si-conditii.html", "politica-de-confidentialitate.html"]
indexable = {u: (t, d, m, q) for u, t, d, m, q in index_entries if not m.get("noindex") and not m.get("unlisted")}
urls = [u for u in order if u in indexable] + sorted(u for u in indexable if u not in order)

def lastmod(page):
    """Data ultimei modificări reale a paginii: data commitului care a schimbat-o, sau azi dacă
    fișierul generat diferă de cel din HEAD. Google ignoră <lastmod> dacă se schimbă la fiecare build."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if git("diff", "--quiet", "HEAD", "--", page).returncode == 0:
        date = git("log", "-1", "--format=%cs", "--", page).stdout.strip()
        if date:
            return date
    return TODAY


(ROOT / "sitemap.xml").write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + "".join(f"  <url><loc>{absu(u)}</loc><lastmod>{lastmod(u)}</lastmod><priority>{'1.0' if u == 'index.html' else '0.8' if u.startswith(('album', 'vestim')) else '0.6'}</priority></url>\n" for u in urls)
    + "</urlset>\n", encoding="utf8")

(ROOT / "robots.txt").write_text(
    "# Absolvire.ro — acces permis motoarelor de căutare și asistenților AI\n"
    "User-agent: *\nAllow: /\nDisallow: /_src/\n\n"
    + "".join(f"User-agent: {bot}\nAllow: /\n\n" for bot in ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "PerplexityBot", "Google-Extended", "Applebot-Extended"))
    + f"Sitemap: {seo.SITE_URL}/sitemap.xml\n", encoding="utf8")

s = data["singles"]
o = data["outfit"]
llms = [
    f"# {seo.SITE_NAME}",
    "",
    f"> Absolvire.ro activează din {seo.FOUNDED}. Albume de absolvire cu selecție online a fotografiilor, vestimentație de absolvire (robă închiriată, tocă, eșarfă, insignă sau cocardă, diplomă A4), fotografii pentru diplomă, servicii pentru festivitate și bal, diplome, medalii și decoruri. Clienții configurează produsele pe site și trimit o cerere de ofertă și disponibilitate; echipa confirmă oferta finală.",
    "",
    "Toate prețurile sunt în lei (RON) și sunt prețuri de referință; transportul, disponibilitatea și programarea se confirmă în oferta personalizată. Trimiterea cererii nu este comandă fermă.",
    "",
    f"Linkurile de mai jos duc la versiunea Markdown a fiecărei pagini; pagina HTML are aceeași adresă fără „.md” (ex. {absu('albume.html')}; prima pagină: {absu('index.html')}).",
    "",
    "## Albume de absolvire",
    f"Prețuri per elev pentru minimum {C['albumMinQty']} albume contra cost, cu ședința foto inclusă; sub prag, ofertă personalizată. De la {C['albumBonusMinQty']} albume plătite, 1 album gratuit pentru diriginte.",
]
for a in data["albums"]:
    llms.append(f"- [Album de absolvire {a['name']}]({mdu('album-' + a['id'] + '.html')}) ({absu('album-' + a['id'] + '.html')}): {lei(a['price'])}/elev — {a['size']}, {a['cover'].lower()}, {a['binding'].lower()}, {a['photos'].lower()}.")
llms += [
    f"- [Comparație modele]({mdu('albume.html')})",
    "",
    "## Vestimentație",
    f"- [Ținuta completă]({mdu('vestimentatie.html')}): robă închiriată + tocă + eșarfă + insignă + diplomă A4, {lei(o['basePriceInsigna'])}/elev; cu cocardă {lei(o['basePriceCocarda'])}. Design comun pe capac +{lei(o['capCommonDesign'])}. De la {C['outfitBonusMinQty']} pachete plătite, 1 pachet gratuit pentru diriginte.",
    f"- [Robă de absolvire]({mdu('vestimentatie.html')}) ({REF['roba']}): din satin, {seo.or_list(r['name'].lower() for r in o['robes'])}; se închiriază doar în ținuta completă ({lei(o['basePriceInsigna'])}/elev) și se returnează după festivitate.",
    f"- [Toca de absolvire]({mdu('toca.html')}) ({absu('toca.html')}): {lei(s['palarie'])}/buc.; {seo.or_list(r['name'].lower() for r in o['robes'])}, panglică în {len(o['scarves'])} culori asortată eșarfei, ciucure cu medalionul anului; design comun pe capac +{lei(o['capCommonDesign'])}.",
    f"- [Eșarfă personalizată]({mdu('esarfa.html')}) ({absu('esarfa.html')}): {lei(s['esarfa'])}/buc.; denumirea instituției și anul promoției, imprimare albă sau neagră; {len(o['scarves'])} culori: " + ", ".join(x['name'].lower() for x in o['scarves']) + ".",
    f"- [Insignă de absolvire]({mdu('insigna-cocarda.html')}) ({REF['insigna']}): {lei(s['insigna'])}/buc.; Ø 6 cm, denumirea și sigla instituției, anul promoției.",
    f"- [Cocardă de absolvire]({mdu('insigna-cocarda.html')}) ({REF['cocarda']}): {lei(s['cocarda'])}/buc.; insigna centrală decorată cu rozetă și panglici textile, rozeta în {len(o['scarves']) + len(o['extraRosettes'])} culori.",
    f"- [Pachete vestimentație + album]({mdu('pachete.html')}): ofertă personalizată, fără preț public.",
    "",
    "## Evenimente și alte produse",
    f"- [Foto și video]({mdu('foto-video.html')}): " + "; ".join(f"{x['name']} {lei(x['price'])}/{x['unit']}" for x in data["idPhotos"]) + ".",
    f"- [Festivități]({mdu('festivitati.html')}): " + "; ".join(f"{x['name']} ({price_label(x).lower()})" for x in data["festivalServices"]) + ".",
    f"- [Banchete]({mdu('banchete.html')}): " + ", ".join(x["name"] for x in data["banquetServices"]) + " — preț la cerere.",
    f"- [Premiere și diplome]({mdu('premiere.html')}): " + "; ".join(f"{x['name']} {lei(x['price'])}" for x in data["awards"]) + ".",
    f"- [Parade și decoruri]({mdu('parade.html')}): " + "; ".join(f"{x['name']} {lei(x['price'])}" for x in data["parade"]) + "; proiecte speciale la cerere.",
    f"- [Promoții]({mdu('promotii.html')})",
    "",
    "## Contact",
    f"- [Despre noi]({mdu('despre-noi.html')}): cine suntem, ce facem și cum lucrăm, din {seo.FOUNDED}.",
    f"- [Contact]({mdu('contact.html')}): telefon, email și datele firmei.",
    f"Cererile de ofertă se trimit din site (pagina [Cererea mea]({absu('cerere.html')})) sau direct:",
] + ([f"- Firma: {C['company']['name']}, {C['company']['city']}, {C['company']['region']}, {C['company']['street']} · CIF {C['company']['cif']} · {C['company']['regCom']}"] if C.get("company") else []) + ([f"- Telefon: {C['contact']['phone']}"] if C["contact"].get("phone") else []) + (
    [f"- Email: {C['contact']['email']}"] if C["contact"].get("email") else []) + [
    "",
    "## Întrebări frecvente",
]
seen = set()
for u in urls:
    for q, a in indexable[u][3]:
        if q not in seen:
            seen.add(q)
            llms.append(f"- **{q}** {a}")
llms += ["", "## Optional", f"- [Prima pagină]({mdu('index.html')})"] + [
    f"- [{t}]({mdu(u)})" for u, t in (("termeni-si-conditii.html", "Termeni și condiții"), ("politica-de-confidentialitate.html", "Politica de confidențialitate")) if u in indexable]
(ROOT / "llms.txt").write_text("\n".join(llms) + "\n", encoding="utf8")

print("Pagini generate:", ", ".join(written))
print("Plus: versiunile .md ale paginilor, sitemap.xml, robots.txt, llms.txt")
