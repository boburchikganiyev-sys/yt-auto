"""Bobur kinosi: Veo (Gemini API) kliplari + ispancha diktor + musiqa + subtitr + (ixtiyoriy) YouTube.
Rejimlar: python film/film.py gen N | assemble | upload"""
import asyncio, faulthandler, json, os, subprocess, sys, textwrap, time
import requests
faulthandler.dump_traceback_later(900, repeat=True, file=sys.stdout)
D=os.path.dirname(os.path.abspath(__file__)); CL=os.path.join(D,"clips"); MAN=os.path.join(D,"manual")
TMP=os.path.join(D,"tmp"); OUT=os.path.join(D,"out")
for p in (CL,MAN,TMP,OUT): os.makedirs(p,exist_ok=True)
API="https://generativelanguage.googleapis.com/v1beta"
KEY=os.environ.get("GEMINI_API_KEY","")
H={"x-goog-api-key":KEY,"Content-Type":"application/json"}
DATA=json.load(open(os.path.join(D,"scenes.json"),encoding="utf-8")); SC=DATA["scenes"]
VOICE=os.environ.get("VOICE","es-MX-JorgeNeural")
PRICE_PER_SEC=0.05  # Veo 3.1 Lite 720p (Google e'loni); haqiqiy narxni Google hisobida tekshiring
def log(*a): print(*a,flush=True)
def run(c,t=180):
    try: r=subprocess.run(c,capture_output=True,text=True,timeout=t,stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired: log("CMD TIMEOUT:"," ".join(c)[:300]); sys.exit(1)
    if r.returncode: log("CMD FAILED:"," ".join(c)[:300]); log(r.stderr[-1500:]); sys.exit(1)
    return r.stdout
def dur(p): return float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]).strip())
def clip_path(n):
    for d in (MAN,CL):
        p=os.path.join(d,f"{n:02d}.mp4")
        if os.path.exists(p): return p
    return None

def pick_model():
    forced=os.environ.get("VEO_MODEL","").strip()
    if forced: return forced
    r=requests.get(f"{API}/models?pageSize=200",headers=H,timeout=60)
    if r.status_code!=200: log("Modellar ro'yxati xatosi:",r.status_code,r.text[:400]); sys.exit(1)
    names=[m["name"].split("/")[-1] for m in r.json().get("models",[]) if "veo" in m["name"] and "predictLongRunning" in m.get("supportedGenerationMethods",[])]
    log("Mavjud Veo modellari:",names)
    for key in ("lite","fast"):
        for n in names:
            if key in n: return n
    if names: return names[0]
    log("Veo modeli topilmadi. Kalit to'lov ulangan loyihaga tegishli emasga o'xshaydi."); sys.exit(1)

def gen_one(model,sc):
    body={"instances":[{"prompt":sc["prompt"]}],
          "parameters":{"aspectRatio":"16:9","resolution":"720p","durationSeconds":8,
                        "negativePrompt":"text, subtitles, captions, watermark, modern objects, cartoon, deformed faces"}}
    r=requests.post(f"{API}/models/{model}:predictLongRunning",headers=H,json=body,timeout=120)
    if r.status_code!=200:
        log(f"  [{sc['n']}] so'rov xatosi {r.status_code}: {r.text[:500]}"); return False
    op=r.json()["name"]
    for _ in range(90):
        time.sleep(10)
        s=requests.get(f"{API}/{op}",headers=H,timeout=60).json()
        if s.get("done"): break
    else:
        log(f"  [{sc['n']}] vaqt tugadi"); return False
    if "error" in s: log(f"  [{sc['n']}] xato:",json.dumps(s["error"])[:500]); return False
    resp=s.get("response",{}).get("generateVideoResponse",{})
    samples=resp.get("generatedSamples") or []
    if not samples:
        log(f"  [{sc['n']}] filtr: ",json.dumps(resp)[:500]); return False
    uri=samples[0]["video"]["uri"]
    raw=os.path.join(TMP,f"raw{sc['n']:02d}.mp4")
    d=requests.get(uri,headers={"x-goog-api-key":KEY},timeout=300,allow_redirects=True)
    if d.status_code!=200: log(f"  [{sc['n']}] yuklab olish xatosi {d.status_code}"); return False
    open(raw,"wb").write(d.content)
    run(["ffmpeg","-nostdin","-v","error","-y","-i",raw,"-c:v","libx264","-preset","veryfast","-crf","24","-vf","scale=1280:720,fps=24,format=yuv420p","-c:a","aac","-b:a","96k",os.path.join(CL,f"{sc['n']:02d}.mp4")])
    return True

def cmd_gen(limit):
    todo=[s for s in SC if not clip_path(s["n"])][:limit]
    log(f"Yaratiladigan klip: {len(todo)} ta | taxminiy narx: ${len(todo)*8*PRICE_PER_SEC:.2f}")
    if not todo: log("Hammasi tayyor"); return
    if not KEY: log("GEMINI_API_KEY yo'q"); sys.exit(1)
    model=pick_model(); log("Model:",model)
    ok=0
    for sc in todo:
        log(f"Klip {sc['n']:02d}: {sc['title']}")
        if gen_one(model,sc): ok+=1; log("  tayyor")
    log(f"Natija: {ok}/{len(todo)} klip yaratildi")
    if ok==0: sys.exit(1)

async def tts(text,path):
    import edge_tts
    last=None
    for a in range(4):
        try:
            await asyncio.wait_for(edge_tts.Communicate(text,VOICE,rate="-6%").save(path),timeout=40); return
        except Exception as e: last=e; log("TTS qayta urinish",a+1,repr(e))
    raise last

def cmd_assemble():
    miss=[s["n"] for s in SC if not clip_path(s["n"])]
    if miss: log("Yetishmayotgan kliplar:",miss); sys.exit(1)
    font="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"; segs=[]
    for s in SC:
        n=f"{s['n']:02d}"; mp3=os.path.join(TMP,f"v{n}.mp3"); seg=os.path.join(TMP,f"s{n}.mp4")
        asyncio.run(tts(s["narration"],mp3)); d=dur(mp3); tempo=max(1.0,min(1.4,d/7.0))
        txt=os.path.join(TMP,f"t{n}.txt"); open(txt,"w",encoding="utf-8").write("\n".join(textwrap.wrap(s["narration"],52)))
        dt=(f"drawtext=fontfile={font}:textfile={txt}:fontsize=34:fontcolor=white:borderw=4:bordercolor=black@0.85:"
            f"x=(w-text_w)/2:y=h-text_h-45:line_spacing=8")
        fc=(f"[1:a]atempo={tempo},adelay=500|500,volume=1.5,apad=whole_dur=8[v];[0:a]volume=0.15,apad=whole_dur=8[o];"
            f"[o][v]amix=inputs=2:duration=longest:normalize=0,atrim=0:8[a];[0:v]scale=1280:720,fps=24,{dt},format=yuv420p[vv]")
        # klipda audio bo'lmasligi mumkin
        has_a=run(["ffprobe","-v","error","-select_streams","a","-show_entries","stream=codec_type","-of","csv=p=0",clip_path(s["n"])]).strip()
        if not has_a:
            fc=(f"[1:a]atempo={tempo},adelay=500|500,volume=1.5,apad=whole_dur=8,atrim=0:8[a];[0:v]scale=1280:720,fps=24,{dt},format=yuv420p[vv]")
        run(["ffmpeg","-nostdin","-v","error","-y","-i",clip_path(s["n"]),"-i",mp3,"-filter_complex",fc,"-map","[vv]","-map","[a]","-t","8",
             "-c:v","libx264","-preset","veryfast","-crf","22","-c:a","aac","-ar","44100","-ac","2",seg])
        segs.append(seg); log("ok",n,round(d,1),"s")
    lst=os.path.join(TMP,"list.txt"); open(lst,"w").write("".join(f"file '{x}'\n" for x in segs))
    joined=os.path.join(TMP,"joined.mp4"); run(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0","-i",lst,"-c","copy",joined])
    final=os.path.join(OUT,"babur_kino.mp4")
    run(["ffmpeg","-nostdin","-v","error","-y","-i",joined,"-stream_loop","-1","-i",os.path.join(D,"music.mp3"),
         "-filter_complex","[1:a]volume=0.22[m];[0:a][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
         "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","160k","-shortest","-movflags","+faststart",final],t=300)
    log("DONE",final,round(dur(final),1),"s")

def cmd_upload():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds=Credentials(None,refresh_token=os.environ["YT_REFRESH_TOKEN"],token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],client_secret=os.environ["YT_CLIENT_SECRET"],scopes=["https://www.googleapis.com/auth/youtube.upload"])
    yt=build("youtube","v3",credentials=creds,cache_discovery=False)
    desc=("La historia de Zahiriddin Muhammad Babur: príncipe de Fergana, conquistador de Kabul y fundador del Imperio mogol.\n\n"
          "Video con imágenes y narración generadas con inteligencia artificial.\n\n"+"\n".join(f"{s['n']}. {s['narration']}" for s in SC))
    body={"snippet":{"title":DATA["title"][:100],"description":desc[:4900],"tags":["Babur","Imperio mogol","historia","Asia Central","Samarcanda","Panipat","documental"],
          "categoryId":"27","defaultLanguage":"es","defaultAudioLanguage":"es"},
          "status":{"privacyStatus":os.environ.get("PRIVACY","private"),"selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
    media=MediaFileUpload(os.path.join(OUT,"babur_kino.mp4"),chunksize=-1,resumable=True,mimetype="video/mp4")
    req=yt.videos().insert(part="snippet,status",body=body,media_body=media); resp=None
    while resp is None: _,resp=req.next_chunk()
    log("YUKLANDI: https://youtu.be/"+resp["id"],"| holat:",body["status"]["privacyStatus"])

if __name__=="__main__":
    c=sys.argv[1]
    if c=="gen": cmd_gen(min(30,int(sys.argv[2]) if len(sys.argv)>2 else 1))
    elif c=="assemble": cmd_assemble()
    elif c=="upload": cmd_upload()
