# 电梯按钮检测

这一步把 **320 × 240 的 RGB 图像**转换成按钮类别、像素中心、检测框和分数。厅外请求 `up`，轿厢内请求 `3`。绿色框标出目标，白框标出其他检测结果。两张原图的布置真值在 [panels.py](panels.py) 中，模型推理只读取图像。

| 厅外 | 轿厢内 |
|:---:|:---:|
| ![上行和下行按钮](hall_detected.png) | ![一楼、二楼、三楼按钮](cabin_detected.png) |
| 上行 · (171.827, 105.758) | 3 楼 · (144.222, 131.934) |

厅外上行按钮的设计中心为 (172, 106)，轿厢内 3 楼按钮为 (144, 132)。它们分别位于相机主点 (160, 120) 的右上方和左下方，方便检查反投影与手眼变换中的方向和符号。检测误差分别为 0.297、0.232 像素，分数分别为 0.968006、0.982658。测试还会将整幅图向右平移 32 像素、向上平移 16 像素，检查检测中心是否跟随目标移动。

## 复现一次推理

在包含 arm 和 vision 的项目目录使用独立的 Python 环境。只想读取已保存的 [detections.json](detections.json) 时无需安装训练依赖。已有兼容 PyTorch 的环境也可直接运行下列模块。

```sh
python -m pip install -r vision/requirements.txt
python -m vision.demo
python -m vision.evaluate
python -m unittest discover -s tests -p 'test_vision.py'
```

`vision.demo` 重新渲染 [hall.png](hall.png) 与 [cabin.png](cabin.png)，从磁盘读回原图，加载 [buttons.pt](buttons.pt) 做 CPU 推理，并写入标注图及 JSON。指定类别的候选数不等于 1 时程序报错退出，不生成一条猜测的坐标。默认覆盖演示文件，可用 `--output` 指定其他目录。失败后调用方应停止流程，不应继续消费先前的结果文件。

- `u, v` 单位为像素，原点在图像左上角，向右和向下为正。`bbox` 顺序为左、上、右、下。
- `confidence` 是目标分数乘以最高类别分数。它不代表按键成功率。
- 深度、内参和机械臂位姿由仿真侧提供。这里的二维图像由程序绘制，与仿真器渲染的相机画面分开。

对另一张同尺寸图像推理时可直接使用以下接口。

```python
from PIL import Image
from vision.detector import detect, load_model

model = load_model()
with Image.open("vision/cabin.png") as frame:
    print(detect(model, frame))
```

## 从零训练

[GridYOLO](detector.py) 是自行实现的 YOLO 风格单阶段网格检测器，共 232,010 个参数。它沿用 YOLOv1 按中心所在网格分配目标的思路，采用全卷积网络、每格一个候选框和独立的目标存在性分支。未使用 Ultralytics、预训练模型、外部图片或字体数据。

输入转为灰度。先在左边补 8 列并裁去右边 8 列，使光轴附近的目标落在网格中心。网络把空间信息重排到通道，再通过卷积输出 20 列 × 15 行的网格。每格预测目标存在性、中心偏移、宽高残差及五类分数。宽高以 44 像素为基准，偏移与残差单位为 16 像素。训练使用二分类焦点损失、正样本坐标平方误差和类别交叉熵。推理过滤分数低于 0.5 的候选框，再以 IoU 0.5 做跨类别非极大值抑制。

[训练脚本](train.py) 按种子 0 至 2047 生成 2,048 张图。每张有 1 至 4 个按钮，随机改变中心、半径、布置、面板颜色与按钮明暗。图标用折线绘制，类别为 `up`、`down`、`1`、`2`、`3`。模型初始化种子为 130，AdamW 初始学习率为 0.003，每批 64 张，训练 24 轮，余弦退火至 0.0001。运行以下命令可保留仓库中已验证的权重与结果。

```sh
mkdir -p run-vision
python -m vision.train --output run-vision/buttons.pt
python -m vision.evaluate --weights run-vision/buttons.pt --output run-vision/metrics.json
python -m vision.demo --weights run-vision/buttons.pt --output run-vision
```

训练自动选择 CUDA 或 CPU，可用 `--device cpu` 指定 CPU。随附权重使用 Python 3.10.20、PyTorch 2.12.0+cu130、NumPy 2.2.6、Pillow 12.2.0 和 RTX 5060 Laptop GPU 训练。[逐轮记录](train.log) 展示了训练损失。硬件、库版本和并行计算可能使重训结果略有变化。

## 同一生成器上的独立验证

[评估脚本](evaluate.py) 使用种子 10000 至 10511。每幅图按分数降序匹配同类别且未使用的真值框，IoU ≥ 0.5 时记为命中。统计覆盖所有五类，中心误差只计算命中框。详见 [metrics.json](metrics.json)。

| 验证图 | 真值框 | 命中 | 误报 | 漏检 | 查准率 | 召回率 | 中心误差均值 / P95 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 512 | 1,280 | 1,271 | 0 | 9 | 100% | 99.30% | 0.3624 / 0.8013 px |

这是固定阈值下的统计，未计算 mAP。验证图与训练图共用同一套图标、背景生成逻辑和正视视角。该结果仅描述合成图中的定位能力，实拍反光、斜视、遮挡、磨损或未知按钮样式尚未验证。
