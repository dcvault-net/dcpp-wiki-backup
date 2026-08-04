#!/usr/bin/env python3
"""Build a download manifest for the dcpp.net DCppWiki (MonoBook MediaWiki ~1.6)
from Wayback CDX data. Picks the NEWEST status-200 capture per page/asset within
the content era, and splits pages, images and CSS into groups.

Input:  tools/cdx_era.txt  (CDX rows "original timestamp", status 200, 2005-2008)
Output: raw/manifest.json  (pages by group) and raw/assets.json (images + css)

dcpp.net uses the /wiki/index.php/<Name> article path and loads site CSS through
action=raw MediaWiki pages, so both need special handling vs a plain /wiki/ wiki.
"""
import json, os, re, urllib.parse, collections

ROOT = r"D:\Projekte\dcpp-wiki-backup"
CDX  = os.path.join(ROOT, "tools", "cdx_era.txt")
RAW  = os.path.join(ROOT, "raw")
os.makedirs(RAW, exist_ok=True)

# namespaces we treat as "meta" content pages (downloaded, minus Special: which is dynamic)
META_NS = ("User_talk:", "Talk:", "DCppWiki_talk:", "DCppWiki:", "Help_talk:", "Help:",
           "Template_talk:", "Template:", "MediaWiki_talk:", "MediaWiki:",
           "Category_talk:", "Image_talk:", "User:")
SKIP_NS = ("Special:",)   # dynamic pages, never real content

def newest(store, key, ts, url):
    if key not in store or ts > store[key][0]:
        store[key] = (ts, url)

pages = {}          # name -> (ts, url)
content_images = {} # "/wiki/images/..path.." -> (ts, url)
skin_assets = {}    # "/wiki/skins/..path.." or logo -> (ts, url)
css_raw = {}        # css id (common|monobook|gen) -> (ts, url)
special_seen = collections.Counter()

for line in open(CDX, encoding="utf-8", errors="replace"):
    parts = line.split()
    if len(parts) < 2:
        continue
    orig, ts = parts[0], parts[1]
    pr = urllib.parse.urlparse(orig)
    path = pr.path
    q = pr.query

    # --- site CSS delivered via action=raw index.php pages ---
    if "action=raw" in q and ("gen=css" in q or "ctype=text/css" in q or ".css" in q.lower()):
        qs = urllib.parse.parse_qs(q)
        title = (qs.get("title") or [""])[0]
        if title == "MediaWiki:Common.css":
            newest(css_raw, "common", ts, orig)
        elif title == "MediaWiki:Monobook.css":
            newest(css_raw, "monobook_site", ts, orig)
        elif "gen=css" in q:
            newest(css_raw, "gen", ts, orig)
        continue

    # --- skin static assets (monobook main.css, common images, etc.) ---
    if path.startswith("/wiki/skins/"):
        newest(skin_assets, urllib.parse.unquote(path), ts, orig)
        continue

    # --- the site logo ---
    if re.match(r"/wiki/logo[-\w]*\.(png|gif|jpg)$", path, re.I):
        newest(skin_assets, urllib.parse.unquote(path), ts, orig)
        continue

    # --- uploaded content images ---
    if path.startswith("/wiki/images/"):
        newest(content_images, urllib.parse.unquote(path), ts, orig)
        continue

    # --- wiki pages ---
    name = None
    m = re.match(r"/wiki/index\.php/(.+)$", path)
    if m:
        name = urllib.parse.unquote(m.group(1))
    elif path in ("/wiki/index.php", "/wiki/", "/wiki") and q:
        qs = urllib.parse.parse_qs(q)
        # a plain ?title=Name view (no action / oldid / printable) is a page
        if "title" in qs and not any(k in qs for k in ("action", "oldid", "printable", "diff", "redlink")):
            name = qs["title"][0]
    if name is None:
        continue
    name = name.split("#")[0]
    if name.endswith(".html"):
        name = name[:-5]
    name = name.replace(" ", "_")
    if not name:
        name = "Main_Page"
    if name.startswith(SKIP_NS):
        special_seen[name.split(":")[0]] += 1
        continue
    newest(pages, name, ts, orig)

# categorize pages
articles, categories, files, meta = {}, {}, {}, {}
for name, (ts, url) in pages.items():
    if name.startswith(("Image:", "File:")):
        files[name] = {"timestamp": ts, "url": url}
    elif name.startswith("Category:"):
        categories[name] = {"timestamp": ts, "url": url}
    elif name.startswith(META_NS):
        meta[name] = {"timestamp": ts, "url": url}
    else:
        articles[name] = {"timestamp": ts, "url": url}

manifest = {"articles": articles, "categories": categories, "files": files, "meta": meta}
assets = {
    "css": {k: {"timestamp": v[0], "url": v[1]} for k, v in css_raw.items()},
    "skin": {k: {"timestamp": v[0], "url": v[1]} for k, v in skin_assets.items()},
    "images": {k: {"timestamp": v[0], "url": v[1]} for k, v in content_images.items()},
}
json.dump(manifest, open(os.path.join(RAW, "manifest.json"), "w", encoding="utf-8"),
          indent=1, ensure_ascii=False)
json.dump(assets, open(os.path.join(RAW, "assets.json"), "w", encoding="utf-8"),
          indent=1, ensure_ascii=False)

print(f"articles   : {len(articles)}")
print(f"categories : {len(categories)}")
print(f"Image pages: {len(files)}")
print(f"meta ns     : {len(meta)}")
print(f"  -> " + ", ".join(f"{k}:{v}" for k, v in
      sorted(collections.Counter(n.split(':')[0] for n in meta).items())))
print(f"content imgs: {len(content_images)}")
print(f"skin assets : {len(skin_assets)}")
print(f"site css    : {sorted(css_raw)}")
print(f"skipped Special: {dict(special_seen)}")
print(f"\nmanifest.json + assets.json written to {RAW}")
