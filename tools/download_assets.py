#!/usr/bin/env python3
"""Download the genuine dcpp.net Wayback assets (content images, common skin
images, commonPrint.css, wikibits, the logo) as pristine originals via the id_
endpoint. Reads raw/assets.json. Skin monobook main.css + its images are stock
files fetched separately (see raw/skin/README.txt)."""
import json, os, time, urllib.request, urllib.error, urllib.parse

ROOT = r"D:\Projekte\dcpp-wiki-backup"
RAW  = os.path.join(ROOT, "raw")
assets = json.load(open(os.path.join(RAW, "assets.json"), encoding="utf-8"))

def fetch(url, tries=5):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (wiki archival research)"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 503, 502, 500):
                time.sleep(6 * (i + 1)); continue
            raise
        except Exception as e:
            last = e; time.sleep(5 * (i + 1))
    raise last

def save(dest, data):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(data)

def dl(local_rel, ts, orig, tag):
    dest = os.path.join(RAW, *local_rel.split("/"))
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return
    try:
        data = fetch(f"http://web.archive.org/web/{ts}id_/{orig}")
        save(dest, data)
        print(f"  ok  {len(data):7d}  {tag}  {local_rel}", flush=True)
    except Exception as e:
        print(f"  ERR {e}  {tag}  {local_rel}", flush=True)
    time.sleep(0.35)

# skin assets: /wiki/skins/<rest> -> raw/skin/<rest>
for path, meta in sorted(assets["skin"].items()):
    rest = path.split("/wiki/skins/", 1)[-1]
    dl("skin/" + rest, meta["timestamp"], meta["url"], "skin")

# content images: /wiki/images/<rest> -> raw/images/<rest>
for path, meta in sorted(assets["images"].items()):
    rest = path.split("/wiki/images/", 1)[-1]
    dl("images/" + rest, meta["timestamp"], meta["url"], "img")

# the site logo was only captured 200 after the wiki died (2015); grab it and vet later
dl("skin/logo-135.png", "20150705064654", "http://dcpp.net/wiki/logo-135.png", "logo")

print("assets done")
