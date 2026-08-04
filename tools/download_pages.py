#!/usr/bin/env python3
"""Download the best-200 captures of DCppWiki pages as pristine originals via the
Wayback id_ endpoint. Reads raw/manifest.json, writes raw/wiki/*.html and
raw/filemap.json. Resumable: existing files are skipped."""
import json, os, time, urllib.request, urllib.error

ROOT = r"D:\Projekte\dcpp-wiki-backup"
RAW  = os.path.join(ROOT, "raw")
OUT  = os.path.join(RAW, "wiki")
os.makedirs(OUT, exist_ok=True)
manifest = json.load(open(os.path.join(RAW, "manifest.json"), encoding="utf-8"))

BAD = '<>:"/\\|?*'
def safe(name):
    return "".join("_" if c in BAD else c for c in name)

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

groups = ["articles", "categories", "meta", "files"]
filemap = {}
if os.path.exists(os.path.join(RAW, "filemap.json")):
    filemap = json.load(open(os.path.join(RAW, "filemap.json"), encoding="utf-8"))
errors = []
n = 0
total = sum(len(manifest[g]) for g in groups)
for group in groups:
    for name, meta in sorted(manifest[group].items()):
        n += 1
        ts, orig = meta["timestamp"], meta["url"]
        fn = safe(name) + ".html"
        dest = os.path.join(OUT, fn)
        if name in filemap and os.path.exists(dest) and os.path.getsize(dest) > 0:
            continue
        url = f"http://web.archive.org/web/{ts}id_/{orig}"
        try:
            data = fetch(url)
            with open(dest, "wb") as f:
                f.write(data)
            filemap[name] = {"file": fn, "timestamp": ts, "url": orig,
                             "group": group, "bytes": len(data)}
            print(f"  [{n}/{total}] ok  {len(data):6d}  {fn}", flush=True)
        except urllib.error.HTTPError as e:
            errors.append((name, e.code)); print(f"  [{n}/{total}] ERR {e.code}  {fn}", flush=True)
        except Exception as e:
            errors.append((name, str(e))); print(f"  [{n}/{total}] ERR {e}  {fn}", flush=True)
        # periodic checkpoint
        if n % 25 == 0:
            json.dump(filemap, open(os.path.join(RAW, "filemap.json"), "w", encoding="utf-8"),
                      indent=1, ensure_ascii=False)
        time.sleep(0.35)

json.dump(filemap, open(os.path.join(RAW, "filemap.json"), "w", encoding="utf-8"),
          indent=1, ensure_ascii=False)
print(f"\ndownloaded {len(filemap)} pages, {len(errors)} errors")
if errors:
    print("errors:", errors[:40])
