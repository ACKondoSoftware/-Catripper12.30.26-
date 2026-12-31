#!/usr/bin/env python3
"""AC's HQ Ripper 1.1.x GitHub Edition | AC Kondo Software
Windows x64, Python 3.10+ and Tkinter. No pip or WinGet installation.
FFmpeg/FFprobe, yt-dlp and Deno auto-download once when missing.
Uses verified cached executables from the Portable build if available.
Use only audio URLs whose content you are authorized to download and edit.
"""
import cmath, hashlib, math, os, queue, shutil, struct, subprocess, sys
import tempfile, threading, time, wave, zipfile
from array import array
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen, Request
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

FILES=False
RATE=44100
MODES=('HQ Rip','rave.dj','Blend','Layer','Sidechain')
BUNDLE_SHA='a6e7417cca3cf1b2224897073d88541fdb08820c0bedb91d205d6a86bc22ea04'
TOOL_HASHES={'ffmpeg.exe': 'ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07', 'ffprobe.exe': 'df0199f606faa88e9ad192732a7c3987acfb647663534c297772e17730611a08', 'deno.exe': '428008ea031e5de664a50d321e1f628bde45d6d40d333e861868b1af412340b2', 'yt-dlp.exe': '4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6'}
TOOLS=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData'/'Local')))/'ACKondoSoftware'/'HQRipper'/('portable-'+BUNDLE_SHA[:12])
CANCEL=threading.Event()

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while b:=f.read(1024*1024): h.update(b)
    return h.hexdigest()

def valid_tool(n):
    p=TOOLS/n
    try: return p.is_file() and sha(p)==TOOL_HASHES[n]
    except OSError: return False

def verify_tools(report):
    versions={}
    for n,arg in [('yt-dlp.exe','--version'),('ffmpeg.exe','-version'),('ffprobe.exe','-version'),('deno.exe','--version')]:
        if not valid_tool(n):
            raise RuntimeError(f'{n} is missing or damaged in {TOOLS}. Click Setup / Retry.')
        report('Checking '+n+'…')
        try:
            output=command([TOOLS/n,arg],timeout=60).strip()
        except (OSError,RuntimeError) as e:
            raise RuntimeError(f'{n} exists but could not run: {e}\nTools folder: {TOOLS}') from e
        versions[n]=output.splitlines()[0] if output else 'version not reported'
    return 'Ready • yt-dlp '+versions['yt-dlp.exe']+' • FFmpeg / FFprobe / Deno OK'

# Exact upstream releases matching the portable bundle's executable hashes.
SOURCES = (
    ('FFmpeg/FFprobe', 'https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip', ('ffmpeg.exe','ffprobe.exe'), True, 160*1024**2),
    ('yt-dlp', 'https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp.exe', ('yt-dlp.exe',), False, 40*1024**2),
    ('Deno', 'https://github.com/denoland/deno/releases/download/v2.9.10/deno-x86_64-pc-windows-msvc.zip', ('deno.exe',), True, 80*1024**2),
)
def download(url,path,report,label,limit):
    start=time.monotonic()
    with urlopen(Request(url,headers={'User-Agent':'HQ-Ripper/1.1'}),timeout=30) as response, path.open('wb') as out:
        if urlparse(response.geturl()).scheme!='https': raise RuntimeError('HTTPS download required')
        length=int(response.headers.get('Content-Length') or 0)
        if length>limit: raise RuntimeError('Unexpected download size')
        done=0
        while True:
            if CANCEL.is_set(): raise RuntimeError('Stopped')
            if time.monotonic()-start>900: raise RuntimeError('Download timed out')
            data=response.read(256*1024)
            if not data: break
            done+=len(data)
            if done>limit: raise RuntimeError('Download exceeds expected size')
            out.write(data)
            if done//1048576!=(done-len(data))//1048576:
                report(f'Downloading {label}: {done//1048576} MiB'+(f' / {length//1048576} MiB' if length else ''))
        if length and done!=length: raise RuntimeError('Incomplete download')

def unpack(report):
    if os.name!='nt' or struct.calcsize('P')!=8:
        raise RuntimeError('Run on 64-bit Windows Python.')
    if all(valid_tool(n) for n in TOOL_HASHES): return verify_tools(report)
    TOOLS.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='hqrip-setup-',dir=TOOLS.parent) as tmp:
        stage=Path(tmp)
        for label,url,names,zipped,limit in SOURCES:
            missing=[n for n in names if not valid_tool(n)]
            if not missing: continue
            report('Downloading '+label+' from official release…')
            blob=stage/('download.zip' if zipped else 'download.exe')
            try: download(url,blob,report,label,limit)
            except Exception as exc: raise RuntimeError(f'Could not download {label}: {exc}') from exc
            if zipped:
                with zipfile.ZipFile(blob) as z:
                    for name in missing:
                        matches=[i for i in z.infolist() if not i.is_dir() and i.filename.split('/')[-1]==name]
                        if len(matches)!=1 or matches[0].file_size>160*1024**2:
                            raise RuntimeError('Unexpected archive layout for '+name)
                        with z.open(matches[0]) as src,(stage/name).open('wb') as dst:
                            shutil.copyfileobj(src,dst)
            else: os.replace(blob,stage/missing[0])
            for name in missing:
                if sha(stage/name)!=TOOL_HASHES[name]: raise RuntimeError('Checksum mismatch for '+name+'; installation stopped.')
            for name in missing:
                if CANCEL.is_set(): raise RuntimeError('Stopped')
                os.replace(stage/name,TOOLS/name)
                if not valid_tool(name): raise RuntimeError(name+' missing or corrupted after installation.')
            blob.unlink(missing_ok=True)
    return verify_tools(report)

def command(args,report=None,timeout=300):
    args=[str(x) for x in args]
    env=os.environ.copy()
    env['PATH']=str(TOOLS)+os.pathsep+env.get('PATH','')
    with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env=env) as child:
        start=time.monotonic()
        while True:
            if CANCEL.is_set() or time.monotonic()-start>timeout:
                child.kill()
                try: child.communicate(timeout=3)
                except subprocess.TimeoutExpired: pass
                raise RuntimeError('Stopped or operation timed out.')
            try: buf,_=child.communicate(timeout=1);break
            except subprocess.TimeoutExpired as e:
                if report:
                    lines=(e.output or b'').decode(errors='replace').strip().splitlines()
                    report(lines[-1][-100:] if lines else f'Working… {int(time.monotonic()-start)}s')
        text=buf.decode(errors='replace')
        if child.returncode: raise RuntimeError(text[-1200:] or f'Program exit {child.returncode}')
        return text

def ffmpeg(*args,report=None):
    return command([TOOLS/'ffmpeg.exe','-hide_banner','-nostdin','-y',*args],report)

def fetch(url,folder,tag,report):
    u=urlparse(url)
    if u.scheme not in ('https','http') or not u.netloc: raise ValueError('Enter an authorized HTTP(S) audio URL.')
    # No playlist, cookies, authentication, DRM bypass or configuration files.
    if not (TOOLS/'yt-dlp.exe').is_file():
        raise RuntimeError(f'yt-dlp.exe disappeared from {TOOLS}. Click Setup / Retry.')
    command([TOOLS/'yt-dlp.exe','--ignore-config','--no-playlist','--newline',
             '--ffmpeg-location',TOOLS,'--js-runtimes','deno:'+str(TOOLS/'deno.exe'),
             '-f','bestaudio/best','-o',str(folder/(tag+'.%(ext)s')),'--',url],report)
    files=[p for p in folder.glob(tag+'.*') if p.is_file() and p.suffix not in ('.part','.ytdl')]
    if len(files)!=1: raise RuntimeError('Download did not produce one complete audio file.')
    target=folder/(tag+'_pcm.wav')
    ffmpeg('-i',files[0],'-t','600','-ac','2','-ar',str(RATE),'-c:a','pcm_s16le',target,report=report)
    return target

def fft(data):
    a=[complex(x) for x in data]; n=len(a);j=0
    for i in range(1,n):
        b=n>>1
        while j&b: j^=b;b>>=1
        j^=b
        if i<j: a[i],a[j]=a[j],a[i]
    m=2
    while m<=n:
        w0=cmath.exp(-2j*math.pi/m)
        for k in range(0,n,m):
            w=1
            for j in range(k,k+m//2):
                u=a[j];v=a[j+m//2]*w
                a[j]=u+v;a[j+m//2]=u-v;w*=w0
        m*=2
    return a

def analyze(path):
    # A short 8 kHz analysis window, pure Python. Approximate tempo and tonic.
    with wave.open(str(path),'rb') as w:
        rate=w.getframerate(); vals=array('h',w.readframes(min(w.getnframes(),rate*24)))
        if sys.byteorder!='little': vals.byteswap()
    if len(vals)<rate*3: raise ValueError('Tracks need at least three seconds of audio.')
    n=1024; hop=256; prev=[0.0]*(n//2); flux=[]; chroma=[0.0]*12
    win=[0.5-0.5*math.cos(2*math.pi*i/(n-1)) for i in range(n)]
    pitch=[]
    for j in range(n//2):
        hz=j*rate/n
        pitch.append(round(69+12*math.log2(hz/440))%12 if 65<=hz<=3500 else None)
    for offset in range(0,len(vals)-n+1,hop):
        if CANCEL.is_set(): raise RuntimeError('Stopped')
        mags=[abs(x) for x in fft([vals[offset+i]*win[i]/32768 for i in range(n)])[:n//2]]
        lg=[math.log1p(x) for x in mags]
        flux.append(sum(max(0,b-a) for a,b in zip(prev,lg)));prev=lg
        for j,p in enumerate(pitch):
            if p is not None: chroma[p]+=mags[j]**2
    mean=sum(flux)/len(flux); flux=[x-mean for x in flux]
    lo=max(1,round(60*rate/hop/180));hi=min(len(flux)//2,round(60*rate/hop/65))
    if max(abs(x) for x in flux)<1e-8 or hi<lo: bpm=120.0
    else:
        lag=max(range(lo,hi+1),key=lambda k:sum(a*b for a,b in zip(flux[:-k],flux[k:]))/(len(flux)-k))
        bpm=60*rate/(hop*lag)
    major=(6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88)
    minor=(6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17)
    def score(p,k):
        m=sum(p)/12
        return sum(chroma[i]*(p[(i-k)%12]-m) for i in range(12))/math.sqrt(sum((x-m)**2 for x in p))
    k,mode=max(((k,m) for k in range(12) for m in ('major','minor')),key=lambda z:score(major if z[1]=='major' else minor,z[0]))
    return bpm,k,mode

def tempo_chain(factor):
    parts=[]
    while factor>2:parts.append('atempo=2');factor/=2
    while factor<.5:parts.append('atempo=0.5');factor*=2
    return parts+[f'atempo={factor:.8f}']

def mix_graph(mode,bpm,balance):
    b=max(0,min(1,float(balance))); phrase=32*60/bpm
    if mode=='HQ Rip':
        w=f'{b}*clip((t-{phrase/2})/2,0,1)'
        first=f'1-0.75*({w})';second=w
    elif mode=='rave.dj':
        w=f'{b}*(0.5-0.5*cos(PI*t/{phrase}))'
        first=f'1-({w})';second=w
    elif mode=='Blend': first=str(1-b);second=str(b)
    elif mode=='Layer': first='1';second=str(b)
    else:
        ratio=1+b*7
        return f'[1:a]asplit=2[side][music];[0:a][side]sidechaincompress=threshold=0.05:ratio={ratio}:attack=15:release=70[a];[music]volume={b}[b];[a][b]amix=inputs=2:duration=shortest:normalize=0,alimiter=limit=0.97:level=false[mix]'
    return f"[0:a]volume='{first}':eval=frame[a];[1:a]volume='{second}':eval=frame[b];[a][b]amix=inputs=2:duration=shortest:normalize=0,alimiter=limit=0.97:level=false[mix]"

def render(url1,url2,mode,balance,keymatch,dest,report):
    with tempfile.TemporaryDirectory(prefix='hqrip-') as d:
        folder=Path(d)
        report('Downloading authorized track 1…');a=fetch(url1,folder,'t1',report)
        report('Downloading authorized track 2…');b=fetch(url2,folder,'t2',report)
        estimates=[]
        for index,p in enumerate((a,b),1):
            sample=folder/f'analysis{index}.wav'
            ffmpeg('-i',p,'-t','24','-ac','1','-ar','8192','-c:a','pcm_s16le',sample)
            report(f'Analyzing track {index}…');estimates.append(analyze(sample))
        (bpm1,k1,m1),(bpm2,k2,m2)=estimates
        shift=(k1-k2+6)%12-6 if keymatch else 0
        pitch=2**(shift/12);filters=[]
        if shift:filters=[f'asetrate={RATE*pitch:.6f}',f'aresample={RATE}']
        filters+=tempo_chain((bpm1/bpm2)/pitch)
        aligned=folder/'aligned.wav'
        report(f'{bpm1:.1f} / {bpm2:.1f} BPM | pitch {shift:+d} semitones')
        ffmpeg('-i',b,'-af',','.join(filters),'-ac','2','-ar',str(RATE),'-c:a','pcm_s16le',aligned,report=report)
        mix=folder/'mix.wav'
        ffmpeg('-i',a,'-i',aligned,'-filter_complex',mix_graph(mode,bpm1,balance),'-map','[mix]','-ar',str(RATE),'-c:a','pcm_s16le',mix,report=report)
        ext=Path(dest).suffix.lower()
        tmp=folder/('export'+ext)
        if ext=='.wav':shutil.copyfile(mix,tmp)
        elif ext=='.mp3':ffmpeg('-i',mix,'-c:a','libmp3lame','-q:a','2',tmp,report=report)
        elif ext=='.mp4':ffmpeg('-f','lavfi','-i','color=c=black:s=640x360:r=25','-i',mix,'-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest',tmp,report=report)
        else:raise ValueError('Choose WAV, MP3 or MP4.')
        # Stage alongside destination so an interrupted export preserves an existing file.
        target=Path(dest)
        with tempfile.NamedTemporaryFile(prefix='.hqrip-',suffix=ext,dir=target.parent,delete=False) as outf:
            staged=Path(outf.name)
        try:
            shutil.copyfile(tmp,staged)
            if CANCEL.is_set(): raise RuntimeError('Stopped')
            os.replace(staged,target)
        finally:
            staged.unlink(missing_ok=True)

class App:
    def __init__(self,root):
        self.root=root;self.q=queue.Queue();self.ready=False;root.title("AC's HQ Ripper 1.1.x GitHub Edition")
        root.configure(bg='#131124');root.update_idletasks()
        root.geometry(f'600x400+{max(0,(root.winfo_screenwidth()-600)//2)}+{max(0,(root.winfo_screenheight()-400)//2)}')
        root.minsize(600,400)
        st=ttk.Style();st.theme_use('clam')
        st.configure('TFrame',background='#131124');st.configure('TLabel',background='#131124',foreground='#f1eaff')
        st.configure('TButton',background='#773add',foreground='white');st.map('TButton',background=[('active','#a85eff')])
        st.configure('TCheckbutton',background='#131124',foreground='#f1eaff')
        f=ttk.Frame(root,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text="HQ RIPPER  /  mashup studio",font=('TkDefaultFont',20,'bold')).pack(anchor='w')
        ttk.Label(f,text="Two tracks. One mix.  •  CatSDK 1.1.x  •  FILES = OFF").pack(anchor='w',pady=(0,5))
        self.inputs=[]
        for label in ('01  /  FIRST TRACK — paste authorized audio URL','02  /  SECOND TRACK — paste authorized audio URL'):
            ttk.Label(f,text=label).pack(anchor='w')
            e=ttk.Entry(f);e.pack(fill='x',pady=(2,6));self.inputs.append(e)
        row=ttk.Frame(f);row.pack(fill='x',pady=3)
        self.mode=tk.StringVar(value='rave.dj');ttk.Combobox(row,textvariable=self.mode,values=MODES,state='readonly',width=16).pack(side='left')
        self.key=tk.BooleanVar(value=True);ttk.Checkbutton(row,text='Match tonic',variable=self.key).pack(side='right')
        self.balance=tk.DoubleVar(value=.65);ttk.Label(f,text='BLEND  /  track 2 strength').pack(anchor='w')
        ttk.Scale(f,from_=0,to=1,variable=self.balance).pack(fill='x')
        row=ttk.Frame(f);row.pack(fill='x',pady=8)
        self.btn=ttk.Button(row,text='CREATE MASHUP',command=self.start,state='disabled');self.btn.pack(side='left',fill='x',expand=True,padx=(0,3))
        self.retry=ttk.Button(row,text='Setup / Retry',command=self.setup,state='disabled');self.retry.pack(side='left',fill='x',expand=True,padx=3)
        self.tools_button=ttk.Button(row,text='Tools',command=self.open_tools);self.tools_button.pack(side='left',padx=3)
        self.stop=ttk.Button(row,text='Stop',command=CANCEL.set,state='disabled');self.stop.pack(side='left',padx=(3,0))
        self.status=ttk.Label(f,text='Checking tools… (first setup downloads if missing)',wraplength=570);self.status.pack(anchor='w')
        self.bar=ttk.Progressbar(f,mode='indeterminate');self.bar.pack(fill='x',pady=3)
        ttk.Label(f,text='© AC Kondo 2026 • Authorized audio only').pack(side='bottom',anchor='w')
        root.after(100,self.poll);root.after(100,self.setup)
    def work(self,fn,success):
        CANCEL.clear();self.btn.config(state='disabled');self.retry.config(state='disabled');self.stop.config(state='normal');self.bar.start(12)
        def worker():
            try:
                result=fn(lambda s:self.q.put(('status',s)))
                self.q.put((success,result if success=='setup' else 'Export complete'))
            except Exception as e:self.q.put(('error',str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def open_tools(self):
        if not TOOLS.is_dir():
            messagebox.showinfo('Tools','Run Setup / Retry first.')
            return
        try: os.startfile(str(TOOLS))
        except OSError as e: messagebox.showerror('Tools',str(e))
    def setup(self):
        self.ready=False;self.work(unpack,'setup')
    def start(self):
        if not all(urlparse(e.get().strip()).scheme in ('http','https') and urlparse(e.get().strip()).netloc for e in self.inputs):
            messagebox.showerror('HQ Ripper','Enter two authorized HTTP(S) audio URLs.')
            return
        dest=filedialog.asksaveasfilename(initialfile='HIGH_QUALITY_RIP.wav',defaultextension='.wav',filetypes=[('WAV','*.wav'),('MP3','*.mp3'),('MP4','*.mp4')])
        if not dest:return
        args=(*[e.get().strip() for e in self.inputs],self.mode.get(),self.balance.get(),self.key.get(),dest)
        self.work(lambda report:render(*args,report),'render')
    def poll(self):
        try:
            while True:
                kind,msg=self.q.get_nowait();self.status.config(text=msg)
                if kind!='status':
                    if kind=='setup': self.ready=True
                    self.bar.stop();self.stop.config(state='disabled');self.retry.config(state='normal');self.btn.config(state='normal' if self.ready else 'disabled')
                    if kind=='error':messagebox.showerror('HQ Ripper',msg)
                    if kind=='render':messagebox.showinfo('HQ Ripper',msg)
        except queue.Empty:pass
        self.root.after(100,self.poll)

if __name__=='__main__':
    if '--setup-only' in sys.argv or '--check-tools' in sys.argv:
        try:
            print(unpack(print) if '--setup-only' in sys.argv else verify_tools(print))
            print('Tools folder:', TOOLS)
        except Exception as error:
            print(error,file=sys.stderr);sys.exit(1)
    else:
        root=tk.Tk();App(root);root.mainloop()

