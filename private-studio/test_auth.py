import hashlib,http.client,os,secrets,socket,subprocess,sys,time,unittest
from pathlib import Path
from urllib.parse import urlencode
ROOT=Path(__file__).resolve().parent.parent
class PrivateStudioTest(unittest.TestCase):
    def start(self,configured):
        with socket.socket() as s:
            s.bind(("127.0.0.1",0));self.port=s.getsockname()[1]
        self.host=f"127.0.0.1:{self.port}"
        self.password=secrets.token_urlsafe(24)
        env={**os.environ,"LOCAL_TEST":"1","PORT":str(self.port)}
        for k in ["OWNER_USERNAME","OWNER_PASSWORD","OWNER_PASSWORD_HASH"]:env.pop(k,None)
        if configured:
            salt=secrets.token_bytes(16)
            digest=hashlib.scrypt(self.password.encode(),salt=salt,n=32768,r=8,p=1,dklen=32,maxmem=64*1024*1024)
            env.update(OWNER_USERNAME="test-owner",OWNER_PASSWORD_HASH=f"scrypt${salt.hex()}${digest.hex()}")
        self.proc=subprocess.Popen([sys.executable,str(ROOT/"private-studio/server.py")],env=env,stdout=subprocess.DEVNULL)
        self.addCleanup(self.stop)
        for _ in range(100):
            try:
                if self.req("GET","/healthz")[0]==200:return
            except OSError:time.sleep(.05)
        self.fail("server did not start")
    def stop(self):
        self.proc.terminate();self.proc.wait(timeout=5)
    def req(self,method,path,form=None,cookie=None,origin=True):
        headers={}
        if cookie:headers["Cookie"]=cookie
        if method=="POST":
            headers["Origin"]="http://"+self.host if origin else "https://example.invalid"
            headers["Content-Type"]="application/x-www-form-urlencoded"
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=75)
        try:
            c.request(method,path,urlencode(form or {}) if method=="POST" else None,headers)
            r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
        finally:c.close()
    def test_unconfigured_fails_closed(self):
        self.start(False)
        self.assertEqual(self.req("GET","/")[0],303)
        self.assertEqual(self.req("GET","/login")[0],503)
        self.assertEqual(self.req("GET","/data/elite-studio-trial-v1.json")[0],401)
    def test_authenticated_and_rejected(self):
        self.start(True)
        for p in ["/","/vi/","/vi","/library/","/index.html"]:
            status,h,_=self.req("GET",p);self.assertEqual(status,303);self.assertEqual(h["Location"],"/login")
        for p in ["/studio-engine.js","/data/elite-studio-trial-v1.json","/_media/audio/forest-stream-real.mp3"]:
            self.assertEqual(self.req("GET",p)[0],401)
        self.assertEqual(self.req("GET","/login")[0],200)
        data={"username":"test-owner","password":self.password}
        self.assertEqual(self.req("POST","/login",data,origin=False)[0],403)
        self.assertEqual(self.req("POST","/login",{"username":"test-owner","password":"wrong"})[0],401)
        status,h,_=self.req("POST","/login",data);self.assertEqual(status,303)
        cookie=h["Set-Cookie"];self.assertTrue(all(x in cookie for x in ["Secure","HttpOnly","SameSite=Strict","Path=/"]))
        cookie=cookie.split(";",1)[0]
        status,h,body=self.req("GET","/",cookie=cookie);self.assertEqual(status,200);self.assertIn("Phòng phối âm thiên nhiên".encode(),body);self.assertIn(b'<html lang="vi">',body);self.assertEqual(h["X-Frame-Options"],"SAMEORIGIN");self.assertIn("frame-ancestors 'self'",h["Content-Security-Policy"]);self.assertEqual(h["Cache-Control"],"private, no-store")
        for element in [b'id="video-input"',b'id="av-live-preview"',b'id="render-video"',b'id="mux-video"',b'id="open-project"',b'id="minutes"']:
            self.assertIn(element,body)
        status,h,vi=self.req("GET","/vi/",cookie=cookie);self.assertEqual(status,200);self.assertEqual(vi,body)
        status,h,dual=self.req("GET","/vi/dual-scene/",cookie=cookie);self.assertEqual(status,200);self.assertIn(b'src="/?dual-scene=A"',dual);self.assertIn(b'src="/?dual-scene=B"',dual)
        status,h,body=self.req("GET","/studio-engine.js",cookie=cookie);self.assertEqual(status,200);self.assertIn(b"location.origin + '/_media/'",body)
        self.assertEqual(self.req("GET","/data/elite-studio-trial-v1.json",cookie=cookie)[0],200)
        for p in ["/private-studio/server.py","/.git/config","/Dockerfile","/AGENTS.md","/data/../private-studio/server.py","/_media/../private-studio/server.py"]:
            self.assertEqual(self.req("GET",p,cookie=cookie)[0],404,p)
        self.assertEqual(self.req("POST","/logout",{},cookie=cookie,origin=False)[0],403)
        self.assertEqual(self.req("POST","/logout",{},cookie=cookie)[0],303)
        self.assertEqual(self.req("GET","/data/elite-studio-trial-v1.json",cookie=cookie)[0],401)
        for _ in range(10):self.assertEqual(self.req("POST","/login",{"username":"wrong","password":"wrong"})[0],401)
        self.assertEqual(self.req("POST","/login",data)[0],429)
    def test_upscale_private_routes(self):
        self.start(True)
        self.assertEqual(self.req("GET","/upscale/")[0],303)
        for p in ["/upscale/upscale.js","/upscale/upscale.css"]:
            self.assertEqual(self.req("GET",p)[0],401)
        status,h,_=self.req("POST","/login",{"username":"test-owner","password":self.password})
        self.assertEqual(status,303)
        cookie=h["Set-Cookie"].split(";",1)[0]
        for p,typ in [("/upscale/","text/html"),("/upscale/upscale.js","text/javascript"),("/upscale/upscale.css","text/css")]:
            status,h,body=self.req("GET",p,cookie=cookie)
            self.assertEqual(status,200,p)
            self.assertTrue(h["Content-Type"].startswith(typ))
            self.assertEqual(h["Cache-Control"],"private, no-store")
            self.assertTrue(body)
        status,h,_=self.req("GET","/upscale",cookie=cookie)
        self.assertEqual(status,303)
        self.assertEqual(h["Location"],"/upscale/")
        for p in ["/upscale/README.md","/upscale/../private-studio/server.py","/upscale/missing.js"]:
            self.assertEqual(self.req("GET",p,cookie=cookie)[0],404,p)
        status,h,body=self.req("GET","/",cookie=cookie)
        self.assertEqual(status,200)
        self.assertIn(b'href="/upscale/"',body)
        self.assertEqual(self.req("GET","/vi/",cookie=cookie)[2],body)
    def test_live_private_routes(self):
        self.start(True)
        for p in ["/live/","/live","/live/local-mode.html"]:
            status,h,_=self.req("GET",p)
            self.assertEqual(status,303,p)
            self.assertEqual(h["Location"],"/login")
        for p in ["/live/live.js","/live/live.css"]:
            self.assertEqual(self.req("GET",p)[0],401)
        status,h,_=self.req("POST","/login",{"username":"test-owner","password":self.password})
        self.assertEqual(status,303)
        cookie=h["Set-Cookie"].split(";",1)[0]
        for p,typ in [("/live/","text/html"),("/live/local-mode.html","text/html"),("/live/live.js","text/javascript"),("/live/live.css","text/css")]:
            status,h,body=self.req("GET",p,cookie=cookie)
            self.assertEqual(status,200,p)
            self.assertTrue(h["Content-Type"].startswith(typ))
            self.assertEqual(h["Cache-Control"],"private, no-store")
            self.assertTrue(body)
            if p=="/live/live.js":
                self.assertIn(b"wnc_live_master_session_v1",body)
                self.assertNotIn(b"studio-public-catalog",body)
            if p=="/live/":
                self.assertIn(b'id="videoFile"',body)
                self.assertNotIn(b'id="catalog"',body)
                self.assertNotIn(b'id="af"',body)
            if p=="/live/local-mode.html":
                self.assertIn(b'url=/live/',body)
        status,h,_=self.req("GET","/live",cookie=cookie)
        self.assertEqual(status,303)
        self.assertEqual(h["Location"],"/live/")
        for p in ["/live/README.md","/live/../private-studio/server.py","/live/missing.js"]:
            self.assertEqual(self.req("GET",p,cookie=cookie)[0],404,p)
    def test_proxy_origin_allowlist(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location("private_server",ROOT/"private-studio/server.py")
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        from unittest.mock import patch
        h=object.__new__(mod.Handler)
        with patch.dict(os.environ,{"LOCAL_TEST":"0"}):
            for origin,ok in [
                ("https://private-studio-production-bc9e53a8.up.railway.app",True),
                ("https://whitenoisechoir.com",True),
                ("https://www.whitenoisechoir.com",True),
                ("null",False),("",False),("https://example.invalid",False),
                ("https://whitenoisechoir.com.example.invalid",False),
                ("http://whitenoisechoir.com",False)]:
                h.headers={"Origin":origin,"Host":"internal-proxy:8080","X-Forwarded-Host":"example.invalid"}
                self.assertEqual(h.same_origin(),ok,origin)
        self.start(True)
        status,h,_=self.req("GET","/login")
        self.assertEqual(status,200)
        self.assertEqual(h["Referrer-Policy"],"same-origin")
        self.assertEqual(h["X-Frame-Options"],"DENY")
    def test_chunked_catalog_and_audio(self):
        import importlib.util,io
        from unittest.mock import patch,Mock
        spec=importlib.util.spec_from_file_location("private_media_server",ROOT/"private-studio/server.py")
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        class Upstream(io.BytesIO):
            status=200
            def __init__(self,data,headers):
                super().__init__(data);self.headers=headers
        h=object.__new__(mod.Handler)
        h.headers={};h.command="GET";h.respond=Mock()
        body=b'{"schema":"wnc_public_studio_catalog_v1","version":1,"rows":[]}'
        with patch.object(mod.OPENER,"open",return_value=Upstream(body,{"Content-Type":"application/json"})):
            h.media("studio-public-catalog/v1.json")
        h.respond.assert_called_once_with(200,body,"application/json",{})
        h.send_response=Mock();h.headers_common=Mock();h.send_header=Mock();h.end_headers=Mock();h.wfile=io.BytesIO()
        with patch.object(mod.OPENER,"open",return_value=Upstream(b"audio-test",{"Content-Type":"audio/mpeg"})):
            h.media("audio/forest-stream-real.mp3")
        self.assertEqual(h.wfile.getvalue(),b"audio-test")
        self.assertTrue(h.close_connection)
        h.send_header.assert_any_call("Connection","close")
    def test_live_catalog_through_authenticated_proxy(self):
        import json
        self.start(True)
        status,h,_=self.req("POST","/login",{"username":"test-owner","password":self.password})
        self.assertEqual(status,303)
        cookie=h["Set-Cookie"].split(";",1)[0]
        status,h,body=self.req("GET","/_media/studio-public-catalog/v1.json",cookie=cookie)
        self.assertEqual(status,200)
        data=json.loads(body)
        self.assertEqual(data["schema"],"wnc_public_studio_catalog_v1")
        self.assertGreaterEqual(len(data["rows"]),1000)
        print("AUTHENTICATED_CATALOG_ROWS",len(data["rows"]))
if __name__=="__main__":unittest.main()
