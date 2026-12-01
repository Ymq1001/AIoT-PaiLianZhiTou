const app = getApp()

// 本地存储键名
const CHAT_HISTORY_KEY = 'etf_chat_history'

function getRequestErrorHint(error, baseUrl) {
  const errorMsg = typeof error === 'string' ? error : (error.errMsg || error.message || '')

  if (errorMsg.includes('url not in domain list')) {
    return '（域名未配置，当前使用本地模拟数据回答）'
  }

  if (errorMsg.includes('timeout')) {
    return '（网络超时，当前使用本地模拟数据回答）'
  }

  if (
    errorMsg.includes('ERR_CONNECTION_REFUSED') ||
    errorMsg.includes('request:fail')
  ) {
    return `（后端未启动或地址不可达：${baseUrl}，当前使用本地模拟数据回答）`
  }

  return '（后端请求失败，当前使用本地模拟数据回答）'
}

Page({
  data: {
    messages: [
      { id: 1, content: '您好！我是ETF智能投顾助手，请问有什么可以帮助您的？', note: '', type: 'ai' }
    ],
    inputText: '',
    suggestions: [
      '什么是ETF？',
      '宽基ETF和行业ETF有什么区别？',
      '如何选择适合自己的ETF？',
      'ETF定投策略'
    ],
    isLoading: false
  },

  goBack: function () {
    wx.navigateBack()
  },

  onLoad: function () {
    // 加载历史对话
    this.loadChatHistory()
  },

  // 加载历史对话
  loadChatHistory: function () {
    try {
      const history = wx.getStorageSync(CHAT_HISTORY_KEY)
      if (history && history.length > 0) {
        // 显示最新的对话（最多保留20条消息）
        const latestMessages = history.slice(-20)
        this.setData({ messages: latestMessages }, () => {
          // 数据更新后滚动到最新消息
          this.scrollToBottom()
        })
      }
    } catch (e) {
      console.error('加载历史对话失败:', e)
    }
  },

  // 滚动到最新消息（页面级滚动，直接滚到最大位置，避免用列表高度算错偏移）
  scrollToBottom: function () {
    wx.pageScrollTo({
      scrollTop: 999999,
      duration: 300
    })
  },

  // 清空历史对话
  clearChatHistory: function () {
    wx.showModal({
      title: '确认清空',
      content: '确定要清空所有历史对话吗？',
      confirmColor: '#ef4444',
      success: (res) => {
        if (res.confirm) {
          // 清除本地存储
          wx.removeStorageSync(CHAT_HISTORY_KEY)
          // 重置为初始消息
          this.setData({
            messages: [
              { id: Date.now(), content: '您好！我是ETF智能投顾助手，请问有什么可以帮助您的？', note: '', type: 'ai' }
            ]
          })
          // 滚动到顶部
          wx.pageScrollTo({
            scrollTop: 0,
            duration: 300
          })
          wx.showToast({
            title: '已清空',
            icon: 'success'
          })
        }
      }
    })
  },

  // 保存对话到本地存储（最多保留最近40条，防止存储无界增长）
  saveChatHistory: function () {
    try {
      wx.setStorageSync(CHAT_HISTORY_KEY, this.data.messages.slice(-40))
    } catch (e) {
      console.error('保存对话失败:', e)
      wx.showToast({ title: '对话保存失败', icon: 'none' })
    }
  },

  onInput: function (e) {
    this.setData({ inputText: e.detail.value })
  },

  sendMessage: function () {
    // 并发防护：上一轮回答未完成时忽略发送
    if (this.data.isLoading) {
      wx.showToast({ title: '正在回答中，请稍候', icon: 'none' })
      return
    }

    const question = this.data.inputText.trim()
    if (!question) {
      return
    }

    // 添加用户消息
    const newUserMessage = {
      id: Date.now(),
      content: question,
      type: 'user'
    }

    this.setData({
      messages: [...this.data.messages, newUserMessage],
      inputText: '',
      isLoading: true
    }, () => {
      // 滚动到最新消息
      this.scrollToBottom()
    })

    // 保存对话
    this.saveChatHistory()

    // 调用后端问答服务
    this.callQAService(question)
  },

  callQAService: function (question) {
    console.log('开始调用后端问答服务...')
    console.log('问题:', question)
    console.log('后端地址:', app.globalData.baseUrl)

    app.request({
      url: '/qa/ask',
      method: 'POST',
      data: {
        question: question,
        openid: app.globalData.openid || 'local_user',
        mode: 'cloud'
      }
    }).then((res) => {
      const responseMode = res.mode || 'unknown'
      let note = res.note || ''

      console.log('后端问答模式:', responseMode)
      if (res.debug_reason) {
        console.warn('DeepSeek 调用失败原因:', res.debug_reason)
      }

      if (responseMode === 'fallback') {
        note = `${note} 当前为本地兜底回答。`.trim()
      }

      let answer = this.cleanAnswer(res.answer || '')
      if (!answer) {
        answer = '抱歉，我暂时无法回答这个问题，请稍后再试。'
      }
      this.addBotMessage(answer, note)
    }).catch((err) => {
      console.error('后端问答失败:', err)
      const errorHint = getRequestErrorHint(err, app.globalData.baseUrl)

      const localAnswer = this.getLocalAnswer(question) + '\n\n' + errorHint
      this.addBotMessage(localAnswer)
    }).finally(() => {
      this.setData({ isLoading: false })
    })
  },

  // 重新生成回答（仅允许对最后一条AI回答操作，避免静默删除其后的对话）
  regenerateAnswer: function (e) {
    if (this.data.isLoading) {
      return
    }
    const messageId = e.currentTarget.dataset.id
    const messages = this.data.messages

    // 找到当前AI消息
    let targetIndex = -1
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].id === messageId) {
        targetIndex = i
        break
      }
    }

    // 只允许最后一条AI消息重新生成
    if (targetIndex === -1 || targetIndex !== messages.length - 1) {
      wx.showToast({
        title: '仅支持重新生成最后一条回答',
        icon: 'none'
      })
      return
    }

    let question = ''
    if (targetIndex > 0 && messages[targetIndex - 1].type === 'user') {
      question = messages[targetIndex - 1].content
    }
    if (!question) {
      wx.showToast({
        title: '无法重新生成',
        icon: 'none'
      })
      return
    }

    // 显示加载状态
    this.setData({
      isLoading: true
    })

    // 删除当前AI消息（它是最后一条，之后的对话为空，不会误删）
    const newMessages = messages.slice(0, targetIndex)
    this.setData({ messages: newMessages })
    this.saveChatHistory()

    // 重新调用问答服务
    this.callQAService(question)
  },

  // 清理回答中的特殊字符
  cleanAnswer: function (text) {
    if (!text) return ''

    // 数字区间保护："3-5年" 先转为 "3至5年"，避免下方全局去除连字符后变成 "35年"
    let cleaned = text
      .replace(/(\d)\s*[-–—]\s*(\d)/g, '$1至$2')
      // 移除markdown标题
      .replace(/^#{1,6}\s+/gm, '')
      // 移除粗体和斜体
      .replace(/\*\*(.*?)\*\*/g, '$1')
      .replace(/\*(.*?)\*/g, '$1')
      .replace(/__(.*?)__/g, '$1')
      .replace(/_(.*?)_/g, '$1')
      // 移除代码块
      .replace(/```[\s\S]*?```/g, '')
      .replace(/`([^`]+)`/g, '$1')
      // 移除链接
      .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
      // 移除特殊符号
      .replace(/[*~`>#+\-\[\]()]/g, '')
      // 移除多余的空格和换行
      .replace(/\s+/g, ' ')
      .replace(/^\s+|\s+$/g, '')

    // 按句子边界截断（优先在句号/问号/感叹号处截断，避免半句话）
    if (cleaned.length > 500) {
      const truncated = cleaned.substring(0, 500)
      const lastBoundary = Math.max(
        truncated.lastIndexOf('。'),
        truncated.lastIndexOf('！'),
        truncated.lastIndexOf('？'),
        truncated.lastIndexOf('!'),
        truncated.lastIndexOf('?')
      )
      cleaned = lastBoundary > 100 ? truncated.substring(0, lastBoundary + 1) : truncated
    }

    return cleaned
  },

  addBotMessage: function (content, note = '') {
    const newBotMessage = {
      id: Date.now() + 1,
      content: content,
      note: note,
      type: 'ai'
    }
    
    this.setData({
      messages: [...this.data.messages, newBotMessage]
    }, () => {
      // 滚动到最新消息
      this.scrollToBottom()
    })

    // 保存对话
    this.saveChatHistory()
  },

  getLocalAnswer: function (question) {
    let answer = '感谢您的提问！'
    
    if (question.includes('ETF')) {
      answer = 'ETF（Exchange Traded Fund）是交易型开放式指数基金的简称。它是一种在证券交易所上市交易的开放式基金，具有分散投资、费率低、透明度高等优点。ETF结合了股票和基金的特点，可以在交易时间内像股票一样买卖。'
    } else if (question.includes('宽基') || question.includes('行业')) {
      answer = '宽基ETF和行业ETF的主要区别在于投资范围：\n\n宽基ETF：跟踪宽基指数，如沪深300、上证50等，覆盖多个行业，风险相对分散。\n\n行业ETF：跟踪特定行业指数，如医药、银行、5G等，集中在单一行业，波动较大。\n\n建议初学者优先考虑宽基ETF，风险相对较低。'
    } else if (question.includes('选择')) {
      answer = '选择适合自己的ETF需要考虑以下几点：\n\n1. 风险偏好：高风险偏好可选行业ETF，低风险偏好可选宽基ETF\n2. 投资目标：长期投资可选指数型，短期交易可选活跃型\n3. 费用：比较管理费和托管费\n4. 规模：规模较大的ETF流动性更好\n5. 跟踪误差：选择跟踪误差小的ETF\n\n最重要的是了解自己的风险承受能力。'
    } else if (question.includes('定投')) {
      answer = 'ETF定投是一种定期定额的投资策略：\n\n优点：\n- 无需判断入场时机\n- 平均成本，降低风险\n- 适合长期投资\n\n建议设置每月固定日期自动扣款，坚持长期投资效果更好。定投需要长期坚持才能看到效果，建议至少3-5年。'
    } else if (question.includes('风险')) {
      answer = '投资ETF的主要风险包括：\n\n1. 市场风险：ETF价格随市场波动\n2. 跟踪误差：ETF净值与指数走势可能有偏差\n3. 流动性风险：部分ETF交易不活跃\n4. 汇率风险：投资海外ETF面临汇率波动\n\n建议分散投资，不要把所有资金放在单一ETF上。投资有风险，入市需谨慎。'
    } else {
      answer = '这是一个很好的问题。关于ETF投资，我建议您可以：\n\n1. 先了解基础知识\n2. 评估自己的风险承受能力\n3. 从宽基ETF开始尝试\n4. 坚持长期投资\n\n如果您想了解更多，可以浏览投资教育板块的内容。'
    }
    
    return answer
  },

  sendSuggestion: function (e) {
    const question = e.currentTarget.dataset.question
    this.setData({ inputText: question })
    this.sendMessage()
  }
})
