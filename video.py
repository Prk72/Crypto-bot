# Alpha Links Bot - resilient video.py replacement
# Compatible replacement module: produces vertical Shorts with voice, captions and fallback visuals.
import os, re, json, math, random, tempfile, subprocess, shutil, time, asyncio, logging
from PIL import Image, ImageDraw, ImageFont
import requests

W,H,FPS=1080,1920,30
CARD_W,CARD_H=940,750
CARD_X,CARD_Y=70,520
LINK_PILL=os.getenv("LINK_PILL","LINK DESCRIPTION MEIN")
FOOTER=os.getenv("FOOTER","Crypto • Research • Risk")
MAX_MB=float(os.getenv("MAX_VIDEO_MB","48"))
BG_MUSIC=os.getenv("BG_MUSIC","false").lower()=="true"
MUSIC_VOL=float(os.getenv("MUSIC_VOL","0.08"))
GEMINI_API_KEY=os.getenv("GEMINI_API_KEY","")
PEXELS_KEY=os.getenv("PEXELS_API_KEY","")
PIXABAY_KEY=os.getenv("PIXABAY_API_KEY","")
PEXAFY_KEY=os.getenv("PEXAFY_API_KEY","")
EDGE_VOICE_HI=os.getenv("EDGE_VOICE_HI","hi-IN-SwaraNeural")
EDGE_VOICE_EN=os.getenv("EDGE_VOICE_EN","en-IN-NeerjaNeural")
EDGE_RATE=os.getenv("EDGE_RATE","+0%")
GEMINI_VOICE=os.getenv("GEMINI_VOICE","Kore")
GEMINI_STYLE=os.getenv("GEMINI_STYLE","conversational")
TTS_MODELS=[x.strip() for x in os.getenv("GEMINI_TTS_MODELS","gemini-2.5-flash-preview-tts").split(",") if x.strip()]
ASS_FONT=os.getenv("ASS_FONT","Arial")
FONT_PATH=os.getenv("FONT_PATH","")
YELLOW=(255,220,40); GREEN=(60,235,145); WHITE=(255,255,255)
UA={"User-Agent":"Mozilla/5.0 AlphaLinksBot"}

def log(s): print("[video] "+str(s),flush=True)
def clean_text(s): return re.sub(r'\s+',' ',str(s or '')).strip()
def has_devanagari(s): return bool(re.search(r'[\u0900-\u097f]',s or ''))
def _run(cmd,timeout=600):
    try:
        p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"FFmpeg timed out ({timeout}s)") from e
    if p.returncode:
        raise RuntimeError("Command failed: "+p.stderr[-2500:])
    return p
def _font(sz):
    candidates=[FONT_PATH,"/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf","/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
    for f in candidates:
        if f and os.path.exists(f):
            try:return ImageFont.truetype(f,sz)
            except:pass
    return ImageFont.load_default()
def _wrap(d,t,f,maxw):
    out=[]; cur=""
    for w in t.split():
        trial=(cur+" "+w).strip()
        if d.textlength(trial,font=f)<=maxw:cur=trial
        else:
            if cur:out.append(cur)
            cur=w
    if cur:out.append(cur)
    return out
def _duration(p):
    try:
        r=_run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",p],30)
        return max(1,float(r.stdout.strip()))
    except:return 3.0
def _shadow_text(d,xy,text,font,fill,off=4):
    x,y=xy;d.text((x+off,y+off),text,font=font,fill=(0,0,0,190));d.text((x,y),text,font=font,fill=fill)

def make_overlay(path,scene):
    im=Image.new("RGBA",(W,H),(0,0,0,0));d=ImageDraw.Draw(im)
    for y in range(1250,H):d.line([(0,y),(W,y)],fill=(0,0,0,int(145*(y-1250)/(H-1250))))
    label=clean_text(scene.get("label","CRYPTO UPDATE")).upper()[:25]; title=clean_text(scene.get("title","UPDATE")).upper()
    size=84
    while size>42:
        tf=_font(size); lines=_wrap(d,title,tf,840)
        if len(lines)<=2:break
        size-=6
    lh=int(size*1.2); top=140; cardh=70+len(lines)*lh+36
    d.rounded_rectangle([70,top,W-70,top+cardh],radius=40,fill=(8,10,18,220),outline=(255,255,255,60),width=2)
    pf=_font(36);pw=int(d.textlength(label,font=pf))+70;px=(W-pw)//2
    d.rounded_rectangle([px,top-32,px+pw,top+32],radius=32,fill=YELLOW+(255,))
    d.text((px+35,top-21),label,font=pf,fill=(15,15,15,255))
    y=top+58
    for ln in lines:
        d.text(((W-d.textlength(ln,font=tf))/2,y),ln,font=tf,fill=WHITE+(255,));y+=lh
    d.rounded_rectangle([CARD_X-2,CARD_Y-2,CARD_X+CARD_W+2,CARD_Y+CARD_H+2],radius=38,outline=(255,255,255,100),width=3)
    stat=clean_text(scene.get("stat",""))[:14]
    if stat:
        sl=clean_text(scene.get("stat_label","")).upper()[:32]; sz=190
        while sz>75 and d.textlength(stat,font=_font(sz))>760:sz-=10
        sf=_font(sz);bb=d.textbbox((0,0),stat,font=sf);sw=bb[2]-bb[0];sh=bb[3]-bb[1];lf=_font(42)
        ph=sh+(75 if sl else 0)+100;pw=sw+130;cx,cy=W//2,CARD_Y+CARD_H//2
        d.rounded_rectangle([cx-pw//2,cy-ph//2,cx+pw//2,cy+ph//2],radius=35,fill=(5,8,16,210),outline=GREEN+(170,),width=3)
        yy=cy-ph//2+45
        if sl:d.text(((W-d.textlength(sl,font=lf))/2,yy),sl,font=lf,fill=(220,220,235,255));yy+=75
        d.text((cx-sw/2-bb[0],yy-bb[1]),stat,font=sf,fill=GREEN+(255,))
    lf=_font(34);tw=d.textlength(LINK_PILL,font=lf);x=(W-tw)/2-36
    d.rounded_rectangle([x,1545,x+tw+72,1615],radius=35,fill=(0,0,0,180),outline=(255,255,255,90),width=2)
    d.text((x+36,1562),LINK_PILL,font=lf,fill=WHITE+(255,))
    ff=_font(30);d.text(((W-d.textlength(FOOTER,font=ff))/2,1800),FOOTER,font=ff,fill=(200,200,222,235))
    im.save(path)
def make_gradient_photo(path,idx):
    pals=[((8,14,40),(60,30,110)),((6,28,40),(20,110,120)),((30,12,30),(120,40,80)),((10,20,15),(40,110,75))]
    a,b=pals[idx%len(pals)];im=Image.new("RGB",(1600,1200));d=ImageDraw.Draw(im)
    for y in range(1200):
        k=y/1200;d.line([(0,y),(1600,y)],fill=tuple(int(a[i]+(b[i]-a[i])*k) for i in range(3)))
    rnd=random.Random(idx)
    for _ in range(36):
        x,y,r=rnd.randint(0,1600),rnd.randint(0,1200),rnd.randint(50,200);c=tuple(min(255,int(b[i]+45)) for i in range(3))
        d.ellipse([x-r,y-r,x+r,y+r],outline=c,width=3)
    im.save(path,quality=90)
def make_card_mask(path):
    m=Image.new("L",(CARD_W,CARD_H),0);ImageDraw.Draw(m).rounded_rectangle([0,0,CARD_W-1,CARD_H-1],radius=36,fill=255);m.save(path)
def _download(url,path):
    with requests.get(url,headers=UA,stream=True,timeout=40) as r:
        r.raise_for_status()
        with open(path,"wb") as f:
            for ch in r.iter_content(65536):
                if ch:f.write(ch)
def fetch_photos(queries,need,workdir,used):
    results=[]
    for q in (queries or [])[:3]:
        if len(results)>=need:break
        if PEXELS_KEY:
            try:
                r=requests.get("https://api.pexels.com/v1/search",headers={"Authorization":PEXELS_KEY},params={"query":q,"orientation":"landscape","per_page":6},timeout=20);r.raise_for_status()
                for hit in r.json().get("photos",[]):
                    url=(hit.get("src") or {}).get("large2x") or (hit.get("src") or {}).get("large")
                    if not url:continue
                    fp=os.path.join(workdir,f"pexels_{hit.get('id')}.jpg")
                    if fp in used:continue
                    try:_download(url,fp);used.add(fp);results.append(fp);break
                    except Exception as e:log("Pexels download: "+str(e)[:120])
            except Exception as e:log("Pexels search: "+str(e)[:120])
        if len(results)>=need:break
        if PIXABAY_KEY:
            try:
                r=requests.get("https://pixabay.com/api/",params={"key":PIXABAY_KEY,"q":q,"image_type":"photo","orientation":"horizontal","safesearch":"true","per_page":6},timeout=20);r.raise_for_status()
                for hit in r.json().get("hits",[]):
                    url=hit.get("largeImageURL")
                    if not url:continue
                    fp=os.path.join(workdir,f"pixabay_{hit.get('id')}.jpg")
                    if fp in used:continue
                    try:_download(url,fp);used.add(fp);results.append(fp);break
                    except Exception as e:log("Pixabay download: "+str(e)[:120])
            except Exception as e:log("Pixabay search: "+str(e)[:120])
    return results
def gemini_tts(text,path,model):
    from google import genai
    client=genai.Client(api_key=GEMINI_API_KEY)
    resp=client.models.generate_content(model=model,contents=text,config={"response_modalities":["AUDIO"],"speech_config":{"voice_config":{"prebuilt_voice_config":{"voice_name":GEMINI_VOICE}}}})
    # SDK response audio payload parsing is version-dependent; try standard inline-data route.
    data=None
    try:data=resp.candidates[0].content.parts[0].inline_data.data
    except:pass
    if not data:raise RuntimeError("TTS response audio data unavailable")
    with open(path,"wb") as f:f.write(data)
def edge_tts_save(text,path):
    import edge_tts
    voice=EDGE_VOICE_HI if has_devanagari(text) else EDGE_VOICE_EN
    asyncio.run(edge_tts.Communicate(text,voice,rate=EDGE_RATE).save(path))
def synth_all(scenes,tmp):
    last=None
    # use Edge first: broadly available and avoids Gemini TTS model/API compatibility issues.
    for engine in ("edge","gemini"):
        try:
            aud=[]
            for i,sc in enumerate(scenes):
                t=clean_text(sc.get("speech") or sc.get("caption"));p=os.path.join(tmp,f"voice{i}.{ 'mp3' if engine=='edge' else 'wav'}")
                if engine=="edge":edge_tts_save(t,p)
                else:
                    if not GEMINI_API_KEY:raise RuntimeError("Gemini key absent")
                    gemini_tts(t,p,TTS_MODELS[0])
                aud.append(p)
            log("Voice engine: "+engine);return aud
        except Exception as e:log(f"TTS {engine} failed: {e}");last=e
    raise RuntimeError(f"Voice creation failed: {last}")
def _ts(t):
    cs=int(round(t*100));return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"
def _ass_color(rgb):
    r,g,b=rgb;return f"&H00{b:02X}{g:02X}{r:02X}&"
def write_ass(path,caption,emphasis,dur):
    words=clean_text(caption).upper().split();emph={re.sub(r"\W","",e.upper()) for e in (emphasis or []) if e};groups=[];cur=[]
    for w in words:
        cur.append(w)
        if len(cur)>=3 or len(" ".join(cur))>=19:groups.append(cur);cur=[]
    if cur:groups.append(cur)
    total=sum(len(" ".join(g)) for g in groups) or 1;span=max(dur-.25,.5);t=.05;events=[]
    for g in groups:
        dd=span*len(" ".join(g))/total;parts=[]
        for w in g:
            k=re.sub(r"\W","",w)
            if any(c in w for c in "$%₹") or re.search(r"\d",w):parts.append("{\\c%s}%s{\\c%s}"%(_ass_color(GREEN),w,_ass_color(WHITE)))
            elif k in emph:parts.append("{\\c%s}%s{\\c%s}"%(_ass_color(YELLOW),w,_ass_color(WHITE)))
            else:parts.append(w)
        txt="{\\fscx86\\fscy86\\t(0,90,\\fscx100\\fscy100)}"+" ".join(parts)
        events.append(f"Dialogue: 0,{_ts(t)},{_ts(t+dd)},Cap,,0,0,0,,{txt}");t+=dd
    header=("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
    f"Style: Cap,{ASS_FONT},90,&H00FFFFFF&,&H000000FF&,&H00000000&,&H80000000&,1,0,0,0,100,100,0,0,1,7,3,2,60,60,455,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    with open(path,"w",encoding="utf8") as f:f.write(header+"\n".join(events)+"\n")
def _motion(i,frames):
    n=max(frames,2);k=i%4
    if k==0:return f"1+0.13*on/{n}","iw/2-(iw/zoom/2)","ih/2-(ih/zoom/2)"
    if k==1:return f"1.13-0.13*on/{n}","iw/2-(iw/zoom/2)","ih/2-(ih/zoom/2)"
    if k==2:return f"1.08+0.05*on/{n}",f"(iw-iw/zoom)*on/{n}","ih/2-(ih/zoom/2)"
    return f"1.08+0.05*on/{n}",f"(iw-iw/zoom)*(1-on/{n})","ih/2-(ih/zoom/2)"
def render_scene(photos,overlay,ass,audio,dur,seg,mask):
    n=len(photos);frames=[int(round(dur*FPS/n))]*n;frames[-1]+=3;inputs=[];ch=[]
    for p in photos:inputs+=["-i",p]
    for i in range(n):inputs+=["-loop","1","-framerate",str(FPS),"-t",f"{frames[i]/FPS+.3:.2f}","-i",mask]
    for i in range(n):
        z,x,y=_motion(i,frames[i])
        ch.append(f"[{i}:v]split=2[a{i}][b{i}]")
        ch.append(f"[a{i}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=26,eq=brightness=-0.30:saturation=0.8,zoompan=z=1:d={frames[i]}:s={W}x{H}:fps={FPS}[bg{i}]")
        ch.append(f"[b{i}]scale=1176:936:force_original_aspect_ratio=increase,crop=1176:936,zoompan=z='{z}':x='{x}':y='{y}':d={frames[i]}:s={CARD_W}x{CARD_H}:fps={FPS},format=yuva420p[c{i}]")
        ch.append(f"[{n+i}:v]format=gray[mk{i}]");ch.append(f"[c{i}][mk{i}]alphamerge[cr{i}]")
        ch.append(f"[bg{i}][cr{i}]overlay={CARD_X}:{CARD_Y}:format=auto:shortest=1[s{i}]")
    cat="".join(f"[s{i}]" for i in range(n));ch.append(f"{cat}concat=n={n}:v=1:a=0[bg]" if n>1 else "[s0]null[bg]")
    ch.append(f"[bg][{2*n}:v]overlay=0:0:format=auto[ov]")
    fontsdir=os.path.dirname(FONT_PATH) if FONT_PATH else None;sub=f"subtitles='{ass}'"+(f":fontsdir='{fontsdir}'" if fontsdir else "")
    ch.append(f"[ov]{sub}[v]")
    cmd=["ffmpeg","-y",*inputs,"-i",overlay,"-i",audio,"-filter_complex",";".join(ch),"-map","[v]","-map",f"{2*n+1}:a","-af","aresample=48000,apad","-ac","2","-t",f"{dur:.2f}","-c:v","libx264","-preset","veryfast","-crf","17","-pix_fmt","yuv420p","-r",str(FPS),"-c:a","aac","-b:a","160k","-ar","48000",seg]
    _run(cmd,timeout=900)
def finalize(concat_path,out_path,total_sec):
    vbit=int(max(1400,min(3200,MAX_MB*8*1024/max(total_sec,1)-220)))
    voice="[0:a]highpass=f=70,acompressor=threshold=-20dB:ratio=3:attack=5:release=90,aresample=48000[v]"
    loud="loudnorm=I=-14:TP=-1.0:LRA=7";cmd=["ffmpeg","-y","-i",concat_path]
    if BG_MUSIC:
        pad="(0.5*sin(2*PI*110*t)+0.35*sin(2*PI*164.81*t)+0.3*sin(2*PI*220*t)+0.2*sin(2*PI*277.18*t))*(0.65+0.35*sin(2*PI*0.08*t))"
        cmd+=["-f","lavfi","-i",f"aevalsrc={pad}|{pad}:s=48000:d={total_sec+1:.1f}"]
        fc=f"{voice};[1:a]volume={MUSIC_VOL},lowpass=f=2200[m];[v][m]amix=inputs=2:duration=first:dropout_transition=0[mix];[mix]{loud}[a]"
    else:fc=f"{voice};[v]{loud}[a]"
    cmd+=["-filter_complex",fc,"-map","0:v","-map","[a]","-c:v","libx264","-preset","medium","-b:v",f"{vbit}k","-maxrate",f"{int(vbit*1.35)}k","-bufsize",f"{vbit*2}k","-pix_fmt","yuv420p","-profile:v","high","-c:a","aac","-b:a","160k","-ar","48000","-movflags","+faststart",out_path]
    _run(cmd,timeout=900);log(f"Final file {os.path.getsize(out_path)/1e6:.1f} MB")
    validate_video(out_path)
def validate_video(path):
    if not os.path.isfile(path) or os.path.getsize(path)<100_000:raise RuntimeError("Video missing or too small")
    r=_run(["ffprobe","-v","error","-show_entries","stream=codec_type,width,height","-of","json",path],30)
    data=json.loads(r.stdout);streams=data.get("streams",[])
    if not any(s.get("codec_type")=="video" and s.get("width")==1080 and s.get("height")==1920 for s in streams):raise RuntimeError("Output video is not valid 1080x1920")
    if not any(s.get("codec_type")=="audio" for s in streams):raise RuntimeError("Output video missing audio")
    d=_duration(path)
    if d<10 or d>180:raise RuntimeError(f"Duration invalid: {d}")
def make_video(scenes,out_path,tts_func=None,photo_func=None):
    os.makedirs(os.path.dirname(os.path.abspath(out_path)),exist_ok=True);used=set();total=0
    with tempfile.TemporaryDirectory() as tmp:
        mask=os.path.join(tmp,"mask.png");make_card_mask(mask)
        audios=[]
        if tts_func:
            for i,sc in enumerate(scenes):
                p=os.path.join(tmp,f"voice{i}.wav");tts_func(clean_text(sc.get("speech") or sc.get("caption")),p);audios.append(p)
        else:audios=synth_all(scenes,tmp)
        segs=[]
        for i,sc in enumerate(scenes):
            dur=max(_duration(audios[i])+.3,2.5);need=max(1,min(3,int(round(dur/3.2))))
            queries=[q for q in (sc.get("photo_queries") or []) if q]
            photos=(photo_func or fetch_photos)(queries,need,tmp,used)
            while len(photos)<need:
                gp=os.path.join(tmp,f"gradient{i}_{len(photos)}.jpg");make_gradient_photo(gp,i+len(photos));photos.append(gp)
            ov=os.path.join(tmp,f"overlay{i}.png");make_overlay(ov,sc);ass=os.path.join(tmp,f"caption{i}.ass");write_ass(ass,sc.get("caption") or sc.get("speech"),sc.get("emphasis"),dur)
            seg=os.path.join(tmp,f"scene{i}.mp4");render_scene(photos,ov,ass,audios[i],dur,seg,mask);segs.append(seg);total+=dur;log(f"Scene {i+1}/{len(scenes)} done, {dur:.1f}s")
        lst=os.path.join(tmp,"concat.txt")
        with open(lst,"w") as f:f.write("".join(f"file '{s}'\n" for s in segs))
        joined=os.path.join(tmp,"joined.mp4");_run(["ffmpeg","-y","-f","concat","-safe","0","-i",lst,"-c","copy",joined],timeout=300)
        finalize(joined,out_path,total)
    return total
