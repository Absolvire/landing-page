"""Micșorare la build, fără dependențe externe.

- strip_js: scoate comentariile și indentarea din JavaScript, în afara șirurilor, a șabloanelor `...`
  și a expresiilor regulate. Rândurile rămân (fără riscuri de inserare automată a „;”), doar cele goale
  dispar; conținutul șabloanelor (HTML-ul generat de app.js) rămâne neschimbat.
- purge_css: pentru o pagină, scoate regulile CSS care folosesc clase ce nu apar nici în pagină, nici
  în JavaScript (unde app.js poate adăuga clase). Ce nu poate fi verificat sigur rămâne.
"""
import re

_REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^")
_REGEX_KEYWORDS = {"return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw",
                   "case", "do", "else", "yield", "await"}


def strip_js(src):
    out = []
    i, n = 0, len(src)
    stack = []            # adâncimea acoladelor din fiecare ${ ... } deschis într-un șablon
    in_template = False
    last, last_word = "", ""
    line_start = True

    def emit(s):
        out.append(s)

    while i < n:
        c = src[i]
        if in_template:
            if c == "\\":
                emit(src[i:i + 2]); i += 2
            elif c == "`":
                emit(c); i += 1; in_template = False; last = "`"
            elif src.startswith("${", i):
                emit("${"); i += 2; stack.append(0); in_template = False; last = "{"
            else:
                emit(c); i += 1
            continue
        if c == "\n":
            while out and out[-1] == " ":
                out.pop()
            if out and out[-1] != "\n":
                emit("\n")
            line_start = True; i += 1
            continue
        if c in " \t\r":
            if not line_start and out and out[-1] not in " \n":
                emit(" ")
            i += 1
            continue
        line_start = False
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            assert j >= 0, "comentariu neînchis"
            emit("\n" if "\n" in src[i:j] else " ")
            i = j + 2
            continue
        if c in "'\"":
            j = i + 1
            while src[j] != c:
                assert src[j] != "\n", "șir neînchis"
                j += 2 if src[j] == "\\" else 1
            emit(src[i:j + 1]); i = j + 1; last = c
            continue
        if c == "`":
            emit(c); i += 1; in_template = True
            continue
        if c == "/" and (last in _REGEX_AFTER or last == "" or last_word in _REGEX_KEYWORDS):
            j, in_class = i + 1, False
            while True:
                ch = src[j]
                assert ch != "\n", "expresie regulată neînchisă"
                if ch == "\\":
                    j += 2; continue
                if ch == "[":
                    in_class = True
                elif ch == "]":
                    in_class = False
                elif ch == "/" and not in_class:
                    break
                j += 1
            j += 1
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            emit(src[i:j]); i = j; last, last_word = "/", ""
            continue
        if c.isalnum() or c in "_$":
            j = i
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            word = src[i:j]
            emit(word); i = j; last, last_word = "a", word
            continue
        if c == "{" and stack:
            stack[-1] += 1
        elif c == "}" and stack:
            if stack[-1] == 0:
                stack.pop(); emit("}"); i += 1; in_template = True
                continue
            stack[-1] -= 1
        emit(c); i += 1; last, last_word = c, ""
    assert not in_template and not stack, "șablon neînchis"
    return "".join(out).strip() + "\n"


# ------------------------------------------------------------------ CSS
def _blocks(css):
    """(prelude, conținut) pentru fiecare bloc de la nivelul curent."""
    i, n = 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            break
        depth, k = 1, j + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        yield css[i:j].strip(), css[j + 1:k - 1]
        i = k


def _split_selectors(prelude):
    parts, depth, cur = [], 0, ""
    for ch in prelude:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            parts.append(cur.strip()); cur = ""
        else:
            cur += ch
    parts.append(cur.strip())
    return parts


def _may_match(selector, used, prefixes):
    s = re.sub(r"\[[^\]]*\]", "", selector)                       # [atribute] (pot conține „.”)
    s = re.sub(r":(?:not|has|is|where)\((?:[^()]|\([^()]*\))*\)", "", s)  # nu putem decide sigur
    for cls in re.findall(r"\.(-?[_a-zA-Z][\w-]*)", s):
        if cls not in used and not cls.startswith(prefixes):
            return False
    return True


def used_tokens(html, js):
    """Clasele din pagină + orice cuvânt din JavaScript (app.js poate adăuga clase oricând)."""
    used = set()
    for value in re.findall(r'class="([^"]*)"', html):
        used.update(value.split())
    used.update(re.findall(r"[\w-]+", js))
    prefixes = tuple(sorted(set(re.findall(r"([A-Za-z][\w-]*-)\$\{", js))))  # ex. `mode-${it.mode}`
    return used, prefixes


def purge_css(css, used, prefixes=()):
    out = []
    for prelude, body in _blocks(css):
        if prelude.startswith(("@media", "@supports")):
            inner = purge_css(body, used, prefixes)
            if inner:
                out.append(f"{prelude}{{{inner}}}")
        elif prelude.startswith("@"):
            out.append(f"{prelude}{{{body}}}")
        else:
            keep = [s for s in _split_selectors(prelude) if _may_match(s, used, prefixes)]
            if keep:
                out.append(f"{','.join(keep)}{{{body}}}")
    return "".join(out)
