# Race Film Kit · 赛车 CG 制作的 6 个 Codex Skills

**“我要改的是车速！”**

做《58/58》时，我让 AI 把红牛跑直道的速度提到 2.5 倍。它把摄影机也提前贴到了车边。好不容易保住了跟拍节奏，主直道又不够长了。

最后，我在赛道图上画了个箭头，把车的起点退到最后一弯之前。镜头朝弯口飞，第 11 秒，红牛刚好出弯。之前要绕开的看台，也不再挡路了。

这套工具是 **小强有点强_** 在完成 2021 阿布扎比大奖赛 CG 回顾《58/58》后整理的制作经验。你可以只挑一项解决眼前的问题，也可以从零规划一次赛车拍摄。

**[下载全部 6 个 Skill（ZIP）](https://github.com/JenkinnLiu/race-film-kit/archive/refs/heads/main.zip)**　·　[直接看运镜方法](skills/race-camera/references/geometry.md)　·　[开工前准备哪些素材](skills/race-film/references/inputs.md)

## 先选一个问题

| 你卡在哪儿 | 在 Codex 里输入 | 能得到什么 |
| --- | --- | --- |
| 新项目从哪一镜开始？ | [`$race-film`](skills/race-film/SKILL.md) | 盘点素材、确定试镜、建制作单、记录下次接着做的地方 |
| 超车一剪就看不懂？ | [`$race-story`](skills/race-story/SKILL.md) | 从回放和解说找出动作起止，安排分镜和连续段 |
| 赛道像沙盘，轮胎像坏了？ | [`$race-world`](skills/race-world/SKILL.md) | 校准场地与车体尺度，核对贴图、轮轴、接地和材质 |
| 只想提车速，摄影机却抢跑？ | [`$race-camera`](skills/race-camera/SKILL.md) | 区分车速和相对机位，设计俯冲、跟拍、飞掠，检查轨迹 |
| 要跑多久，硬盘够不够？ | [`$race-render`](skills/race-render/SKILL.md) | 按试渲实测估时、查缺帧、排局部重渲与断点续做 |
| 火花太短，音乐压住了解说？ | [`$race-finish`](skills/race-finish/SKILL.md) | 逐处调整效果，分层检查声音、字幕、插镜和成片 |

## 安装到 Codex

1. 下载上方 ZIP 并解压，打开里面的 `skills` 目录。先阅读准备安装的 `SKILL.md` 和脚本。
2. 将需要的 **整个 `race-*` 文件夹** 复制到下列位置之一。缺少目录可新建，同名旧版先备份。
   - 仅这个项目使用 → 项目根目录下的 `.agents/skills/`
   - 本机所有项目使用 → Windows 的 `%USERPROFILE%\.agents\skills\` 或 macOS / Linux 的 `~/.agents/skills/`
3. 确认路径类似 `.agents/skills/race-camera/SKILL.md`，中间没有多套一层 `skills` 或仓库名。打开目标项目的新 Codex 会话，输入 `$race-camera` 查看是否能选中。

安装位置参考 [Codex Skills 官方文档](https://developers.openai.com/codex/skills/)。更新时重新下载，按目录比较后再替换，别覆盖自己的修改。

## 复制一句，试一次

**还没有模型？** 先把赛道图、画了箭头的截图或一段参考视频放进项目。只有文字也可以先讨论构图。

```text
$race-film 先盘点当前目录。我要拍一段从高空俯冲到赛车出弯的长镜头。
把已有素材、还缺什么、能先试的一个镜头列出来。不要下载素材或启动渲染。
```

**想试视频里的红箭头？** 提供旧版和目标截图，最好再给出车和摄影机的旧轨迹。

```text
$race-camera 保留航拍下降的节奏，让镜头沿箭头方向一路推向弯口，
第 11 秒遇到刚出弯的赛车。跟拍段只把车在赛道上的速度提高到原来的 2.5 倍，
保留摄影机相对车身的角度、距离变化、焦距和贴近所用时间。
先算实际路程。直道不够就从弯前倒推起点，检查弯速是否合理。
先给我修改前后的轨迹对比和三个关键时刻，缺数据就标出来，别先跑整片。
```

11 秒和 2.5 倍只用于这个镜头。换赛道时，先选一个观众能认出的地标，再决定车和摄影机何时相遇。有两版轨迹可用 [逐帧机位校验](skills/race-camera/references/verify.md)。

## 给什么参考最有用？

- **模型**　车身、轮组、头盔、赛道和配套贴图。再给同年度近照，方便核对涂装与轮胎。
- **空间**　俯视图看位置，斜向航拍看高度，已知距离定比例。标出希望摄影机去的地方。
- **动作**　给回放时间码和想保留的部分。例如“第一束火花不动，只把后两束拖长”。
- **声音与预算**　说明解说和音乐谁优先，附帧率、分辨率、可用显存和磁盘空间。

只提供有权使用的资料。仓库包含工作方法、模板和校验脚本，不附赛车模型、电影、比赛回放、音乐、角色或成片工程。实际三维制作需另备 Blender、素材和算力。

## 可选的离线检查

在解压后的仓库根目录运行，使用 Python 3.9+ 标准库。测试在临时目录生成小样，覆盖建目录、模型检查、分镜、轨迹、帧清单和音画同步。它不会启动 Blender 或下载素材。

```sh
python -X utf8 -B qa/verify.py
```

仅建立一个空项目可运行下面的命令。目标要选空目录或新路径。

```sh
python -X utf8 -B skills/race-film/scripts/project.py init "../my-race" --event "我的赛车短片" --fps 24
```

欢迎用 [Issues](https://github.com/JenkinnLiu/race-film-kit/issues) 反馈。请附上使用的 Skill、预期、实际结果和可公开的最小示例，注意隐藏私人路径。
