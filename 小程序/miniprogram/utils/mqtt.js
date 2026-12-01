/**
 * 小程序实时通道：后端 WebSocket 桥接（wx.connectSocket）
 *
 * 背景：OneNET-AIoT 不提供 MQTT-over-WebSocket 端点，小程序无法直连 OneNET。
 * 因此详情页先调后端 /mqtt/credential 换取桥接地址（ws_url），再直连后端
 * /ws/mqtt。消息为 JSON 文本帧，与旧 OneNET 下行信封保持一致：
 *   { v, ts, type: 'command', command: {...} }
 *
 * 设计要点：
 * - 关闭自动重连，改为自管重连：每次重连前重新取凭证（openid/地址可能变化）；
 * - 所有失败都通过 onStatusChange({ mqtt: false }) 通知页面，由页面回退 3s HTTP 轮询；
 * - publishAck 在连接存活时同步返回 true（与旧 mqtt.js fire-and-forget 语义一致），
 *   发送失败回调里主动降级，让轮询补投未 ack 的 pending 指令。
 */
function buildUrl(credential) {
  if (credential.ws_url) {
    return credential.ws_url
  }
  if (credential.url) {
    return credential.url
  }
  const protocol = credential.protocol || 'wss'
  const host = credential.host
  const port = Number(credential.port) || 443
  let path = credential.path || '/ws/mqtt'
  if (path.charAt(0) !== '/') {
    path = '/' + path
  }
  const portPart = (port === 80 || port === 443) ? '' : ':' + port
  return protocol + '://' + host + portPart + path
}

function payloadToString(payload) {
  if (typeof payload === 'string') {
    return payload
  }
  if (typeof TextDecoder !== 'undefined' && payload instanceof ArrayBuffer) {
    try {
      return new TextDecoder('utf-8').decode(new Uint8Array(payload))
    } catch (err) {
      // ignore and fall through
    }
  }
  return ''
}

function connect(options) {
  const opts = options || {}
  const openid = opts.openid || 'local_user'
  const reconnectDelay = opts.reconnectDelay || 5000
  const connectTimeout = opts.connectTimeout || 10000

  let socket = null
  let connected = false
  let stopped = false
  let opening = false
  let reconnectTimer = null
  let connectTimer = null

  function notify(status) {
    if (typeof opts.onStatusChange === 'function') {
      try {
        opts.onStatusChange(status)
      } catch (err) {
        console.warn('WebSocket 状态回调异常:', err)
      }
    }
  }

  function clearConnectTimer() {
    if (connectTimer) {
      clearTimeout(connectTimer)
      connectTimer = null
    }
  }

  function scheduleReconnect(reason) {
    if (stopped || reconnectTimer) {
      return
    }
    opening = false
    clearConnectTimer()
    notify({ mqtt: false, reason: reason || 'disconnected' })
    // 释放旧 socket，否则 open() 会被残留引用阻塞；延迟 close 避免在回调中重入
    const staleSocket = socket
    socket = null
    connected = false
    if (staleSocket) {
      setTimeout(() => {
        try {
          staleSocket.close({})
        } catch (err) {
          // ignore
        }
      }, 0)
    }
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null
      open()
    }, reconnectDelay)
  }

  function handleCommandPayload(text) {
    let message = null
    try {
      message = JSON.parse(text)
    } catch (err) {
      return
    }
    if (!message || message.type !== 'command' || !message.command) {
      return
    }
    if (typeof opts.onCommand === 'function') {
      try {
        opts.onCommand(message.command)
      } catch (err) {
        console.warn('WebSocket 指令处理异常:', err)
      }
    }
  }

  function openSocket(url) {
    let task = null
    try {
      task = wx.connectSocket({ url })
      socket = task
    } catch (err) {
      opening = false
      console.warn('WebSocket 连接创建失败:', err)
      scheduleReconnect('connect_failed')
      return
    }

    connectTimer = setTimeout(() => {
      connectTimer = null
      if (socket === task && !connected) {
        console.warn('WebSocket 连接超时:', url)
        scheduleReconnect('connect_timeout')
      }
    }, connectTimeout)

    task.onOpen(() => {
      if (socket !== task) {
        return
      }
      opening = false
      connected = true
      clearConnectTimer()
      try {
        task.send({
          data: JSON.stringify({
            v: 1,
            type: 'hello',
            openid,
            page: 'etf_detail',
            ts: new Date().toISOString()
          })
        })
      } catch (err) {
        console.warn('WebSocket hello 发送失败:', err)
      }
      notify({ mqtt: true })
    })

    task.onMessage((res) => {
      if (socket !== task) {
        return
      }
      handleCommandPayload(payloadToString(res && res.data))
    })

    task.onClose(() => {
      if (socket !== task) {
        return
      }
      connected = false
      if (!stopped) {
        scheduleReconnect('closed')
      }
    })

    task.onError((err) => {
      if (socket !== task) {
        return
      }
      connected = false
      console.warn('WebSocket 连接异常:', err && err.errMsg ? err.errMsg : err)
      if (!stopped) {
        scheduleReconnect('error')
      }
    })
  }

  function fetchAndStart() {
    const app = getApp()
    if (!app || typeof app.request !== 'function') {
      opening = false
      notify({ mqtt: false, reason: 'app_unavailable' })
      return
    }
    app.request({
      url: '/mqtt/credential',
      method: 'POST',
      data: { openid }
    }).then((data) => {
      if (stopped) {
        opening = false
        return
      }
      if (!data || data.enabled !== true || !data.ws_url) {
        opening = false
        notify({ mqtt: false, reason: (data && data.reason) || 'disabled' })
        return
      }
      openSocket(data.ws_url)
    }).catch((err) => {
      opening = false
      console.warn('WebSocket 桥接地址获取失败:', err)
      scheduleReconnect('credential_failed')
    })
  }

  function open() {
    if (stopped || opening || socket) {
      return
    }
    opening = true
    fetchAndStart()
  }

  open()

  return {
    isConnected: function () {
      return connected && !!socket
    },
    publishAck: function (commandId, result, detail) {
      if (!connected || !socket) {
        return false
      }
      try {
        socket.send({
          data: JSON.stringify({
            v: 1,
            ts: new Date().toISOString(),
            type: 'ack',
            command_id: commandId,
            status: 'acknowledged',
            result: result || '执行成功',
            detail: detail || ''
          }),
          fail: () => {
            // 连接已死：降级到轮询，pending 指令会被重新投递
            connected = false
            notify({ mqtt: false, reason: 'ack_send_failed' })
          }
        })
        return true
      } catch (err) {
        console.warn('WebSocket ack 发送失败:', err)
        return false
      }
    },
    close: function () {
      stopped = true
      connected = false
      clearConnectTimer()
      if (reconnectTimer) {
        clearTimeout(reconnectTimer)
        reconnectTimer = null
      }
      if (socket) {
        try {
          socket.close({})
        } catch (err) {
          // ignore
        }
        socket = null
      }
    }
  }
}

module.exports = {
  connect: connect,
  buildUrl: buildUrl
}
