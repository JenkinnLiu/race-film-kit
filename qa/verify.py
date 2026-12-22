"""Offline integration tests for an unpacked set. Only writes to a temporary sandbox."""
from pathlib import Path
import csv, io, json, re, sys, tempfile, time, subprocess as sp
import ast
import struct
import zlib
import wave

S = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/"skills"
NAMES = ["race-"+s for s in "film story world camera render finish".split()]
t0 = time.monotonic()
nrun = 0
largest = 0
def check(ok, msg):
    if not ok:
        raise AssertionError(msg)

def run(name, script, *args, rc=0):
    global nrun
    command = [sys.executable, "-X", "utf8", "-B", S/("race-"+name)/"scripts"/(script+".py"), *args]
    p = sp.run(command, cwd=root, capture_output=True, encoding="utf8", timeout=12)
    check(p.returncode==rc and "Traceback" not in p.stderr,
          (command,p.returncode,rc,p.stdout,p.stderr))
    nrun+=1
    return json.loads(p.stdout) if p.stdout.strip() else None

def write(path, data):
    path.write_text(data.strip()+'\n',encoding="utf-8")

def measure():
    global largest
    largest = max(largest,sum(p.stat().st_size for p in root.rglob("*") if p.is_file()))

def block(skill, file, lang="csv", i=0):
    txt=(S/("race-"+skill)/"references"/file).read_text(encoding="utf8")
    return re.findall(r"(?:~{3}|\x60{3})"+lang+r"\n(.*?)(?:~{3}|\x60{3})",txt,re.S)[i]

def check_contents():
    for name in NAMES:
        folder = S/name
        all_files = {p.resolve() for p in folder.rglob("*") if p.is_file()}
        seen = set()
        ui = folder/"agents"/"openai.yaml"
        check("$"+name+" " in ui.read_text(encoding="utf8"),"default prompt: "+name)
        stack=[folder/'SKILL.md']
        while stack:
            p=stack.pop()
            if p in seen:
                continue
            seen.add(p)
            check(p in all_files,p)
            text=p.read_text(encoding='utf-8')
            if p.name=="SKILL.md":
                check(text.startswith("---\nname: "+name+"\n"),name)
            if p.suffix=='.py':
                ast.parse(text,filename=str(p))
            if p.suffix=='.md':
                for url in re.findall(r"\]\(([^)]+)\)",text):
                    if '://' not in url:
                        stack.append((p.parent/url.split('#')[0]).resolve())
        check(seen|{ui}==all_files, f"unlinked {all_files - seen - {ui}}")

def check_project():
    dest = root/'26 临时 赛道'
    args=('film','project','init',dest,'--event','2026 试建','--fps','25')
    run(*args)
    plan=dest/'plan'
    fresh=sum(p.stat().st_size for p in plan.iterdir())
    check(len(list(plan.iterdir()))==5 and '25 fps' in (plan/'brief.md').read_text(encoding='utf-8'), 'project')
    check(all(len(p.read_text(encoding='utf-8-sig').splitlines())==1 for p in plan.glob('*.csv')), 'no prior event rows')
    run(*args,rc=2)
    groups=run('film','project','scan',dest)['groups']
    check(len(groups)==7 and sum(x['candidates'] for x in groups.values())==0,'empty')
    car=dest/'input/03_cars'
    (car/'incomplete.glb').touch()
    write(car/'model.part','partial')
    write(car/'年份.txt','仅为测试')
    item=run('film','project','scan',dest)['groups']['03_cars']
    check(item['candidates']==1 and '年份' in item['examples'][0] and len(item['skipped_examples'])==2,item)
    run('world','gltf_check',car/'incomplete.glb',rc=2)
    write(car/'broken.gltf','{"asset":{"version":"2.0"},"buffers":[{"byteLength":50,"uri":"absent.bin"}]}')
    err=run('world','gltf_check',car/'broken.gltf',rc=1)
    check('missing' in err['issues'][0],err)
    points=root/'点.csv'
    write(points,block('world','venue.md'))
    result=run('world','survey_fit',points,'--max-check-m','0.5')
    check(result['within_limit'] and result['metres_per_pixel']==.5,result)
    write(points,block('world','venue.md').replace('60,70,check','60,71,check'))
    check(not run('world','survey_fit',points,'--max-check-m','0.5',rc=1)['within_limit'],'survey bad')
    print("new project bytes",fresh)
    measure()
    return plan

def check_story(plan):
    e,s,c=[plan/(n+'.csv') for n in ('events','shots','cuts')]
    for i,p in enumerate([e,s,c]):
        data=block('story','timeline.md',i=i)
        if p.exists():
            check(p.read_text(encoding='utf-8-sig').strip()==data.splitlines()[0],p)
        write(p,data)
    base=('story','timeline',s,'--events',e,'--last','72','--cuts',c)
    rep=run(*base)
    check(rep['frames_by_kind']=={'CG':48,'TEMP':24} and rep['actual_runs']==2 and rep['warnings'],rep)
    run(*base,'--lock',rc=2)
    write(s,block('story','timeline.md',i=1).replace('25,48','26,48'))
    run(*base,rc=2)
    write(s,block('story','timeline.md',i=1).replace('25,48','24,48'))
    run(*base,rc=2)
    write(s,block('story','timeline.md',i=1).replace('TEMP,E1','TITLE,D1').replace('待核,待补,待补,待补','结束,原创字卡,字幕层,静音'))
    rep=run(*base,'--lock','--fps','24000/1001')
    check(abs(rep['seconds']-3.003)<1e-8,rep)
    rep=run('render','frame_audit','--estimate-only','--shots',s,'--sec-per-frame','2','--mb-per-frame','1')
    check(rep['full']['frames']==48 and rep['full']['GB']==.048,rep)
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))
    png=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"\0"*4))+chunk(b"IEND",b"")
    (root/'0001.png').write_bytes(png)
    (root/'0003.png').write_bytes(png[:-4])
    rep=run('render','frame_audit',root,'--frames','1-3','--size','1x1','--png-depth','8',rc=1)
    check(rep['passed']==1 and rep['review']=='3' and rep['missing']=='2',rep)
    measure()

def check_sound(plan):
    path=plan/'audio.csv'
    data=block('finish','sound.md')
    check(path.read_text(encoding='utf-8-sig').strip()==data.splitlines()[0],path)
    write(path,data)
    base=('finish','sync_check','--frames','144','--fps','24','--sheet',path)
    rep=run(*base)
    check(rep['sheet']['anchors'][0]['frame']==61,rep)
    write(path,data.replace('PASS','PSS'))
    run(*base,rc=2)
    write(path,data.replace('4.5=2.5','4.5=2.6'))
    run(*base,rc=2)
    write(path,data.replace('PASS','MUSIC').replace('COMMENTARY','MIXED'))
    check(len(run(*base)['warnings'])==1,'bed overlap')
    sub=root/'sub.srt'
    write(sub,'1\n00:00:00,000 --> 00:00:01,000\n测试')
    with wave.open(str(root/'master.wav'),'wb') as f:
        f.setparams((1,1,8000,8000,'NONE','not compressed'))
        f.writeframes(b'\x80'*8000)
    call=('finish','sync_check','--frames','25','--fps','25','--wav',root/'master.wav','--srt',sub)
    check(run(*call)['wav']['samples_per_channel']==8000,'WAV tail')
    write(sub,'1\n00:00:00,000 --> 00:00:01,200\n出界')
    run(*call,rc=2)
    measure()

def check_camera():
    for name,k in [('old',1),('new',1.6),('bad',1.6),('shift',1.6)]:
        a=['frame,x,y,z,yaw,roll,pitch']
        b=['frame,shot,x,y,z,qw,qx,qy,qz,mm,focus,fstop,sx,sy']
        for i in range(26):
            d=(i-25)*k+(name=='shift')
            a.append(f'{i+1},{d},0,0,0,0,0')
            b.append(f'{i+1},T,{d-3+i/25},{0.1 if name=="bad" and i==12 else 0},1,1,0,0,0,35,3,4,0,0')
        write(root/(name+'.csv'),'\n'.join(a))
        write(root/(name+'Cam.csv'),'\n'.join(b))
    a=('camera','check_follow')
    b=('--start-frame','1','--end-frame','26','--fps','25','--ratio','1.6','--against','old.csv','oldCam.csv')
    check(run(*a,'new.csv','newCam.csv',*b)['ok'],'camera follow A/B')
    check(not run(*a,'new.csv','badCam.csv',*b,rc=1)['ok'],'camera drift')
    lock=('--lock-car-frame','26')
    check(run(*a,'new.csv','newCam.csv',*b,*lock)['ok'],'fixed end marker')
    check(run(*a,'shift.csv','shiftCam.csv',*b)['ok'],'relative-only mode')
    hit=run(*a,'shift.csv','shiftCam.csv',*b,*lock,rc=1)['checks']['world_car_position_f26_m']
    check(hit['peak']==1 and not hit['ok'],'world position drift')
    run(*a,'new.csv','newCam.csv',*b,'--lock-car-frame','27',rc=2)
    measure()

if __name__=='__main__':
    check_contents()
    with tempfile.TemporaryDirectory(prefix='race-skills-') as d:
        root=Path(d)
        plan=check_project()
        check_story(plan)
        check_sound(plan)
        check_camera()
    check(not root.exists(), 'test artifacts')
    print(nrun,'CLI checks passed',round(time.monotonic()-t0,3),'seconds',largest,'max test bytes, removed')
