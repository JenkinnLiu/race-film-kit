# 帧序列的只读核查

使用 [frame_audit.py](../scripts/frame_audit.py)，仅依赖 Python 3.9+ 标准库。脚本不启动 Blender、不写入帧、不删除或改名。长期同步盘先核实文件是否已下载，完整结构检查会读取所选帧的全部字节。只估算用 `--estimate-only`，不会打开帧。

## 预算

下例在项目根目录的 PowerShell 运行。示例按已安装的 Skill 定位，若环境变量未设或使用便携版，把 `$audit` 设置为当前 Skill 的 `scripts/frame_audit.py` 实际路径。下方借用旧片均值演示十进制 MB 和秒数。新硬件和场景按实测替换。

```powershell
$audit = Join-Path $env:CODEX_HOME 'skills/race-render/scripts/frame_audit.py'
python -X utf8 -B $audit --estimate-only --frames 1-288 --sec-per-frame 15.1155 --mb-per-frame 8.89
python -X utf8 -B $audit --estimate-only --shots plan/shots.csv --shot-ids '42,85A' --pattern '{frame:04d}.exr' --sec-per-frame 2.0802 --mb-per-frame 46.91
```

- 用 `--frames 1-10,12,50-55` 选含端点的正整数，重复号自动去重。或用 `--shots` 读 UTF-8 CSV，只取 `kind=CG`。可用 `--shot-ids` 缩小到同一源目录的镜号，保留原表前导零及字母。未选中 CG、重复镜号、CG 帧重叠或未知类型都会报错，先分开图层和备用轨。
- 识别新表 `shot_id,start_frame,end_frame,kind` 或《58/58》旧表 `镜号,首帧_1起,末帧_含,类型`，允许其他列。类型为 CG、LIVE、FLOW、TITLE、TEMP。每一列帧号均按成片时钟解释。若文件按片段局部帧号编排，按换算后的本地号用 `--frames`。连续运镜 ID 不表示同一磁盘目录。
- `full` 给整批时间（小时）、容量（GB）与帧数。未传某个测量值会返回 `null`。脚本没有内置速度预测、余量或费用，不会替你判断可以开拍。

## 已有序列

```powershell
python -X utf8 -B $audit render/r03/beauty --frames '1-12,14-20' --pattern '{frame:04d}.png' --samples 12 --size 1920x1080 --sec-per-frame 15.1155 --mb-per-frame 8.89
python -X utf8 -B $audit render/r03/auxiliary --frames '1-12,14-20' --pattern '{frame:04d}.exr' --samples 1 --size 1920x1080
```

`--pattern` 只给文件名，目录另传。默认是 `{frame:04d}.png`，也可用 `shotA-{frame:06d}.png`。默认 1920×1080，按需传 `--size`。带 `--samples` 时强制校验 Blender 写入的 `cycles.ViewLayer.samples`，无此元数据也会进入复查。未带这一选项时不检查采样数。若有 `Frame` 元数据则对照文件名中的帧号。

- PNG 路径支持非隔行 RGB/RGBA，默认 16 位，8 位预览可传 `--png-depth 8`。检查块 CRC、IHDR、解压行数及过滤标记、IEND。
- EXR 路径面向本片辅助层，检查单部件、全幅、同层 Depth.Z 与 Vector.XYZW、各通道 32 位浮点、ZIP 正序连续扫描块、偏移表和解压长度。其他格式可能正常，请转交相应读取器。通过不保证深度数值合理或矢量方向正确。另用支持该层的工具检查有限值、运动方向、真实遮挡和相机投影。

## 对应版本、退出码与差集

结构检查单独通过只说明文件可解析。若有渲染时记录的独立摘要清单，可追加 `--manifest render/r03/beauty.jsonl --scene-id run03-opticsA`。每个通道一份清单，每行 JSON 含 `scene_id` 字符串、`frame` 整数和 `sha256` 字符串（64 位十六进制）。使用渲染时以场景、外链资产、脚本、相机、帧映射、设置及通道共同确定的版本标识，不能凭现有可疑文件反向补一份清单自证。不同指纹可以共存，选中同一指纹时每帧限一项。重拍时先分清各镜号的有效版本。旧版 timings.jsonl 没有上述字段，需另核旧日志与依赖。

| 字段 | 行动 |
|---|---|
| `check=structure_only` | 对照场景、设置和日志后才可跳过 |
| `check=structure+manifest` | 在结构通过后还比对了所选指纹和清单摘要，仍须确认清单可信并复看画面 |
| `missing`、`missing_only` | 所选目录内未找到的帧及条件估算。确认目录、帧号及未在写入后再补 |
| `review`、`issues` | 结构、权限、写入中、版本或摘要异常。先查原因，保留原件 |
| `if_review_rebuilt` | 在已通过的帧都可复用的前提下，缺失与复查帧全部新做的合计，无额外安全余量。证据不足时也给出全批风险 `full` |
| `free_GB` | 这一目录所在卷的即时余量。不能把同一卷两个通道的余量相加 |

退出 0 代表完成估算或通过所选检查，1 表示有缺失或需复查，2 表示参数、输入表、清单或环境有误。临时名未计入成品序列，需另外检查。不要把任一退出码直接接到覆写、删除或整批重渲命令。
