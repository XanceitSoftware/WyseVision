"""Telefoon als afstandsbediening: een kleine webserver op de Wyse.

Staat alleen aan als je dat kiest (Instellingen → Afstandsbediening → Telefoon als afstandsbediening).
Een telefoon op hetzelfde netwerk scant de QR-code op de tv en krijgt een afstandsbediening in de
browser: knoppen, zenders kiezen en typen in zoekschermen. Zonder de koppelcode uit die QR-code
mag een telefoon niets bedienen.

Dezelfde server laat andere Wyses in huis de toetsindeling ophalen (alleen lezen), en beantwoordt
een UDP-rondvraag zodat die Wyses hem kunnen vinden.
"""
import hmac
import json
import secrets
import socket
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8080
DISCOVERY_PORT = 8339
HELLO = b"WYSEVISION?"

# Knoppen die de telefoon mag sturen (dezelfde namen als in keys.ACTIONS)
PHONE_KEYS = {"UP", "DOWN", "LEFT", "RIGHT", "OK", "BACK", "CHUP", "CHDN", "VOLUP", "VOLDOWN", "MUTE",
              "GUIDE", "LIST", "INFO", "MENU", "HOME", "TVRADIO", "REC", "FAV", "AUDIO", "SUBS",
              "STANDBY", "PLAYPAUSE", "REW", "FF", "LIVE", "RECORDINGS", "TELETEXT", "SEARCH", "APPS",
              "OPTIONS", "RED", "GREEN", "YELLOW", "BLUE"} | {str(i) for i in range(10)}


def new_token():
    return secrets.token_urlsafe(9)


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))            # er gaat niets de deur uit; alleen de route kiezen
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


class PhoneServer:
    """events: de wachtrij van de app; state(): dict met wat de telefoon mag zien;
    keys(): de toetsindeling voor andere Wyses; token: de koppelcode."""

    def __init__(self, events, state, keys, token, name="Wysevision", port=PORT, logo=None, guide=None):
        self.events, self.state, self.keys = events, state, keys
        self.guide = guide                     # guide(uuid) -> dict met programma's
        self.logo = logo                       # logo(uuid) -> PNG-bytes of None
        self.token, self.name, self.port = token, name, port
        self.httpd = None
        self.udp = None
        self.error = ""

    # -- starten en stoppen --------------------------------------------------
    def start(self):
        server = self

        class Handler(_Handler):
            srv = server
        try:
            self.httpd = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
        except OSError as exc:
            self.error = f"poort {self.port} is bezet" if exc.errno == 98 else str(exc)[:60]
            self.httpd = None
            return False
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        try:
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp.bind(("0.0.0.0", DISCOVERY_PORT))
            threading.Thread(target=self._answer, daemon=True).start()
        except OSError:
            self.udp = None                    # vinden lukt dan niet, de rest werkt wel
        return True

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
        if self.udp:
            try:
                self.udp.close()
            except OSError:
                pass
            self.udp = None

    @property
    def running(self):
        return self.httpd is not None

    def url(self, with_token=True):
        base = f"http://{local_ip()}:{self.port}/"
        return base + (f"?t={self.token}" if with_token else "")

    def _answer(self):
        sock = self.udp
        while sock is self.udp and sock is not None:
            try:
                data, addr = sock.recvfrom(64)
            except OSError:
                return
            if data.strip() == HELLO:
                reply = json.dumps({"name": self.name, "port": self.port}).encode()
                try:
                    sock.sendto(reply, addr)
                except OSError:
                    pass

    def authorized(self, token):
        return bool(token) and hmac.compare_digest(str(token), str(self.token))


class _Handler(BaseHTTPRequestHandler):
    srv = None
    server_version = "Wysevision"

    def log_message(self, *a):          # niet in het logboek van de Wyse spammen
        pass

    def _send(self, code, body, ctype="application/json", cache=False):
        data = body if isinstance(body, bytes) else (json.dumps(body) if ctype == "application/json"
                                                     else body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "private, max-age=86400" if cache else "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _token(self):
        from urllib.parse import urlsplit, parse_qs
        t = self.headers.get("X-Token")
        if not t:
            t = (parse_qs(urlsplit(self.path).query).get("t") or [""])[0]
        return t

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            return self._send(200, PAGE, "text/html")
        if path == "/api/keys":                    # voor andere Wyses; alleen lezen
            return self._send(200, self.srv.keys())
        if not self.srv.authorized(self._token()):
            return self._send(403, {"error": "koppelcode"})
        if path == "/api/status":
            return self._send(200, self.srv.state())
        if path == "/api/guide" and self.srv.guide:
            from urllib.parse import urlsplit, parse_qs
            uuid = (parse_qs(urlsplit(self.path).query).get("uuid") or [""])[0][:64]
            g = self.srv.guide(uuid)
            return self._send(200, g) if g else self._send(404, {"error": "onbekende zender"})
        if path.startswith("/logo/") and self.srv.logo:      # zenderlogo, uit de cache van de Wyse
            png = self.srv.logo(path[6:].split(".", 1)[0][:64])
            return self._send(200, png, "image/png", cache=True) if png else self._send(404, {"error": "geen logo"})
        return self._send(404, {"error": "onbekend"})

    def do_POST(self):
        if not self.srv.authorized(self._token()):
            return self._send(403, {"error": "koppelcode"})
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 4096)
            body = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, OSError):
            return self._send(400, {"error": "geen json"})
        path = self.path.split("?", 1)[0]
        ev = self.srv.events
        if path == "/api/key":
            k = str(body.get("k", ""))
            if k not in PHONE_KEYS:
                return self._send(400, {"error": "onbekende knop"})
            ev.put(("phone", ("key", k)))
        elif path == "/api/text":
            ev.put(("phone", ("text", str(body.get("text", ""))[:120], bool(body.get("submit")))))
        elif path == "/api/zap":
            ev.put(("phone", ("zap", str(body.get("uuid", ""))[:64])))
        elif path == "/api/do":
            what = str(body.get("do", ""))
            if what not in ("rec", "series", "remind", "watch"):
                return self._send(400, {"error": "onbekende actie"})
            try:
                eid = int(body.get("event") or 0)
            except (TypeError, ValueError):
                eid = 0
            ev.put(("phone", ("do", what, str(body.get("uuid", ""))[:64], eid)))
        elif path == "/api/hello":
            ev.put(("phone", ("hello", None)))
        else:
            return self._send(404, {"error": "onbekend"})
        return self._send(200, {"ok": True})


# -- andere Wyses ------------------------------------------------------------------
def discover(timeout=1.5, own_name=""):
    """Andere Wyses met de webserver aan: [{"name", "ip", "port"}]."""
    found = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(0.3)
        s.sendto(HELLO, ("255.255.255.255", DISCOVERY_PORT))
        import time
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, addr = s.recvfrom(512)
            except socket.timeout:
                continue
            try:
                info = json.loads(data)
            except ValueError:
                continue
            if info.get("name") == own_name and addr[0] == local_ip():
                continue
            found[addr[0]] = {"name": str(info.get("name") or addr[0]), "ip": addr[0],
                              "port": int(info.get("port") or PORT)}
    finally:
        s.close()
    return sorted(found.values(), key=lambda w: w["name"])


def fetch_keys(ip, port=PORT, timeout=5):
    with urllib.request.urlopen(f"http://{ip}:{port}/api/keys", timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


# -- de pagina op de telefoon ------------------------------------------------------
PAGE = r"""<!doctype html>
<html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<meta name="theme-color" content="#0b0f16">
<title>Wysevision</title>
<style>
:root{--bg:#0b0f16;--panel:#151b26;--chip:#1e2633;--text:#eef2f7;--dim:#8b96a8;--acc:#3fd0c0}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.35 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
 user-select:none;-webkit-user-select:none;padding:12px 14px 24px;max-width:460px;margin:auto}
header{display:flex;align-items:center;gap:10px;margin:4px 0 12px}
header b{font-size:20px}header b span{color:var(--acc)}
#nowbox{display:flex;align-items:center;gap:10px;margin:-6px 0 12px;min-height:28px}
#nowlogo{width:56px;height:28px;object-fit:contain;display:none}
#now{color:var(--dim);font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.logo{width:56px;height:28px;object-fit:contain;flex:none}
.logo.none{visibility:hidden}
nav{display:flex;gap:6px;margin-bottom:14px}
nav button{flex:1;padding:10px;border-radius:12px;border:0;background:var(--panel);color:var(--dim);font-size:15px}
nav button.on{background:var(--acc);color:#04201d;font-weight:700}
.tab{display:none}.tab.on{display:block}
button.k{border:0;border-radius:14px;background:var(--chip);color:var(--text);font-size:15px;padding:14px 6px;width:100%}
button.k:active{background:var(--acc);color:#04201d}
.row{display:grid;gap:8px;margin-bottom:8px}.c3{grid-template-columns:repeat(3,1fr)}.c4{grid-template-columns:repeat(4,1fr)}
.pad{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px auto;max-width:300px}
.pad button{aspect-ratio:1;font-size:24px;border-radius:50%}.pad .ok{background:var(--acc);color:#04201d;font-weight:700;font-size:18px}
.rock{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:12px 0}
.rock div{display:grid;gap:6px;background:var(--panel);border-radius:16px;padding:8px;text-align:center;color:var(--dim);font-size:13px}
.col button{padding:10px 0}.red{background:#c4384f!important}.green{background:#2e9b55!important}
.yellow{background:#c99a1c!important}.blue{background:#2f62c7!important}
#chs div{display:flex;align-items:center;gap:12px;padding:12px;border-radius:12px;background:var(--panel);margin-bottom:6px}
#chs div:active{background:var(--acc);color:#04201d}#chs small{color:var(--dim);display:block}
#chs .n{width:30px;text-align:right;color:var(--dim);flex:none}
input{width:100%;padding:14px;border-radius:12px;border:1px solid #2a3445;background:var(--panel);color:var(--text);font-size:17px}
.hint{color:var(--dim);font-size:14px;margin:10px 2px}
#gch{display:flex;align-items:center;gap:10px;margin-bottom:10px}
#gch select{flex:1;padding:12px;border-radius:12px;border:1px solid #2a3445;background:var(--panel);color:var(--text);font-size:16px}
#glist h3{font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:var(--dim);margin:16px 4px 8px}
.ev{display:flex;gap:12px;padding:12px;border-radius:12px;background:var(--panel);margin-bottom:6px;position:relative;overflow:hidden}
.ev:active{background:#223047}.ev .t{width:46px;flex:none;color:var(--dim);font-variant-numeric:tabular-nums}
.ev b{display:block}.ev small{color:var(--dim)}.ev.past{opacity:.45}
.ev .bar{position:absolute;left:0;bottom:0;height:3px;background:var(--acc)}
.tag{display:inline-block;font-size:11px;font-weight:700;border-radius:6px;padding:1px 6px;margin-left:6px;vertical-align:2px}
.tag.now{background:var(--acc);color:#04201d}.tag.rec{background:#c4384f;color:#fff}.tag.rem{background:#2f62c7;color:#fff}
#sheet{position:fixed;inset:0;background:rgba(0,0,0,.55);display:none;align-items:flex-end;z-index:9}
#sheet.on{display:flex}#sheet>div{background:var(--panel);width:100%;max-width:460px;margin:auto auto 0;border-radius:20px 20px 0 0;padding:20px 18px 28px;max-height:80vh;overflow:auto}
#sheet h2{margin:0 0 4px;font-size:20px}#sheet .when{color:var(--dim);font-size:14px;margin-bottom:12px}
#sheet p{color:#c8d0dc;font-size:15px;margin:0 0 16px}
#sheet .acts{display:grid;grid-template-columns:1fr 1fr;gap:8px}
#sheet .acts button.on{background:var(--acc);color:#04201d}
#msg{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#e8edf4;color:#0b0f16;padding:10px 16px;border-radius:12px;font-size:15px;display:none;z-index:10}
#err{display:none;background:#3a1520;color:#ffb3c0;padding:14px;border-radius:12px;margin-bottom:12px}
</style></head><body>
<header><b>Wyse<span>vision</span></b></header>
<div id="err"></div>
<div id="nowbox"><img id="nowlogo" alt=""><div id="now"></div></div>
<nav><button data-t="r" class="on">Knoppen</button><button data-t="z">Zenders</button><button data-t="g">Gids</button><button data-t="s">Typen</button></nav>
<section class="tab on" id="r">
 <div class="row c4"><button class="k" data-k="STANDBY">⏻</button><button class="k" data-k="HOME">Start</button>
  <button class="k" data-k="GUIDE">Gids</button><button class="k" data-k="MENU">⚙</button></div>
 <div class="pad"><span></span><button class="k" data-k="UP">▲</button><span></span>
  <button class="k" data-k="LEFT">◀</button><button class="k ok" data-k="OK">OK</button><button class="k" data-k="RIGHT">▶</button>
  <button class="k" data-k="BACK">↩</button><button class="k" data-k="DOWN">▼</button><button class="k" data-k="INFO">i</button></div>
 <div class="rock"><div><button class="k" data-k="VOLUP">＋</button>Volume<button class="k" data-k="VOLDOWN">−</button></div>
  <div><button class="k" data-k="CHUP">▲</button>Zender<button class="k" data-k="CHDN">▼</button></div></div>
 <div class="row c4"><button class="k" data-k="MUTE">🔇</button><button class="k" data-k="LIST">Lijst</button>
  <button class="k" data-k="RECORDINGS">Opnames</button><button class="k" data-k="OPTIONS">Opties</button></div>
 <div class="row c4"><button class="k" data-k="REW">⏪</button><button class="k" data-k="PLAYPAUSE">⏯</button>
  <button class="k" data-k="FF">⏩</button><button class="k" data-k="LIVE">Live</button></div>
 <div class="row c4 col"><button class="k red" data-k="RED">●</button><button class="k green" data-k="GREEN">&nbsp;</button>
  <button class="k yellow" data-k="YELLOW">&nbsp;</button><button class="k blue" data-k="BLUE">&nbsp;</button></div>
 <div class="row c3"><button class="k" data-k="1">1</button><button class="k" data-k="2">2</button><button class="k" data-k="3">3</button>
  <button class="k" data-k="4">4</button><button class="k" data-k="5">5</button><button class="k" data-k="6">6</button>
  <button class="k" data-k="7">7</button><button class="k" data-k="8">8</button><button class="k" data-k="9">9</button>
  <button class="k" data-k="TVRADIO">Tv/Radio</button><button class="k" data-k="0">0</button><button class="k" data-k="TELETEXT">Tekst</button></div>
</section>
<section class="tab" id="z"><div id="chs"></div></section>
<section class="tab" id="g"><div id="gch"><img class="logo" id="glogo" alt=""><select id="gsel"></select></div><div id="glist"></div></section>
<div id="sheet"><div><h2 id="sht"></h2><div class="when" id="shw"></div><p id="shp"></p><div class="acts" id="sha"></div></div></div>
<div id="msg"></div>
<section class="tab" id="s">
 <input id="q" placeholder="Zoeken naar een programma, video of zender" autocomplete="off" enterkeyhint="search">
 <p class="hint">Wat je typt verschijnt meteen op de tv. Staat er geen zoekscherm open, dan opent Wysevision het zoeken.
 In YouTube, Twitch en internetradio typ je in hun eigen zoekveld.</p>
 <div class="row c3"><button class="k" id="go">Zoeken</button><button class="k" id="clr">Wissen</button><button class="k" data-k="BACK">↩ Terug</button></div>
</section>
<script>
const qs=new URLSearchParams(location.search);let tok=qs.get("t");
try{if(tok)localStorage.setItem("wv",tok);else tok=localStorage.getItem("wv")}catch(e){}
if(tok&&qs.get("t"))history.replaceState(null,"","/");
const err=m=>{const e=document.getElementById("err");e.textContent=m;e.style.display=m?"block":"none"};
async function api(p,b){const o={headers:{"X-Token":tok||""}};if(b!==undefined){o.method="POST";o.body=JSON.stringify(b);o.headers["Content-Type"]="application/json"}
 const r=await fetch(p,o);if(r.status==403){err("Deze telefoon is niet (meer) gekoppeld. Scan de QR-code op de tv: Instellingen → Afstandsbediening → QR-code tonen.");throw 0}
 err("");return r.json()}
const vib=()=>{try{navigator.vibrate&&navigator.vibrate(12)}catch(e){}};
document.querySelectorAll("[data-k]").forEach(b=>b.addEventListener("click",()=>{vib();api("/api/key",{k:b.dataset.k}).catch(()=>{})}));
document.querySelectorAll("nav button").forEach(b=>b.addEventListener("click",()=>{
 document.querySelectorAll("nav button,.tab").forEach(x=>x.classList.remove("on"));b.classList.add("on");
 document.getElementById(b.dataset.t).classList.add("on");if(b.dataset.t=="z")loadCh();if(b.dataset.t=="g")openGuide()}));
let chs=[];function loadCh(){api("/api/status").then(s=>{chs=s.channels||[];const box=document.getElementById("chs");box.innerHTML="";
 chs.forEach(c=>{const d=document.createElement("div");d.innerHTML='<span class="n"></span><img class="logo" alt="" loading="lazy"><span><b></b><small></small></span>';
 d.querySelector(".n").textContent=c.number||"";const im=d.querySelector(".logo");im.src=logo(c.uuid);im.onerror=()=>im.classList.add("none");d.querySelector("b").textContent=c.name;d.querySelector("small").textContent=c.now||"";
 d.onclick=()=>{vib();api("/api/zap",{uuid:c.uuid}).catch(()=>{})};box.appendChild(d)})}).catch(()=>{})}
const q=document.getElementById("q");let tq;
q.addEventListener("input",()=>{clearTimeout(tq);tq=setTimeout(()=>api("/api/text",{text:q.value}).catch(()=>{}),250)});
q.addEventListener("keydown",e=>{if(e.key=="Enter"){api("/api/text",{text:q.value,submit:true}).catch(()=>{});q.blur()}});
document.getElementById("go").onclick=()=>api("/api/text",{text:q.value,submit:true}).catch(()=>{});
document.getElementById("clr").onclick=()=>{q.value="";api("/api/text",{text:""}).catch(()=>{})};
const logo=u=>"/logo/"+encodeURIComponent(u)+".png?t="+encodeURIComponent(tok||"");
let gUuid="",gData=null,curUuid="";
const msg=t=>{const m=document.getElementById("msg");m.textContent=t;m.style.display="block";clearTimeout(m._t);m._t=setTimeout(()=>m.style.display="none",2200)};
function openGuide(){api("/api/status").then(s=>{chs=s.channels||[];const sel=document.getElementById("gsel");sel.innerHTML="";
 chs.forEach(c=>{const o=document.createElement("option");o.value=c.uuid;o.textContent=(c.number?c.number+"  ":"")+c.name;sel.appendChild(o)});
 if(!gUuid||!chs.some(c=>c.uuid==gUuid))gUuid=s.uuid||(chs[0]||{}).uuid||"";sel.value=gUuid;loadGuide()}).catch(()=>{})}
document.getElementById("gsel").addEventListener("change",e=>{gUuid=e.target.value;loadGuide()});
function loadGuide(){if(!gUuid)return;const gl=document.getElementById("glogo");gl.classList.remove("none");gl.src=logo(gUuid);gl.onerror=()=>gl.classList.add("none");
 api("/api/guide?uuid="+encodeURIComponent(gUuid)).then(g=>{gData=g;const box=document.getElementById("glist");box.innerHTML="";let day="";
 if(!g.events.length){box.innerHTML='<p class="hint">Geen gids voor deze zender.</p>';return}
 g.events.forEach((e,i)=>{if(e.day!==day){day=e.day;const h=document.createElement("h3");h.textContent=day;box.appendChild(h)}
  const d=document.createElement("div");d.className="ev"+(e.past?" past":"");
  d.innerHTML='<span class="t"></span><span><b></b><small></small></span>';d.querySelector(".t").textContent=e.time;
  const b=d.querySelector("b");b.textContent=e.title;
  [[e.now,"now","NU"],[e.rec,"rec","● OPNAME"],[e.remind,"rem","HERINNERING"]].forEach(([on,c,t])=>{if(on){const s=document.createElement("span");s.className="tag "+c;s.textContent=t;b.appendChild(s)}});
  d.querySelector("small").textContent=e.sub||"";
  if(e.now){const bar=document.createElement("div");bar.className="bar";bar.style.width=Math.round(e.frac*100)+"%";d.appendChild(bar)}
  d.onclick=()=>sheet(e);box.appendChild(d)});
 const nowEl=box.querySelector(".ev .bar");if(nowEl)nowEl.parentNode.scrollIntoView({block:"center"})}).catch(()=>{})}
function sheet(e){document.getElementById("sht").textContent=e.title;
 document.getElementById("shw").textContent=e.day+" · "+e.time+" – "+e.end+" · "+(gData?gData.channel.name:"");
 document.getElementById("shp").textContent=e.text||"Geen beschrijving.";const a=document.getElementById("sha");a.innerHTML="";
 const btn=(t,what,on)=>{const b=document.createElement("button");b.className="k"+(on?" on":"");b.textContent=t;
  b.onclick=()=>{vib();api("/api/do",{do:what,uuid:gUuid,event:e.id}).then(()=>{closeSheet();msg({watch:"Wysevision zapt naar "+(gData?gData.channel.name:""),rec:e.rec?"Staat al ingepland":"Opname ingepland",series:"Serie-opname ingesteld",remind:e.remind?"Herinnering verwijderd":"Herinnering gezet"}[what]);setTimeout(loadGuide,900)}).catch(()=>{})};a.appendChild(b)};
 btn(e.now?"Nu kijken":"Naar zender","watch",false);if(!e.past){btn(e.rec?"● Ingepland":"● Opnemen","rec",e.rec);btn("Serie opnemen","series",false)}
 if(!e.now&&!e.past)btn(e.remind?"Herinnering uit":"Herinnering","remind",e.remind);
 document.getElementById("sheet").classList.add("on")}
const closeSheet=()=>document.getElementById("sheet").classList.remove("on");
document.getElementById("sheet").addEventListener("click",e=>{if(e.target.id=="sheet")closeSheet()});
function poll(){api("/api/status").then(s=>{document.getElementById("now").textContent=s.now||"";
 const nl=document.getElementById("nowlogo");if(s.uuid){const src=logo(s.uuid);if(nl.dataset.u!==s.uuid){nl.dataset.u=s.uuid;nl.style.display="block";nl.src=src}}
 else nl.style.display="none";nl.onerror=()=>{nl.style.display="none"}}).catch(()=>{})}
if(!tok)err("Scan de QR-code op de tv om deze telefoon te koppelen: Instellingen → Afstandsbediening → QR-code tonen.");
else{api("/api/hello",{}).catch(()=>{});poll();setInterval(poll,4000)}
</script></body></html>
"""
