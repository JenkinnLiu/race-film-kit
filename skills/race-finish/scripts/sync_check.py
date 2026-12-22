"""Read-only timing checks for PCM WAV, SRTs, and a programme cue sheet. No media copied."""
import argparse
import csv
import json
import re
import wave
from fractions import Fraction as F
from pathlib import Path

def stamp(value):
    m = re.fullmatch(r'(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})', value.strip())
    if not m:
        raise ValueError(f'无效 SRT 时间 {value}')
    h,minute,s,ms=map(int, m.groups())
    return h*3600 + minute*60 + s + F(ms,1000)

def subtitles(path, duration):
    blocks = re.split(r'\n[ \t]*\n+', path.read_text(encoding='utf-8-sig').strip())
    out = []
    for ix, block in enumerate(blocks,1):
        lines = block.splitlines()
        if len(lines)<3 or not lines[0].strip().isdigit() or '-->' not in lines[1] or not ''.join(lines[2:]).strip():
            raise ValueError(f'{path.name} 字幕块 {ix} 有空行、缺正文或非简式 SRT')
        a,b = map(stamp,lines[1].split('-->'))
        if b<=a or b>duration+F(1,2000) or out and a<out[-1][0]:
            raise ValueError(f'{path.name} 字幕块 {ix} 时间倒置、乱序或越界')
        out.append((a,b))
    return out

def cues(path, duration, fps, warnings):
    # Each row describes one continuous source interval. Split at any speed change.
    music, seen, anchors = [], set(), []
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f,strict=True):
            name = r['cue_id'].strip()
            layer = r['layer'].strip().upper()
            if not name or name in seen or not r['src'].strip() or not layer:
                raise ValueError(f'音源、层名或唯一 ID 有误 {name}')
            if layer not in {'MUSIC','MIXED','COMMENTARY','RADIO','ENGINE','PASS','AIR','FX'}:
                raise ValueError(f'{name} 未知音轨类型 {layer}，详见 sound.md')
            seen.add(name)
            x,y,a,b = (F(r[k].strip()) for k in ['source_in_s','source_out_s','timeline_in_s','timeline_out_s'])
            if x<0 or y<=x or a<0 or b<=a or b>duration:
                raise ValueError(f'{name} 源或成片时长非法')
            if layer in {'MUSIC','MIXED'}:
                for other,t0,t1 in music:
                    start,end=max(a,t0),min(b,t1)
                    if end>start:
                        warnings.append(f'{name} 与 {other} 底乐可能重叠 {float(start):.4f}–{float(end):.4f}s。核对交叉淡化。')
                music.append((name,a,b))
            if abs((b-a)-(y-x)) > F(1,1000) and layer in {'MIXED','MUSIC','COMMENTARY','RADIO'}:
                warnings.append(f'{name} 变速 {float((y-x)/(b-a)):.5f}×，核对是否有意')
            if r['anchor'].strip():
                src,tl = map(F,r['anchor'].strip().split('='))
                if not (x<=src<y and a<=tl<b):
                    raise ValueError(f'{name} 同步点在音段外')
                mapped = a+(src-x)*(b-a)/(y-x)
                delta = (mapped-tl)*fps
                if abs(delta)>F(1,2):
                    raise ValueError(f'{name} 同步点相差 {float(delta):.3f} 帧')
                anchors.append(dict(cue=name, mapped_s=float(mapped), frame=1+int(mapped*fps),
                                    error_frames=float(delta)))
    if not seen:
        raise ValueError('音轨表无数据')
    return dict(count=len(seen), anchors=anchors)

def check(frames, fps, wav=None, srt=(), sheet=None):
    if frames<1 or fps<=0:
        raise ValueError('帧数与帧率必须为正')
    dur = frames/fps
    warnings = []
    result = dict(seconds=float(dur),warnings=warnings)
    if not (wav or srt or sheet):
        raise ValueError('至少提供一个 --wav、--srt 或 --sheet')
    if wav:
        with wave.open(str(wav),'rb') as f:
            hz,n = f.getframerate(),f.getnframes()
            if abs(n-round(dur*hz))>1 or n<1:
                raise ValueError(f'WAV 每声道 {n} 采样，预期约 {round(dur*hz)}')
            f.setpos(n-1)
            if len(f.readframes(1))!=f.getsampwidth()*f.getnchannels():
                raise ValueError('WAV 尾部不完整')
            result['wav']=dict(hz=hz,samples_per_channel=n,channels=f.getnchannels(),bits=8*f.getsampwidth())
    if srt:
        result['srt']=[]
        ref=None
        for p in srt:
            values=subtitles(p,dur)
            result['srt'].append(dict(file=p.name, cues=len(values)))
            if any(a<prev for (_,prev),(a,_) in zip(values,values[1:])):
                warnings.append(f'{p.name} 有重叠字幕，请回看')
            if ref is not None and values!=ref:
                warnings.append(f'{p.name} 与第一份字幕的分段或时间不完全相同')
            if ref is None:
                ref=values
    if sheet:
        result['sheet']=cues(sheet,dur,fps,warnings)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--frames',type=int,required=True)
    p.add_argument('--fps',default='24')
    p.add_argument('--wav',type=Path)
    p.add_argument('--srt',type=Path,action='append',default=[])
    p.add_argument('--sheet',type=Path)
    a=p.parse_args()
    try:
        report=check(a.frames,F(a.fps),a.wav,a.srt,a.sheet)
    except (ValueError,TypeError,OSError,wave.Error,EOFError,KeyError,csv.Error,ZeroDivisionError,AttributeError) as exc:
        p.error(str(exc))
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
