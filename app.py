# app.py — снимок фронталкой и карточка «фото + ссылка»
# pip install fastapi uvicorn
# SHOTS_DIR=shots INDEX_KEY=секрет uvicorn app:app --port 8080
import json
import os
import re
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

ROOT = Path(os.environ.get("SHOTS_DIR", "shots")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
INDEX_KEY = os.environ.get("INDEX_KEY", "")
MAX_BYTES = 6 * 1024 * 1024
KEEP = 50
TICKET = re.compile(r"^(-?\d*)\.([0-9a-z]{1,12})\.([a-z0-9]{6,12})$")
NAME = re.compile(r"^(-?\d*)\.[0-9a-z]{1,12}\.[a-z0-9]{6,12}_\d{10,16}\.jpg$")
REF = re.compile(r"^https://(www\.|vm\.|vt\.)?tiktok\.com/\S+$")

app = FastAPI()


def unenc(s):
    return re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), s or "")


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def meta_path(t):
    return ROOT / (t + ".json")


def load_meta(t):
    p = meta_path(t)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text())
    except Exception:
        return []


def save_meta(t, items):
    meta_path(t).write_text(json.dumps(items[-KEEP:], ensure_ascii=False))


def prune(t, items):
    for old in items[:-KEEP]:
        f = ROOT / old["f"]
        if f.exists():
            f.unlink()


STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#0b0d10;color:#e7ecf3;
font:16px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
a{color:#7ab3ff}
button{padding:14px 26px;border:0;border-radius:12px;background:#3b82f6;
color:#fff;font-size:16px;font-weight:600;cursor:pointer}
"""

PAGE = """<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Снимок</title><style>__STYLE__
body{overflow:hidden}
#v{width:100vw;height:100vh;object-fit:cover;display:block;background:#000;
transform:scaleX(-1)}
#hud{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;
font-size:104px;font-weight:800;color:#fff;text-shadow:0 4px 18px rgba(0,0,0,.7);
pointer-events:none}
#msg{position:fixed;left:16px;right:16px;bottom:20px;text-align:center;
padding:14px 16px;border-radius:14px;background:rgba(12,14,18,.82);font-size:15px}
#msg.hide{display:none}
</style>
<video id=v autoplay playsinline muted></video>
<div id=hud></div>
<div id=msg><button id=go>Открыть фронтальную камеру</button></div>
<script>
const TK="__TICKET__", REF="__REF__";
const v=document.getElementById('v'),hud=document.getElementById('hud'),
msg=document.getElementById('msg'),go=document.getElementById('go');
let stream=null;
function say(t){msg.className='';msg.textContent=t}
async function open(){
  msg.className='hide';
  const want={video:{facingMode:{exact:'user'},width:{ideal:1440}},audio:false};
  try{stream=await navigator.mediaDevices.getUserMedia(want)}
  catch(e){
    try{stream=await navigator.mediaDevices.getUserMedia({video:true,audio:false})}
    catch(e2){say('Камера недоступна: '+e2.name+'. Нужен HTTPS и разрешение.');return}
  }
  v.srcObject=stream;
  try{await v.play()}catch(e){}
  for(let i=3;i>0;i--){hud.textContent=i;await new Promise(r=>setTimeout(r,700))}
  hud.textContent='';snap();
}
function snap(){
  const w=v.videoWidth||1280,h=v.videoHeight||960;
  const c=document.createElement('canvas');c.width=w;c.height=h;
  c.getContext('2d').drawImage(v,0,0,w,h);
  c.toBlob(async b=>{
    say('Прикрепляю к ссылке…');
    try{
      const r=await fetch('/u/'+encodeURIComponent(TK)+'?ref='+encodeURIComponent(REF),
        {method:'POST',body:b,headers:{'Content-Type':'image/jpeg'}});
      if(!r.ok)throw new Error(r.status);
      if(stream)stream.getTracks().forEach(t=>t.stop());
      location.replace('/p/'+encodeURIComponent(TK));
    }catch(e){say('Ошибка отправки: '+e.message)}
  },'image/jpeg',0.92);
}
go.onclick=open;
</script>"""

CARD = """<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Кадр __TICKET__</title><style>__STYLE__
body{padding:18px;max-width:760px;margin:0 auto}
h1{font-size:16px;margin:0 0 12px;color:#8b96a5;word-break:break-all}
.shot{background:#14181f;border-radius:16px;overflow:hidden;margin-bottom:14px}
.shot img{width:100%;display:block;aspect-ratio:3/4;object-fit:cover}
.shot .ph{aspect-ratio:3/4;display:flex;align-items:center;justify-content:center;
color:#8b96a5;font-size:15px;padding:20px;text-align:center}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.btn{display:inline-block;padding:13px 20px;border-radius:12px;background:#1b2430;
color:#e7ecf3;text-decoration:none;font-size:15px}
.btn.blue{background:#3b82f6;color:#fff;font-weight:600}
.meta{color:#8b96a5;font-size:13px;margin-top:10px}
</style>
<h1>Пропуск __TICKET__</h1>
<div class=shot id=box><div class=ph>Кадра пока нет</div></div>
<div class=row id=row><a class=btn blue id=shoot href="#">Снять фронталкой</a>
<a class=btn id=vid href="#" target=_blank rel=noopener hidden>Открыть видео</a></div>
<div class=meta id=meta></div>
<script>
const TK="__TICKET__";
function fmt(ms){return new Date(ms).toLocaleString('ru-RU')}
async function tick(){
  let d=[];
  try{d=await fetch('/api/'+encodeURIComponent(TK),{cache:'no-store'}).then(r=>r.json())}
  catch(e){return}
  const box=document.getElementById('box'),shoot=document.getElementById('shoot'),
    vid=document.getElementById('vid'),meta=document.getElementById('meta');
  if(!d.length){meta.textContent='Ждём кадр — страница обновится сама.';return}
  const last=d[0];
  box.innerHTML='';
  const img=document.createElement('img');
  img.src='/img/'+last.f+'?t='+last.ts;img.alt='снимок';
  box.appendChild(img);
  shoot.href='/c/'+encodeURIComponent(TK)+'?ref='+encodeURIComponent(last.ref||'');
  shoot.textContent='Снять заново';
  if(last.ref){vid.href=last.ref;vid.hidden=false}
  meta.textContent='Кадров: '+d.length+' · последний '+fmt(last.ts);
}
tick();setInterval(tick,3000);
</script>"""


@app.get("/c/{ticket}", response_class=HTMLResponse)
def capture(ticket: str, ref: str = ""):
    if not TICKET.match(ticket):
        raise HTTPException(404, "bad ticket")
    link = unenc(ref)
    html = (PAGE.replace("__STYLE__", STYLE).replace("__TICKET__", ticket)
            .replace("__REF__", esc(link if REF.match(link) else "")))
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.post("/u/{ticket}")
async def upload(ticket: str, request: Request, ref: str = ""):
    if not TICKET.match(ticket):
        raise HTTPException(400, "bad ticket")
    body = await request.body()
    if not body or body[:3] != b"\xff\xd8\xff":
        raise HTTPException(400, "not jpeg")
    if len(body) > MAX_BYTES:
        raise HTTPException(413, "too big")
    ts = int(time.time() * 1000)
    name = "%s_%d.jpg" % (ticket, ts)
    (ROOT / name).write_bytes(body)
    items = load_meta(ticket)
    link = unenc(ref)
    items.append({
        "f": name, "ts": ts, "size": len(body),
        "ref": link if REF.match(link) else "",
        "ip": (request.client.host if request.client else ""),
    })
    save_meta(ticket, items)
    prune(ticket, items)
    return JSONResponse({"ok": True, "file": name})


@app.get("/p/{ticket}", response_class=HTMLResponse)
def card(ticket: str):
    if not TICKET.match(ticket):
        raise HTTPException(404, "bad ticket")
    return HTMLResponse(CARD.replace("__STYLE__", STYLE).replace("__TICKET__", ticket))


@app.get("/api/{ticket}")
def api(ticket: str):
    if not TICKET.match(ticket):
        raise HTTPException(404, "bad ticket")
    return JSONResponse(list(reversed(load_meta(ticket))))


@app.get("/img/{name}")
def img(name: str):
    if not NAME.match(name):
        raise HTTPException(404, "bad name")
    p = ROOT / name
    if not p.exists():
        raise HTTPException(404, "gone")
    return FileResponse(p, media_type="image/jpeg")


@app.get("/", response_class=HTMLResponse)
def index(key: str = ""):
    if INDEX_KEY and key != INDEX_KEY:
        return HTMLResponse("<p style='font-family:system-ui;padding:18px'>Нужен ключ: /?key=...</p>")
    rows = []
    for p in sorted(ROOT.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:100]:
        t = p.stem
        rows.append('<tr><td><a href="/p/%s">%s</a></td><td>%d</td></tr>'
                    % (t, t, len(load_meta(t))))
    body = "".join(rows) or "<tr><td colspan=2>Пока пусто</td></tr>"
    return HTMLResponse(
        "<meta charset=utf-8><body style='font:15px system-ui;padding:18px'>"
        "<h3>Пропуска</h3><table cellpadding=8><tr><th align=left>пропуск</th>"
        "<th>кадров</th></tr>" + body + "</table></body>"
    )


@app.get("/health")
def health():
    return {"ok": True}
