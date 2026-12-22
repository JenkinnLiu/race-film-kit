# 只读机位校验

用 [check_follow.py](../scripts/check_follow.py) 回答三个不同问题。相机在远景是否定向推进？跟拍提速后是否保住车身相对位姿和光学设置？哪一帧最接近车身根节点？Python 3.9+ 标准库即可。工具仅向标准输出写 JSON，输入文件保持原样。

## 导出两个 CSV

按**最终求值**逐帧导出，记录约束、父子层级、镜头切换与摇晃后的世界变换。UTF-8，逗号分隔，首行是下列表头，开头可带 `# `。建议米制位置至少 6 位小数，角度与四元数至少 8 位。保持车辆和场景同一真实尺度，去掉缩放和剪切。

- `position.csv` 的必需字段为 `frame,x,y,z,yaw,roll,pitch`。车架本地 +X 前、+Y 左、+Z 上，位置以米计，角以弧度计，旋转矩阵 `Rz(yaw) Ry(pitch) Rx(roll)`。可选列 `t` 是成片秒。旧工程将两车的同名列并排写出，`--car 1` 默认第一组，`--car 2` 取第二组。也可每车一张表。
- `cameras.csv` 的必需字段为 `frame,x,y,z,qw,qx,qy,qz,mm,focus,fstop,sx,sy`。世界眼位以米计，四元数表示从局部到世界的旋转，单位长度、标量在前。mm 为焦距毫米数，focus 为对焦距离米数，fstop 为光圈值，sx、sy 是无量纲镜头偏移。建议加 `shot` 列，填写同一连续机位的标识。两表可含额外列。
- 时间轴从 1 起，`--start-frame`、`--end-frame` 均包含。至少两帧，不跨机位和时间跳跃。检查器按帧号配对，全片表可按连续段取用。若有 `t`，需在 0.00001 秒容差内匹配 `(frame−1)/fps`。帧率默认 24，可传 `--fps 24000/1001`。

## 常用命令

从技能目录运行，文件路径换成实际位置。下例反映旧片时码，范围按当前目标修改。

```powershell
# 检查定轴。附加 --against 旧车表 旧机位表 可比较逐帧推进距离，允许新轴方向不同。
python -X utf8 -B scripts/check_follow.py position.csv cameras.csv --start-frame 1 --end-frame 265 --mode axis

# 同帧 A/B。仅在整个检查段确实按同一倍率提速时传 --ratio。
python -X utf8 -B scripts/check_follow.py new/position.csv new/cameras.csv --start-frame 275 --end-frame 486 --against old/position.csv old/cameras.csv --ratio 2.5

# 独立飞掠。在本片 V11 位置和机位表上应找到最近帧 543，约 22.583 秒。
python -X utf8 -B scripts/check_follow.py position.csv cameras.csv --start-frame 487 --end-frame 672
```

## 读结果和定位问题

如果明确要求“提速后，指定帧的车根仍在原来同一位置”，在 A/B 命令后加 `--lock-car-frame 帧号`，可多次指定。工具逐个比较新旧车根世界 XYZ，误差上限 1 mm。同一帧控制车根不意味着前翼已经越线，过线也要看朝向与前探量。换路线、改变参考点或希望车提前到达时不要加这项。纯跟拍测试允许车和相机整体平移，不能证明世界位置没变。

默认 `follow` 无基准时只报速度范围、最近车根距离和帧，`ok: null` 表示未做判定。带 `--against` 后比较相同帧的 `inverse(C) × E`、焦距、对焦、光圈、偏移，同时报告总路程倍率。车速按车根三维相邻采样的弦长计算，对弯道、侧滑和悬挂起伏是近似值。仅输入的整数帧被检查。

| 检查结果 | 如何处理 |
|---|---|
| `world_car_position_f…_m` 偏大 | 核对是否锁错帧、坐标系或车根，再从目标锚帧沿赛道反积分车速，按逐帧相对变换重建相机 |
| `relative_position_m` 或 `relative_rotation_deg` 峰值大 | 在报告帧检查是否只沿世界轴平移、重复烘焙追踪或摇晃。先在车身局部比对两台相机 |
| 相对位姿过关，`diff_mm` 或 `diff_sx` 等漂移 | 还原逐帧光学参数，另查传感器、宽高比、镜头畸变和后期裁幅 |
| `distance_ratio` 正确而 `speed_error_mps` 有峰值 | 总路程相同不代表每帧速度相同。检查曲线切线和减速段。分段变速应分段核对 |
| `axis_error_m`、`orientation_change_deg`、`stopped_or_reversed` 异常 | 查路径折返、跟踪目标或终点缓停。定轴段不包含进入相对跟拍的转向窗口 |

**一次排错实例**。用旧项目 `v11/code/position.csv`、`v11/code/cameras.csv` 检查 F1–275，定轴模式在 F275 报朝向变化约 7.53°。先看时间表，F265 后本来就要转入跟拍。改用 F1–265 检查，轴线误差约 0.042 mm、姿态变化近零。对 F265–275 改查画面和速度衔接，避免把正常转向抹掉。

示例容差取位置与轴线 1 mm、姿态 0.01°、焦距 0.001 mm、对焦距离 0.001 m、光圈 0.001、镜头偏移 0.00001、倍率目标速度误差 0.05 m/s。它们用于判断“同一套曲线是否保留”，并非所有项目的电影审美阈值。退出码 0 表示上述检查通过或仅打印数值，1 表示超出容差，2 表示输入无效。脚本不检测碰撞、遮挡、路面、轮子、时域闪烁或声音。
