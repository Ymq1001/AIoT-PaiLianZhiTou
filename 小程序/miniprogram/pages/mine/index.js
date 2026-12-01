const app = getApp()
const storage = require('../../utils/storage.js')
const simulationStorage = require('../simulation/simulationStorage.js')

Page({
  data: {
    favoriteCount: 0,
    tradeCount: 0,
    learnCount: 0,
    userInfo: {
      nickname: 'ETF投资者',
      riskLevel: '稳健型',
      avatar: '投'
    },
    favorites: [],
    tradeHistory: [],
    isHistoryExpanded: false
  },

  onLoad: function () {
    this.loadStats()
  },

  onShow: function () {
    // 首次显示由 onLoad 加载，避免双重请求
    if (this._hasShown) {
      this.loadStats()
    } else {
      this._hasShown = true
    }
  },

  loadStats: function () {
    // 从本地存储获取数据
    const userInfo = storage.getUserInfo()
    const localFavorites = storage.getFavorites()
    const learningProgress = storage.getLearningProgress()
    const openid = app.globalData.openid || 'local_user'

    // 从模拟交易模块获取交易记录（先按需播种，保证交易次数口径一致）
    simulationStorage.ensureInitialized()
    const tradeHistory = simulationStorage.getTradeHistory()

    // 处理交易历史数据
    const processedHistory = tradeHistory.slice(0, 5).map(item => ({
      ...item,
      iconClass: item.direction === 'buy' ? 'buy' : 'sell',
      iconText: item.direction === 'buy' ? '买' : '卖',
      actionText: item.direction === 'buy' ? '买入' : '卖出',
      amount: item.quantity
    }))

    this.setData({
      userInfo: userInfo,
      tradeCount: tradeHistory.length,
      learnCount: learningProgress.filter(item => item.progress === 100).length,
      favoriteCount: localFavorites.length,
      favorites: localFavorites.slice(0, 3), // 先用本地兜底
      tradeHistory: processedHistory
    })

    app.request({
      url: '/user/favorite',
      method: 'GET',
      data: { openid }
    }).then((favorites) => {
      const serverList = favorites || []
      const serverCodes = {}
      serverList.forEach(item => { serverCodes[item.etf_code] = true })

      // 本地独有的收藏（服务端未同步或 openid 不一致时）也计入，避免收藏数被服务端空结果覆盖
      const localOnly = localFavorites
        .filter(item => !serverCodes[item.code])
        .map(item => ({
          code: item.code,
          name: item.name,
          price: item.price,
          change: item.change,
          changeRate: item.changeRate,
          type: item.type
        }))

      const mergedList = serverList.slice(0, 3).map((item) => ({
        code: item.etf_code,
        name: item.etf_name,
        price: item.current_price,
        change: item.change,
        changeRate: item.change_rate,
        type: item.index_type
      })).concat(localOnly).slice(0, 3)

      this.setData({
        favoriteCount: serverList.length + localOnly.length,
        favorites: mergedList
      })
    }).catch(() => {})
  },

  goToProfile: function () {
    wx.navigateTo({
      url: '/pages/mine/profile/index'
    })
  },

  goToFavorites: function () {
    wx.navigateTo({
      url: '/pages/mine/favorites/index'
    })
  },

  goToHistory: function () {
    wx.navigateTo({
      url: '/pages/simulation/history'
    })
  },

  goToTradeDetail: function (e) {
    const code = e.currentTarget.dataset.code
    const name = e.currentTarget.dataset.name
    wx.navigateTo({
      url: `/pages/etf/detail?code=${code}&name=${encodeURIComponent(name)}`
    })
  },

  toggleHistory: function () {
    this.setData({
      isHistoryExpanded: !this.data.isHistoryExpanded
    })
  },

  goToLearning: function () {
    wx.navigateTo({
      url: '/pages/mine/learning/index'
    })
  },

  goToEducation: function () {
    wx.switchTab({
      url: '/pages/education/index'
    })
  },

  goToSimulation: function () {
    wx.switchTab({
      url: '/pages/simulation/index'
    })
  },

  showRiskTest: function () {
    wx.navigateTo({
      url: '/pages/mine/risk/index'
    })
  },

  goToQA: function () {
    wx.navigateTo({
      url: '/pages/qa/index'
    })
  },

  goToFeedback: function () {
    wx.navigateTo({
      url: '/pages/mine/feedback/index'
    })
  },

  showAbout: function () {
    wx.showModal({
      title: '关于我们',
      content: 'ETF智能投顾\n\n大学生创新创业训练计划项目\n\n版本：V1.0.0\n\n本平台旨在为投资者提供专业的ETF投资建议、风险评估和投资教育资源。',
      showCancel: false
    })
  },

  showPrivacy: function () {
    wx.navigateTo({
      url: '/pages/mine/privacy/index'
    })
  },

  showAgreement: function () {
    wx.navigateTo({
      url: '/pages/mine/agreement/index'
    })
  }
})
