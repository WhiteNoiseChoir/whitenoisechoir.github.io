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
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=10)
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
        status,h,body=self.req("GET","/",cookie=cookie);self.assertEqual(status,200);self.assertIn(b"Nature Sound Studio",body);self.assertEqual(h["Cache-Control"],"private, no-store")
        self.assertEqual(self.req("GET","/vi/",cookie=cookie)[0],200)
        status,h,body=self.req("GET","/studio-engine.js",cookie=cookie);self.assertEqual(status,200);self.assertIn(b"location.origin + '/_media/'",body)
        self.assertEqual(self.req("GET","/data/elite-studio-trial-v1.json",cookie=cookie)[0],200)
        for p in ["/private-studio/server.py","/.git/config","/Dockerfile","/AGENTS.md","/data/../private-studio/server.py","/_media/../private-studio/server.py"]:
            self.assertEqual(self.req("GET",p,cookie=cookie)[0],404,p)
        self.assertEqual(self.req("POST","/logout",{},cookie=cookie,origin=False)[0],403)
        self.assertEqual(self.req("POST","/logout",{},cookie=cookie)[0],303)
        self.assertEqual(self.req("GET","/data/elite-studio-trial-v1.json",cookie=cookie)[0],401)
        for _ in range(10):self.assertEqual(self.req("POST","/login",{"username":"wrong","password":"wrong"})[0],401)
        self.assertEqual(self.req("POST","/login",data)[0],429)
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
if __name__=="__main__":unittest.main()
