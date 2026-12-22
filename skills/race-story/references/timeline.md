# 分镜与事件的最小约定

如有 `race-film` 建的项目，沿用它的 `plan/`，已有其他格式时先映射，不改原表。下文样表用 UTF-8 CSV。例中为虚构 A、B 两车走位测试，不是某站记录。

`events.csv` 的 status 取 verified（已人工核对）、pending（待证）、design（明确创作）。证据定位可用源编号和时间段、页码或计时记录，赛车路线参考与实况台词来源分开。一个镜号对应一个主要事件，相关节点写进 notes。

~~~csv
event_id,status,claim,evidence,notes
D1,design,测试两车距离对可读性的影响,,灰模演示，不指代真实名次
E1,pending,本站是否发生位置交换,,待回放与计时互证
~~~

`shots.csv` 的 kind 取 CG、LIVE、FLOW、TITLE 或 TEMP。连续运动共用非空 continuous_id，独立镜可留空。style_ref 写素材时间码和借的手法，原创写清选择依据。visual_src 写实际画面或构建出处，sound_src 写实用音源及入出点或明确写静音。不要用同一个笼统文件名填完所有列。

~~~csv
shot_id,start_frame,end_frame,kind,event_id,viewpoint,action,style_ref,visual_src,sound_src,continuous_id,check
01,1,24,CG,D1,A车后方,两台车入画,原创·用标线建立距离,测试场景双车,静音,L1,确认左右关系
01A,25,48,CG,D1,A车后方,拉开半个车身,原创·固定相对机位,测试场景双车,静音,L1,前翼不重叠
02,49,72,TEMP,E1,出口长焦,待核,待补,待补,待补,,不预判顺序
~~~

`cuts.csv` 可选。按回看确认的实际连续画面写，多个镜号按顺序用空格分隔。跨素材条但不中断的运动写在同一行。

~~~csv
cut_id,start_frame,end_frame,shot_ids
1,1,48,01 01A
2,49,72,02
~~~

成片从 F1 起，首末帧均含。时间从 0 起，时段含入不含出。n 帧的起点是 (n−1)/fps，F1–24 正好占 [0,1) 秒。原素材的帧率、起始时间戳和是否 0 起另记。只在切点把绝对时间换成整数帧，共享边界，不逐段四舍五入后累加。

## 校验

从本 Skill 目录调用，路径换成项目实值。需要 Python 3.9+，无第三方依赖。

~~~text
python -X utf8 -B scripts/timeline.py "项目/plan/shots.csv" --events "项目/plan/events.csv" --fps 24 --last 72 --cuts "项目/plan/cuts.csv"
~~~

- 初稿没有 cuts 或未定尾帧，省略对应参数。分数帧率用 `--fps 24000/1001` 等准确值。仅运行已填行，空表会报错。
- planned_runs 统计所有画面段，包含字卡等不需要摄影机的部分。上例应报 3 条分镜、2 个计划连续段、2 个实剪段、72 帧及待补提示。加 `--lock` 后若仍有 TEMP、待核事件、缺项或连续段被切断会退出非零。锁稿检查不验证链接可读性、事实真伪、媒资授权或成片观感。
- 旧片回归可直接给 V16 的中文 `Shots.csv` 与 `--cuts .../Cuts.csv --last 5208 --fps 24`，只查有序区间、两表覆盖、镜号对应和时长，不使用 `--lock`。
