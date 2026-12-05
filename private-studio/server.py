#!/usr/bin/env python3
"""Single-owner private Studio. No public fallback or embedded credentials."""
import hashlib, hmac, html, http.client, http.cookies, json, mimetypes, os, re, secrets, threading, time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent.parent
TTL = 12 * 3600
COOKIE = "__Host-wnc_session"
USER = os.environ.get("OWNER_USERNAME", "").strip()
HASH = os.environ.get("OWNER_PASSWORD_HASH", "")
# Optional secret-variable setup; the digest is derived once and plaintext is removed
# from this process environment. Prefer OWNER_PASSWORD_HASH for persistent setup.
if not HASH and len(os.environ.get("OWNER_PASSWORD", "")) >= 16:
    salt = secrets.token_bytes(16)
    password = os.environ.pop("OWNER_PASSWORD")
    HASH = "scrypt$" + salt.hex() + "$" + hashlib.scrypt(password.encode(), salt=salt,n=32768,r=8,p=1,dklen=32,maxmem=64*1024*1024).hex()
    del password
READY = bool(USER and re.fullmatch(r"scrypt\$[0-9a-f]{32}\$[0-9a-f]{64}", HASH))
LOCK = threading.Lock()
SESSIONS = {}
ATTEMPTS = deque()
LOGIN_LIMIT = 10
LOGIN_WINDOW = 300
MEDIA_ORIGIN = "https://media.whitenoisechoir.com"
MIME = {".js":"text/javascript", ".mjs":"text/javascript", ".json":"application/json", ".html":"text/html; charset=utf-8", ".css":"text/css; charset=utf-8", ".wasm":"application/wasm", ".m3u8":"application/vnd.apple.mpegurl", ".ts":"video/mp2t", ".wav":"audio/wav", ".mp3":"audio/mpeg", ".m4a":"audio/mp4"}
# Serve only production assets, never repository files, scripts, docs, CI, or secrets.
TOP_FILES = {"index.html","listen.html","loop-check.html","sources.html","studio.css","public-sounds.css","public-sounds.js","published-library.js","published-mixes.css","published-player.js"}
TOP_DIRS = {"vi","library","sounds","soundscapes","collections","assets","audio","audio-tools","catalog","data"}
EXTS = {".html",".js",".mjs",".css",".json",".png",".jpg",".jpeg",".webp",".svg",".ico",".mp3",".wav",".m4a",".ogg",".flac",".mp4",".webm",".m3u8",".ts",".wasm",".woff",".woff2",".vtt"}
MEDIA_PATH = re.compile(r"(?:studio-public-catalog/v1\.json|asset-library/(?:commons|raw|kenney|cc0-github-mirror|studio-loop)/sha256/[0-9a-f]{2}/[0-9a-f]{64}\.(?:wav|mp3|m4a|aac|flac|ogg|oga|opus|webm|mp4)|audio/[A-Za-z0-9_./-]+\.(?:mp3|wav|m4a|ogg|flac|m3u8|ts|mp4))",re.I)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
OPENER=build_opener(NoRedirect())

def verify(username,password):
    if not READY: return False
    try:
        _,salt,digest=HASH.split("$")
        actual=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=1,dklen=32,maxmem=64*1024*1024)
        return hmac.compare_digest(actual,bytes.fromhex(digest)) and hmac.compare_digest(username.encode(),USER.encode())
    except (ValueError, UnicodeError): return False

def allowed_file(p):
    parts=p.split("/")
    if not p or any(not x or x.startswith(".") for x in parts): return None
    if len(parts)==1:
        if p not in TOP_FILES and not re.fullmatch(r"studio-[a-z0-9-]+\.(?:js|mjs)",p): return None
    elif parts[0]=="upscale":
        if p not in {"upscale/index.html","upscale/upscale.js","upscale/upscale.css"}: return None
    elif parts[0]=="live":
        if p not in {"live/index.html","live/local-mode.html","live/live.js","live/live.css"}: return None
    elif parts[0] not in TOP_DIRS: return None
    f=(ROOT/p).resolve()
    if not f.is_relative_to(ROOT) or f.suffix.lower() not in EXTS or not f.is_file(): return None
    return f

def login_page(error="",configured=True):
    msg=html.escape(error)
    form=('<form method="post" action="/login"><label>Tên đăng nhập<input name="username" autocomplete="username" required maxlength="128"></label><label>Mật khẩu<input type="password" name="password" autocomplete="current-password" required maxlength="1024"></label><button type="submit">Đăng nhập</button></form>' if configured else '<p>Chưa cấu hình tài khoản chủ sở hữu. Vui lòng thiết lập biến bảo mật trong Railway.</p>')
    return ('<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>WhiteNoiseChoir · Private Studio</title><style>body{margin:0;background:#101a18;color:#e7eee9;font:16px system-ui;min-height:100vh;display:grid;place-items:center}main{width:min(360px,calc(100vw - 64px));padding:32px;border:1px solid #354b43;border-radius:18px;background:#192723}small{letter-spacing:.14em;color:#a1bdac}h1{font-size:26px;margin:12px 0}p{color:#b4c8bd;line-height:1.5}label{display:block;margin:18px 0}input,button{box-sizing:border-box;width:100%;padding:13px;border-radius:8px;border:1px solid #496457;background:#101a18;color:#fff;font:inherit;margin-top:8px}button{background:#356b54;border:0;font-weight:600;cursor:pointer}.error{color:#ffb4a6}</style><main><small>WHITE NOISE CHOIR · PRIVATE WORKSPACE</small><h1>Chào mừng trở lại</h1><p>Phòng sản xuất âm thanh thiên nhiên dành riêng cho chủ sở hữu.</p>'+('<p class="error">'+msg+'</p>' if msg else '')+form+'<p><small>PRIVATE STUDIO · SECURE SESSION</small></p></main></html>').encode()

class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    server_version="PrivateStudio"
    sys_version=""
    def log_message(self,fmt,*args):
        # Do not write URL query strings, cookies, form fields, or credential data to logs.
        print(self.command, urlsplit(self.path).path.split("?")[0][:100], str(args[1]) if len(args)>1 else "", flush=True)
    def headers_common(self):
        self.send_header("Cache-Control","private, no-store")
        self.send_header("X-Robots-Tag","noindex, nofollow")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","SAMEORIGIN" if self.authorized() else "DENY")
        self.send_header("Referrer-Policy","same-origin")
        self.send_header("Content-Security-Policy",("frame-ancestors 'self'" if self.authorized() else "frame-ancestors 'none'")+"; base-uri 'self'; form-action 'self'")
    def respond(self,status,body=b"",typ="text/plain; charset=utf-8",extra=None):
        self.send_response(status);self.headers_common();self.send_header("Content-Type",typ)
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.send_header("Content-Length",str(len(body)));self.end_headers()
        if self.command!="HEAD" and body:self.wfile.write(body)
    def redirect(self,target,cookie=None):
        extra={"Location":target}
        if cookie:extra["Set-Cookie"]=cookie
        self.respond(303,extra=extra)
    def cookie_token(self):
        try:
            c=http.cookies.SimpleCookie();c.load(self.headers.get("Cookie",""))
            return c[COOKIE].value if COOKIE in c else ""
        except (http.cookies.CookieError,ValueError):return ""
    def authorized(self):
        if not READY:return False
        t=self.cookie_token()
        with LOCK:
            expires=SESSIONS.get(t,0)
            return expires>time.time()
    def same_origin(self):
        origin=self.headers.get("Origin","")
        host=self.headers.get("Host","")
        if os.environ.get("LOCAL_TEST")=="1":
            return origin in {"https://"+host, "http://"+host}
        # Railway may rewrite Host. Trust only explicitly approved HTTPS origins,
        # never arbitrary forwarded headers or opaque/null origins.
        allowed={"https://private-studio-production-bc9e53a8.up.railway.app",
                 "https://whitenoisechoir.com","https://www.whitenoisechoir.com"}
        return origin in allowed
    def do_POST(self):
        p=urlsplit(self.path).path
        if p not in {"/login","/logout"}:self.respond(404);return
        if not self.same_origin():
            self.close_connection=True
            self.respond(403,login_page("Yêu cầu đăng nhập không hợp lệ. Mở lại trang đăng nhập và thử lại.",configured=READY),"text/html; charset=utf-8");return
        if p=="/logout":
            with LOCK:SESSIONS.pop(self.cookie_token(),None)
            self.redirect("/login",COOKIE+"=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0");return
        if not READY:self.respond(503,login_page(configured=False),"text/html; charset=utf-8");return
        try:n=int(self.headers.get("Content-Length","0"))
        except ValueError:n=0
        if not 0<n<=8192:self.close_connection=True;self.respond(400,b"Invalid request");return
        if not self.headers.get("Content-Type","").startswith("application/x-www-form-urlencoded"):
            self.close_connection=True;self.respond(415);return
        raw=self.rfile.read(n)
        now=time.time()
        with LOCK:
            while ATTEMPTS and ATTEMPTS[0]<now-LOGIN_WINDOW:ATTEMPTS.popleft()
            limited=len(ATTEMPTS)>=LOGIN_LIMIT
            if not limited:ATTEMPTS.append(now)
        if limited:self.respond(429,login_page("Quá nhiều lần thử. Vui lòng thử lại sau."),"text/html; charset=utf-8",{"Retry-After":str(LOGIN_WINDOW)});return
        try:
            values=parse_qs(raw.decode(),max_num_fields=4)
            u=values.get("username",[""])[0];pword=values.get("password",[""])[0]
            ok=len(u)<=128 and len(pword)<=1024 and verify(u,pword)
        except (ValueError,UnicodeError):ok=False
        if not ok:self.respond(401,login_page("Thông tin đăng nhập không đúng."),"text/html; charset=utf-8");return
        token=secrets.token_urlsafe(48)
        with LOCK:
            for t,expiry in list(SESSIONS.items()):
                if expiry<=now:SESSIONS.pop(t,None)
            SESSIONS.pop(self.cookie_token(),None)
            SESSIONS[token]=now+TTL
            ATTEMPTS.clear()
        self.redirect("/",COOKIE+"="+token+"; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age="+str(TTL))
    def do_HEAD(self):self.do_GET()
    def do_GET(self):
        try:p=unquote(urlsplit(self.path).path,errors="strict")
        except UnicodeError:self.respond(400);return
        if p=="/healthz":self.respond(200,b"ok");return
        if p=="/robots.txt":self.respond(200,b"User-agent: *\nDisallow: /\n");return
        if p=="/login":
            if self.authorized():self.redirect("/");return
            self.respond(200 if READY else 503,login_page(configured=READY),"text/html; charset=utf-8");return
        if not self.authorized():
            if p=="/" or p.endswith("/") or p.endswith(".html") or "." not in p.rsplit("/",1)[-1]:self.redirect("/login")
            else:self.respond(401,b"Authentication required")
            return
        if p.startswith("/_media/"):
            self.media(p[len("/_media/"):]);return
        if "\\" in p or "\x00" in p or any(x in {".",".."} for x in p.split("/")):self.respond(404);return
        relative=p.lstrip("/")
        if not relative or p.endswith("/"):relative+="index.html"
        elif "." not in relative.rsplit("/",1)[-1]:
            if allowed_file(relative+"/index.html"):
                self.redirect("/"+relative+"/");return
            relative+="/index.html"
        f=allowed_file(relative)
        if not f:self.respond(404,b"Not found");return
        # Same-origin media route avoids preview-host CORS failures; fixed upstream and strict key patterns.
        if f.suffix.lower() in {".html",".js",".mjs",".json"}:
            body=f.read_bytes()
            # The engine uses new URL(media) for diagnostics, so keep its base absolute.
            if f.name=="studio-engine.js":
                body=body.replace(b"const media = 'https://media.whitenoisechoir.com/';",b"const media = location.origin + '/_media/';")
            body=body.replace(MEDIA_ORIGIN.encode()+b"/",b"/_media/")
            if f.suffix.lower()==".html":
                logout=b'<form method="post" action="/logout" style="position:fixed;right:12px;bottom:12px;z-index:1000"><button type="submit" style="padding:8px 12px;border-radius:8px">&#272;&#259;ng xu&#7845;t</button></form>'
                body=body.replace(b"</body>",logout+b"</body>",1)
            self.respond(200,body,MIME.get(f.suffix.lower(),"application/octet-stream"));return
        size=f.stat().st_size
        self.send_response(200);self.headers_common()
        self.send_header("Content-Type",MIME.get(f.suffix.lower(),mimetypes.guess_type(f.name)[0] or "application/octet-stream"))
        self.send_header("Content-Length",str(size));self.end_headers()
        if self.command!="HEAD":
            with f.open("rb") as src:
                while block:=src.read(65536):self.wfile.write(block)
    def media(self,key):
        if not MEDIA_PATH.fullmatch(key) or any(x in {".",".."} for x in key.split("/")):self.respond(404);return
        headers={"Accept-Encoding":"identity","User-Agent":"WhiteNoiseChoir-Studio/1.0"}
        range_header=self.headers.get("Range","")
        if range_header:
            if not re.fullmatch(r"bytes=(?:\d+-\d*|-\d+)",range_header):self.respond(416);return
            headers["Range"]=range_header
        try:
            upstream=OPENER.open(Request(MEDIA_ORIGIN+"/"+key,headers=headers,method=self.command),timeout=35)
        except HTTPError as e:
            print("Media upstream HTTP",e.code,key,flush=True)
            self.respond(e.code if e.code in {404,416} else 502);return
        except (URLError,TimeoutError,OSError) as e:
            print("Media upstream connection error",type(e).__name__,key,flush=True)
            self.respond(502);return
        with upstream:
            length=upstream.headers.get("Content-Length")
            length_known=bool(length and length.isdigit())
            # R2/CDN can return chunked transfer without Content-Length.
            # Buffer only the JSON catalog (bounded); audio stays streaming.
            if key=="studio-public-catalog/v1.json" and self.command=="GET":
                cap=64*1024*1024
                typ=upstream.headers.get("Content-Type","")
                if "application/json" not in typ.lower() or (length_known and int(length)>cap):
                    print("Catalog unexpected content type or size",flush=True)
                    self.respond(502);return
                try:body=upstream.read(cap+1)
                except (OSError,TimeoutError,http.client.HTTPException):
                    print("Catalog upstream read failed",flush=True)
                    self.respond(502);return
                if len(body)>cap or (length_known and len(body)!=int(length)):
                    print("Catalog upstream size mismatch",flush=True)
                    self.respond(502);return
                extra={}
                if upstream.headers.get("Content-Encoding"):extra["Content-Encoding"]=upstream.headers["Content-Encoding"]
                print("Catalog proxy OK",len(body),"upstream-length",length_known,flush=True)
                self.respond(upstream.status,body,typ,extra);return
            self.send_response(upstream.status);self.headers_common()
            for name in ("Content-Type","Content-Encoding","Content-Range","Accept-Ranges"):
                value=upstream.headers.get(name)
                if value:self.send_header(name,value)
            if length_known:self.send_header("Content-Length",length)
            else:
                self.close_connection=True
                self.send_header("Connection","close")
            self.end_headers()
            if self.command!="HEAD":
                try:
                    while block:=upstream.read(65536):self.wfile.write(block)
                except (OSError,TimeoutError,http.client.HTTPException):
                    self.close_connection=True
                    print("Media stream interrupted",key,flush=True)

if __name__=="__main__":
    print("Studio authentication configured:", READY, flush=True)
    ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","8080"))),Handler).serve_forever()
