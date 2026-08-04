#!/usr/bin/env python3
"""Reconstruct the dcpp.net DCppWiki as a static site keeping the original
MediaWiki MonoBook skin. Reads raw/wiki/*.html (pristine Wayback captures) and
the skin/image assets in raw/, writes the deliverable to site/.

- stock MonoBook main.css + its images (raw/skin/monobook, see raw/skin/README)
- genuine dcpp commonPrint.css, common images and uploaded content images
- internal /wiki/index.php/<Name> links resolve to local pages; links to pages
  the archive never captured go red and inert; a footer note explains all this.
"""
import os, re, json, shutil, urllib.parse, collections
from bs4 import BeautifulSoup, Comment

ROOT = r"D:\Projekte\dcpp-wiki-backup"
RAW  = os.path.join(ROOT, "raw")
SITE = os.path.join(ROOT, "site")
WIKI = os.path.join(RAW, "wiki")
TOOLS = os.path.dirname(os.path.abspath(__file__))

filemap = json.load(open(os.path.join(RAW, "filemap.json"), encoding="utf-8"))
name2file = {name: meta["file"] for name, meta in filemap.items()}
name2file["Main_Page"] = "index.html"

# MediaWiki titles are case-sensitive after the first letter, so a static site on
# a case-insensitive host cannot keep two files that differ only in case. Collapse
# each collision onto one canonical file (prefer the larger page) and route the
# other name(s) to it.
_groups = collections.defaultdict(list)
for _nm, _meta in filemap.items():
    _groups[_meta["file"].lower()].append(_nm)
write_names = set(filemap)
for _low, _names in _groups.items():
    if len(_names) == 1:
        continue
    _winner = max(_names, key=lambda n: filemap[n].get("bytes", 0))
    _win_file = filemap[_winner]["file"]
    for _nm in _names:
        name2file[_nm] = _win_file
        if _nm != _winner:
            write_names.discard(_nm)

# collapse Wayback double-encoding duplicates (e.g. "%24Key" -> "$Key")
for _nm in list(write_names):
    _dec = _nm
    for _ in range(3):
        _d2 = urllib.parse.unquote(_dec)
        if _d2 == _dec:
            break
        _dec = _d2
    if _dec != _nm and _dec in name2file and _dec in write_names:
        name2file[_nm] = name2file[_dec]
        write_names.discard(_nm)

lower2name = {k.lower(): k for k in name2file}

ARCHIVE_NOTE = (
    'This is a static archive of the <b>DCppWiki</b> (dcpp.net/wiki), the DC++ '
    'project wiki and NMDC protocol reference. It was reconstructed from '
    '<a href="https://web.archive.org/">Internet Archive</a> snapshots of 2005 to '
    '2007, each page taken from its last good capture. Links to pages the archive '
    'never captured are shown <span style="color:#ba0000">red</span> and cannot be '
    'opened. The MonoBook skin CSS is the stock MediaWiki 1.6 file, since dcpp.net’s '
    'own copy was not archived.'
)

def resolve_page(target):
    t = urllib.parse.unquote(target).replace(" ", "_")
    if t in name2file:
        return name2file[t]
    if t.lower() in lower2name:
        return name2file[lower2name[t.lower()]]
    return None

def page_href(tgt, frag=""):
    """Clean local URL for a resolved target file (Main_Page -> /)."""
    if tgt == "index.html":
        h = "/"
    elif tgt.endswith(".html"):
        h = "/" + tgt[:-5]
    else:
        h = "/" + tgt
    return h + (("#" + frag) if frag else "")

# ---- assets present on disk (populated after copytree, below) ----
present_assets = set()
def refresh_assets():
    present_assets.clear()
    for base in ("skin", "images"):
        root_dir = os.path.join(SITE, base)
        if not os.path.isdir(root_dir):
            continue
        for r, _, files in os.walk(root_dir):
            for f in files:
                rel = os.path.relpath(os.path.join(r, f), SITE).replace("\\", "/")
                present_assets.add("/" + urllib.parse.unquote(rel))

def map_asset(src):
    p = urllib.parse.unquote(urllib.parse.urlparse(src).path)
    if p.startswith("/wiki/skins/"):
        cand = "/skin/" + p[len("/wiki/skins/"):]
    elif p.startswith("/wiki/images/"):
        cand = "/images/" + p[len("/wiki/images/"):]
    elif re.match(r"/wiki/logo[-\w]*\.(png|gif|jpg)$", p, re.I):
        cand = "/skin/logo-135.png"
    else:
        return None
    return cand if cand in present_assets else None

stats = collections.Counter()
search_docs = []

def in_content(el):
    p = el
    while p is not None:
        if getattr(p, "get", None) and p.get("id") == "bodyContent":
            return True
        p = p.parent
    return False

def process(path, name, out_name, logo_href):
    soup = BeautifulSoup(open(path, encoding="utf-8", errors="replace").read(), "html.parser")
    head = soup.head
    if head is None:
        return False

    # drop scripts, original stylesheets/imports, favicon/search links, base
    for s in soup.find_all("script"):
        s.decompose()
    for st in head.find_all("style"):
        st.decompose()
    for l in head.find_all("link"):
        rel = " ".join(l.get("rel") or [])
        if any(k in rel for k in ("stylesheet", "icon", "search", "alternate")):
            l.decompose()
    for b in head.find_all("base"):
        b.decompose()
    for c in head.find_all(string=lambda s: isinstance(s, Comment)):
        if "skins/" in c or "IEFixes" in c:   # dead IE-conditional CSS/JS refs
            c.extract()

    # inject local MonoBook stylesheets in original load order
    css_chain = [("skin/monobook/main.css", "screen"),
                 ("skin/common/commonPrint.css", "print"),
                 ("overrides.css", "all")]
    for href, media in css_chain:
        if not os.path.exists(os.path.join(SITE, *href.split("/"))):
            continue
        link = soup.new_tag("link", rel="stylesheet", href="/" + href)
        link["media"] = media
        head.append(link)

    # logo (MonoBook #p-logo a background-image)
    logo_li = soup.find(id="p-logo")
    logo = logo_li.find("a") if logo_li else None
    if logo:
        st = logo.get("style", "")
        if logo_href:
            st = re.sub(r'url\((?:https?:)?[^)]*\)', f'url({logo_href})', st)
        else:
            st = re.sub(r'background-image\s*:\s*url\([^)]*\)\s*;?', '', st)
        logo["style"] = st
        logo["href"] = "/"
        logo.attrs.pop("title", None)

    body_content = soup.find(id="bodyContent")

    # drop the inert [edit] section links (no editing in a static archive)
    for es in soup.find_all(class_="editsection"):
        es.decompose()

    # add an "All pages" entry to the sidebar navigation (our generated index)
    nav_ul = soup.find(id="p-navigation")
    nav_ul = nav_ul.find("ul") if nav_ul else None
    if nav_ul is not None and not soup.find(id="n-allpages"):
        li = soup.new_tag("li"); li["id"] = "n-allpages"
        ana = soup.new_tag("a"); ana["href"] = "/Special_Allpages"; ana.string = "All pages"
        li.append(ana); nav_ul.append(li)

    # images
    for img in list(soup.find_all("img")):
        src = img.get("src", "")
        loc = map_asset(src) if src.startswith(("/wiki/", "//web.archive")) or src.startswith("http") else None
        if src.startswith("/wiki/"):
            if loc:
                img["src"] = loc
                img.attrs.pop("srcset", None)
                stats["img_ok"] += 1
            elif in_content(img):
                alt = (img.get("alt") or "").strip()
                span = soup.new_tag("span"); span["class"] = "noimg"
                span["title"] = "Image not archived"
                span.string = alt if alt else "\u25a2"
                img.replace_with(span); stats["img_missing"] += 1
            else:
                img.decompose(); stats["img_chrome_dropped"] += 1
        elif src.startswith("http") or src.startswith("//"):
            img.decompose()  # offsite / wayback pixels

    # image links: keep the <img>/placeholder, drop the dead File: link wrapper
    for a in soup.find_all("a", class_="image"):
        a.replace_with(*a.contents)

    # links
    def clear_tab_new(anchor):
        li = anchor.find_parent("li")
        if li and li.get("class"):
            li["class"] = [c for c in li["class"] if c != "new"]

    def make_inert(a, tip, chrome=False):
        # chrome = a dead MediaWiki feature (Special:/edit/history/login): muted grey.
        # otherwise = a content page the archive never captured: red.
        a["href"] = "#"
        a["class"] = (a.get("class") or []) + (["disabled-chrome"] if chrome else ["archived-inert"])
        a["title"] = tip
        stats["link_chrome" if chrome else "link_inert"] += 1

    for a in soup.find_all("a", href=True):
        href = a["href"].replace("&amp;", "&")
        if href.startswith("/wiki/index.php/"):
            rest = href[len("/wiki/index.php/"):]; frag = ""
            if "#" in rest:
                rest, frag = rest.split("#", 1)
            tgt = resolve_page(rest)
            if tgt:
                a["href"] = page_href(tgt, frag)
                a.attrs.pop("title", None)
                a.attrs.pop("class", None)
                clear_tab_new(a)
                stats["link_ok"] += 1
            else:
                make_inert(a, "Page not archived", chrome=rest.startswith("Special:"))
        elif href.startswith("/wiki/index.php?") or href.startswith("/index.php?"):
            q = urllib.parse.urlparse(href).query
            qs = urllib.parse.parse_qs(q)
            title = (qs.get("title") or [None])[0]
            # a plain view or a redlink whose page we do have -> wire it up
            if title and not any(k in qs for k in ("action", "oldid", "printable", "diff")):
                tgt = resolve_page(title)
            elif title and qs.get("redlink"):
                tgt = resolve_page(title)
            else:
                tgt = None
            if tgt:
                a["href"] = page_href(tgt)
                a.attrs.pop("title", None); a.attrs.pop("class", None)
                clear_tab_new(a)
                stats["link_ok"] += 1
            else:
                red = bool(title) and not title.startswith("Special:") and bool(qs.get("redlink"))
                make_inert(a, "Page not archived" if red else "Not available in this archive", chrome=not red)
        elif href.startswith("/wiki/") or href == "/favicon.ico":
            make_inert(a, "Not available in this archive", chrome=True)
        elif href.startswith("//"):
            a["href"] = "https:" + href
        elif href.startswith("http://web.archive.org"):
            m = re.search(r"/https?://(.+)$", href)
            a["href"] = ("https://" + m.group(1)) if m else "#"
        # external http(s) and #anchors: keep as-is

    # rewire the MediaWiki search box to the static search page; neutralise others
    for form in soup.find_all("form"):
        if form.get("id") == "searchform" or form.find("input", id="searchInput"):
            form["action"] = "/search"; form["method"] = "get"
            form.attrs.pop("onsubmit", None)
        else:
            form["action"] = "#"; form["onsubmit"] = "return false"

    # wrap wide content tables
    if body_content:
        for table in body_content.find_all("table"):
            if table.find_parent("table") is not None:
                continue
            cls = table.get("class") or []
            if "infobox" in cls:
                continue
            w = soup.new_tag("div"); w["class"] = "table-scroll"
            table.wrap(w); stats["table_wrapped"] += 1

    # reconstruction note at the top of the footer
    footer = soup.find(id="footer")
    if footer:
        note = soup.new_tag("div"); note["class"] = "archive-note"
        note.append(BeautifulSoup(ARCHIVE_NOTE, "html.parser"))
        footer.insert(0, note)
        stats["footer_note"] += 1

    # search index (content text only, minus MonoBook chrome)
    if body_content:
        chrome = body_content.find(id="siteSub"), body_content.find(id="contentSub"), \
                 body_content.find(id="jump-to-nav")
        for c in chrome:
            if c:
                c.extract()
        for pf in body_content.find_all(class_="printfooter"):
            pf.extract()
    title_el = soup.find(class_="firstHeading")
    title = title_el.get_text(" ", strip=True) if title_el else name.replace("_", " ")
    text = re.sub(r"\s+", " ", body_content.get_text(" ", strip=True)) if body_content else ""
    if text.strip():
        u = "" if out_name == "index.html" else out_name
        search_docs.append({"t": title, "u": u, "x": text[:6000]})

    with open(os.path.join(SITE, out_name), "w", encoding="utf-8") as fh:
        fh.write(str(soup))
    stats["pages"] += 1
    return True

# ---- build ----
if os.path.isdir(SITE):
    shutil.rmtree(SITE)
os.makedirs(SITE)
shutil.copytree(os.path.join(RAW, "skin"), os.path.join(SITE, "skin"))
if os.path.isdir(os.path.join(RAW, "images")):
    shutil.copytree(os.path.join(RAW, "images"), os.path.join(SITE, "images"))
shutil.copy(os.path.join(TOOLS, "overrides.css"), os.path.join(SITE, "overrides.css"))
refresh_assets()

# vet the logo: only use it if it is a real, non-trivial image
logo_href = None
logo_path = os.path.join(SITE, "skin", "logo-135.png")
if os.path.exists(logo_path) and os.path.getsize(logo_path) > 800:
    with open(logo_path, "rb") as f:
        head_bytes = f.read(8)
    if head_bytes.startswith(b"\x89PNG") or head_bytes.startswith(b"GIF8") or head_bytes[:2] == b"\xff\xd8":
        logo_href = "/skin/logo-135.png"
if not logo_href:
    print("logo: not usable, dropping background")

for name, meta in filemap.items():
    if name not in write_names:
        continue
    out = "index.html" if name == "Main_Page" else meta["file"]
    process(os.path.join(WIKI, meta["file"]), name, out, logo_href)

# ---- generated "All pages" index (our own, from the pages we actually have) ----
def build_allpages():
    with open(os.path.join(SITE, "index.html"), encoding="utf-8") as f:
        shell = BeautifulSoup(f.read(), "html.parser")
    if shell.title:
        shell.title.string = "All pages - DCppWiki"
    fh = shell.find(class_="firstHeading")
    if fh:
        fh.string = "All pages"
    cact = shell.find(id="p-cactions")   # drop Main-Page-specific action tabs
    if cact:
        cact.decompose()
    bc = shell.find(id="bodyContent")
    if bc is None:
        return
    bc.clear()
    NS = [("", "Articles"), ("Category:", "Categories"), ("DCppWiki:", "Project pages"),
          ("Help:", "Help"), ("Template:", "Templates"), ("Image:", "Image pages"),
          ("MediaWiki:", "MediaWiki"), ("Talk:", "Article talk"),
          ("Category_talk:", "Category talk"), ("DCppWiki_talk:", "Project talk"),
          ("Help_talk:", "Help talk"), ("Template_talk:", "Template talk"),
          ("Image_talk:", "Image talk"), ("User:", "User pages"), ("User_talk:", "User talk")]
    colon = sorted([p for p, _ in NS if p], key=len, reverse=True)
    groups = collections.defaultdict(list)
    for nm in write_names:
        pref = next((p for p in colon if nm.startswith(p)), "")
        groups[pref].append(nm)
    total = len(write_names)
    bc.append(BeautifulSoup(
        f'<p>This index lists all {total} pages preserved in this archive, grouped by '
        f'namespace. It is generated from the reconstructed pages themselves, so it reflects '
        f'exactly what the archive contains.</p>', "html.parser"))
    for pref, label in NS:
        names = groups.get(pref)
        if not names:
            continue
        h = shell.new_tag("h2"); h.string = f"{label} ({len(names)})"
        bc.append(h)
        ul = shell.new_tag("ul"); ul["class"] = "allpages-list"
        for nm in sorted(names, key=lambda s: s.lower()):
            disp = (nm[len(pref):] if pref else nm).replace("_", " ").strip() or nm
            li = shell.new_tag("li")
            a = shell.new_tag("a"); a["href"] = page_href(name2file[nm]); a.string = disp
            li.append(a); ul.append(li)
        bc.append(ul)
    with open(os.path.join(SITE, "Special_Allpages.html"), "w", encoding="utf-8") as f:
        f.write(str(shell))
    print(f"all-pages index: {total} pages listed")

build_allpages()

# Cloudflare Pages redirects: original MediaWiki URLs -> static files
NS = ["Category", "Talk", "User_talk", "User", "DCppWiki_talk", "DCppWiki",
      "Help_talk", "Help", "Template_talk", "Template", "MediaWiki",
      "Category_talk", "Image_talk", "Image"]
lines = ["# Map original DCppWiki URLs to the static files.\n",
         "/wiki/index.php/Main_Page   /            301\n"]
for ns in NS:
    lines.append(f"/wiki/index.php/{ns}:*   /{ns}_:splat   301\n")
    lines.append(f"/{ns}:*                  /{ns}_:splat   301\n")
lines.append("/wiki/index.php/*   /:splat   301\n")
lines.append("/wiki/index.php     /         301\n")
lines.append("/wiki/*             /:splat   301\n")
lines.append("/wiki               /         301\n")
open(os.path.join(SITE, "_redirects"), "w", encoding="utf-8").write("".join(lines))

# ---- client-side search: JSON index + static page ----
json.dump(search_docs, open(os.path.join(SITE, "search-index.json"), "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))

SEARCH_HTML = r'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Search - DCppWiki</title>
<link rel="stylesheet" href="/skin/monobook/main.css" media="screen">
<link rel="stylesheet" href="/overrides.css">
<style>
  body { background:#f9f9f9; margin:0; }
  #sw { max-width:900px; margin:0 auto; padding:16px 20px 40px; }
  #sw-top { display:flex; align-items:center; gap:12px; border-bottom:1px solid #aaa; padding-bottom:10px; margin-bottom:16px; }
  #sw-top a.home { font-size:15px; }
  h1.sw-h { font-family:"Times New Roman",serif; font-weight:normal; border-bottom:1px solid #aaa;
            margin:0 0 12px; padding-bottom:4px; font-size:26px; }
  #sw-form { display:flex; gap:8px; margin-bottom:8px; }
  #sw-q { flex:1; padding:6px 9px; font-size:15px; border:1px solid #7d9bb3; }
  #sw-btn { padding:6px 16px; font-size:14px; cursor:pointer; border:1px solid #7d9bb3; background:#f0f0f0; }
  #sw-status { color:#54595d; font-size:13px; margin:8px 2px; min-height:16px; }
  .swr { padding:9px 0; border-bottom:1px solid #eaecf0; }
  .swr-title { font-size:16px; }
  .swr-snip { color:#202122; line-height:1.5; margin-top:2px; font-size:14px; }
  .swr-snip mark { background:#fc3; color:inherit; padding:0 1px; }
  .swr-url { color:#007720; font-size:12px; margin-top:2px; }
</style></head><body>
<div id="sw">
  <div id="sw-top"><a class="home" href="/">&larr; DCppWiki</a></div>
  <h1 class="sw-h">Search</h1>
  <form id="sw-form" onsubmit="return run(event)">
    <input id="sw-q" type="search" name="search" placeholder="Search the wiki\u2026" autocomplete="off" autofocus>
    <button id="sw-btn" type="submit">Search</button>
  </form>
  <div id="sw-status"></div>
  <div id="results"></div>
</div>
<script>
var DOCS=[], READY=false, PENDING=null;
function esc(s){ return (s||"").replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];}); }
function escRe(s){ return s.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"); }
function toks(s){ return (s.toLowerCase().match(/[a-z0-9$]+/g)||[]); }
function query(q){
  var terms=toks(q); if(!terms.length) return [];
  var out=[];
  for(var i=0;i<DOCS.length;i++){
    var d=DOCS[i], tl=d.t.toLowerCase(), xl=d.x.toLowerCase(), score=0, ok=true;
    for(var j=0;j<terms.length;j++){
      var t=terms[j], s=0;
      if(tl.indexOf(t)>=0) s+=12;
      var n=xl.split(t).length-1; if(n>0) s+=Math.min(n,10);
      if(s===0) ok=false; score+=s;
    }
    if(ok&&score>0) out.push({d:d,score:score,terms:terms});
  }
  out.sort(function(a,b){return b.score-a.score;});
  return out.slice(0,50);
}
function snippet(d,terms){
  var xl=d.x.toLowerCase(), pos=-1;
  for(var i=0;i<terms.length;i++){ var k=xl.indexOf(terms[i]); if(k>=0&&(pos<0||k<pos)) pos=k; }
  if(pos<0) pos=0;
  var start=Math.max(0,pos-70), snip=d.x.substr(start,260);
  var html=esc((start>0?"\u2026 ":"")+snip+" \u2026");
  for(var i=0;i<terms.length;i++){ html=html.replace(new RegExp("("+escRe(terms[i])+")","gi"),"<mark>$1</mark>"); }
  return html;
}
function render(q){
  var box=document.getElementById("results"), st=document.getElementById("sw-status");
  if(!q){ box.innerHTML=""; st.textContent=""; return; }
  var res=query(q);
  if(!res.length){ st.textContent='No pages found for \u201c'+q+'\u201d.'; box.innerHTML=""; return; }
  st.textContent=res.length+(res.length===50?"+":"")+' result'+(res.length===1?"":"s")+' for \u201c'+q+'\u201d';
  box.innerHTML=res.map(function(r){
    var url="/"+r.d.u.replace(/\.html$/,"");
    return '<div class="swr"><div class="swr-title"><a href="'+url+'">'+esc(r.d.t)+'</a></div>'+
           '<div class="swr-snip">'+snippet(r.d,r.terms)+'</div>'+
           '<div class="swr-url">'+esc(url)+'</div></div>';
  }).join("");
}
function run(e){ if(e) e.preventDefault();
  var q=document.getElementById("sw-q").value.trim();
  history.replaceState(null,"",q?("?search="+encodeURIComponent(q)):location.pathname);
  if(READY) render(q); else PENDING=q; return false; }
fetch("/search-index.json").then(function(r){return r.json();}).then(function(d){
  DOCS=d; READY=true; if(PENDING!==null){ render(PENDING); PENDING=null; }
}).catch(function(){ document.getElementById("sw-status").textContent="Search index failed to load."; });
(function(){ var p=new URLSearchParams(location.search).get("search")||new URLSearchParams(location.search).get("q");
  if(p){ document.getElementById("sw-q").value=p; PENDING=p; } })();
</script>
</body></html>'''
open(os.path.join(SITE, "search.html"), "w", encoding="utf-8").write(SEARCH_HTML)

print(f"search index: {len(search_docs)} pages")
print("=== build stats ===")
for k in sorted(stats):
    print(f"  {stats[k]:5}  {k}")
print(f"site written to {SITE}")
