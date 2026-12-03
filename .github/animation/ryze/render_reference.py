"""Data-driven GIF recreation of the archived Meta workflow design."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter
import argparse, csv, hashlib, json, math, re, sys
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor

BASE=Path(__file__).parent
W,H=1280,640
INK="#1f1f22"; GRAY="#8a8780"; LINE="#ede9e0"; ORANGE="#ff6b35"
GREEN="#268754"; GREEN_BG="#e4f4ea"; BLUE="#0866ff"; PEACH="#fffaf7"
DATE="Sample data"
@lru_cache(maxsize=60)
def font(size,bold=False):
    for path in (Path("C:/Windows/Fonts")/("segoeuib.ttf" if bold else "segoeui.ttf"),
                 Path("/usr/share/fonts/truetype/dejavu")/("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")):
        if path.is_file(): return ImageFont.truetype(str(path),size)
    return ImageFont.load_default(size=size)
@lru_cache(maxsize=3)
def icon(name,size):
    p=BASE/"assets"/name
    if not p.is_file(): return None
    with Image.open(p) as im: return im.convert("RGBA").resize((size,size),Image.Resampling.LANCZOS)
@lru_cache(maxsize=1)
def background():
    img=Image.new("RGB",(W,H),"#f4f2ec"); d=ImageDraw.Draw(img)
    for y in range(H):
        f=y/H
        d.line((640,y,W-1,y),fill=tuple(round(a+(b-a)*f) for a,b in zip((255,246,241),(253,232,221))))
    shadow=Image.new("RGBA",(W,H)); sd=ImageDraw.Draw(shadow)
    for x,y,h in ((26,65,240),(26,320,297),(666,65,552)):
        sd.rounded_rectangle((x,y+4,x+588,y+h+4),15,fill=(48,30,22,32))
    img.paste(shadow,mask=shadow.getchannel("A").filter(ImageFilter.GaussianBlur(12)))
    d=ImageDraw.Draw(img)
    for x,y,h in ((26,62,242),(26,316,298),(666,62,552)):
        d.rounded_rectangle((x,y,x+588,y+h),14,fill="white")
        d.rounded_rectangle((x,y,x+588,y+34),14,fill="#f7f6f2")
        d.rectangle((x,y+20,x+588,y+34),fill="#f7f6f2")
        d.line((x,y+34,x+588,y+34),fill=LINE)
        for j,c in enumerate(("#ff5f56","#ffbd2e","#27c93f")):
            d.ellipse((x+12+j*15,y+12,x+22+j*15,y+22),fill=c)
    return img
def fit(d,s,size,max_w,bold=False):
    s=str(s)
    f=font(size,bold)
    if d.textlength(s,font=f)<=max_w:return s
    while s and d.textlength(s+"…",font=f)>max_w:s=s[:-1]
    return s+"…"
def ease(f):
    f=max(0,min(1,f))
    return f*f*(3-2*f)
def travel(a,b,f):
    e=ease(f);return (round(a[0]+(b[0]-a[0])*e),round(a[1]+(b[1]-a[1])*e))
def source_name(scene):
    i=scene["id"]
    special={"L08":"Meta Ads Manager","L05":"Google Ads","L17":"Google Analytics",
             "L18":"Google Search Console","L20":"Ads Manager","L22":"Shopify",
             "P01":"Meta Ad Library","P02":"Google Ads"}
    return special.get(i,scene.get("left_origin") or scene["left_title"])
FRAME_SECONDS = 0.04
RIGHT_PLAYBACK_SCALE = 0.77
SKILL_SCENES = set(['L03', 'L04', 'L05', 'L06', 'L07', 'L08', 'L09', 'L10', 'L12', 'L13', 'L14', 'L17', 'L18', 'L19', 'L20', 'L22', 'L23', 'L24', 'N01', 'L11', 'L15', 'L16', 'L21', 'P12', 'P07'])

def shows_ryze(scene):
    return has_ryze_path(scene) or scene.get("right_kind") == "related"


def has_ryze_path(scene):
    return scene.get("right_kind") == "documented" and (
        "ryze" in scene["right_title"].lower()
        or "ryze" in scene.get("right_actor", "").lower()
    )

def result_times(scene):
    amount = len(scene.get("files", []))
    ready = {1: 3.2, 2: 4.0, 3: 5.55}.get(amount, 5.55)
    return ready, ready + 1.85, 4.45 if shows_ryze(scene) else 3.9

def render_frame(s,t):
    im=background().copy();d=ImageDraw.Draw(im)
    files=s.get("files",[])
    is_ryze = shows_ryze(s)
    t_right = t / RIGHT_PLAYBACK_SCALE
    alternate_workflow = s.get("right_workflow") in {"template", "configured", "help"}
    connects_source = is_ryze and not alternate_workflow
    connect_button = s.get("right_connect_button", "Connect source")
    right_prompt = s.get("right_prompt", s["prompt"])
    left_client=("Claude" if "claude" in (s.get("left_target","")+" "+s["left_title"]).lower() or s["id"] in {"L05","L08"} else s.get("left_target") or "Local review")
    right_actor=s.get("right_actor") or s["right_title"]
    def txt(x,y,v,size=13,c=INK,b=False,w=None):
        v = str(v).replace(" \u2014 ", ", ").replace("\u2014", "-").replace("\u2013", "-")
        d.text((x,y),fit(d,v,size,w,b) if w else v,font=font(size,b),fill=c)
    def box(x,y,w,h,fill="white",line=None,r=8):
        d.rounded_rectangle((x,y,x+w,y+h),r,fill=fill,outline=line)
    def pill(x,y,str_,fill="#fff",stroke="#e3dfd5",fg="#555",size=13,maxw=220):
        w=min(maxw,round(d.textlength(str_,font=font(size,True)))+20)
        box(x,y,w,24,fill,stroke,12);txt(x+10,y+3,str_,size,fg,True,w-17)
        return w
    def button(x,y,w,label,background=ORANGE):
        box(x,y,w,29,background,None,7);txt(x+9,y+5,label,12,"white",True,w-14)
    def chip(x,y,name):
        box(x,y,165,25,"white","#e6e2d8",7)
        ext=name.rsplit(".",1)[-1].upper()[:5] if "." in name else "FILE"
        box(x+6,y+6,30,15,"#2e7d32",None,3);txt(x+9,y+7,ext,8,"white",True,26)
        txt(x+43,y+4,name,11,INK,False,115)
    def cursor(p,pulse=0):
        x,y=p
        if pulse: d.ellipse((x-8,y-8,x+22,y+22),outline="#ee7856",width=2)
        d.polygon([(x,y),(x+18,y+12),(x+10,y+14),(x+6,y+23)],fill=INK,outline="white",width=2)
    def data_rows(rows): return [r for r in rows if isinstance(r,list) and len(r)>=2][:5]
    schedule=[(1.0,1.52,2.1),(2.6,3.12,3.7),(4.2,4.72,5.3)]
    amount=max(1,len(files))
    ready, left_done, right_done = result_times(s)
    left_heading = "How the skill works without Ryze"
    txt(26,28,left_heading,15,GRAY,True,350)
    logo=icon("logo.png",22)
    if is_ryze:
        if logo: im.paste(logo,(666,25),logo)
        else: txt(666,26,"✦",20,INK,True)
    right_heading = "How the skill works with Ryze"
    txt(696 if is_ryze else 666,28,right_heading,15,"#df6334",True,345)
    local_files=s.get("left_transfer_mode")=="local"
    phase=("Upload and ask" if t>=ready else ("Find source files" if local_files else "Export reports")) if files else ("Review result" if t>=ready else "3 manual steps")
    pill(455,24,phase,maxw=160)
    pill(1100,24,"Ask for report" if t_right>2.6 and connects_source else connect_button if connects_source else "Run workflow",stroke="#ffd2bf",fg="#dd5c30",maxw=155)
    pst=source_name(s)
    txt(90,71,pst,13,INK,True,420)
    txt(90,325,left_client,13,GRAY,False,385)
    txt(730,71,("Claude with Ryze AI" if is_ryze and s["id"]=="L08" else s["right_title"]),13,GRAY,False,390)
    pill(516,320,DATE,size=10,maxw=90)
    pill(1135,66,DATE,size=10,maxw=95)
    box(38,105,564,25,"#f1efe9",None,6)
    url="adsmanager.facebook.com/adsmanager/manage" if s["id"]=="L08" else pst
    txt(47,108,url,12,"#555",False,540)
    tabs=["Ad sets","Ads by week","Placement"] if s["id"]=="L08" else (["Overview","Report","Breakdown"] if is_ryze else ["Inputs","Review","Results"])
    tab=0 if t<2.4 else 1 if t<4 else 2
    for i,tabname in enumerate(tabs):
        if i==tab: box(38,138+i*28,111,25,"#eaf1fe",None,6)
        txt(45,142+i*28,tabname,13,BLUE if i==tab else "#666",i==tab,100)
    d.line((155,134,155,249),fill=LINE)
    for i,label in enumerate(("Last 28 days","Breakdown", "Reports") if s["id"]=="L08" else (("Report range","Breakdown","Reports") if is_ryze else ("Inputs","Fields","Preview"))):
        x=(170,292,490)[i]
        box(x,139,112 if i<2 else 105,23,"#f8f6f1","#e4e0d8",6)
        txt(x+8,142,label+"  v",11,"#52504a",True,94)
    if files:
        for i,width in enumerate((370,345,358,296)):box(170,175+i*19,width,8,"#f0ede6",None,5)
    else:
        for i,step in enumerate(s["left_steps"][:3]):
            completed = t >= schedule[i][2]
            current = schedule[i][0]-.48 <= t < schedule[i][2]
            y=169+i*25
            box(169,y,19,19,GREEN_BG if completed else "#eaf1fe" if current else "#f2f0eb",None,6)
            if completed:
                d.line(((173,y+9),(177,y+13),(184,y+5)),fill=GREEN,width=2)
            else:
                txt(175,y+1,i+1,11,BLUE,True,16)
            txt(198,y+1,step,12,INK if completed or current else "#8a8780",current,390)
    d.line((26,267,614,267),fill=LINE)
    txt(38,278,("Files" if local_files else "Downloads") if files else "Manual checks",12,GRAY)
    for i,name in enumerate(files[:3]):
        download,begin,end=schedule[i]
        x=127+i*158
        if download<=t<begin: chip(x,272,name)
        if begin<=t<end:
            p=travel((x,272),(40+i*173,364),(t-begin)/(end-begin))
            chip(*p,name);cursor((p[0]+109,p[1]+10))
        if t>=end: chip(40+i*173,364,name)
    if files and t<ready:
        for i,(download,begin,end) in enumerate(schedule[:amount]):
            if download-.48<=t<download:
                p=travel((84,145+i*28),(544,149),(t-download+.48)/.48);cursor(p)
            if download<=t<download+.26:
                cursor((544,149),1)
                box(453,164,143,45,"white","#ded7cb",7)
                txt(462,174,"Select source file" if local_files else "Export report",12,INK,True)
                txt(462,191,f"{i+1} of 3",10,GRAY,False)
    if not files and t<ready:
        i=sum(t>=end for _,_,end in schedule)
        if i<3:
            _,begin,end=schedule[i]
            box(41,373,549,33,"#f7f6f2",LINE,8)
            txt(54,380,f"{i+1}/3  {s['left_steps'][i]}",13,INK,True,515)
            if begin-.35 <= t < end:
                y=169+i*25
                cursor(travel((173,y+8),(390,y+13),(t-begin+.35)/.8),end-.2<t)
    if t>=ready:
        left_msg=s["prompt"]
        box(164,403,432,31,"#f1efe8",None,11);txt(176,408,left_msg,13,INK,False,410)
        if t<ready+.7:
            cursor(travel((279,425),(564,418),(t-ready)/.6),t>=ready+.5)
        if ready + .72 <= t < left_done:
            txt(42,443,"Preparing the report",13,GRAY,False,530)
            f=(t-ready-.72)/(left_done-ready-.72)
            box(42,468,415,6,"#eeeae1",None,3)
            box(42,468,max(2,round(415*f)),6,"#9c978a",None,3)
        if t>=left_done:
            txt(42,443,s["result_title"],17,INK,True,530)
            for i,(k,v,*_) in enumerate(data_rows(s["rows"])):
                y=472+25*i
                if y+20>607:break
                d.line((42,y+20,596,y+20),fill="#f0ede6")
                txt(43,y,k,12,INK,False,357)
                txt(411,y,v,12,"#4a4b43",True,179)

    txt(681,106,"Connect your sources" if connects_source else right_actor,15,INK,True,550)
    box(681,132,557,56,"white","#f1dfd5",11)
    provider = right_actor.split(" · ", 1)[1] if " · " in right_actor else pst
    platform=s.get("right_platform") or ("Meta Ads" if s["id"]=="L08" else (provider if connects_source else right_actor))
    ico=icon("meta.png",35) if s["id"]=="L08" else None
    if ico: im.paste(ico,(693,142),ico)
    else:
        box(693,142,35,35,"#eaf1fe",None,7);txt(701,149,platform.split()[0][:2].upper(),12,BLUE,True,22)
    txt(740,143,platform,14,INK,True,269)
    status=("Ad account" if s["id"]=="L08" else "Account data source") if connects_source and t_right<1.46 else "Authorize account access" if connects_source and t_right<2.22 else (s.get("right_state") or s["right_title"])
    txt(740,163,status,11,"#96928a",False,300)
    if t_right<1.46:
        btn_x, btn_width = (1069, 157) if len(connect_button) > 17 else (1097, 129)
        button(btn_x,145,btn_width,connect_button if connects_source else s.get("right_button","Open workflow"))
        if .25<t_right<1.45:cursor(travel((946,215),(1164,154),(t_right-.25)/1.07),t_right>1.25)
    elif connects_source and t_right<2.22:
        pill(1090,145,"Authorize access",fill="#edf2fc",stroke="#dbe4fa",fg=BLUE,maxw=138)
    else:
        label="Connected" if connects_source else "Ready"
        pill(1127,147,label,fill=GREEN_BG,stroke="#dcece4",fg=GREEN,maxw=100)
    box(681,200,557,44,"white","#ece4de",11)
    manual_input=s.get("right_manual_input")
    if manual_input and t_right>=2.22:
        txt(682,186,manual_input,11,"#635b55",True,520)
    txt(695,213,right_prompt if t_right>2 else "Ask about the report…" if connects_source else s.get("right_button","Run the workflow"),13,INK if t_right>2 else GRAY,False,499)
    button(1198,207,29,"^")
    if 2.45<t_right<3.19:cursor(travel((1166,159),(1213,218),(t_right-2.45)/.65),t_right>2.97)
    if t_right>3.1:
        box(836,257,391,31,"#f1efe8",None,11)
        txt(850,264,right_prompt,13,INK,False,356)
        box(684,304,27,27,"#232322" if not is_ryze else "white",None,6)
        if is_ryze and logo: im.paste(logo,(686,306),logo)
        else: txt(691,308,"+",14,"white",True)
        msg=(s.get("right_done") or s["result_title"]) if t_right>=right_done else (s.get("right_progress") or "Reading the report…")
        txt(723,306,msg,13,INK,False,513)
    if 3.1<t_right<right_done:
        f=round((t_right-3.1)/(right_done-3.1),2)
        box(723,329,415,6,"#f3e8e0",None,3);box(723,329,max(2,round(415*f)),6,ORANGE,None,3)
    if t_right>=right_done:
        result=s.get("right_result_rows") or s.get("right_rows") or s["rows"]
        visible=data_rows(result)
        box(714,339,524,254,"white","#f1dfd5",12)
        txt(727,347,s.get("right_result_title") or s["result_title"],15,INK,True,491)
        for i,(k,v,*_) in enumerate(visible[:4]):
            gap=125
            x=727+i*gap
            box(x,373,113,63,PEACH,"#f1e6df",10)
            txt(x+8,381,k,10,GRAY,False,100)
            txt(x+8,403,v,16,GREEN if i==2 else INK,True,100)
        txt(727,451,s.get("right_result_context","Report detail"),12,"#555",True)
        for i,(k,v,*_) in enumerate(visible):
            y=471+i*20
            if y+16>585:break
            col=(GREEN,ORANGE,"#5e8bc5","#b98443")[i%4]
            d.ellipse((729,y+4,736,y+11),fill=col)
            if isinstance(v,str) and re.fullmatch(r"[€$£]?[\d.,]+%?",v):
                vals=[float(re.sub(r"[^\d.]","",str(r[1]).replace(",","")) or "0") for r in visible
                      if re.fullmatch(r"[€$£]?[\d.,]+%?",str(r[1]))]
                raw=re.sub(r"[^\d.]","",v.replace(",","")) or "0"
                x2=1040+round(90*float(raw)/max(1,max(vals or [1])))
                box(1040,y+5,90,5,"#f2ede7",None,3)
                box(1040,y+5,x2-1040,5,col,None,3)
            txt(745,y,k,11,INK,False,295)
            txt(1158,y,v,11,INK,True,73)
            d.line((727,y+17,1225,y+17),fill="#f3eee8")
    return im

def run(item):
    path,out=item
    scene=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    sid=scene["id"]
    secs=8.24
    timeline = [i * FRAME_SECONDS for i in range(round(secs / FRAME_SECONDS))]
    _, left_done, right_done = result_times(scene)
    left_completed = next(i for i, t in enumerate(timeline) if t >= left_done)
    right_completed = next(i for i, t in enumerate(timeline) if t / RIGHT_PLAYBACK_SCALE >= right_done)
    assert right_completed < left_completed
    right_box=(714, 339, 1238, 593)
    left_box=(42, 443, 597, 608)
    for index, box in ((right_completed, right_box), (left_completed, left_box)):
        before = render_frame(scene, timeline[index - 1]).crop(box)
        at_result = render_frame(scene, timeline[index]).crop(box)
        final_result = render_frame(scene, timeline[-1]).crop(box)
        assert before.tobytes() != at_result.tobytes(), (sid, index)
        assert at_result.tobytes() == final_result.tobytes(), (sid, index)
    palette=render_frame(scene,7.8).quantize(colors=240)
    ims=[]; durations=[]; previous=None
    for t in timeline:
        im=render_frame(scene,t).quantize(palette=palette,dither=Image.Dither.NONE)
        raw=im.tobytes()
        if raw==previous: durations[-1]+=40
        else: ims.append(im);durations.append(40);previous=raw
    durations[-1]+=1600
    out=Path(out)
    gif=out/(sid+".gif")
    ims[0].save(gif,save_all=True,append_images=ims[1:],duration=durations,loop=0,optimize=False,disposal=1)
    with Image.open(gif) as im:
        assert im.size==(W,H) and im.n_frames>=22, (sid,im.n_frames)
        tot=0; med=[]
        timestamps = {left_completed * 40, right_completed * 40}
        for i in range(im.n_frames):
            im.seek(i)
            d = im.info["duration"]
            timestamps.discard(tot)
            med.append(d)
            tot += d
        assert not timestamps, (sid, timestamps)
        sheet=out/"sheets";sheet.mkdir(exist_ok=True)
        render_frame(scene,7.8).resize((640,320)).save(sheet/(sid+".png"))
        return [sid,im.n_frames,med.count(40),tot,gif.stat().st_size,hashlib.sha256(gif.read_bytes()).hexdigest(),left_completed*40,right_completed*40,has_ryze_path(scene),scene["left_action"],len(scene.get("files",[])),shows_ryze(scene)]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=BASE)
    parser.add_argument("--scenes",type=Path,default=BASE/"scenes")
    parser.add_argument("--id",action="append")
    parser.add_argument("--jobs",type=int,default=2)
    a=parser.parse_args()
    inputs=[(f,a.out) for f in sorted(a.scenes.glob("*.json")) if not a.id or f.stem in a.id]
    assert inputs, "No scenes selected"
    a.out.mkdir(exist_ok=True,parents=True)
    (a.out/"sheets").mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=a.jobs) as pool:
        with (a.out/("RENDER-"+a.id[0]+".tsv" if a.id else "RENDER.tsv")).open("w",encoding="utf-8",newline="") as s:
            w=csv.writer(s,delimiter="\t")
            w.writerow(["id","frames","frames_at_40ms","duration_ms","bytes","sha256","left_result_ms","right_result_ms","documented_ryze_path","left_mode","left_files","shows_ryze"])
            for row in pool.map(run,inputs):
                w.writerow(row);s.flush();print(*row[:5],flush=True)

if __name__=="__main__":main()
