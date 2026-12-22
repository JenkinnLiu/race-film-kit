"""Create a non-destructive race-film workspace or inventory the seven inputs."""
import argparse
import csv
import json
import os
from fractions import Fraction
from pathlib import Path

GROUPS = {
    '01_race': '本站回放或时间证据，未到先做条件分镜',
    '02_track': '布局、卫星图、地标与现场机位，未到先做灰模',
    '03_cars': '当季车辆、涂装、轮胎、头盔，未到先用匿名代理',
    '04_camera': '本片或参考镜头时间段，未到先用文字机位图',
    '05_audio': '解说、无线电、引擎、掠过与音乐，也可来自回放',
    '06_rights': '作者、来源、许可、允许的用途，未核不标已清权',
    '07_inserts': '可选人物、镜面、策略台插镜，未到留 CG 或实拍替代',
}
TABLES = {
    'assets': 'asset_id,role,path_or_url,locator,credit,use,notes',
    'events': 'event_id,status,claim,evidence,notes',
    'shots': 'shot_id,start_frame,end_frame,kind,event_id,viewpoint,action,style_ref,visual_src,sound_src,continuous_id,check',
    'audio': 'cue_id,layer,src,source_in_s,source_out_s,timeline_in_s,timeline_out_s,anchor,notes',
}

def init(root, event, fps):
    rate = Fraction(fps)
    if rate <= 0 or not event.strip() or len(event.splitlines()) != 1:
        raise ValueError('赛事名须单行非空，fps 须为正数或正分数')
    template = (Path(__file__).resolve().parents[1] / 'assets' / 'brief.md').read_text(encoding='utf-8')
    if root.is_symlink() or root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise ValueError('仅在新目录或空目录创建。已有项目用 scan，不覆盖旧文件。')
    plan = root / 'plan'
    plan.mkdir(parents=True, exist_ok=False)
    for group in GROUPS:
        (root / 'input' / group).mkdir(parents=True, exist_ok=False)
    for key, header in TABLES.items():
        with (plan / (key + '.csv')).open('x', encoding='utf-8-sig', newline='') as f:
            csv.writer(f).writerow(header.split(','))
    with (plan / 'brief.md').open('x', encoding='utf-8') as f:
        f.write(template.replace('__FPS__', str(rate)).replace('__EVENT__', event))
    return {'project': str(root), 'event': event, 'fps': str(rate), 'created': list(TABLES) + ['brief.md']}

def link(p):
    # Skip symbolic links and Windows reparse points, including directory junctions.
    return p.is_symlink() or bool(getattr(p.lstat(), 'st_file_attributes', 0) & 0x400)

def scan(root):
    if not root.is_dir():
        raise ValueError('未找到项目目录')
    base = root / 'input'
    if not base.is_dir() or link(base):
        raise ValueError('未找到可直接只读盘点的 input 目录。散放的原素材可直接登记，无须搬运。')
    report = {}
    for name, hint in GROUPS.items():
        group = base / name
        count, size, examples, skipped = 0, 0, [], []
        def skip(path):
            if len(skipped) < 8:
                skipped.append(str(path))
        if group.is_dir() and not link(group):
            for current, dirs, files in os.walk(group, onerror=lambda exc: skip(exc.filename)):
                parent = Path(current)
                safe = []
                for entry in sorted(dirs):
                    p = parent / entry
                    if entry.startswith('.') or link(p):
                        skip(p.relative_to(root))
                    else:
                        safe.append(entry)
                dirs[:] = safe
                for entry in sorted(files):
                    p = parent / entry
                    short = p.relative_to(root).as_posix()
                    if (entry.startswith('.') or entry.lower() in ('thumbs.db','desktop.ini')
                            or p.suffix.lower() in {'.part','.tmp','.crdownload','.download','.aria2'}
                            or link(p) or not p.is_file() or not p.stat().st_size):
                        skip(short)
                        continue
                    count += 1
                    size += p.stat().st_size
                    if len(examples) < 4:
                        examples.append(short)
        else:
            skip(group.relative_to(root))
        report[name] = dict(candidates=count, bytes=size, examples=examples, skipped_examples=skipped,
                            need=hint)
    return dict(project=str(root), note='仅文件线索，未检查内容、授权、年份或表中外部路径。', groups=report)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    create = sub.add_parser('init', help='Create only in an empty or new directory')
    create.add_argument('root', type=Path)
    create.add_argument('--event', required=True)
    create.add_argument('--fps', default='24')
    sub.add_parser('scan', help='Read-only file counts, no media decoding').add_argument('root', type=Path)
    args = parser.parse_args()
    try:
        result = init(args.root, args.event, args.fps) if args.action == 'init' else scan(args.root)
    except (OSError, ValueError, ZeroDivisionError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))

if __name__ == '__main__':
    main()
