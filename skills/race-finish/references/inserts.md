# 生成插镜的拍摄单

选择重复结构难做、短时间可辨真伪的局部，例如耳机旁的手、策略席由静到动、看台几层错开的起身。决定赛果的动作、轮到轮关系、计时文字和精确反射优先留给可核实的实拍或可控的三维。每个候选写明它补哪一处信息，删掉也不影响理解的插镜优先省掉。

## 一次交接

在 `input/07_inserts/<镜号>/` 或已有目录给一张拍摄单、可用参考和替代方案。先确认能否把相应素材交给该生成服务。制作人自己生成时只整理材料。

- 01 只管视角、前景遮挡与画幅。优先用自己的三维构图帧。02 管衣饰、手部道具或被反射车辆。03 管环境灯、车身局部或连续性。04 以后作核对备用。每张图注明不得沿用的字、人物和错误年份。
- 写镜头前后各一帧的方向、所需净秒数、动作落点、允许的取用窗口和余量。选一条有完整动作的镜头，可以从同一条截两处，避免反复付费。参考图来自不同视角时不要把它们指定为同一运动的首尾帧。
- 把下面方括号换成本次观测。写清只出现几个人、哪只手、向哪边动、不能出现什么。不要冒充真实人物反应、伪造台词或把生成界面当作真实数据。

### 策略台范本

> Single continuous [duration] s shot, [aspect] at [fps], photographed behind an anonymous pit engineer at [venue and lighting]. Match reference 01 only for shoulder position and lens height, 02 for headset shape and sleeve texture, 03 for ambient spill. A dark earcup stays at [frame position]. Hold still until [time], then the near hand presses the earcup once and releases by [time]. In the background a second person glances toward the timing wall slightly later. End on [pose matching the next shot]. Fixed camera with slight breathing movement. Shallow but steady focus on the earcup, restrained reflections in glass. Keep screen corners planar and visible for compositing. No readable invented timings, no dialogue, no captions, no score, no cuts, no one addressing the camera.

### 后视镜范本

> One unbroken rigid onboard shot, [duration] s. Reference 01 gives the mirror rim, arm and crop, 02 the pursuing vehicle only, 03 the host car finish and track lights. The mirror spans [fraction] of frame width. Its mounting point stays fixed apart from subtle chassis vibration. Exactly one trailing car in the glass. Its apparent width changes from [a] to [b] of the mirror by [time] as the gap closes, then shifts toward [edge] and stays behind. Track markers recede through the reflection. Keep the rim stable, reflection inside the glass, tyre colours consistent and both front wheels plausible. No pass, duplicate vehicle, new lights, readable text, camera zoom, voice, titles or edits.

## 回收和失败处理

1. 保留生成原件。测真实帧率和首个有效时间，静音，以源时间映射到成片。对齐前后机位的白平衡、曝光、颗粒和运动方向。动作可以落在插镜中间，不要求从源片首帧取。
2. 镜中车慢，先确认**真实车距变化**与**环境掠过速度**哪个不对。以两端目标车宽、路灯间隔和车身振幅估计变速，源时间用起点加成片经过秒数乘倍率。确保完整覆盖，另查抖动、倒轮和跳帧。前车不动而背景慢时，只改环境层更稳。不能为了速度让后车提前反超。
3. 显示器四角跟踪后替换可信画面。反射漂移、轮胎形变时留镜壳并单做三维反射。人群失败就用已授权的现场远景、程序化群体或删镜重分时间。不要因某组未生成阻塞整片。
4. 交付取用表，包含组别、版本、源起始帧基准、源秒、成片帧、倍速、替换层和备用方案。逐帧抽检含变速的镜头，实际使用版本优先于旧拍摄单。
