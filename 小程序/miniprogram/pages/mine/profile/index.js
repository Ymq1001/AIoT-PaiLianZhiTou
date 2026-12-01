const app = getApp()
const storage = require('../../../utils/storage.js')
const simulationStorage = require('../../simulation/simulationStorage.js')
const networkConfig = require('../../../utils/networkConfig.js')
const { formatMoney } = require('../../../utils/numberFormat.js')

Page({
  data: {
    userInfo: {},
    stats: {},
    riskDescription: '',
    riskPosition: 50,
    totalAssets: 0,
    totalAssetsStr: '0',
    profitRate: '0.00',
    tradeCount: 0,
    holdCount: 0,
    baseUrlInput: '',
    showDevOptions: false
  },

  onLoad: function () {
    this.loadProfile()
    this.setData({ baseUrlInput: app.globalData.baseUrl })
  },

  onShow: function () {
    // 每次显示页面时重新加载数据，确保数据最新
    this.loadProfile()
  },

  loadProfile: function () {
    // 从本地存储获取用户信息
    const userInfo = storage.getUserInfo()
    
    // 从模拟交易模块获取账户数据
    const account = simulationStorage.getAccount()
    const positions = simulationStorage.getPositions()
    const history = simulationStorage.getTradeHistory()

    // 计算统计数据（对旧版本/异常存储值做数值兜底，避免 toFixed 崩溃）
    const totalAssets = Number(account.totalAssets) || 0
    const profitRate = (Number(account.profitRate) || 0).toFixed(2)
    const tradeCount = history.length
    const holdCount = positions.length

    // 风险偏好配置
    const riskConfig = {
      '保守型': { description: '倾向于低风险投资，注重资金安全，追求稳定收益', position: 25 },
      '稳健型': { description: '愿意承担适度风险，追求稳健增长，平衡收益与风险', position: 50 },
      '积极型': { description: '能够承担较高风险，追求较高收益，关注成长机会', position: 75 },
      '激进型': { description: '追求高收益，能够承受较大波动，适合风险偏好较高的投资者', position: 95 }
    }

    const config = riskConfig[userInfo.riskLevel] || riskConfig['稳健型']

    this.setData({
      userInfo: userInfo,
      totalAssets: totalAssets,
      totalAssetsStr: formatMoney(totalAssets),
      profitRate: profitRate,
      tradeCount: tradeCount,
      holdCount: holdCount,
      riskDescription: config.description,
      riskPosition: config.position
    })
  },

  goToSimulation: function () {
    wx.switchTab({
      url: '/pages/simulation/index'
    })
  },

  editProfile: function () {
    wx.navigateTo({
      url: '/pages/mine/profile/edit/index'
    })
  },

  changePassword: function () {
    wx.navigateTo({
      url: '/pages/mine/profile/change-pwd/index'
    })
  },

  // 开发者选项：配置后端服务地址
  toggleDevOptions: function () {
    this.setData({ showDevOptions: !this.data.showDevOptions })
  },

  onBaseUrlInput: function (e) {
    this.setData({ baseUrlInput: e.detail.value })
  },

  saveBaseUrl: function () {
    const input = (this.data.baseUrlInput || '').trim()
    if (!input) {
      wx.showToast({ title: '请输入后端地址', icon: 'none' })
      return
    }
    if (networkConfig.setConfiguredBaseUrl(input)) {
      app.globalData.baseUrl = networkConfig.normalizeBaseUrl(input)
      this.setData({ baseUrlInput: app.globalData.baseUrl })
      wx.showToast({ title: '已保存，重启生效', icon: 'success' })
    } else {
      wx.showToast({ title: '保存失败', icon: 'none' })
    }
  }
})