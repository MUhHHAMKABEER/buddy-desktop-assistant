"""The phone link on its own: signing, replays, wrong codes, privacy, and the words that start it.  Run: .venv\\Scripts\\python.exe -u test_phone.py"""
import sys,os,time,json,hmac,hashlib,secrets,threading,http.client,io,wave; sys.path.insert(0,os.getcwd())
import numpy as np, remote, commands
bad=0
def ck(n,ok,x=""):
    global bad
    bad+=not ok; print("ok   " if ok else "WRONG",n,x if not ok else "")
got=[]; st={"busy":False,"asking":False,"locked":False}
tone=(np.sin(np.arange(24000)/20).astype(np.float32)*.5,24000)
CODE="ABCDEFGH23456789"; PORT=8799
r=remote.Remote(CODE,lambda w:got.append(w),lambda:got.append("STOP"),lambda:dict(st),lambda t:tone,PORT); r.start()
def req(path,body=b"{}",code=CODE,ts=None,nonce=None,host="127.0.0.1",method="POST",head=None):
    ts=ts or str(int(time.time())); nonce=nonce or secrets.token_hex(8)
    sig=hmac.new(code.encode(),"\n".join([path,ts,nonce]).encode()+b"\n"+body,hashlib.sha256).hexdigest()
    c=http.client.HTTPConnection("127.0.0.1",PORT,timeout=30); c.request(method,path,body if method=="POST" else None,{"Host":host,"X-Time":ts,"X-Nonce":nonce,"X-Sign":sig,**(head or {})}); a=c.getresponse(); d=a.read(); c.close()
    return a.status,d,a
s,d,a=req("/",method="GET"); ck("page",s==200 and b"Buddy" in d); ck("csp","frame-ancestors 'none'" in a.headers["Content-Security-Policy"])
ck("icon",req("/icon.png",method="GET")[1][:4]==b"\x89PNG"); ck("no other files",req("/../.env",method="GET")[0]==404 and req("/remote.py",method="GET")[0]==404)
ck("tailscale host",req("/",method="GET",host="x.tail1.ts.net")[0]==200); ck("foreign host refused",req("/",method="GET",host="evil.com")[0]==404 and req("/say",host="evil.com")[0]==404)
ck("say",req("/say",json.dumps({"text":" open chrome "}).encode())[0]==200 and got[-1]=="open chrome")
ck("empty say",req("/say",b'{"text":""}')[0]==200 and len(got)==1)
n="a"*16; req("/say",b'{"text":"x"}',nonce=n); ck("replay refused",req("/say",b'{"text":"x"}',nonce=n)[0]==401 and len(got)==2)
s,d,_=req("/say",b'{"text":"y"}',ts=str(int(time.time())-300)); ck("old request refused, told the time",s==401 and "now" in json.loads(d) and len(got)==2)
ck("bad json",req("/say",b'nope')[0]==400); ck("too big",req("/say",b'x'*5000)[0]==404); ck("stop",req("/stop")[0]==200 and got[-1]=="STOP")
w=remote.write_sound(np.sin(np.arange(16000)/10).astype(np.float32),16000); ck("voice",req("/voice",w)[0]==200 and len(got[-1])==16000); ck("bad sound",req("/voice",b"junk")[0]==400)
w2=remote.write_sound(tone[0],24000); ck("wrong rate refused",req("/voice",w2)[0]==400)
p=json.loads(req("/poll")[1]); ck("poll first",p["items"]==[] and p["state"]==st)
def later(): time.sleep(1); r.note("Done.",speak=True)
threading.Thread(target=later).start(); t=time.time(); p2=json.loads(req("/poll",json.dumps({"after":0,"start":p["start"],"state":p["state"]}).encode())[1]); ck("long poll wakes",.8<time.time()-t<2 and p2["items"][0]["text"]=="Done.",time.time()-t)
st2=threading.Timer(1,lambda:(st.update(busy=True),r.stir())); st2.start(); t=time.time(); p3=json.loads(req("/poll",json.dumps({"after":p2["last"],"start":p["start"],"state":p2["state"]}).encode())[1]); ck("state change wakes",p3["state"]["busy"] and time.time()-t<2)
s,d,a=req("/speech",json.dumps({"id":p2["last"]}).encode()); ck("speech is wav",a.headers["Content-Type"]=="audio/wav" and wave.open(io.BytesIO(d)).getframerate()==24000); ck("speech unknown",json.loads(req("/speech",b'{"id":99}')[1]).get("none"))
k={"X-Key":remote.siri_key(CODE)}
threading.Timer(.7,lambda:r.note("Opening Chrome.",speak=True)).start(); ck("siri",json.loads(req("/siri",b'{"text":"open chrome"}',head=k)[1])["answer"]=="Opening Chrome.")
threading.Timer(.7,lambda:r.note("Ali: secret",speak=True,private=True)).start(); ck("siri private",b"secret" not in req("/siri",b'{"text":"whatsapp"}',head=k)[1])
ck("siri wrong key",req("/siri",b'{"text":"x"}',head={"X-Key":"no"})[0]==401); ck("siri key can't sign",req("/say",b'{"text":"x"}',code=remote.siri_key(CODE))[0]==401)
r.items[-1]["at"]-=200; ck("private forgotten",b"secret" not in req("/poll")[1])
res=[]; x=threading.Thread(target=lambda:res.append(req("/poll",json.dumps({"after":r.count,"start":r.start_id,"state":st}).encode())[0])); x.start(); time.sleep(.5); r.new_code("Z"*16); x.join(5); ck("open request ends when disconnected",res==[401],res); ck("old code dead",req("/poll")[0]==401)
for _ in range(10): req("/poll",code="WRONG")
ck("locked out after 10",req("/poll",code="Z"*16)[0]==429)
N=commands.normalize
for s in ("connect my phone","Connect to my iPhone.","pair my phone","can you connect my phone to you","set up my iphone","show me the phone code","how do i connect my phone","connect my mobile","connect with my mobile phone please","link my phone to this laptop"): ck("connect: "+s,bool(remote.CONNECT.search(N(s))) and not remote.FORGET.search(N(s)),N(s))
for s in ("disconnect my phone","remove my phone","forget all phones","unpair my iphone","disconnect the phone please"): ck("forget: "+s,bool(remote.FORGET.search(N(s))),N(s))
for s in ("connect my phone to bluetooth","forget my phone number","add phone to my shopping list","remove phone from my list","connect my headphones","search for iphone 16","how do i connect my phone to the wifi","remind me to charge my phone","set up a call with my phone company","open phone link","block my phone number"): ck("neither: "+s,not remote.CONNECT.search(N(s)) and not remote.FORGET.search(N(s)),N(s))
remote._tailscale=lambda *a,wait=0:SAID[a[0]]; remote._sign_in_page=lambda:"https://login.tailscale.com/a/1"
run=lambda state:(0,json.dumps({"BackendState":state,"Self":{"DNSName":"mk.tail1.ts.net."}}))
for name,said,want in (("missing",{"status":(-1,"")},("missing","")),("sign in",{"status":run("NeedsLogin")},("signin","https://login.tailscale.com/a/1")),("off",{"status":run("Stopped")},("off","")),
                       ("allow",{"status":run("Running"),"serve":(1,"Serve is not enabled.\nhttps://login.tailscale.com/f/serve?node=x\n")},("allow","https://login.tailscale.com/f/serve?node=x")),
                       ("ready",{"status":run("Running"),"serve":(0,"")},("ok","https://mk.tail1.ts.net")),("no answer",{"status":(1,"")},("failed",""))):
    SAID=said; ck("link: "+name,remote.link(8765)==want,remote.link(8765))
print("bad",bad); os._exit(bad>0)
