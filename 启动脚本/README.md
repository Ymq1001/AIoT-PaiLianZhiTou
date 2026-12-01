# 启动脚本说明

- `端侧环境变量模板.sh`：树莓派端侧（edge_terminal）启动环境变量模板。把 `<>` 占位替换为实际值后执行。
- 服务端启动（Windows / 云服务器）：

  ```bat
  set EDGE_DEFAULT_DEVICE_ID=raspberry_pi_01
  set DEEPSEEK_API_KEY=<你的 DeepSeek API Key>
  set WX_SECRET=<你的小程序密钥>
  python -m backend.manage
  ```
  （在 `01_代码/服务端/` 目录下执行，默认监听 0.0.0.0:5000）

> **密钥约定**：本目录只提供占位模板，任何真实的 API Key / 设备密钥 / Token 均不随源码提交。
