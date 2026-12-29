## chow416 · 机器人规划与控制

最近在折腾多无人机探索。如果四架飞机同时看见了同一片未知区域，该让谁飞过去，另外三架又该往哪儿走？

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/aurora.png">
  <img src="assets/aurora.gif" alt="AURORA 四机协同探索仿真。四条彩色航迹从场地中央散开，绕过障碍物，陆续返回起点附近。" width="100%">
</picture>

**AURORA** 是我在 ROS 2 和 MARSIM 上做的四机探索项目。每架飞机用激光雷达更新自己的地图，和队友交换观测，再决定下一段航迹。

留意回放里的白线和红线。第 73 秒，白色的 2 号机开始返航。约 9.5 秒后，红色的 1 号机也开始往回飞。

<sub>单次仿真回放 · 90.8 秒 · 四机合计 465.1 米 · [查看完整轨迹](assets/aurora.png)</sub>

---

扫地机沿着第一条清扫带走到一半，激光雷达扫到了地图上没有的障碍物。绕过去以后，该从哪儿接着扫？

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/sweep-nav2.png">
  <img src="assets/sweep-nav2.gif" alt="Sweep Nav2 室内清扫仿真。扫地机向左绕过圆形障碍，回到第一条清扫带，随后在两端掉头，扫完三条清扫带。" width="100%">
</picture>

**Sweep Nav2** 是我用 ROS 2 和 Nav2 做的室内覆盖清扫项目。灰色虚线是规划好的路线，彩色实线是扫地机在仿真里实际走过的轨迹。

留意回放里橙色的那一段。扫地机绕障时已经越过了第二条清扫带，却又回到第一条，把剩下的路扫完，才在右边掉头。

<sub>单次闭环仿真 · 43.23 秒 · 行驶 16.15 米 · [查看完整轨迹](assets/sweep-nav2.png) · [项目源码](https://github.com/chow416/chow416-sweep-nav2)</sub>
