const app = getApp()
const simulationStorage = require('../../simulation/simulationStorage.js')

Page({
  data: {
    activeTab: 'all',
    tradeHistory: [],
    filteredList: []
  },

  onLoad: function () {
    this.loadHistory()
  },

  onShow: function () {
    // 首次显示由 onLoad 加载，避免双重请求/重载
    if (this._hasShown) {
      this.loadHistory()
    } else {
      this._hasShown = true
    }
  },

  loadHistory: function () {
    // 读取真实模拟交易记录（与 simulation/history 口径一致）
    const tradeHistory = simulationStorage.getTradeHistory()

    // WXML 不支持方法调用，展示字段全部预计算
    const processedList = tradeHistory.map(item => {
      const price = Number(item.price) || 0
      const amount = Number(item.amount) || 0
      const profit = Number(item.profit) || 0
      return {
        ...item,
        quantity: Number(item.quantity) || 0,
        priceStr: price.toFixed(2),
        amountStr: amount.toFixed(2),
        profitStr: (profit >= 0 ? '+' : '-') + '¥' + Math.abs(profit).toFixed(2),
        profitClass: profit >= 0 ? 'up' : 'down'
      }
    })

    this.setData({
      tradeHistory: processedList,
      filteredList: this._filterByTab(processedList, this.data.activeTab)
    })
  },

  _filterByTab: function (list, tab) {
    if (tab === 'buy') {
      return list.filter(item => item.direction === 'buy')
    }
    if (tab === 'sell') {
      return list.filter(item => item.direction === 'sell')
    }
    return list
  },

  setTab: function (e) {
    const tab = e.currentTarget.dataset.tab
    this.setData({
      activeTab: tab,
      filteredList: this._filterByTab(this.data.tradeHistory, tab)
    })
  },

  goToTrade: function () {
    wx.switchTab({
      url: '/pages/simulation/index'
    })
  }
})
