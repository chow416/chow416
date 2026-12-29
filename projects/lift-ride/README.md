# Lift Ride · 商清机器人自主乘梯

从 1 楼去 3 楼，机械臂要按两次按钮。第一次在门外呼梯，第二次进了轿厢选楼层。最容易误判的是按完之后的那一刻。机械臂走完了轨迹，按钮真的亮了吗？

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/ride.png">
  <img src="assets/ride.gif" alt="商清底盘在厅外按上行，收臂进梯，转向轿厢侧壁按 3 楼，到站开门后驶出。右侧同步显示杆尖位置与运动阶段。" width="100%">
</picture>

我把实习时做过的乘梯任务写成了一套独立仿真。左边是底盘和电梯，右边是机械臂侧视图。回放在两次触发时短暂停留，右上角显示仿真时间。[完整记录](assets/ride.json) 包含每一帧的底盘位姿、关节角、连杆坐标、门开度和楼层。

| 单次仿真 | 厅外上行 | 轿厢 3 楼 | 出梯完成 |
|---|---:|---:|---:|
| 时间 | 8.105 s | 34.823 s | 56.818 s |
| 按钮最大行程 | 5.993 mm | 5.996 mm | — |
| 杆尖相对按钮中心的径向误差 | 0.292 mm | 0.231 mm | — |

底盘共行驶 **8.63 m**，采样点上车身与墙或门的最小净距为 **0.23 m**。以上数据来自一组固定的合成场景，未测量真机精度或乘梯成功率。

## 先跑一趟

只需 Python 3.10 或更新版本。第一次下载可以只取这个项目。

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/chow416/chow416.git lift-demo
cd lift-demo
git sparse-checkout set projects/lift-ride
cd projects/lift-ride
```

以下命令都在包含 `lift_ride/` 的项目目录执行。

```bash
python3 -m lift_ride
python3 -m unittest discover -s tests -v
```

默认读取[按键检测结果](vision/detections.json)和两条 MoveIt 轨迹，重新计算底盘运动、开关接触、电梯运动与通行条件。成功会打印 `DONE`，把新记录写入 `run/ride.json`。缺少规划器或视觉依赖时，测试会明确跳过相应项目。

再把到站楼层改成 2 楼，观察门已经全开时底盘会不会驶出。

```bash
python3 -m lift_ride --fault wrong-floor --out run/wrong-floor.json
```

预期结果为 `STOP`，退出码为 2。记录的最后一帧仍在 `RIDE`，楼层为 2，门开度为 1。没有一帧进入 `EXIT`。

## 从图像到杆尖

| 厅外找上行 | 轿厢内找 3 楼 |
|:---:|:---:|
| ![上行按钮检测结果](vision/hall_detected.png) | ![三楼按钮检测结果](vision/cabin_detected.png) |
| 中心 (171.827, 105.758) px | 中心 (144.222, 131.934) px |

[GridYOLO](vision/README.md) 是按 YOLOv1 网格预测思路自行实现的轻量检测器。用程序生成的 2,048 张图从零训练。在同一生成器的另外 512 张图中，1,280 个真值框命中 1,271 个，漏检 9 个，误报 0 个。该统计使用分数和 IoU 均为 0.5 的阈值。项目附带训练代码、[权重](vision/buttons.pt)和[分类统计](vision/metrics.json)。

[检测程序](vision/demo.py)只接受唯一的目标，[定位程序](lift_ride/perception.py)进一步要求分数不低于 0.75。对齐深度小样本的中值为 0.300 m。用焦距 300 px 和主点 (160, 120) 反投影，再用观测姿态下的相机正运动学把点变到臂基座系。光学系向右为正，臂基座系向左为正。

可以用[偏移实验](tests/test_guards.py)检查这个符号。把厅外检测框向右移 7 px，重算后的目标横向坐标就减小 7 mm。右移 21 px 时，杆尖会撞到虚拟按钮的边框，任务停止。仿真里的开关位置独立于检测结果，检测错了，开关不会跟着移动。

## MoveIt 2 如何规划一次按键

[六轴模型](arm/model/lift.urdf)把相机和杆尖分成两条固定变换。[C++ 规划器](arm/plan.cpp)调用 MoveIt Core、KDL 逆解和 PlanningScene 碰撞检查。下表以按钮表面为零点，沿按压方向为正。取景与收臂在四段动作之外单独记录。

| 运动段 | 目标 | 实现 |
|---|---|---|
| 自由段 `FREE` | 从观测姿态到 −90 mm | 先求预接近位姿的逆解，用五次时间函数在关节空间插值，逐点检查限位和碰撞 |
| 接近段 `APPROACH` | −90 → −10 mm | 沿工具轴走直线，笛卡尔采样步长上限 1.5 mm |
| 按压段 `PRESS` | −10 → +6 mm | 保持工具方向，虚拟开关根据世界坐标下的杆尖位置判断触发 |
| 回退段 `RETREAT` | +6 → −90 mm | 沿原轴退回，随后另行执行 `STOW` 并核对收臂状态 |

优先沿面板法向求解，失败后尝试有限的俯仰角。每个候选都要完整走通，直线段还检查方向、偏离量和逆解跳变。自由段没有接入 OMPL 搜索，碰撞会使当前候选失败。关节采样见[厅外轨迹](data/hall.csv)和[轿厢轨迹](data/cabin.csv)。

## 底盘什么时候能走

[差速底盘](lift_ride/base.py)按 20 Hz 跟踪预设停靠点，限制线速度、角速度和加速度，用半径 0.30 m 的圆盘检查相邻采样间是否扫过门角。[任务控制器](lift_ride/ride.py)在底盘运动前和运动途中核对收臂状态。按键至少压入 3 mm 且径向偏差不超过 18 mm 才能触发。控制器在回退、收臂后读取模拟灯态。

| 向 `--fault` 传入 | 发生的事 | 预期 |
|---|---|---|
| `missing-key` | 目标分数过低 | 拒绝按压 |
| `miss`、`no-lamp` | 面板偏深或没有亮灯反馈 | 保持在厅外 |
| `bad-stow` | 机械臂没有收好 | 底盘保持静止 |
| `stuck-door` | 厅门未打开 | 等待超时，不进梯 |
| `wrong-floor`、`unknown-floor`、`blocked-exit` | 停错层、楼层未知或到站门未开 | 保持在轿厢内 |

## 重新推理、规划和生成动图

完整路径在 Ubuntu 24.04、ROS 2 Jazzy、MoveIt 2.12.4 上验证过。以下命令假设已有 ROS 2 Jazzy 及其软件源。视觉环境可以独立于 ROS 的系统 Python。

```bash
sudo apt install build-essential cmake python3-venv fonts-dejavu-core \
  ros-jazzy-moveit-core ros-jazzy-moveit-kinematics
source /opt/ros/jazzy/setup.bash
python3 -m venv .venv
.venv/bin/python -m pip install -r vision/requirements.txt
VISION_PYTHON=.venv/bin/python bash tools/reproduce.sh
```

[脚本](tools/reproduce.sh)重新编译规划器，用合成面板做 CPU 推理，将本次检测坐标交给 MoveIt，完成整趟仿真、测试和绘图。结果在 `run/` 下。只有成功完成行程才导出两份新轨迹。仅想重新规划时，在上述构建完成后执行 `python3 -m lift_ride --live`。这里的 `--live` 仅调用本地规划进程，程序没有真机控制接口。

### RViz 观察

安装了 RViz 2、rclpy 和 visualization_msgs 时，可以在项目目录运行以下命令。仅发布可视化 MarkerArray，固定坐标系为 `lift_map`。默认循环播放随附记录，可通过 `--trace run/ride.json` 改用新记录。

```bash
source /opt/ros/jazzy/setup.bash
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
rviz2 -d tools/lift.rviz &
python3 tools/rviz_replay.py --speed 2
```

## 仿真边界

图像来自正视面板生成器，深度和面板法向已给定，未接入真实 RGB-D、楼层识别或按键灯分类器。底盘在已知二维几何中行驶，通行期间门保持全开。按键使用行程阈值，没有模拟接触力、弹性形变和控制器延迟。动态人群、抢行、关门防夹和跨楼层地图切换仍需单独验证。所有模型、参数、图像和权重都是为本实验独立制作的。

本目录按 [MIT 许可](LICENSE)开源。
