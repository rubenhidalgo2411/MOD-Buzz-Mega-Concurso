import struct
F=[(0,0),(60,0),(115,-52),(98,-55),(122,-60)]
CH=2336; NB=144; SPC=NB*28   # 4032 muestras por trozo
def clamp(x): return -32768 if x<-32768 else 32767 if x>32767 else x
def _pred(h1,h2,pr):
    f0,f1=F[pr]; t=h1*f0+h2*f1
    return -((-t)>>6) if t<0 else t>>6      # truncado hacia cero (verificado con los trailers originales)
def decode_block(b,h1,h2):
    sh=b[0]&15; pr=min(b[0]>>4,4)
    if sh>12: sh=9
    out=[]
    for d in b[2:16]:
        for n in (d&15,d>>4):
            if n>=8: n-=16
            s=clamp(((n<<12)>>sh)+_pred(h1,h2,pr)); out.append(s); h2=h1; h1=s
    return out,h1,h2
def decode(d, use_trailer=True):
    """devuelve (muestras, muestras_validas_o_None)"""
    out=[]; h1=h2=0; n=len(d)//CH; valid=None
    for c in range(n):
        ch=d[c*CH:(c+1)*CH]
        if use_trailer: h1,h2=struct.unpack('<hh',ch[2304:2308])
        for i in range(NB):
            o,h1,h2=decode_block(ch[i*16:i*16+16],h1,h2); out+=o
        if c==n-1: valid=(n-1)*SPC+struct.unpack('<H',ch[2332:2334])[0]
    return out,valid
def encode_block(x,h1,h2):
    """x: 28 muestras. Devuelve (bytes16, h1, h2) con el menor error cuadratico."""
    best=None
    for pr in range(5):
        for sh in range(12,-1,-1):
            step=4096>>sh
            a,b=h1,h2; err=0; nib=[]
            for s in x:
                p=_pred(a,b,pr); e=s-p
                n=int(round(e/step)) if step else 0
                n=-8 if n<-8 else 7 if n>7 else n
                r=clamp(((n<<12)>>sh)+p)
                err+=(s-r)*(s-r); nib.append(n&15); a,b=r,a
                if best is not None and err>=best[0]: break
            else:
                if best is None or err<best[0]: best=(err,pr,sh,nib,a,b)
    err,pr,sh,nib,a,b=best
    by=bytearray([(pr<<4)|sh,0])
    for i in range(0,28,2): by.append(nib[i]|(nib[i+1]<<4))
    return bytes(by),a,b
def encode(samples):
    x=list(samples)
    n=len(x)
    if n%SPC==0: x.append(0); 
    valid=len(x); chunks=(valid+SPC-1)//SPC
    x+=[0]*(chunks*SPC-len(x))
    out=bytearray(); h1=h2=0
    for c in range(chunks):
        start=bytearray(); st=(h1,h2)
        for i in range(NB):
            o=(c*NB+i)*28
            b,h1,h2=encode_block(x[o:o+28],h1,h2); start+=b
        tr=bytearray(32); tr[0:4]=struct.pack('<hh',*st)
        if c==chunks-1: tr[28:30]=struct.pack('<H',valid-(chunks-1)*SPC)
        tr[30]=0x16; tr[31]=0x01
        out+=start+tr
    return bytes(out)
def write_wav(path,samples,rate):
    import wave,array
    w=wave.open(path,'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes(array.array('h',samples).tobytes()); w.close()
