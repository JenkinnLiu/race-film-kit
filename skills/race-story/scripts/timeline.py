"""Read-only editorial checks. Supports the kit CSVs and legacy 58/58 Shots and Cuts."""
import argparse
import csv
import json
import statistics
from collections import Counter
from fractions import Fraction
from pathlib import Path

def table(file):
    with file.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f, strict=True)
        headers = reader.fieldnames or []
        if not headers or len(set(headers)) != len(headers) or '' in headers:
            raise ValueError(f'{file.name} 缺少或重复表头')
        out = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f'{file.name} 行 {reader.line_num} 列数错误')
            out.append({k:v.strip() for k,v in row.items()})
        if not out:
            raise ValueError(f'{file.name} 仅有表头，尚未排镜或填表')
        return out

def unique(rows, field):
    result = {}
    for row in rows:
        name = row.get(field)
        if not name or name in result:
            raise ValueError(f'{field} 缺失或重复 {name!r}')
        result[name] = row
    return result

def intervals(rows, name, start, end, last, fps):
    unique(rows, name)
    cursor = 1
    spans = []
    for row in rows:
        sid = row[name]
        a,b = int(row[start]),int(row[end])
        if b<a or a != cursor:
            raise ValueError(f'{sid} 应从 F{cursor} 开始，实为 F{a}–{b}。有缺帧、重叠、乱序或倒置。')
        if '帧数' in row and int(row['帧数']) != b-a+1:
            raise ValueError(f'{sid} 帧数不匹配')
        if '秒数' in row and abs(Fraction(row['秒数'])*fps-(b-a+1)) > Fraction(1,1000):
            raise ValueError(f'{sid} 秒数或帧率与首末帧不符')
        spans.append((a,b,sid))
        cursor = b+1
    if last is not None and cursor-1 != last:
        raise ValueError(f'末帧预期 {last}，实际 {cursor-1}')
    return spans

def audit(path, fps=Fraction(24), last=None, events=None, cuts=None, lock=False):
    if fps <= 0:
        raise ValueError('fps 须为正')
    shots = table(path)
    legacy = '首帧_1起' in shots[0]
    spec = ('镜号','首帧_1起','末帧_含') if legacy else ('shot_id','start_frame','end_frame')
    spans = intervals(shots,*spec,last,fps)
    total = spans[-1][1]
    lengths = Counter()
    warnings, runs = [], []
    ids = set()
    if legacy and (lock or events):
        raise ValueError('旧表只支持结构检查。锁稿前先按本站重新登记 event_id 和证据。')
    registry = unique(table(events),'event_id') if events else {}
    if lock and not events:
        raise ValueError('锁稿检查需要 --events')
    for row,(a,b,sid) in zip(shots,spans):
        kind = row['类型' if legacy else 'kind']
        if kind not in {'CG','LIVE','FLOW','TITLE','TEMP'}:
            raise ValueError(f'{sid} 类型 {kind!r} 未定义')
        lengths[kind] += b-a+1
        if legacy:
            continue
        def flag(text):
            warnings.append(sid+' '+text)
        if kind=='TEMP':
            flag('仍为临时镜头')
        for field in ('event_id','viewpoint','action','style_ref','visual_src','sound_src','check'):
            val = row.get(field,'')
            if not val or val.lower() in {'?','tbd','unknown','pending','待定','待核','待补'}:
                flag('待补 '+field)
        eid = row.get('event_id')
        if events and eid:
            if eid not in registry:
                raise ValueError(f'{sid} 找不到事件 {eid}')
            event = registry[eid]
            status = event['status']
            if not event['claim']:
                flag('事件描述为空')
            if status == 'verified':
                if event['evidence'].lower() in {'','?','待核','待定','待补','tbd','unknown','pending'}:
                    flag('已核实事件缺证据')
            elif status == 'design':
                if kind == 'LIVE':
                    flag('实拍需记录真实事件依据')
            elif status == 'pending':
                flag('待核实事件 '+eid)
            else:
                raise ValueError(f'{eid} 未知状态 {status!r}')
        group = row.get('continuous_id','')
        if group and runs and group == runs[-1][0]:
            runs[-1][2] = b
        else:
            if group and group in ids:
                raise ValueError(f'{sid} 连续段 {group} 被其他镜头打断')
            ids.add(group)
            runs.append([group,a,b])
    result = dict(shots=len(spans), frames=total, fps=str(fps), seconds=float(total/fps),
                  frames_by_kind=dict(lengths), warnings=warnings)
    if not legacy:
        result['planned_runs'] = len(runs)
        result['events_checked'] = bool(events)
    if cuts:
        rows = table(cuts)
        cspec = ('画面段落','首帧','末帧') if '画面段落' in rows[0] else ('cut_id','start_frame','end_frame')
        sections = intervals(rows,*cspec,total,fps)
        for row,(a,b,cid) in zip(rows,sections):
            targets = row.get('对应分镜',row.get('shot_ids','')).split()
            actual = [key for x,y,key in spans if x<=b and y>=a]
            if targets and targets != actual:
                raise ValueError(f'切段 {cid} 的镜号与帧区间不符，应为 {actual}')
        if not legacy:
            boundaries = [a for a,b,_ in sections[1:]]
            for group,a,b in runs:
                if group and any(a<x<=b for x in boundaries):
                    warnings.append(f'{group} 标为连续运动，但实剪有切点，需回看')
        result.update(actual_runs=len(sections),
                      median_run_s=float(statistics.median([b-a+1 for a,b,_ in sections])/fps))
    if lock and warnings:
        raise ValueError('素材或分镜仍有未决项\n'+'\n'.join(warnings))
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('shots',type=Path)
    p.add_argument('--fps',default='24')
    p.add_argument('--last',type=int)
    p.add_argument('--events',type=Path)
    p.add_argument('--cuts',type=Path)
    p.add_argument('--lock',action='store_true',help='Require a linked event sheet and no pending rows')
    args=p.parse_args()
    try:
        result=audit(args.shots,Fraction(args.fps),args.last,args.events,args.cuts,args.lock)
    except (KeyError,ValueError,OSError,csv.Error,ZeroDivisionError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=='__main__':
    main()
