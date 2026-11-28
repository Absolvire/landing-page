"""Imaginile de share (Open Graph / Twitter) ale paginilor: assets/og/<pagină>.jpg, 1200 × 630.

Fiecare imagine e o „carte” HTML (titlu, preț, produs sau fotografie, logo, adresa paginii) randată cu
Chrome headless, apoi micșorată la 1200 × 630 și salvată ca JPG (Facebook, WhatsApp și LinkedIn nu
afișează sigur WebP și nici imagini transparente). _src/build.py le folosește automat în og:image.

Rulare (local, după ce se schimbă prețuri, titluri sau imagini):
    python3 scripts/og_images.py            # toate paginile
    python3 scripts/og_images.py toca esarfa
Necesită Google Chrome (sau CHROME=<cale>) și ffmpeg. Fișierele generate se publică împreună cu site-ul.
"""
from html import escape
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets/og"
W, H = 1200, 630

DATA = json.loads(subprocess.check_output(
    ["node", "-e", "global.window={};require(process.argv[1]);process.stdout.write(JSON.stringify(window.ABS))", str(ROOT / "assets/js/data.js")]))
C, O, S = DATA["config"], DATA["outfit"], DATA["singles"]
YEAR = C["promoYear"]


def lei(n):
    return f"{n:,}".replace(",", ".") + " lei"


def asset(p):
    return (ROOT / p).as_uri()


# ------------------------------------------------------------------ elementele vizuale
def photo(src, w, h, left, top):
    """Fotografie decupată în zona din dreapta (560 × 630): imaginea are w × h și e mutată cu left/top."""
    return f'<div class="visual photo"><img src="{asset(src)}" style="width:{w}px;height:{h}px;left:{left}px;top:{top}px"></div>'


def cut(src, css):
    """Produs decupat (WebP transparent) așezat în zona din dreapta."""
    return f'<img class="cut" src="{asset(src)}" style="{css}">'


TMP = Path(tempfile.mkdtemp(prefix="og-"))


def sash(color, css):
    """Eșarfa albă din site, colorată cu ffmpeg (alb → culoarea eșarfei, umbrele și transparența rămân)."""
    out = TMP / f"esarfa-{color.lstrip('#')}.png"
    if not out.exists():
        r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ROOT / "assets/img/esarfa-fata.webp"), "-vf",
                        f"format=rgba,colorchannelmixer=rr={r:.3f}:rg=0:rb=0:gr=0:gg={g:.3f}:gb=0:br=0:bg=0:bb={b:.3f}",
                        str(out)], check=True)
    return f'<img class="cut" src="{out.as_uri()}" style="{css}">'


def cuts(*items):
    return '<div class="visual">' + "".join(items) + "</div>"


ROBES = cuts(
    cut("assets/img/roba-negru.webp", "height:420px;left:6px;top:118px;transform:rotate(-7deg)"),
    cut("assets/img/roba-albastru.webp", "height:420px;right:6px;top:118px;transform:rotate(7deg)"),
    cut("assets/img/roba-visiniu.webp", "height:500px;left:114px;top:58px"),
    cut("assets/img/palarie-visiniu.webp", "width:290px;left:-14px;top:396px;transform:rotate(-8deg)"),
)
GRADUATES = photo("assets/img/photo-wall.webp", 1350, 900, -410, -220)   # absolvenții, fără textul de pe fotografie
STAGE = photo("assets/img/photo-wall-2.webp", 945, 630, -192, 0)          # scena festivității, cu bannerul Absolvire.ro


def cover(src, css):
    return cuts(cut(src, css))


# ------------------------------------------------------------------ paginile
# eyebrow, titlu (HTML: <em> pentru partea aurie), subtitlu, preț (sau None), vizual
CARDS = {
    "index": ("Din 2002 · în toată România", "Albume, robe și <em>festivități de absolvire</em>",
              "Tot ce îi trebuie clasei pentru absolvire, într-o singură ofertă.", None, GRADUATES),
    "albume": ("Albume de absolvire", "Albumul clasei, <em>în 5 modele</em>",
               "Ședința foto inclusă. Fiecare elev își alege online fotografiile.", f"de la {lei(min(a['price'] for a in DATA['albums']))} / elev",
               cuts(cut("assets/img/class-cover.webp", "width:300px;left:250px;top:40px;transform:rotate(6deg)"),
                    cut("assets/img/velvet-cover.webp", "width:330px;left:10px;top:90px;transform:rotate(-6deg)"),
                    cut("assets/img/elite-lila.webp", "width:300px;left:200px;top:300px;transform:rotate(3deg)"))),
    "vestimentatie": ("Promoția " + str(YEAR), "Ținuta completă <em>de absolvire</em>",
                      "Robă închiriată, tocă, eșarfă personalizată, insignă și diplomă A4.", f"{lei(O['basePriceInsigna'])} / elev", ROBES),
    "toca": ("Vestimentație de absolvire", "Toca <em>de absolvire</em>",
             f"Bentiță în {len(O['scarves'])} culori și ciucure cu medalionul anului. Capac personalizabil.", f"{lei(S['palarie'])} / buc.",
             cuts(cut("assets/img/palarie-negru.webp", "width:270px;left:0;top:70px;transform:rotate(-10deg)"),
                  cut("assets/img/palarie-albastru.webp", "width:270px;right:0;top:70px;transform:rotate(10deg)"),
                  cut("assets/img/palarie-visiniu.webp", "width:470px;left:45px;top:230px"))),
    "esarfa": ("Vestimentație de absolvire", "Eșarfa <em>personalizată</em>",
               f"Cu numele instituției și anul promoției, în {len(O['scarves'])} culori.", f"{lei(S['esarfa'])} / buc.",
               cuts(sash("#143da1", "height:480px;left:30px;top:80px;transform:rotate(-12deg)"),
                    sash("#e9cf9d", "height:480px;left:290px;top:80px;transform:rotate(12deg)"),
                    sash("#790d2d", "height:540px;left:160px;top:40px"))),
    "insigna-cocarda": ("Vestimentație de absolvire", "Insigna și <em>cocarda</em>",
                        "Cu denumirea, sigla instituției și anul promoției; cocarda are rozetă și panglici.",
                        f"de la {lei(S['insigna'])} / buc.",
                        cuts(cut("assets/img/cocarda-albastru.webp", "height:400px;right:20px;top:150px;transform:rotate(9deg)"),
                             cut("assets/img/cocarda-visiniu.webp", "height:500px;left:110px;top:50px"),
                             cut("assets/img/insigna.webp", "width:180px;left:0;top:380px;transform:rotate(-8deg)"))),
    "pachete": ("Vestimentație + album", "Ținuta și albumul, <em>într-o ofertă</em>",
                "Pachetul clasei: ținuta completă de absolvire și albumul ales.", None,
                cuts(cut("assets/img/velvet-cover.webp", "width:320px;right:10px;top:70px;transform:rotate(6deg)"),
                     cut("assets/img/roba-negru-pack.webp", "width:360px;left:0;top:200px"))),
    "foto-video": ("Foto și video", "Fotografii pentru diplomă <em>și foto-video</em>",
                   "Fotografii tip ID și fotografierea sau filmarea festivității de absolvire.",
                   f"de la {lei(min(x['price'] for x in DATA['idPhotos']))} / set", GRADUATES),
    "festivitati": ("Festivitatea de absolvire", "Festivitatea, <em>gata organizată</em>",
                    "Foto, video, sonorizare, decor cu baloane, scenă, scaune și photo corner.", None, STAGE),
    "banchete": ("Balul de absolvire", "Balul <em>de absolvire</em>",
                 "Foto și video, DJ/MC, cabină foto, video 360, decor și lumini.", None,
                 photo("assets/img/photo-wall-2.webp", 945, 630, -385, 0)),
    "premiere": ("Premiere", "Diplome, medalii <em>și plachete</em>",
                 "Diplome personalizate, medalii inscripționate, trofee și diplome de onoare în mapă de catifea.",
                 f"de la {lei(min(x['price'] for x in DATA['awards']))}",
                 cuts(cut("assets/img/lauri.webp", "width:520px;left:20px;top:110px;opacity:.55"),
                      cut("assets/img/diploma-mapa.webp", "height:470px;left:115px;top:70px;transform:rotate(-3deg);border-radius:6px"))),
    "parade": ("Parade și decoruri", "Steaguri și pancarte <em>pentru paradă</em>",
               "Steag personalizat, pancartă 50 × 35 cm și mini-banner cu suport de lemn.",
               f"de la {lei(min(x['price'] for x in DATA['parade']))}", photo("assets/img/photo-wall-2.webp", 945, 630, 0, 0)),
    "promotii": ("Oferte pentru absolvenți", "Promoțiile <em>clasei voastre</em>",
                 "Ofertele active pentru albume și vestimentația de absolvire.", None,
                 cuts(cut("assets/img/velvet-cover.webp", "width:330px;left:10px;top:70px;transform:rotate(-6deg)"),
                      cut("assets/img/palarie-visiniu.webp", "width:340px;right:0;top:330px;transform:rotate(6deg)"))),
    "despre-noi": ("Din 2002", "Despre <em>Absolvire.ro</em>",
                   "Albume, vestimentație și evenimente de absolvire pentru clase din toată România.", None, GRADUATES),
    "contact": ("Contact", "Vorbim despre <em>absolvirea clasei</em>",
                f"{C['contact']['phone']} · {C['contact']['email']}", None, STAGE),
    "cerere": ("Cererea mea", "Cererea de ofertă <em>a clasei</em>",
               "Alegeți produsele pe site și trimiteți cererea; revenim cu oferta.", None, STAGE),
    "termeni-si-conditii": ("Informații legale", "Termeni <em>și condiții</em>",
                            "Condițiile în care Absolvire.ro primește și confirmă cererile de ofertă.", None, STAGE),
    "politica-de-confidentialitate": ("Informații legale", "Politica de <em>confidențialitate</em>",
                                      "Cum folosim și protejăm datele trimise prin site.", None, STAGE),
    "404": ("Absolvire.ro", "Albume, robe și <em>festivități de absolvire</em>",
            "Pagina căutată nu există, dar restul site-ului vă așteaptă.", None, GRADUATES),
}
ALBUM_COVER_CSS = {"economy": "height:560px;left:70px;top:28px", "deluxe": "height:570px;left:90px;top:24px"}
for a in DATA["albums"]:
    CARDS[f"album-{a['id']}"] = (
        "Album de absolvire", f"Albumul <em>{escape(a['name'])}</em>",
        f"{a['size']}, {a['cover'].lower()}, {a['photos'].lower()}. Ședința foto inclusă.", f"{lei(a['price'])} / elev",
        cover(a["img"], ALBUM_COVER_CSS.get(a["id"], "width:540px;left:6px;top:36px")))

PATHS = {"index": "absolvire.ro", "404": "absolvire.ro"}

CSS = f"""
@font-face {{ font-family: Playfair; src: url({asset('assets/fonts/playfair-display.woff2')}); font-weight: 500 700; }}
@font-face {{ font-family: Playfair; src: url({asset('assets/fonts/playfair-display-italic.woff2')}); font-style: italic; font-weight: 500 600; }}
@font-face {{ font-family: Inter; src: url({asset('assets/fonts/inter.woff2')}); font-weight: 400 700; }}
* {{ box-sizing: border-box; margin: 0; }}
body {{ width: {W}px; height: {H}px; overflow: hidden; font-family: Inter, sans-serif; color: #1f1a16;
  background: radial-gradient(ellipse 55% 85% at 76% 50%, #fffdf8 0%, #faf5ec 58%, #f3ead9 100%); position: relative; }}
.text {{ position: absolute; left: 64px; top: 0; width: 560px; height: 540px; display: flex; flex-direction: column; justify-content: center; }}
.eyebrow {{ font-size: 17px; font-weight: 700; letter-spacing: .26em; text-transform: uppercase; color: #86631e; margin-bottom: 18px; }}
h1 {{ font-family: Playfair, serif; font-weight: 700; font-size: 60px; line-height: 1.03; letter-spacing: -.01em; color: #6e1129; margin-bottom: 20px; }}
h1 em {{ display: block; font-style: italic; font-weight: 500; color: #a8802e; }}
.sub {{ font-size: 23px; line-height: 1.42; color: #4a3f37; max-width: 520px; }}
.price {{ align-self: flex-start; margin-top: 26px; background: #6e1129; color: #fff; border-radius: 999px; padding: 11px 26px;
  font-size: 26px; font-weight: 700; box-shadow: 0 0 0 4px #faf5ec, 0 0 0 6px #d8bd80; }}
.foot {{ position: absolute; left: 64px; width: 540px; bottom: 40px; display: flex; align-items: center; justify-content: space-between;
  border-top: 1px solid #e7dcc8; padding-top: 18px; }}
.foot img {{ height: 38px; }}
.foot span {{ font-size: 19px; font-weight: 700; color: #6e1129; }}
.bar {{ position: absolute; left: 0; right: 0; bottom: 0; height: 8px; background: linear-gradient(90deg, #6e1129, #a8802e 50%, #6e1129); }}
.visual {{ position: absolute; right: 0; top: 0; width: 560px; height: 622px; }}
.visual.photo {{ overflow: hidden; }}
.visual.photo img {{ position: absolute; }}
.visual.photo::after {{ content: ""; position: absolute; inset: 0; background: linear-gradient(90deg, #faf5ec 0%, rgba(250, 245, 236, 0) 26%); }}
.cut {{ position: absolute; filter: drop-shadow(0 16px 20px rgba(74, 11, 27, .25)); }}
"""


def card_html(key):
    eyebrow, title, sub, price, visual = CARDS[key]
    path = PATHS.get(key, f"absolvire.ro/{key}")
    return f"""<!doctype html><html lang="ro"><head><meta charset="utf-8"><style>{CSS}</style></head><body>
{visual}
<div class="text"><p class="eyebrow">{escape(eyebrow)}</p><h1>{title}</h1><p class="sub">{escape(sub)}</p>{f'<p class="price">{escape(price)}</p>' if price else ''}</div>
<div class="foot"><img src="{asset('assets/img/logo-black.webp')}" alt=""><span>{escape(path)} →</span></div>
<div class="bar"></div>
</body></html>"""


def chrome():
    for c in (os.environ.get("CHROME"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser")):
        if c and Path(c).exists():
            return c
    sys.exit("Lipsește Google Chrome (setează CHROME=<cale>).")


def main(keys):
    if not shutil.which("ffmpeg"):
        sys.exit("Lipsește ffmpeg.")
    OUT.mkdir(parents=True, exist_ok=True)
    browser = chrome()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for key in keys:
            page, shot = tmp / f"{key}.html", tmp / f"{key}.png"
            page.write_text(card_html(key), encoding="utf8")
            subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                            f"--user-data-dir={tmp / 'profile'}", "--force-device-scale-factor=2", f"--window-size={W},{H}",
                            "--virtual-time-budget=3000", f"--screenshot={shot}", page.as_uri()],
                           check=True, capture_output=True)
            out = OUT / f"{key}.jpg"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(shot), "-vf", f"scale={W}:{H}:flags=lanczos",
                            "-q:v", "3", str(out)], check=True)
            print(f"{out.relative_to(ROOT)}  {out.stat().st_size // 1024} KB")
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    wanted = sys.argv[1:] or list(CARDS)
    unknown = [k for k in wanted if k not in CARDS]
    if unknown:
        sys.exit(f"Pagini necunoscute: {', '.join(unknown)}. Disponibile: {', '.join(CARDS)}")
    main(wanted)
