# Edge Terminal

本目录用于承载树莓派端的可运行融合实现。当前推荐默认使用“本地按住说话语音入口 + Flask `/api/edge/query`”，小智 MQTT 链路保留为可选历史入口。

## 当前结构

- `app.py`: 树莓派端主入口
- `config.py`: 终端配置
- `gui/tk_chat_window.py`: Tk 全屏界面
- `adapters/button_adapter.py`: GPIO 按钮适配
- `contracts/voice_entry.py`: 通用语音入口接口
- `clients/local_asr_client.py`: 本地按住说话语音入口
- `clients/xiaozhi_client.py`: 小智链路客户端
- `clients/backend_client.py`: Flask `/api/edge/query` 客户端
- `services/message_router.py`: 文本消息路由
- `services/voice_message_adapter.py`: 语音识别消息标准化
- `services/edge_query_executor.py`: 执行 edge query 请求
- `contracts/events.py`: 事件模型

## 运行前准备

建议在树莓派环境中配置以下变量：

- `EDGE_BACKEND_BASE_URL`
- `EDGE_VOICE_INPUT_MODE`
- `EDGE_ASR_MODEL_PATH`
- `EDGE_ASR_SAMPLE_RATE`
- `EDGE_ASR_CHANNELS`
- `EDGE_ASR_FRAMES_PER_BUFFER`
- `EDGE_ASR_MIN_TEXT_LENGTH`
- `EDGE_ASR_INPUT_DEVICE_INDEX`
- `XIAOZHI_MAC_ADDR`
- `XIAOZHI_AUTO_HELLO_ON_CONNECT`
- `XIAOZHI_DEBUG_CONNECTION`
- `XIAOZHI_TLS_INSECURE`
- `XIAOZHI_DEBUG_MQTT`
- `XIAOZHI_DEBUG_PROTOCOL`
- `XIAOZHI_ENABLE_NATIVE_ANSWER_BRIDGE`
- `XIAOZHI_AUDIO_INPUT_RATE`
- `XIAOZHI_AUDIO_FRAME_DURATION_MS`
- `XIAOZHI_AUDIO_INPUT_DEVICE_INDEX`
- `XIAOZHI_AUDIO_OUTPUT_DEVICE_INDEX`
- `EDGE_QA_MODE`
- `EDGE_OLLAMA_BASE_URL`
- `EDGE_OLLAMA_MODEL`
- `EDGE_OLLAMA_TIMEOUT`
- `EDGE_LOCAL_CONTEXT_CACHE_FILE`
- `EDGE_LOCAL_TTS_FALLBACK`
- `EDGE_MQTT_ENABLED` / `EDGE_MQTT_HOST` / `EDGE_MQTT_PORT` / `EDGE_MQTT_TLS`
- `EDGE_MQTT_PRODUCT_ID` / `EDGE_MQTT_ACCESS_KEY`（设备密钥）/ `EDGE_MQTT_DEVICE_NAME`
- `EDGE_MQTT_HEARTBEAT_INTERVAL` / `EDGE_MQTT_TOPIC_UP` / `EDGE_MQTT_TOPIC_DOWN` / `EDGE_MQTT_TOPIC_SET_REPLY`
- `EDGE_MQTT_PROPERTY_STATUS` / `EDGE_MQTT_PROPERTY_CMD`
- `EDGE_COMMAND_POLL_ENABLED` / `EDGE_COMMAND_POLL_INTERVAL`
- `EDGE_HTTP_HEARTBEAT_ENABLED` / `EDGE_HTTP_HEARTBEAT_INTERVAL`
- `DISPLAY`
- `XAUTHORITY`

示例：

```bash
export EDGE_BACKEND_BASE_URL=http://192.168.1.10:5000/api
export EDGE_VOICE_INPUT_MODE=local_asr
export EDGE_ASR_MODEL_PATH=./edge_terminal/models/vosk-cn
export EDGE_QA_MODE=auto
python -m edge_terminal.app
```

Windows `cmd` 示例：

```cmd
set EDGE_BACKEND_BASE_URL=http://127.0.0.1:5000/api
set EDGE_VOICE_INPUT_MODE=local_asr
set EDGE_ASR_MODEL_PATH=.\edge_terminal\models\vosk-cn
set EDGE_QA_MODE=auto
python -m edge_terminal.app
```

## OneNET MQTT 云接入（OneNET Studio 物模型，可选，与 XIAOZHI_* 语音链路独立）

设置 `EDGE_MQTT_ENABLED=1` 后，终端以设备身份（MQTTS `studio-mqtts.heclouds.com:8883`）接入 OneNET Studio，按物模型 OneJSON 收发：

- 上行：`$sys/{产品ID}/{设备名}/thing/property/post`，统一上报 `status` 字符串属性（心跳：语音模式/手势开关/当前 ETF；手势事件镜像；指令回执）；
- 下行：订阅 `$sys/{产品ID}/{设备名}/thing/property/set`，解析 `params.cmd` 里的 JSON 指令（`show_message` / `refresh_quote` / `device_status_request`），执行后回 `set_reply`（回显平台下发 id，code=200/500）；
- 手势事件在 HTTP 上报成功时镜像一份到 OneNET；HTTP 失败时也会带 `fallback=true` 上报（平台侧可见）。后端已删除 OneNET 应用长连接、不再消费 MQTT 消息，指令与日志以 HTTP 上报为准。

> 前提：产品已在控制台「物模型」中定义两个字符串属性 —— `status`（只读）与 `cmd`（读写），并发布产品；设备已创建且持有设备密钥。
>
> 小程序侧连接后端 WebSocket 桥接（`/ws/mqtt`），不直接接入 OneNET。

```bash
export EDGE_MQTT_ENABLED=1
export EDGE_MQTT_HOST=studio-mqtt.heclouds.com   # 官方明文接入点（见下方 TLS 说明）
export EDGE_MQTT_PORT=1883
export EDGE_MQTT_TLS=0
export EDGE_MQTT_PRODUCT_ID=你的产品ID
export EDGE_MQTT_ACCESS_KEY=设备密钥（base64，设备详情页）   # 不是产品/用户 access_key
export EDGE_MQTT_DEVICE_NAME=raspberrypi_5                  # 必须与控制台设备名一致
```

> **TLS 说明**：平台的 `studio-mqtts.heclouds.com:8883` 使用 `CN=OneNET MQTTS` 自签名证书（主体=签发者），
> 系统 CA 校验必然失败，且证书不含主机名 SAN，无法直接按主机名校验。演示环境建议使用官方明文端口
> `studio-mqtt.heclouds.com:1883`（如上）；如需 TLS，请自行将平台证书作为受信根并关闭主机名校验
> （证书钉扎），或在前置代理/网关层终止 TLS。

未启用、缺少凭证或网络不可达时终端正常启动，全部业务继续走 HTTP。

## HTTP 主链路：指令轮询 + 心跳（默认开启，不依赖 OneNET）

后端 → 树莓派的云端指令与树莓派 → 后端的心跳默认走 HTTP（即使 `EDGE_MQTT_ENABLED=0` 也可用）：

- 每 `EDGE_COMMAND_POLL_INTERVAL`（默认 2.5 秒）`GET {后端}/edge/commands?device_id={设备名}`，
  拿到指令后复用与 MQTT 相同的 `show_message` / `refresh_quote` / `device_status_request` 分发逻辑，
  执行完 `POST {后端}/edge/commands/ack` 回执；
- 每 `EDGE_HTTP_HEARTBEAT_INTERVAL`（默认 20 秒）`POST {后端}/edge/heartbeat`，消息结构与 MQTT
  心跳一致，后端据此刷新 `/api/mqtt/status` 的 `devices.<设备>.last_heartbeat/online`；
- 轮询使用的设备名固定为 `EDGE_DEVICE_ID`，需与后端 `EDGE_DEFAULT_DEVICE_ID`
  / 指令里的 `device_id` 一致；**不受 `EDGE_MQTT_DEVICE_NAME`（OneNET 设备名）影响**，
  启用设备侧 MQTT 后 HTTP 指令队列键不变；
- 关闭对应功能设置 `EDGE_COMMAND_POLL_ENABLED=0` / `EDGE_HTTP_HEARTBEAT_ENABLED=0`。

```bash
export EDGE_COMMAND_POLL_ENABLED=1
export EDGE_COMMAND_POLL_INTERVAL=2.5
export EDGE_HTTP_HEARTBEAT_ENABLED=1
export EDGE_HTTP_HEARTBEAT_INTERVAL=20
```

## 推荐模式：无 MQTT 本地语音入口

当前推荐把树莓派端语音入口设置为：

- `EDGE_VOICE_INPUT_MODE=local_asr`

该模式的特点：

- 使用 GPIO 按钮或空格键按住说话
- 松开后在本地完成语音识别
- 将识别文本直接送入现有 `MessageRouter -> EdgeQueryExecutor -> /api/edge/query`
- 保留云端问答、Ollama 本地兜底、后端中文音频播报和手势联动
- 不再依赖小智平台的 MQTT broker、设备绑定和鉴权令牌

依赖说明：

- `pyaudio`
- `vosk`
- 一个可用的中文 Vosk 模型目录，例如 `edge_terminal/models/vosk-cn`

树莓派示例：

```bash
export EDGE_BACKEND_BASE_URL=http://192.168.1.10:5000/api
export EDGE_VOICE_INPUT_MODE=local_asr
export EDGE_ASR_MODEL_PATH=./edge_terminal/models/vosk-cn
export EDGE_QA_MODE=auto
export EDGE_USE_BACKEND_ANSWER_AUDIO=1
python -m edge_terminal.app
```

如果你仍要复现旧方案，可显式切回：

```bash
export EDGE_VOICE_INPUT_MODE=xiaozhi
export XIAOZHI_MAC_ADDR=88:a2:9e:0c:da:66
python -m edge_terminal.app
```

## MQTT 证书测试模式

如果小智 MQTT 在联调时出现：

- `CERTIFICATE_VERIFY_FAILED`
- `certificate has expired`

可仅在测试阶段临时开启：

```bash
export XIAOZHI_TLS_INSECURE=1
python -m edge_terminal.app
```

Windows `cmd` 示例：

```cmd
set XIAOZHI_TLS_INSECURE=1
python -m edge_terminal.app
```

说明：

- 该模式仅用于联调和论文原型验证
- 开启后会跳过 MQTT TLS 证书校验
- 不建议作为正式部署方案长期使用

## MQTT 调试模式

如果需要先判断问题出在“连接生命周期”还是“消息结构”，建议优先开启连接调试：

```bash
export XIAOZHI_DEBUG_CONNECTION=1
python -m edge_terminal.app
```

Windows `cmd` 示例：

```cmd
set XIAOZHI_DEBUG_CONNECTION=1
python -m edge_terminal.app
```

开启后会输出：

- `MQTT配置`
- `准备连接 MQTT`
- `paho-mqtt[...]`
- `MQTT订阅成功`
- `MQTT连接断开（... rc=...）`
- `MQTT重连请求已发出`

用途：

- 判断 OTA 下发的 `endpoint / topic / client_id` 是否正常
- 判断断线发生在“初始化阶段断开”还是“已连接未建会话断开”
- 判断是否已经自动发送 `HELLO`
- 判断是否存在 TLS / 认证 / 网络层线索

如果需要确认小智实际回来的 MQTT 消息结构，可临时开启：

```bash
export XIAOZHI_DEBUG_MQTT=1
python -m edge_terminal.app
```

Windows `cmd` 示例：

```cmd
set XIAOZHI_DEBUG_MQTT=1
python -m edge_terminal.app
```

开启后会输出：

- `MQTT原始主题`
- `MQTT原始payload`
- `MQTT解析后消息`
- `MQTT关键字段`

用途：

- 判断小智是否真的回了 `text`
- 判断 `type / role / state` 是否命中当前消息路由规则

## 非 TTS 原生播报调试

如果你希望继续基于当前小智链路验证“是否能把后端最终答案注入回小智原生播报通道”，可开启：

```bash
export XIAOZHI_DEBUG_PROTOCOL=1
export XIAOZHI_ENABLE_NATIVE_ANSWER_BRIDGE=1
python -m edge_terminal.app
```

说明：

- 该模式不会启用本地 TTS
- 会在拿到后端 `/api/edge/query` 的最终答案后，尝试发送候选小智协议 payload
- 当前仅用于验证第三方小智协议是否支持“外部答案注入原生播报”
- 若第三方协议本身不支持，这里只会留下日志证据，不保证一定能播报成功

日志输出说明：

- 调试信息会同时输出到终端和 `edge_terminal.log`
- `edge_terminal.log` 默认生成在你执行 `python -m edge_terminal.app` 的当前目录
- 例如在树莓派执行：

```bash
cd /home/pi/ETF_project/ETF2.0-True/ETF
python -m edge_terminal.app
```

则日志文件默认位于：

```bash
/home/pi/ETF_project/ETF2.0-True/ETF/edge_terminal.log
```

树莓派上可用以下命令快速确认日志是否开始写入：

```bash
ls -lh edge_terminal.log
tail -n 50 edge_terminal.log
```

## 树莓派 MQTT 断线排查

如果启动后持续看到：

- `MQTT连接断开，尝试重连...`

建议按下面顺序排查：

1. 先确认启动命令写法正确，尤其是 `export EDGE_BACKEND_BASE_URL=http://...` 这一行后面不要有空格或反引号
2. 再确认当前只有一个实例在使用同一个 `XIAOZHI_MAC_ADDR`
3. 再确认树莓派时间和时区正确
4. 开启 `XIAOZHI_DEBUG_CONNECTION=1`
5. 如需看消息内容，再叠加 `XIAOZHI_DEBUG_MQTT=1`
6. 观察是否出现 `MQTT连接成功`
7. 若 GUI 直接显示 `MQTT 连接初始化失败: timed out`，说明问题已发生在 `connect()` 超时阶段
8. 若你手动设置了 `XIAOZHI_MQTT_HOST` 或 `XIAOZHI_MQTT_TLS`，请先移除，这两个变量当前实现不读取
9. 若严格 TLS 与 `XIAOZHI_TLS_INSECURE=1` 都一样停在 `Sending CONNECT`，优先排查 OTA 字段解析、MQTT 协议版本、clean session 和 broker 鉴权令牌
10. 只有在连接阶段始终失败时，再依次尝试 `XIAOZHI_TLS_INSECURE=1`、`XIAOZHI_MQTT_PROTOCOL=mqtt5`、`XIAOZHI_MQTT_CLEAN_SESSION=0`

当前版本会在 MQTT 连接成功后自动发送 `HELLO` 建立会话。正常情况下应看到：

- `MQTT连接成功`
- `HELLO 已发送`
- `会话已建立`

如果日志像下面这样：

- 有 `准备连接 MQTT`
- 有 `MQTT网络循环已启动`
- 但始终没有 `MQTT连接成功`
- 很快就出现 `MQTT连接断开（初始化阶段断开，rc=7(7)）`

则说明问题仍在 MQTT 建链阶段，当前不要优先怀疑 `HELLO` 会话逻辑。

这时应优先检查：

- OTA 返回的 `port / protocol / clean_session / publish_topic / subscribe_topic`
- 实际使用的 MQTT 端口与协议版本
- OTA `username` 是否像结构化鉴权令牌
- broker 是否接受当前 `client_id / username / password`
- 用户名密码是否被 broker 接受
- 网络连通性

如果日志里出现：

- `MQTT username 结构化令牌: keys=...`
- `MQTT username 脱敏内容: ...`

则说明当前 `username` 不是普通 broker 用户名，而更像带上下文约束的鉴权 token。此时要优先怀疑 broker 在 `CONNECT` 阶段拒绝该 token，而不是优先怀疑 `HELLO` 会话逻辑。

如果同时满足下面三点：

- 当前协议仍是 `mqtt311`
- `MQTT username 结构化令牌` 中出现了 `ip`
- `CONNECT` 发出后始终拿不到成功 `CONNACK`

则当前更像“小智平台侧设备绑定或鉴权状态异常”，而不是本地旧 token 缓存问题。因为当前程序每次启动都会重新调用 OTA 接口获取新的 `username / password / client_id`。

在这种场景下，优先级最高的恢复动作应改为：

1. 进入小智设备管理页
2. 找到当前 MAC `88:a2:9e:0c:da:66`
3. 解绑该设备
4. 重新绑定同一 MAC
5. 回到树莓派用默认 `mqtt311` 的最小稳定命令复测

注意：

- `mqtt5` 已经被当前 broker 明确拒绝为 `Unsupported protocol version`
- 因此重绑后应先回到默认 `mqtt311`
- 这一步比继续试 `mqtt5` 或反复切 `clean_session` 更优先

如果你已经执行过解绑重绑，但默认 `mqtt311` 仍然失败，则下一步优先顺序改为：

1. 保持默认 `mqtt311`，先看新增的 `OTA请求元数据: ...` 日志
2. 试 `mqtt31`
3. 再试覆盖 OTA 请求元数据：
   - `XIAOZHI_OTA_APP_VERSION`
   - `XIAOZHI_OTA_BOARD_TYPE`

原因：

- 当前程序每次都会重新向 OTA 服务请求 MQTT 凭证
- 若重绑后仍失败，则更需要怀疑“当前请求给 OTA 的设备元数据”与 broker / 平台策略不兼容
- 你在命令里切换 Windows 后端地址，不会影响这里的 OTA/MQTT 结论

## 当前不支持的变量

下面这两个变量当前实现会提示“检测到但不生效”，不要再把它们当成切换 MQTT 模式的手段：

- `XIAOZHI_MQTT_HOST`
- `XIAOZHI_MQTT_TLS`

当前真实规则是：

- 远端 host 来自 OTA 的 `mqtt.endpoint`
- TLS 证书校验开关使用 `XIAOZHI_TLS_INSECURE=1`
- 端口覆盖使用 `XIAOZHI_MQTT_PORT_OVERRIDE`
- 协议覆盖使用 `XIAOZHI_MQTT_PROTOCOL`

如果新增日志里同时看到：

- `MQTT OTA keys: [...]`
- `MQTT OTA详情: ...`
- `MQTT运行参数: port=... protocol=... clean_session=...`
- `诊断提示：当前已发送 CONNECT 但未收到成功 CONNACK`

则说明当前已经进入“broker 在 CONNECT 后关闭连接”的专项排障阶段。

## 树莓派推荐启动命令

下面是一份基于旧成功命令整理出的“最小稳定版”树莓派启动命令，已经避开了常见 shell 写法错误，并显式清理了旧终端里可能残留的 MQTT 调试变量：

```bash
cd /home/pi/ETF_project/ETF2.0-True/ETF

export EDGE_BACKEND_BASE_URL=http://192.168.0.110:5000/api
export EDGE_OPENID=local_user
export EDGE_CURRENT_ETF_CODE=510300
export XIAOZHI_MAC_ADDR=88:a2:9e:0c:da:66

export EDGE_GESTURE_ENABLED=0

unset XIAOZHI_TLS_INSECURE
unset XIAOZHI_MQTT_PROTOCOL
unset XIAOZHI_MQTT_PORT_OVERRIDE
unset XIAOZHI_MQTT_HOST
unset XIAOZHI_MQTT_TLS

export EDGE_QA_MODE=auto
export EDGE_OLLAMA_BASE_URL=http://127.0.0.1:11434
export EDGE_OLLAMA_MODEL=deepseek-r1:1.5b
export EDGE_OLLAMA_TIMEOUT=45
export EDGE_LOCAL_CONTEXT_CACHE_FILE=edge_local_context_cache.json

export EDGE_USE_BACKEND_ANSWER_AUDIO=1
export EDGE_ANSWER_AUDIO_VOICE_KEYWORD=zh

export XIAOZHI_AUTO_HELLO_ON_CONNECT=1
export XIAOZHI_DEBUG_CONNECTION=1
export XIAOZHI_DEBUG_MQTT=1

python -m edge_terminal.app
```

说明：

- `EDGE_BACKEND_BASE_URL` 后面不要加空格，也不要加反引号
- 主入口固定使用 `python -m edge_terminal.app`
- 这版命令默认关闭手势，先把排障焦点收敛到 MQTT 与问答主链路
- `unset ...` 这几行不是多余的，它们用于清掉旧 shell 里残留的实验变量
- 不要再设置 `XIAOZHI_MQTT_HOST` 和 `XIAOZHI_MQTT_TLS`，当前实现不会读取
- 若始终没有出现 `MQTT连接成功`，下一轮排障先试 `export XIAOZHI_TLS_INSECURE=1`
- 若 `TLS_INSECURE=1` 仍一样停在 `Sending CONNECT`，继续试 `export XIAOZHI_MQTT_PROTOCOL=mqtt5`
- 若 `mqtt5` 仍失败，再试 `export XIAOZHI_MQTT_CLEAN_SESSION=0`
- 若 `mqtt5` 已明确返回 `Unsupported protocol version`，并且 `username` 是带 `ip` 的结构化 token，则优先去设备管理页解绑重绑这台 MAC
- 若你已经重绑过但仍失败，则不要继续优先试 `mqtt5`，应转到 `mqtt31` 和 OTA 元数据覆盖

## CONNECT 后即断开的二分验证

如果日志长期停在：

- `paho-mqtt[16]: Sending CONNECT (...)`
- `MQTT连接断开（初始化阶段断开，rc=7(7)）`

可按下面顺序二分：

### 1. 默认参数

```bash
unset XIAOZHI_TLS_INSECURE
unset XIAOZHI_MQTT_PROTOCOL
unset XIAOZHI_MQTT_PORT_OVERRIDE
python -m edge_terminal.app
```

### 2. 跳过 TLS 校验

```bash
export XIAOZHI_TLS_INSECURE=1
unset XIAOZHI_MQTT_PROTOCOL
unset XIAOZHI_MQTT_PORT_OVERRIDE
python -m edge_terminal.app
```

### 3. 强制试 MQTT v5

```bash
export XIAOZHI_TLS_INSECURE=1
export XIAOZHI_MQTT_PROTOCOL=mqtt5
unset XIAOZHI_MQTT_PORT_OVERRIDE
python -m edge_terminal.app
```

### 4. 保持当前协议试 `clean_session=0`

```bash
export XIAOZHI_TLS_INSECURE=1
export XIAOZHI_MQTT_PROTOCOL=mqtt5
export XIAOZHI_MQTT_CLEAN_SESSION=0
unset XIAOZHI_MQTT_PORT_OVERRIDE
python -m edge_terminal.app
```

### 5. 仅当 OTA 或日志显示端口差异时，再手动覆盖端口

```bash
export XIAOZHI_MQTT_PORT_OVERRIDE=8883
python -m edge_terminal.app
```

### 6. 重绑后仍失败时，试 MQTT v3.1

```bash
unset XIAOZHI_TLS_INSECURE
export XIAOZHI_MQTT_PROTOCOL=mqtt31
unset XIAOZHI_MQTT_CLEAN_SESSION
unset XIAOZHI_MQTT_PORT_OVERRIDE
python -m edge_terminal.app
```

### 7. 在 MQTT v3.1 基础上试 OTA 元数据覆盖

```bash
unset XIAOZHI_TLS_INSECURE
export XIAOZHI_MQTT_PROTOCOL=mqtt31
export XIAOZHI_OTA_APP_VERSION=0.9.9
export XIAOZHI_OTA_BOARD_TYPE=bread-compact-wifi
python -m edge_terminal.app
```

如果你手头有设备管理页或旧固件记录里更接近历史成功状态的版本号 / 板型，也可以把上面两项替换成那组值再试。

判断原则：

- 如果默认与 `TLS_INSECURE=1` 一样失败，说明重点已不再是本地证书校验
- 如果切到 `mqtt5` 后首次出现 `MQTT连接成功`，说明更像是协议版本不匹配
- 如果 `mqtt5` 仍失败但 `clean_session=0` 改变了日志形态，说明更像是 broker 对会话参数有要求
- 如果日志新增了结构化 token 信息，优先检查 token 中的上下文字段是否与当前设备/网络状态匹配
- 如果 `mqtt5` 被明确拒绝且 `mqtt311` 下结构化 token 仍在 `CONNECT` 后被踢断，优先走平台侧解绑重绑恢复
- 如果重绑后仍失败，优先观察 `OTA请求元数据: ...`，再试 `mqtt31` 与 OTA 元数据覆盖
- 如果日志显示 OTA 下发了非默认端口，再优先相信 OTA 端口

## 音频依赖

树莓派上要让小智真正识别说话内容，除了 MQTT 之外，还需要完整音频链路依赖：

- `pyaudio`
- `opuslib`
- `cryptography`

如果这些依赖未安装，当前版本会提示音频链路依赖缺失，且只能完成会话层验证，无法把麦克风语音真正发给小智。

## 音频链路说明

当前版本已经接入：

1. 麦克风采集
2. Opus 编码
3. 小智 `hello` 回包里的 UDP 参数解析
4. UDP 音频发送与接收
5. 会话结束时的音频线程清理

如果树莓派上有多个音频设备，可用以下变量切换设备：

```bash
export XIAOZHI_AUDIO_INPUT_DEVICE_INDEX=0
export XIAOZHI_AUDIO_OUTPUT_DEVICE_INDEX=0
```

如需微调输入采样参数，可设置：

```bash
export XIAOZHI_AUDIO_INPUT_RATE=16000
export XIAOZHI_AUDIO_FRAME_DURATION_MS=60
```

## 第一版行为

1. 按住 GPIO 按钮或空格键开始说话
2. 小智链路收到文本消息
3. 仅提取识别文本，不展示小智云原回答
4. 将文本发送到 Flask `/api/edge/query`
5. Tk 界面显示问题、回答和风险等级

## 当前联调界面说明

为避免混淆当前已经拆分两类输出：

- `后端实时答案`
  - 来自 Flask `/api/edge/query`
  - 这部分当前优先只按详情页同步字段、实时行情和页面展示的综合评分/因子分析回答
  - 语音准确率实验中，不再把后端 EMFR 模型分、RDEC 驱动因子当作页面实时答案
- `语音入口原生回复`
  - 仅在 `EDGE_VOICE_INPUT_MODE=xiaozhi` 时可能出现
  - 来自小智云端原生 `tts/text`
  - 若当前使用 `local_asr`，则通常不会出现这类输出

如果界面提示：

- `原生播报未接管，当前声音仍来自小智云端`

则说明：

- 绿字答案已经生成
- 但当前第三方小智原生播报并没有被后端答案成功接管
- 因而你听到的声音和绿字可能继续不一致

## 高成功率中文播报模式

为避免小智原生云端语音与后端答案不一致，当前支持启用“后端答案中文音频播报”模式：

- `EDGE_USE_BACKEND_ANSWER_AUDIO=1`
  - 启用后：
    - 当前语音入口继续负责录音、识别和文本回调
    - 后端 `/api/edge/answer-audio` 负责把最终答案转换成中文 `wav`
    - 树莓派本地播放这段 `wav`
    - 若当前为 `xiaozhi` 模式，小智原始云端 `tts` 音频不再作为最终用户播报输出
    - 播报前会把答案做中文口语化处理，因此播报文本可以比屏幕显示文本更适合中文朗读
- `EDGE_ANSWER_AUDIO_VOICE_KEYWORD=zh`
  - 用于选择后端 Windows 机器上的中文语音
- `EDGE_ANSWER_AUDIO_VOICE_NAME`
  - 可选，精确指定后端中文 voice 名称关键字，例如 `xiaoxiao`
- `EDGE_ANSWER_AUDIO_VOICE_ID`
  - 可选，精确指定后端中文 voice id，优先级高于 keyword

说明：

- `local_asr` 当前也可以播报，但默认走的仍是“后端中文音频”主链路，不是小智原生云端 TTS
- 如果你觉得当前声音很怪，优先检查后端 Windows 机器可用 voice，并用 `EDGE_ANSWER_AUDIO_VOICE_NAME` 或 `EDGE_ANSWER_AUDIO_VOICE_ID` 精确锁定
- 后端可通过 `GET /api/edge/answer-audio/voices` 查看当前可用 voice 列表

树莓派示例：

```bash
export EDGE_BACKEND_BASE_URL=http://192.168.2.100:5000/api
export EDGE_OPENID=local_user
export EDGE_CURRENT_ETF_CODE=510300
export EDGE_USE_BACKEND_ANSWER_AUDIO=1
export EDGE_ANSWER_AUDIO_VOICE_KEYWORD=zh
export EDGE_ANSWER_AUDIO_VOICE_NAME=xiaoxiao
python -m edge_terminal.app
```

注意：

- 该模式要求后端运行在 Windows 环境，并已安装中文语音包
- 若后端中文音频生成失败，界面仍会显示绿字答案，但会提示播报失败
- 当前语音准确率实验采用“页面字段严格对齐模式”
  - 页面综合评分属于页面展示分，不是实时行情
  - 页面因子分析和后端 EMFR 因子不是同一口径
  - 如果页面没有“风险分”字段，语音回答会明确说页面未展示，而不会补一个后端模型分

## 云端 / 本地双模式

当前版本支持三种问答模式：

- `EDGE_QA_MODE=cloud`
  - 强制走后端 DeepSeek 主答
- `EDGE_QA_MODE=local`
  - 强制走树莓派本地 Ollama 保底问答
- `EDGE_QA_MODE=auto`
  - 优先走云端 DeepSeek
  - 若 DeepSeek 或后端不可用，则回退到本地 Ollama

本地 Ollama 默认配置：

```bash
export EDGE_QA_MODE=auto
export EDGE_OLLAMA_BASE_URL=http://127.0.0.1:11434
export EDGE_OLLAMA_MODEL=qwen2.5:1.5b-instruct
export EDGE_OLLAMA_TIMEOUT=45
export EDGE_LOCAL_CONTEXT_CACHE_FILE=edge_local_context_cache.json
export EDGE_LOCAL_TTS_FALLBACK=0
```

说明：

- 本地模式依赖标准 Ollama HTTP API
- 离线模式优先基于最近一次成功缓存的当前 ETF 上下文做保底解释
- 本地缓存是本地 Ollama 兜底的实现细节，不是论文里单独声明的业务模块
- 默认缓存文件是当前启动目录下的 `edge_local_context_cache.json`
- 本地兜底前请先确认小程序 ETF 详情页已同步，且 `EDGE_OPENID` 与小程序当前 `openid` 一致
- 当前离线模式不保证实时行情一定最新
- 论文对齐口径下，中文播报默认优先走后端中文音频
- 若本地离线模式下后端音频接口不可用，界面会保留文字回答
- 仅当显式设置 `EDGE_LOCAL_TTS_FALLBACK=1` 时，才会启用本地 `espeak/espeak-ng` 调试回退

树莓派本地 Ollama 排障顺序：

```bash
curl http://127.0.0.1:11434/api/tags
ollama --version
ollama list
ollama run qwen2.5:1.5b-instruct
```

- 如果 `curl /api/tags` 直接失败或返回 `404`
  - 说明当前 `11434` 端口上的服务不是完整可用的 Ollama API
  - 此时优先检查树莓派上的 `ollama` 安装，而不是只改模型名
- 如果 `ollama pull` 或 `ollama run` 直接出现“段错误”
  - 说明更可能是树莓派上的 Ollama 安装损坏、二进制不兼容或系统依赖异常
  - 这时单改 `EDGE_OLLAMA_MODEL` 通常没有用
- 当前版本启动时会先做一次本地 Ollama 预检
  - 若 GUI 看到“本地 Ollama 预检失败”
  - 请优先按上面的顺序检查服务、接口和模型
- `EDGE_QA_MODE=local` 或 `EDGE_QA_MODE=auto` 前，最好先保留一次成功联网问答缓存
  - 否则离线模式即使 Ollama 正常，也可能缺少当前 ETF 上下文

## 当前限制

- 在线主答仍依赖 Flask 与 DeepSeek
- 本地 Ollama 仅作为断网 / 弱网保底问答，不保证与云端效果完全一致
- 离线模式当前优先保证围绕当前 ETF 的基础问答与风险解释，不保证实时行情

## 手势识别配置

当前版本已支持把摄像头手势动作映射为 ETF 详情页控制命令。

建议配置以下变量：

- `EDGE_GESTURE_ENABLED=1`
- `EDGE_GESTURE_MODEL_PATH`
- `EDGE_GESTURE_CAMERA_WIDTH`
- `EDGE_GESTURE_CAMERA_HEIGHT`
- `EDGE_GESTURE_TRIGGER_COOLDOWN_MS`
- `EDGE_GESTURE_STABLE_FRAMES`
- `EDGE_GESTURE_HISTORY_FRAMES`
- `EDGE_GESTURE_CONFIRM_FRAMES`
- `EDGE_GESTURE_FIST_CONFIRM_FRAMES`
- `EDGE_GESTURE_FIST_SCORE_THRESHOLD`
- `EDGE_GESTURE_FIST_MAX_PINCH_RATIO`
- `EDGE_GESTURE_FIST_MAX_SWIPE_CONFLICT`
- `EDGE_GESTURE_FIST_MIN_PALM_WIDTH`
- `EDGE_GESTURE_FIST_MAX_OPEN_FINGERS`
- `EDGE_GESTURE_FIST_MIN_FOLDED_FINGERS`
- `EDGE_GESTURE_PINCH_MAX_SWIPE_CONFLICT`
- `EDGE_GESTURE_FINGER_EXTENDED_RATIO`
- `EDGE_GESTURE_FINGER_FOLDED_RATIO`
- `EDGE_GESTURE_OPEN_HAND_MIN_FINGERS`
- `EDGE_GESTURE_PINCH_MIN_OPEN_FINGERS`
- `EDGE_OPENID`
- `EDGE_CURRENT_ETF_CODE`
- `EDGE_DEVICE_ID`

树莓派示例：

```bash
export EDGE_BACKEND_BASE_URL=http://192.168.1.10:5000/api
export EDGE_GESTURE_ENABLED=1
export EDGE_GESTURE_MODEL_PATH=/home/pi/models/gesture_recognizer.task
export EDGE_GESTURE_HISTORY_FRAMES=5
export EDGE_GESTURE_CONFIRM_FRAMES=2
export EDGE_GESTURE_FIST_CONFIRM_FRAMES=2
export EDGE_GESTURE_FIST_SCORE_THRESHOLD=0.65
export EDGE_GESTURE_FIST_MAX_PINCH_RATIO=0.90
export EDGE_GESTURE_FIST_MAX_SWIPE_CONFLICT=0.35
export EDGE_GESTURE_FIST_MIN_PALM_WIDTH=0.06
export EDGE_GESTURE_FIST_MAX_OPEN_FINGERS=1
export EDGE_GESTURE_FIST_MIN_FOLDED_FINGERS=3
export EDGE_GESTURE_SWIPE_THRESHOLD=0.25
export EDGE_GESTURE_SWIPE_DIRECTION_RATIO=0.55
export EDGE_GESTURE_PINCH_MAX_SWIPE_CONFLICT=0.22
export EDGE_GESTURE_PINCH_THRESHOLD=0.22
export EDGE_GESTURE_MIN_PALM_WIDTH=0.07
export EDGE_GESTURE_PINCH_CLOSE_RATIO=0.95
export EDGE_GESTURE_PINCH_OPEN_RATIO=2.20
export EDGE_GESTURE_FINGER_EXTENDED_RATIO=1.35
export EDGE_GESTURE_FINGER_FOLDED_RATIO=1.28
export EDGE_GESTURE_OPEN_HAND_MIN_FINGERS=2
export EDGE_GESTURE_PINCH_MIN_OPEN_FINGERS=1
export EDGE_OPENID=local_user
export EDGE_CURRENT_ETF_CODE=510300
python -m edge_terminal.app
```

Windows `cmd` 示例：

```cmd
set EDGE_BACKEND_BASE_URL=http://127.0.0.1:5000/api
set EDGE_GESTURE_ENABLED=1
set EDGE_GESTURE_MODEL_PATH=c:\path\to\gesture_recognizer.task
set EDGE_GESTURE_HISTORY_FRAMES=5
set EDGE_GESTURE_CONFIRM_FRAMES=2
set EDGE_GESTURE_FIST_CONFIRM_FRAMES=2
set EDGE_GESTURE_FIST_SCORE_THRESHOLD=0.65
set EDGE_GESTURE_FIST_MAX_PINCH_RATIO=0.90
set EDGE_GESTURE_FIST_MAX_SWIPE_CONFLICT=0.35
set EDGE_GESTURE_FIST_MIN_PALM_WIDTH=0.06
set EDGE_GESTURE_FIST_MAX_OPEN_FINGERS=1
set EDGE_GESTURE_FIST_MIN_FOLDED_FINGERS=3
set EDGE_GESTURE_SWIPE_THRESHOLD=0.25
set EDGE_GESTURE_SWIPE_DIRECTION_RATIO=0.55
set EDGE_GESTURE_PINCH_MAX_SWIPE_CONFLICT=0.22
set EDGE_GESTURE_PINCH_THRESHOLD=0.22
set EDGE_GESTURE_MIN_PALM_WIDTH=0.07
set EDGE_GESTURE_PINCH_CLOSE_RATIO=0.95
set EDGE_GESTURE_PINCH_OPEN_RATIO=2.20
set EDGE_GESTURE_FINGER_EXTENDED_RATIO=1.35
set EDGE_GESTURE_FINGER_FOLDED_RATIO=1.28
set EDGE_GESTURE_OPEN_HAND_MIN_FINGERS=2
set EDGE_GESTURE_PINCH_MIN_OPEN_FINGERS=1
set EDGE_OPENID=local_user
set EDGE_CURRENT_ETF_CODE=510300
python -m edge_terminal.app
```

## 手势依赖

树莓派侧需要额外安装：

- `opencv-python`
- `mediapipe`
- `picamera2`
- `libcamera`

说明：

- `gesture_recognizer.task` 模型文件当前不在仓库内，需要自行准备并通过 `EDGE_GESTURE_MODEL_PATH` 指定
- 模型文件不存在、摄像头不可用或依赖缺失时，主程序仍可继续运行语音链路，手势服务会自动降级

## 手势动作映射

当前动作定义：

- 向左挥动：`prev_period`，切换到上一个 K 线周期
- 向右挥动：`next_period`，切换到下一个 K 线周期
- 捏合变小：`zoom_out`，缩小 K 线视图
- 捏合变大：`zoom_in`，放大 K 线视图
- 握拳：`toggle_favorite`，切换收藏状态

当前版本包含连续命中帧数与冷却时间控制，避免单帧误触导致重复触发。

### 参数说明

- `EDGE_GESTURE_STABLE_FRAMES`
  - 兼容旧参数，默认仍可继续使用
- `EDGE_GESTURE_HISTORY_FRAMES`
  - 用于平滑历史窗口长度，建议大于等于 `5`
- `EDGE_GESTURE_CONFIRM_FRAMES`
  - 用于普通动作确认帧数，极简稳定版建议设置为 `2`
- `EDGE_GESTURE_FIST_CONFIRM_FRAMES`
  - 用于握拳确认帧数，建议高于普通动作，避免误切收藏
- `EDGE_GESTURE_FIST_SCORE_THRESHOLD`
  - 握拳分类最低置信度，默认建议 `0.8`
- `EDGE_GESTURE_FIST_MAX_PINCH_RATIO`
  - 握拳允许的最大捏合比例；若 `ratio` 很大，说明更像张手或捏合过程，不应触发收藏
- `EDGE_GESTURE_FIST_MAX_SWIPE_CONFLICT`
  - 握拳允许的最大横向移动冲突；若 `swipe` 过大，说明更像翻页动作，不应触发收藏
- `EDGE_GESTURE_FIST_MIN_PALM_WIDTH`
  - 握拳允许的最小手掌宽度；用于过滤手部太远或检测框过小的误判
- `EDGE_GESTURE_FIST_MAX_OPEN_FINGERS`
  - 握拳允许的最大张开手指数；越小越严格
- `EDGE_GESTURE_FIST_MIN_FOLDED_FINGERS`
  - 握拳至少需要多少个弯曲手指，避免普通姿态被当成收藏
- `EDGE_GESTURE_PINCH_MAX_SWIPE_CONFLICT`
  - 捏合允许的最大横向移动；超过时优先视为挥手而不是缩放
- `EDGE_GESTURE_FINGER_EXTENDED_RATIO`
  - 单指判定为伸展的几何比例阈值
- `EDGE_GESTURE_FINGER_FOLDED_RATIO`
  - 单指判定为弯曲的几何比例阈值
- `EDGE_GESTURE_OPEN_HAND_MIN_FINGERS`
  - 至少多少个手指伸展才把当前姿态视为“张手”，用于挥手识别，极简稳定版建议为 `3`
- `EDGE_GESTURE_PINCH_MIN_OPEN_FINGERS`
  - 捏合时至少多少个手指处于张开状态，避免闭拳/折指状态误触发缩放

### 推荐联调参数

如当前现象为“能触发但识别不准”，建议优先使用下面这组比“极低阈值跑通”更稳的参数：

```bash
export EDGE_GESTURE_HISTORY_FRAMES=5
export EDGE_GESTURE_CONFIRM_FRAMES=2
export EDGE_GESTURE_FIST_CONFIRM_FRAMES=2
export EDGE_GESTURE_FIST_SCORE_THRESHOLD=0.65
export EDGE_GESTURE_FIST_MAX_PINCH_RATIO=0.90
export EDGE_GESTURE_FIST_MAX_SWIPE_CONFLICT=0.35
export EDGE_GESTURE_FIST_MIN_PALM_WIDTH=0.06
export EDGE_GESTURE_FIST_MAX_OPEN_FINGERS=1
export EDGE_GESTURE_FIST_MIN_FOLDED_FINGERS=3
export EDGE_GESTURE_SWIPE_THRESHOLD=0.25
export EDGE_GESTURE_SWIPE_DIRECTION_RATIO=0.55
export EDGE_GESTURE_PINCH_MAX_SWIPE_CONFLICT=0.22
export EDGE_GESTURE_PINCH_THRESHOLD=0.22
export EDGE_GESTURE_MIN_PALM_WIDTH=0.07
export EDGE_GESTURE_PINCH_CLOSE_RATIO=0.95
export EDGE_GESTURE_PINCH_OPEN_RATIO=2.20
export EDGE_GESTURE_FINGER_EXTENDED_RATIO=1.35
export EDGE_GESTURE_FINGER_FOLDED_RATIO=1.28
export EDGE_GESTURE_OPEN_HAND_MIN_FINGERS=2
export EDGE_GESTURE_PINCH_MIN_OPEN_FINGERS=1
```

### 标定方法

打开：

```bash
export EDGE_GESTURE_DEBUG=1
```

观察日志中的：

- `swipe`
- `pinch`
- `ratio`
- `palm_width`
- `open`
- `fold`

调参建议：

- 左右挥动容易误触时，提高 `EDGE_GESTURE_SWIPE_THRESHOLD` 或 `EDGE_GESTURE_SWIPE_DIRECTION_RATIO`
- 左右挥动不易触发时，降低 `EDGE_GESTURE_SWIPE_THRESHOLD`，但不要过度降低 `DIRECTION_RATIO`
- 缩放误触较多时，提高 `EDGE_GESTURE_PINCH_THRESHOLD`，并收紧 `PINCH_CLOSE_RATIO` / `PINCH_OPEN_RATIO`
- 缩放经常不触发时，检查 `palm_width` 是否长期低于 `EDGE_GESTURE_MIN_PALM_WIDTH`
- 收藏切换过于敏感时，提高 `EDGE_GESTURE_FIST_SCORE_THRESHOLD` 或 `EDGE_GESTURE_FIST_CONFIRM_FRAMES`
- 如果 `gesture=None` / `Open_Palm` 仍误切收藏，优先降低 `EDGE_GESTURE_FIST_MAX_PINCH_RATIO`
- 如果左右挥手期间误切收藏，优先降低 `EDGE_GESTURE_FIST_MAX_SWIPE_CONFLICT`
- 如果真实握拳始终不触发，再适当放宽 `EDGE_GESTURE_FIST_MIN_PALM_WIDTH`
- 如果张手挥动不触发，优先观察 `open` 是否达到 `EDGE_GESTURE_OPEN_HAND_MIN_FINGERS`
- 如果捏合不触发，优先观察 `index` 是否真的保持伸展、`swipe` 是否过大

### 收藏误触发排查

如果日志中出现：

- `gesture=None` 或 `gesture=Open_Palm`
- 但仍触发 `已切换收藏状态`

优先检查以下字段：

- `EDGE_GESTURE_FIST_SCORE_THRESHOLD`
- `EDGE_GESTURE_FIST_MAX_PINCH_RATIO`
- `EDGE_GESTURE_FIST_MAX_SWIPE_CONFLICT`
- `EDGE_GESTURE_FIST_MIN_PALM_WIDTH`

推荐判断原则：

- 真正闭拳时 `ratio` 应明显偏小
- 如果 `ratio` 很大，通常更像张手或捏合，不应触发收藏
- 如果 `current_swipe` 很大，通常更像左右挥手，不应触发收藏

## 手势联调步骤

1. 启动 Flask 后端
2. 打开小程序 ETF 详情页，确保当前 `openid` 与树莓派侧 `EDGE_OPENID` 一致
3. 在树莓派设置：

```bash
export EDGE_GESTURE_ENABLED=1
export EDGE_GESTURE_MODEL_PATH=/home/pi/models/gesture_recognizer.task
export EDGE_CURRENT_ETF_CODE=510300
python -m edge_terminal.app
```

4. 观察日志，预期出现：
   - `手势服务启动中`
   - `手势服务启动成功`
   - `手势触发成功`
5. 小程序端验证：
   - 左右翻页切换周期
   - 捏合调整缩放倍率
   - 握拳切换收藏
   - 操作日志同步显示

## 远程接管联调

当前远程接管入口为后端 API，可直接写入命令：

```bash
curl -X POST "http://127.0.0.1:5000/api/remote-control/command" \
  -H "Content-Type: application/json" \
  -d "{\"openid\":\"local_user\",\"page\":\"etf_detail\",\"etf_code\":\"510300\",\"command\":\"zoom_in\"}"
```

小程序 ETF 详情页保持打开后，会自动轮询并执行，再向后端发送 `ack`。
