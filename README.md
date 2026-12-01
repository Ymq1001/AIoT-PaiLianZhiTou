# 派联智投 · AIoT 多模态 ETF 智能交互终端

> 传智杯 · AIoT 嵌入式系统创新大赛参赛作品源码仓库（Public）。
> 基于树莓派 5 的边缘 AI 终端 + Flask 云端后端 + 微信小程序，手势与语音替代触屏完成 ETF 行情问答与投资教育交互。

**仓库地址：https://github.com/Ymq1001/AIoT-PaiLianZhiTou （Public，无需登录即可访问；本目录 `01_代码/` 即该仓库的完整快照）**

## 作品简介

针对「看盘时频繁触屏操作不便、盯盘负担重」的问题，本作品在树莓派 5 上实现**端侧多模态交互**：

- **手势识别**：MediaPipe Gesture Recognizer（TFLite/XNNPACK, FP16），握拳/左右滑/捏合 5 类动作；单帧处理实测 47.6 ms（p50 47 ms，n=2506）
- **语音问答**：Vosk 本地中文 ASR + 云端 DeepSeek / 断网本地 Ollama 兜底（deepseek-r1:1.5b）；声控端到端 4.049 s，比触屏对照快 65.8%
- **三链路通信保底**：HTTP 指令队列（2.5 s 轮询 + ack + 15 s 重投）／OneNET MQTT（QoS1 状态上报）／WebSocket 桥 + 小程序 3 s 轮询
- **实测**：手势准确率 90%、误触发率 0%（论文 Table 2）；连续运行 2 小时 RSS 仅 +1.4 MB、CPU 84.9–85.7%、温度 54.3–60.9 °C、全程无降频

硬件：CreatePi AI 实验开发板（CreatePi V2，含树莓派 5 8GB 主控、35 类传感器模块、板载数字麦克风与音箱）+ 树莓派摄像头模组 Rev 1.3（OV5647）+ 13 寸显示屏 + GPIO 按键（BCM 13）。

## 仓库结构

```
端侧/edge_terminal/      # 树莓派端侧：手势 / 语音 / Tk 界面 / MQTT 上报 / HTTP 轮询
服务端/backend/          # Flask 后端：问答路由、EMFR 风险引擎、指令队列、WS 桥接
小程序/miniprogram/      # 微信小程序：ETF 详情页、手势接管、指令 ack
启动脚本/                # 端侧环境变量模板（占位，不含任何密钥）
00_运行说明.md           # 三端启动步骤与目录说明
```

## 快速开始

```bash
# 服务端（Windows / 云服务器）
pip install -r 服务端/backend/requirements.txt
set EDGE_DEFAULT_DEVICE_ID=raspberry_pi_01
set DEEPSEEK_API_KEY=<你的 Key>
python -m backend.manage          # 在 服务端/ 目录下执行

# 端侧（树莓派，在 端侧/ 目录下）
# 按 启动脚本/端侧环境变量模板.sh 设置环境变量后：
python -m edge_terminal.app

# 小程序：miniprogram/ 导入微信开发者工具
```

详见 `00_运行说明.md`。

## 模型与密钥说明

- **模型本体不入库**（体积原因）：Vosk 中文模型 ~183MB、手势模型 ~8MB、Ollama deepseek-r1:1.5b ~1.3GB，获取与校验方式见参赛 ZIP 内 `02_模型/模型获取说明.md`（URL 对应官方发布页）。
- **密钥不入库**：OneNET 设备密钥、DeepSeek API Key、小程序密钥均通过环境变量注入；`启动脚本/` 仅提供占位模板，仓库内不含任何真实凭证。

## 开源组件（节选）

| 组件 | License | 用途 |
|---|---|---|
| MediaPipe（Gesture Recognizer） | Apache-2.0 | 手势识别框架与 FP16 模型 |
| Vosk / Kaldi | Apache-2.0 | 本地中文语音识别 |
| Ollama（deepseek-r1:1.5b） | MIT | 断网本地兜底问答 |
| Flask / SQLAlchemy | BSD-3-Clause | 云端后端 |
| opencv-python | Apache-2.0 | 图像采集与预处理 |

所有组件均以调用/集成方式使用，未对上游代码做分发性修改；模型使用官方发布权重。

## 相关材料

作品介绍文档（PDF，含指标表与测试记录索引）、BOM 表与测试原始数据随参赛 ZIP 提交。
