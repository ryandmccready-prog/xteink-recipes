#!/usr/bin/env python3
"""Turn recipes/*.json into EPUBs and rebuild opds.xml. Run: python3 build.py"""
import json
import re
import zipfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = "https://ryandmccready-prog.github.io/xteink-recipes"
FEED = "application/atom+xml;profile=opds-catalog;kind=acquisition"
XML = '<?xml version="1.0" encoding="utf-8"?>\n'


FRACTIONS = {"⅛": 1/8, "¼": 1/4, "⅓": 1/3, "⅜": 3/8, "½": 1/2, "⅝": 5/8, "⅔": 2/3, "¾": 3/4, "⅞": 7/8}
NUMBER = re.compile(r"(\d+(?:\.\d+)?)?([⅛¼⅓⅜½⅝⅔¾⅞])?")


def times(text, x):
    """Multiply every number in text, showing the nearest cooking fraction."""
    def one(m):
        if not m.group():
            return ""
        n = (float(m[1] or 0) + FRACTIONS.get(m[2], 0)) * x
        whole = int(n + 1e-6)
        part = min([("", 0), ("+", 1), *FRACTIONS.items()], key=lambda f: abs(f[1] - (n - whole)))[0]
        if part == "+":
            whole, part = whole + 1, ""
        return (str(whole) if whole or not part else "") + part
    return NUMBER.sub(one, text)


def scale_item(item, x):
    """Scale the leading grams and anything in parentheses."""
    def grams(m):
        n = float(m[1]) * x
        n = int(n + 0.5) if n >= 10 else int(n * 2 + 0.5) / 2
        return f"{n:g} g "
    item = re.sub(r"^([\d.]+) g ", grams, item)
    return re.sub(r"\(.*?\)", lambda m: times(m.group(), x), item)


def scaled(r, x):
    """Copy of a recipe at x times the size. Text in {braces} is scaled everywhere else."""
    def walk(v):
        if isinstance(v, str):
            return re.sub(r"\{(.*?)\}", lambda m: times(m[1], x), v)
        if isinstance(v, list):
            return [walk(i) for i in v]
        return {k: walk(i) for k, i in v.items()} if isinstance(v, dict) else v
    out = walk(r)
    out["title"] = f'{r["title"]} {x:g}x'
    out["ingredients"] = [[g, [scale_item(i, x) for i in items]] for g, items in r["ingredients"]]
    out["steps"] = [[n, [scale_item(i, x) for i in items], walk(t)] for n, items, t in r["steps"]]
    return out


def expand(slug, r):
    """One entry per size in "scales". Recipes without it are left as they are."""
    if not r.get("scales"):
        return [(slug, r)]
    return [(slug if x == 1 else f"{slug}-{x:g}x".replace(".", "-"), scaled(r, x)) for x in r["scales"]]


def bullets(items):
    return "<ul>" + "".join(f"<li>{escape(i)}</li>" for i in items) + "</ul>" if items else ""


def table(items):
    """Ingredients as amount | name. Lines without a gram amount get 'as needed'."""
    rows = []
    for i in items:
        m = re.match(r"([\d.]+ g) (.+)", i)
        amount, name = m.groups() if m else ("as needed", i)
        rows.append(f"<tr><td><b>{escape(amount)}</b> </td><td>{escape(name)}</td></tr>")
    return "<table>" + "".join(rows) + "</table>"


def section(title, items, note=""):
    if not items:
        return ""
    return f"<h2>{escape(title)}</h2>{bullets(items)}" + (f"<p>{escape(note)}</p>" if note else "")


def pages(r):
    """Return (name, html) pairs. Each is its own file, so each starts on a fresh screen."""
    out = [("Overview", f'<h1>{escape(r["title"])}</h1>' + bullets(r.get("glance"))
            + section("Heads up", r.get("heads_up")))]
    if r.get("plan"):
        out.append(("Timeline", section("Timeline", r["plan"], r.get("plan_note", ""))))
    out.append(("Ingredients", "<h2>Ingredients</h2>" + "".join(
        (f"<h3>{escape(g)}</h3>" if g else "") + table(items) for g, items in r["ingredients"])))
    if r.get("gear"):
        out.append(("Gear", section("Gear", r["gear"])))
    for n, (name, items, text) in enumerate(r["steps"], 1):
        out.append((f"{n}. {name}", f"<h2>{n}. {escape(name)}</h2>{bullets(items)}"
                    + "".join(f"<p>{escape(p)}</p>" for p in text)))
    end = section("Notes", r.get("notes"))
    if r.get("source"):
        end += f'<p>Adapted from {escape(r["source_name"])}: {escape(r["source"])}</p>'
    if end:
        out.append(("Notes", end))
    return out


def write_epub(slug, r):
    t, uid = escape(r["title"]), f"xteink-{slug}"
    parts = [(f"p{i:02}", escape(name), body) for i, (name, body) in enumerate(pages(r))]
    items = "".join(f'<item id="{i}" href="{i}.xhtml" media-type="application/xhtml+xml"/>' for i, _, _ in parts)
    spine = "".join(f'<itemref idref="{i}"/>' for i, _, _ in parts)
    toc = "".join(f'<li><a href="{i}.xhtml">{name}</a></li>' for i, name, _ in parts)
    nav = "".join(f'<navPoint id="n{k}" playOrder="{k}"><navLabel><text>{name}</text></navLabel><content src="{i}.xhtml"/></navPoint>'
                  for k, (i, name, _) in enumerate(parts, 1))
    files = {
        "mimetype": "application/epub+zip",  # must be first and uncompressed
        "META-INF/container.xml": f'{XML}<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
        "OEBPS/content.opf": f'{XML}<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">{uid}</dc:identifier><dc:title>{t}</dc:title><dc:language>en</dc:language><dc:creator>Recipes</dc:creator><meta property="dcterms:modified">{r["added"]}</meta></metadata><manifest>{items}<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/></manifest><spine toc="ncx">{spine}</spine></package>',
        "OEBPS/nav.xhtml": f'{XML}<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>{t}</title></head><body><nav epub:type="toc"><ol>{toc}</ol></nav></body></html>',
        "OEBPS/toc.ncx": f'{XML}<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="{uid}"/></head><docTitle><text>{t}</text></docTitle><navMap>{nav}</navMap></ncx>',
    }
    for i, name, body in parts:
        files[f"OEBPS/{i}.xhtml"] = f'{XML}<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{name}</title></head><body>{body}</body></html>'
    with zipfile.ZipFile(ROOT / f"{slug}.epub", "w") as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name)  # fixed date, so unchanged recipes stay unchanged
            info.compress_type = zipfile.ZIP_STORED if name == "mimetype" else zipfile.ZIP_DEFLATED
            z.writestr(info, data)


def main():
    recipes = [(p.stem, json.loads(p.read_text("utf-8"))) for p in (ROOT / "recipes").glob("*.json")]
    recipes.sort(key=lambda x: x[1]["added"], reverse=True)
    recipes = [e for slug, r in recipes for e in expand(slug, r)]
    out = [f'{XML}<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opds="http://opds-spec.org/2010/catalog">',
           "<id>urn:xteink-recipes</id>", "<title>Recipes</title>",
           f'<updated>{recipes[0][1]["added"]}</updated>', "<author><name>Recipes</name></author>",
           f'<link rel="self" href="{BASE}/opds.xml" type="{FEED}"/>',
           f'<link rel="start" href="{BASE}/opds.xml" type="{FEED}"/>']
    for slug, r in recipes:
        write_epub(slug, r)
        out += ["<entry>", f'<title>{escape(r["title"])}</title>', f"<id>urn:xteink-recipes:{slug}</id>",
                f'<updated>{r["added"]}</updated>', "<author><name>Recipes</name></author>",
                f'<link rel="http://opds-spec.org/acquisition" href="{BASE}/{slug}.epub" type="application/epub+zip"/>',
                "</entry>"]
    (ROOT / "opds.xml").write_text("\n".join(out + ["</feed>", ""]), "utf-8")
    print(f"Built {len(recipes)} files")


if __name__ == "__main__":
    main()
