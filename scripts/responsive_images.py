"""Imagini responsive (unealtă de dezvoltare, nu rulează în pipeline).

Pentru fiecare imagine mare folosită direct în paginile generate (și pentru imaginile albumelor din
data.js, pe care app.js le afișează ca miniaturi):
1. creează variantele mai mici <nume>-480.webp și <nume>-800.webp (cu `cwebp`), plus miniaturile
   <nume>-240.webp pentru imaginile afișate în butoanele de alegere (thumb_images) și <nume>-400/-560.webp
   pentru coperțile din studioul albumelor (stage_images);
2. măsoară în Chrome (fără interfață) lățimea afișată pe telefon (412 px) și pe desktop (1350 și 1920 px)
   și scrie rezultatul în _src/image_sizes.json.

_src/build.py adaugă apoi `srcset` și `sizes` pe toate <img> care au variante, ca fiecare ecran să
descarce doar imaginea de care are nevoie.

Rulare (după python3 _src/build.py), apoi build-ul din nou:
    python3 scripts/responsive_images.py [--chrome /cale/spre/chrome]
"""
from pathlib import Path
import argparse
import functools
import http.server
import json
import re
import shutil
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent))
from image_info import image_size  # noqa: E402
from seo import ROOT, SRC  # noqa: E402

WIDTHS = (480, 800, 1200)    # lățimile variantelor
MIN_WIDTH = 600              # imaginile mai înguste nu primesc variante
THUMB = 240                  # miniaturile din butoanele de alegere (app.js: small() → <nume>-240.webp)
STAGE = (400, 560)           # coperțile din studioul albumelor: pe telefon se afișează la ~400–500 px reali
VIEWPORTS = {"m": 412, "d": 1350, "w": 1920}
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
VARIANT = re.compile(r"-(?:%s)\.webp$" % "|".join(map(str, WIDTHS + STAGE + (THUMB,))))

MEASURE = """<!doctype html><meta charset="utf-8"><body style="margin:0">
<pre id="out"></pre><script>
const vps = %s, page = new URLSearchParams(location.search).get("p"), res = {};
let left = Object.keys(vps).length;
for (const [k, w] of Object.entries(vps)) {
  const f = document.createElement("iframe");
  f.style.cssText = `width:${w}px;height:1000px;border:0;display:block`;
  f.src = page;
  f.onload = () => setTimeout(() => {
    for (const img of f.contentDocument.querySelectorAll("img[src^='assets/img/']")) {
      const src = img.getAttribute("src"), x = img.getBoundingClientRect().width;
      if (!x) continue;
      res[src] = res[src] || {};
      res[src][k] = Math.max(res[src][k] || 0, Math.ceil(x));
    }
    if (!--left) document.getElementById("out").textContent = JSON.stringify(res);
  }, 300);
  document.body.appendChild(f);
}
</script>"""


def used_images():
    """Imaginile din <img src> ale paginilor generate (nu și cele adăugate doar de scripturi)."""
    out = set()
    for page in ROOT.glob("*.html"):
        out |= set(re.findall(r'<img [^>]*src="(assets/img/[^"]+\.webp)"', page.read_text(encoding="utf8")))
    return sorted(x for x in out if not VARIANT.search(x))


def site_data():
    return json.loads(subprocess.check_output([
        "node", "-e", "global.window={};require(process.argv[1]);process.stdout.write(JSON.stringify(window.ABS))",
        str(ROOT / "assets/js/data.js")]))


def album_images(data=None):
    """Imaginile albumelor din data.js (copertă, opțiuni de copertă, interior)."""
    out = set()
    for a in (data or site_data())["albums"]:
        out.add(a["img"])
        for key in ("options", "options2", "interior"):
            out |= {x["img"] for x in a.get(key) or [] if x.get("img")}
    return sorted(out)


def thumb_images():
    """Imaginile afișate și ca miniaturi de 50–100 px, care primesc <nume>-240.webp: imaginile albumelor
    (galeria studioului, mostrele de copertă), robele și tocile din butoanele de culoare, cocardele în
    toate culorile, insigna, laurii de pe eșarfă și miniaturile din „Ce include ținuta”."""
    data = site_data()
    out = set(album_images(data))
    o = data["outfit"]
    for r in o["robes"]:
        out |= {r[k] for k in ("img", "hat", "hatPers") if r.get(k)}
    out |= {f"assets/img/cocarda-{s['id']}.webp" for s in o["scarves"] + o.get("extraRosettes", [])}
    out |= {o["insignaImg"], "assets/img/lauri.webp", "assets/img/roba-visiniu-pack.webp",
            "assets/img/esarfa-alba.webp", "assets/img/diploma-a4.webp"}
    return sorted(x for x in out if (ROOT / x).is_file())


def stage_images(data=None):
    """Imaginile cu care pornește studioul fiecărui album (coperta sau prima opțiune), celelalte coperți din
    opțiuni și straturile de recolorare (Velvet): sunt imaginea principală (LCP) a paginii, deci primesc și
    variantele STAGE (app.js alege stratul de recolorare în aceeași lățime ca coperta de pe ecran)."""
    out = set()
    for a in (data or site_data())["albums"]:
        out.add(a["img"])
        out |= {x["img"] for x in a.get("options") or [] if x.get("img")}
        out |= set((a.get("recolor") or {}).values())
    return sorted(out)


def make_variants(images, thumbs):
    """Variante -480/-800 pentru imaginile mari; imaginile albumelor primesc mereu -480 și toate
    miniaturile (`thumbs`) primesc -240."""
    albums, stage = set(album_images()), set(stage_images())
    if not shutil.which("cwebp"):
        sys.exit("Lipsește cwebp (brew install webp).")
    made = 0

    def encode(path, target, width):
        nonlocal made
        if not target.exists():
            subprocess.run(["cwebp", "-quiet", "-q", "78", "-m", "6", "-alpha_q", "100", "-resize", str(width), "0",
                            str(path), "-o", str(target)], check=True)
            made += 1

    for src in sorted(set(images) | set(thumbs) | stage):
        path = ROOT / src
        w, _ = image_size(path)
        for vw in WIDTHS:
            target = path.with_name(f"{path.stem}-{vw}.webp")
            if w >= MIN_WIDTH and vw < w * 0.9:
                encode(path, target, vw)
            elif vw == 480 and src in albums:
                encode(path, target, min(480, w))  # varianta mică a imaginilor de album, chiar dacă imaginea e mică
        if src in thumbs:
            encode(path, path.with_name(f"{path.stem}-{THUMB}.webp"), min(THUMB, w))
        if src in stage:
            for vw in STAGE:
                if vw < w * 0.9:
                    encode(path, path.with_name(f"{path.stem}-{vw}.webp"), vw)
    print(f"Variante noi: {made}")


def measure(chrome):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def handle(self):  # Chrome anulează des cereri de imagini în timpul măsurării: nu e o eroare
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):
            if self.path.startswith("/__measure.html"):
                body = (MEASURE % json.dumps(VIEWPORTS)).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    sizes = {}
    try:
        for page in sorted(ROOT.glob("*.html")):
            dom = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=2000,1100",
                                  "--virtual-time-budget=8000", "--dump-dom",
                                  f"http://127.0.0.1:{port}/__measure.html?p={page.name}"],
                                 capture_output=True, text=True, timeout=120).stdout
            m = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)
            if not m or not m.group(1).strip():
                print("  fără măsurători:", page.name)
                continue
            for src, v in json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&")).items():
                cur = sizes.setdefault(src, {})
                for k, x in v.items():
                    cur[k] = max(cur.get(k, 0), x)
    finally:
        server.shutdown()
    out = {}
    for src, v in sorted(sizes.items()):
        mob = min(100, -(-v.get("m", VIEWPORTS["m"]) * 100 // VIEWPORTS["m"]))   # % din lățimea ecranului
        d, w = v.get("d", 0), v.get("w", 0)
        desk = max(d, w) or VIEWPORTS["w"]                                        # px pe desktop
        # laptop (până la 1350 px) separat de ecranele late, dacă imaginea e mult mai mică acolo
        mid = f"(max-width: {VIEWPORTS['d']}px) {d}px, " if d and d < desk * 0.85 else ""
        out[src] = f"(max-width: 760px) {mob}vw, {mid}{desk}px"
    (SRC / "image_sizes.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    print(f"Dimensiuni măsurate pentru {len(out)} imagini → _src/image_sizes.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--chrome", default=CHROME)
    ap.add_argument("--no-measure", action="store_true", help="doar variantele noi, fără măsurarea în Chrome")
    args = ap.parse_args()
    make_variants(used_images(), set(thumb_images()))
    if not args.no_measure:
        measure(args.chrome)
