# DCppWiki backup

A static reconstruction of the **DCppWiki** (`dcpp.net/wiki`), the DC++ project
wiki and the main community reference for the **NMDC** Direct Connect protocol.
The wiki ran on MediaWiki (MonoBook skin) and is long gone; this rebuilds it from
Internet Archive snapshots of 2005 to 2007.

Live copy: <https://dcppwiki.dcvault.net> (Cloudflare Pages)

## What this is

The original wiki documented the NMDC client-hub and client-client protocols
command by command (`$MyINFO`, `$ConnectToMe`, `$Lock`, `$SR`, `$Search`,
`$Supports`, …), plus ADC, the client and hub software of the era, and example
source (LockToKey, the Huffman file-list format). This repository preserves those
pages and rebuilds them into a browsable, searchable static site that keeps the
original MonoBook look.

- `raw/` — pristine originals pulled through the Wayback `id_` endpoint: the wiki
  pages (`raw/wiki/`), uploaded content images (`raw/images/`), and the skin
  assets (`raw/skin/`). `manifest.json` / `assets.json` record what was fetched
  and from which capture; `filemap.json` maps each page to its saved file.
- `site/` — the rebuilt wiki (Cloudflare Pages output directory).
- `tools/` — the crawl and build scripts.

## How it is built

- `tools/build_manifest.py` reads the content-era CDX (`tools/cdx_era.txt`) and,
  for every page and asset, picks the newest genuine status-200 capture.
- `tools/download_pages.py` and `tools/download_assets.py` download those as
  pristine originals (resumable, with backoff for Wayback rate limits).
- `tools/build_site_skin.py` rebuilds `site/`: it strips the Wayback and script
  wrappers, links the local MonoBook CSS and images, rewrites internal
  `/wiki/index.php/<Name>` links to clean local URLs, marks pages the archive
  never captured as red inert links, adds a footer note, and wires up a
  client-side full-text search (`search-index.json` + `search.html`).

### A note on the skin CSS

dcpp.net's own `skins/monobook/main.css` and its site CSS
(`MediaWiki:Common.css` / `MediaWiki:Monobook.css`) were never captured with
content by the Wayback Machine. Since `main.css` is a stock, unmodified MediaWiki
skin file, `raw/skin/monobook/` uses the period-correct stock files from
MediaWiki 1.6.0 (the version dcpp.net ran), which reproduces the original look.
See `raw/skin/README.txt`. Everything else (page content, uploaded images,
commonPrint.css, the edit-toolbar images) is a genuine dcpp.net capture.

## License and attribution

The wiki content belongs to its original authors and contributors. This
repository is an independent community preservation copy, not affiliated with the
DC++ project. The bundled MonoBook skin files are from MediaWiki (GPL).
