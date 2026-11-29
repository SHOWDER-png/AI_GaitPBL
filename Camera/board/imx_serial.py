#!/usr/bin/env python3
"""FRDM-i.MX95 over the USB debug console (no network needed). Mac side; needs pyserial.
The Linux console is the first of the four WCH ports; set IMX_PORT if yours differs.
Speed: about 7 KB/s of compressed data (115200 baud; faster rates did not work on this cable).
  imx.py run 'cmd' [timeout_s]     run a shell command, print output, exit with its status
  imx.py push LOCAL REMOTE         copy a file to the board (gzip+base64, per-chunk md5, final sha256)
  imx.py pull REMOTE LOCAL         copy a file from the board"""
import serial, sys, time, base64, hashlib, gzip, os, re, random
BAUD=int(os.environ.get("IMX_BAUD","115200"))
PORT=os.environ.get("IMX_PORT","/dev/cu.usbmodem01234567891")
s=serial.Serial(PORT,BAUD,timeout=0.2)
def rd(t):
    end=time.time()+t; buf=b""
    while time.time()<end:
        b=s.read(4096)
        if b: buf+=b
    return buf.decode(errors="replace")
def login():
    s.reset_input_buffer(); s.write(b"\x03\n"); o=rd(1.0)
    if "login:" in o:
        s.write(b"root\n"); o=rd(3)
        if "assword" in o: sys.exit("password required")
    s.write(b"stty -echo; export PS1='# ' TERM=dumb\n"); rd(0.8); s.reset_input_buffer()
    import atexit
    atexit.register(restore)
def restore():
    """Give the console back as a person expects it (echo on, normal prompt)."""
    try:
        s.write(b"stty echo; export PS1='\\u@\\h:\\w\\$ '\n"); time.sleep(0.3)
    except Exception:
        pass
def run(cmd,timeout=60):
    tag="__E%06d__"%random.randint(0,999999)
    s.reset_input_buffer(); s.write((cmd+"\necho "+tag+"$?\n").encode())
    buf=""; end=time.time()+timeout
    while time.time()<end:
        b=s.read(8192)
        if b:
            buf+=b.decode(errors="replace")
            m=re.search(tag+r"(\d+)",buf)
            if m:
                out=buf[:m.start()].replace("\r","")
                out="\n".join(l for l in out.split("\n") if l.strip() not in ("#",""))
                return out, int(m.group(1))
    return buf.replace("\r",""), -1
def send_paced(data, slice_=256, gap=0.004):
    for i in range(0, len(data), slice_):
        s.write(data[i:i+slice_]); s.flush(); time.sleep(gap)
def run_paced(cmd,timeout=20):
    tag="__E%06d__"%random.randint(0,999999)
    s.reset_input_buffer(); send_paced((cmd+"\necho "+tag+"$?\n").encode())
    buf=""; end=time.time()+timeout
    while time.time()<end:
        b=s.read(8192)
        if b:
            buf+=b.decode(errors="replace")
            m=re.search(tag+r"(\d+)",buf)
            if m: return buf[:m.start()], int(m.group(1))
    return buf, -1
def recover():
    s.write(b"\x03"); time.sleep(0.5); s.write(b"\n"); time.sleep(0.5); s.reset_input_buffer()
def push(local,remote,resume=True):
    raw=open(local,"rb").read(); sha=hashlib.sha256(raw).hexdigest()
    b64=base64.b64encode(gzip.compress(raw,6,mtime=0)).decode()
    state=os.path.join(os.environ.get("TMPDIR","/tmp"),"imx_push_%s.idx")%sha[:16]
    start=0
    if resume and os.path.exists(state):
        start=int(open(state).read().strip() or 0)
        print("resuming at chunk",start,flush=True)
    else:
        run("rm -rf /tmp/_p && mkdir -p /tmp/_p",10)
    CH=1500; n=(len(b64)+CH-1)//CH; t0=time.time()
    for k in range(start,n):
        chunk=b64[k*CH:(k+1)*CH]; md5=hashlib.md5(chunk.encode()).hexdigest()
        for attempt in range(8):
            o,rc=run_paced("printf %%s '%s' > /tmp/_p/%06d; md5sum < /tmp/_p/%06d"%(chunk,k,k),15)
            if md5 in o: break
            recover()
        else: sys.exit("chunk %d failed: %r"%(k,o[-200:]))
        if k%50==49: open(state,"w").write(str(k+1))
        if k%200==199: print("  %d/%d chunks, %.0fs"%(k+1,n,time.time()-t0),flush=True)
    o,rc=run("mkdir -p \"$(dirname '%s')\" && cat /tmp/_p/* | base64 -d | gunzip > '%s' && sha256sum '%s' && rm -rf /tmp/_p"%(remote,remote,remote),600)
    if sha not in o: sys.exit("SHA MISMATCH "+o)
    if os.path.exists(state): os.remove(state)
    print("push OK %s -> %s (%d bytes, %.0fs)"%(local,remote,len(raw),time.time()-t0))
def pull(remote,local):
    o,rc=run("gzip -6c '%s' | base64 -w0; echo"%remote,900)
    data=gzip.decompress(base64.b64decode("".join(o.split())))
    open(local,"wb").write(data); print("pull OK",remote,"->",local,len(data),"bytes")
if __name__=="__main__":
    login(); a=sys.argv
    if a[1]=="run":
        o,rc=run(a[2],int(a[3]) if len(a)>3 else 60); print(o); sys.exit(0 if rc==0 else 1)
    elif a[1]=="push": push(a[2],a[3])
    elif a[1]=="pull": pull(a[2],a[3])
