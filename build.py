import json, os, urllib.request, html, zlib

URL = "https://api.notion.com/v1/data_sources/441d4d73-7ce4-8181-be71-000b6a42fe5d/query"
HEAD = {"Authorization": "Bearer " + os.environ["NOTION_TOKEN"],
        "Notion-Version": "2025-09-03", "Content-Type": "application/json"}
COLORS = "#f4a6a6 #f7d674 #9ed9c3 #9cc4f0 #c9b1ee #f5b67a #e9e4d8 #b9d98b".split()

def text(p):
    return "".join(t["plain_text"] for t in p.get("title", p.get("rich_text", [])))

years, body = {}, {"filter": {"property": "Status", "status": {"equals": "Finished"}}}
while True:
    req = urllib.request.Request(URL, json.dumps(body).encode(), HEAD)
    data = json.load(urllib.request.urlopen(req))
    for row in data["results"]:
        p = row["properties"]
        d = p["Read dates"]["date"] or {}
        year = (d.get("end") or d.get("start") or "Undated")[:4]
        years.setdefault(year, []).append(p)
    if not data["has_more"]:
        break
    body["start_cursor"] = data["next_cursor"]

out = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Shelf of years</title>
<style>body{font:14px system-ui,sans-serif;margin:16px}
.shelf{display:flex;align-items:flex-end;gap:2px;overflow-x:auto;padding-top:16px;border-bottom:8px solid #c9b79c}
.s{flex:none;border:0;padding:6px 0;writing-mode:vertical-rl;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-size:11px;color:#222;cursor:pointer;transition:transform .2s ease}
.s:hover,.s:focus-visible{transform:translateY(-14px)}
#info{position:sticky;top:0;background:#fff;min-height:20px}</style>
<p id="info">Tap a book for details.</p>"""

for year in sorted(years, reverse=True):
    out += f'<h3>{year} · {len(years[year])}</h3><div class="shelf">'
    for p in years[year]:
        title = text(p["Title"]) or "Untitled"
        h = zlib.crc32(title.encode())
        rating = (p["Rating"]["select"] or {}).get("name", "")
        info = " · ".join(x for x in (title, text(p["Author"]), rating) if x)
        width = max(18, min(44, (p["Pages"]["number"] or 300) // 12))
        out += (f'<button class="s" style="background:{COLORS[h % 8]};width:{width}px;height:{130 + h % 35}px" '
                f'data-i="{html.escape(info)}" onclick="info.textContent=this.dataset.i">{html.escape(title)}</button>')
    out += "</div>"

os.makedirs("site", exist_ok=True)
open("site/index.html", "w", encoding="utf-8").write(out)
