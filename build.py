import json, os, urllib.request, html, zlib

URL = "https://api.notion.com/v1/data_sources/441d4d73-7ce4-8181-be71-000b6a42fe5d/query"
HEAD = {"Authorization": "Bearer " + os.environ["NOTION_TOKEN"],
        "Notion-Version": "2025-09-03", "Content-Type": "application/json"}
COLORS = "#f4a6a6 #f7d674 #9ed9c3 #9cc4f0 #c9b1ee #f5b67a #e9e4d8 #b9d98b".split()

def text(p):
    return "".join(t["plain_text"] for t in p.get("title", p.get("rich_text", [])))

import colorsys, io, subprocess, sys
try:
    from PIL import Image
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "--user", "--break-system-packages", "pillow==12.0.0"])
    try:
        from PIL import Image
    except ImportError:
        Image = None

def color(p):
    """Pastel version of the cover's main color; a title-based color if there is no cover."""
    title = text(p["Title"]) or "Untitled"
    files = p["Cover"]["files"] or ([p["_page_cover"]] if p.get("_page_cover") else [])
    if files and Image:
        try:
            url = files[0][files[0]["type"]]["url"]
            req = urllib.request.Request(url, headers={"User-Agent": "bookshelf"})
            img = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=20).read())).convert("RGB")
            img = img.resize((50, 75)).quantize(6).convert("RGB")
            def weight(c):  # favour large, colorful areas over white or black
                h, l, sat = colorsys.rgb_to_hls(*(v / 255 for v in c[1]))
                return c[0] * (0.1 + sat * (1 - abs(2 * l - 1)))
            r, g, b = max(img.getcolors(), key=weight)[1]
            h, l, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
            chroma = max(r, g, b) - min(r, g, b)
            sat = 0.08 if chroma < 20 else min(max(sat, 0.45), 0.7)
            return "#" + "".join(f"{round(v * 255):02x}" for v in colorsys.hls_to_rgb(h, 0.78, sat))
        except Exception as error:
            print("No cover color for", title, error)
    return COLORS[zlib.crc32(title.encode()) % 8]

def card(p, title, rating):
    files = p["Cover"]["files"] or ([p["_page_cover"]] if p.get("_page_cover") else [])
    cover = ""
    if files:
        cover = files[0][files[0]["type"]]["url"]
        if files[0]["type"] == "file":  # Notion's upload links expire, so keep a copy
            try:
                os.makedirs("site", exist_ok=True)
                urllib.request.urlretrieve(cover, "site/cover-" + p["_id"] + ".img")
                cover = "cover-" + p["_id"] + ".img"
            except Exception as error:
                print("No cover copy for", title, error)
    d = p["Read dates"]["date"] or {}
    dates = " to ".join(x[:10] for x in (d.get("start"), d.get("end")) if x)
    return {"t": title, "a": text(p["Author"]), "c": cover, "r": rating, "d": dates,
            "v": text(p.get("Review", {}))}

years, body = {}, {"filter": {"property": "Status", "status": {"equals": "Finished"}}}
while True:
    req = urllib.request.Request(URL, json.dumps(body).encode(), HEAD)
    data = json.load(urllib.request.urlopen(req))
    for row in data["results"]:
        p = row["properties"]
        p["_page_cover"] = row.get("cover")
        p["_id"] = row["id"]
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
<p>Hover over or tap a book for details.</p>"""

for year in sorted(years, reverse=True):
    out += f'<h3>{year} · {len(years[year])}</h3><div class="shelf">'
    for p in sorted(years[year], key=lambda p: ((p["Read dates"]["date"] or {}).get("end") or (p["Read dates"]["date"] or {}).get("start") or "")[:10]):
        title = text(p["Title"]) or "Untitled"
        h = zlib.crc32(title.encode())
        rating = (p["Rating"]["select"] or {}).get("name", "")
        info = " · ".join(x for x in (title, text(p["Author"]), rating) if x)
        width = max(18, min(44, (p["Pages"]["number"] or 300) // 12))
        out += (f'<button class="s" style="background:{color(p)};width:{width}px;height:{130 + h % 35}px" '
                f'data-c="{html.escape(json.dumps(card(p, title, rating)))}">{html.escape(title)}</button>')
    out += "</div>"

out += """<style>#card{position:fixed;display:none;z-index:2;width:240px;max-height:90vh;overflow:auto;padding:12px;background:#fff;color:#222;border-radius:8px;box-shadow:0 4px 20px #0004;white-space:pre-line}
#card img{width:90px;display:block;margin-bottom:8px}</style><div id="card"></div>
<script>
const card=document.getElementById('card');let now,timer;
function add(tag,text){const e=document.createElement(tag);e.textContent=text;card.append(e);return e}
async function findCover(b){
 const key='cover:'+b.t;try{const c=localStorage.getItem(key);if(c)return c}catch(e){}
 const q=new URLSearchParams({title:b.t.split(' (')[0],author:b.a,limit:1,fields:'cover_i'});
 const j=await(await fetch('https://openlibrary.org/search.json?'+q)).json();
 const id=j.docs[0]&&j.docs[0].cover_i;if(!id)return '';
 const u='https://covers.openlibrary.org/b/id/'+id+'-M.jpg';try{localStorage.setItem(key,u)}catch(e){}return u}
function show(el){
 clearTimeout(timer);const b=JSON.parse(el.dataset.c);now=el;card.textContent='';
 const img=add('img','');img.alt='';img.hidden=true;img.onload=()=>{img.hidden=false;place()};
 (b.c?Promise.resolve(b.c):findCover(b)).then(u=>{if(u)img.src=u}).catch(()=>{});
 add('b',b.t);add('div',b.a);add('div',b.r||'Not rated');add('div',b.d?'Read: '+b.d:'No dates');add('p',b.v||'No review yet');
 card.style.display='block';place()}
function place(){
 const r=now.getBoundingClientRect();let x=r.right+8;
 if(x+card.offsetWidth>innerWidth)x=Math.max(4,r.left-card.offsetWidth-8);
 card.style.left=x+'px';card.style.top=Math.max(4,Math.min(r.top,innerHeight-card.offsetHeight-4))+'px'}
const hide=()=>{timer=setTimeout(()=>card.style.display='none',250)};
for(const s of document.querySelectorAll('.s')){s.onmouseenter=s.onfocus=s.onclick=()=>show(s);s.onmouseleave=s.onblur=hide}
card.onmouseenter=()=>clearTimeout(timer);card.onmouseleave=hide;
</script>"""

os.makedirs("site", exist_ok=True)
open("site/index.html", "w", encoding="utf-8").write(out)

# ---- reading calendar (site/calendar.html) ----
books, body = [], {"filter": {"property": "Status", "status": {"does_not_equal": "Want to read"}}}
while True:
    data = json.load(urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode(), HEAD)))
    for row in data["results"]:
        p = row["properties"]
        p["_page_cover"] = row.get("cover")
        d = p["Read dates"]["date"]
        if not d:
            continue
        cover, files = "", p["Cover"]["files"]
        if not files and row.get("cover"):  # fall back to the page cover
            files = [row["cover"]]
        if files and files[0]["type"] == "external":
            cover = files[0]["external"]["url"]
        elif files:  # Notion's upload links expire, so keep a copy
            cover = "cover-" + row["id"] + ".img"
            urllib.request.urlretrieve(files[0]["file"]["url"], "site/" + cover)
        reading = (p["Status"]["status"] or {}).get("name") == "Reading"
        books.append({"t": text(p["Title"]), "k": color(p),
                      "a": text(p["Author"]), "c": cover, "r": reading,
                      "s": d["start"][:10], "e": (d.get("end") or d["start"])[:10]})
    if not data["has_more"]:
        break
    body["start_cursor"] = data["next_cursor"]

CAL = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Reading calendar</title>
<style>body{font:13px system-ui,sans-serif;margin:12px;color:#222;background:#fff}
header{display:flex;align-items:center;gap:8px}h2{flex:1}
button{border:0;background:none;font-size:20px;cursor:pointer}
#g{display:grid;grid-template-columns:repeat(7,1fr)}
.d{position:relative;min-height:112px;border-top:1px solid #eee}
.w{color:#999;font-size:11px}.o{color:#ccc}
.bar{position:absolute;left:0;right:0;height:6px}
.books{position:absolute;left:0;right:0;top:20px;display:flex;justify-content:center;gap:2px}
.b{position:relative;width:56px;min-width:0;height:82px;border-radius:2px;overflow:hidden;font-size:8px;box-shadow:0 1px 4px #0003;transition:transform .2s}
.b:hover{transform:translateY(-6px)}.b img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}</style>
<header><h2 id="m"></h2><button id="prev">‹</button><button id="next">›</button></header><div id="g"></div>
<script>
const books=__DATA__;
const iso=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
const today=iso(new Date());let view=new Date();view.setDate(1);
function el(tag,cls,txt){const e=document.createElement(tag);if(cls)e.className=cls;if(txt)e.textContent=txt;return e}
async function findCover(b){
 const key='cover:'+b.t;try{const c=localStorage.getItem(key);if(c)return c}catch(e){}
 const q=new URLSearchParams({title:b.t.split(' (')[0],author:b.a,limit:1,fields:'cover_i'});
 const j=await(await fetch('https://openlibrary.org/search.json?'+q)).json();
 const id=j.docs[0]&&j.docs[0].cover_i;if(!id)return '';
 const u='https://covers.openlibrary.org/b/id/'+id+'-M.jpg';try{localStorage.setItem(key,u)}catch(e){}return u}
const found={};
function draw(){
 m.textContent=view.toLocaleString('en',{month:'short'})+"’ "+view.getFullYear();
 g.textContent='';for(const w of ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'])g.append(el('div','w',w));
 const day=new Date(view);day.setDate(1-(view.getDay()+6)%7);
 const last=new Date(view.getFullYear(),view.getMonth()+1,0);
 while(day<=last||day.getDay()!==1){
  const k=iso(day),cell=el('div','d'+(day.getMonth()===view.getMonth()?'':' o'),String(day.getDate())),list=el('div','books');
  books.forEach((b,i)=>{
   const end=b.r&&b.s===b.e?(today>b.s?today:b.s):b.e;
   if(b.s<end&&k>=b.s&&k<=end){const bar=el('div','bar');bar.style.background=b.k;bar.style.top=(58+(i%4)*9)+'px';cell.append(bar)}
   if(k===end){const c=el('div','b',b.t);c.title=b.t+' · '+b.a;c.style.background=b.k;list.append(c);
    (found[i]=found[i]||(b.c?Promise.resolve(b.c):findCover(b))).then(u=>{if(u){const img=el('img');img.src=u;img.alt=b.t;img.onerror=()=>img.remove();c.append(img)}}).catch(()=>{})}
  });
  cell.append(list);g.append(cell);day.setDate(day.getDate()+1)}
}
prev.onclick=()=>{view.setMonth(view.getMonth()-1);draw()};
next.onclick=()=>{view.setMonth(view.getMonth()+1);draw()};
draw();
</script>"""
open("site/calendar.html", "w", encoding="utf-8").write(
    CAL.replace("__DATA__", json.dumps(books).replace("<", "\\u003c")))

# ---- both together (site/home.html) ----
open("site/home.html", "w", encoding="utf-8").write("""<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>My reading log</title>
<style>body{margin:0;font:14px system-ui,sans-serif;background:#fff}
iframe{display:block;width:100%;border:0;height:700px}h2{margin:16px}</style>
<h2>Shelf of years</h2><iframe src="index.html" title="Bookshelf"></iframe>
<h2>Reading calendar</h2><iframe src="calendar.html" title="Reading calendar"></iframe>""")
