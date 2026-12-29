## chow416 · 机器人规划与控制

最近在折腾多无人机探索。如果四架飞机同时看见了同一片未知区域，该让谁飞过去，另外三架又该往哪儿走？

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/aurora.png">
  <img src="assets/aurora.gif" alt="AURORA 四机协同探索仿真。四条彩色航迹从场地中央散开，绕过障碍物，陆续返回起点附近。" width="100%">
</picture>

**AURORA** 是我在 ROS 2 和 MARSIM 上做的四机探索项目。每架飞机用激光雷达更新自己的地图，和队友交换观测，再决定下一段航迹。

留意回放里的白线和红线。第 73 秒，白色的 2 号机开始返航。约 9.5 秒后，红色的 1 号机也开始往回飞。

<sub>单次仿真回放 · 90.8 秒 · 四机合计 465.1 米 · [查看完整轨迹](assets/aurora.png)</sub>
