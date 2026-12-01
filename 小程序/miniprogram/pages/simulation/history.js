const app = getApp()
const simulationStorage = require('./simulationStorage.js')
const { formatMoney } = require('../../utils/numberFormat.js')

Page({
  data: {
    tradeHistory: [],
    filteredHistory: [],
    filterType: 'all', // all, buy, sell
    summary: {
      totalBuy: 0,
      totalSell: 0,
      totalProfit: 0
    }
  },

  onLoad: function () {
    this.loadHistory()
  },

  onShow: function () {
    // 首次显示由 onLoad 加载，避免双重加载
    if (this._loaded) {
      this.loadHistory()
    }
  },

  loadHistory: function () {
    wx.showLoading({
      title: '加载中...',
      mask: true
    })

    setTimeout(() => {
      try {
        // 按需播种：覆盖清缓存后 App.onLaunch 未重新触发的场景
        simulationStorage.ensureInitialized()

        const history = simulationStorage.getTradeHistory()

        // 处理交易历史，添加显示所需的字段（仅渲染最近 200 条，存储上限 500 条）
        const processedHistory = history.slice(0, 200).map(item => {
          const isBuy = item.direction === 'buy'
          const amount = Number(item.amount) || 0
          const price = Number(item.price) || 0
          const profit = Number(item.profit) || 0
          return {
            ...item,
            iconClass: isBuy ? 'buy' : 'sell',
            iconText: isBuy ? '买' : '卖',
            actionText: isBuy ? '买入' : '卖出',
            amount: item.quantity,
            amountStr: '¥' + amount.toFixed(2),
            priceStr: '¥' + price.toFixed(2),
            profitStr: profit >= 0 ? '+¥' + profit.toFixed(2) : '-¥' + Math.abs(profit).toFixed(2),
            profitClass: profit >= 0 ? 'profit' : 'loss',
            statusClass: isBuy ? 'buy-status' : 'sell-status'
          }
        })

        // 计算统计
        const summary = this.calculateSummary(history)

        // 重新加载时保持当前筛选条件，避免高亮的 Tab 与列表不一致
        this.setData({
          tradeHistory: processedHistory,
          filteredHistory: this._filterHistory(processedHistory, this.data.filterType),
          summary: summary
        })
      } catch (err) {
        console.error('加载交易历史失败', err)
        wx.showToast({ title: '加载失败', icon: 'none' })
      } finally {
        wx.hideLoading()
        this._loaded = true
      }
    }, 300)
  },

  calculateSummary: function (history) {
    let totalBuy = 0
    let totalSell = 0
    let totalProfit = 0
    
    history.forEach(item => {
      // 旧存储里金额可能是字符串，先转数字，避免总额变成字符串拼接
      const amount = Number(item.amount) || 0
      if (item.direction === 'buy') {
        totalBuy += amount
      } else {
        totalSell += amount
        totalProfit += Number(item.profit) || 0
      }
    })

    return {
      totalBuy: totalBuy,
      // WXML 中已带 ¥ 前缀，这里只返回数字字符串，避免出现 ¥¥
      totalBuyStr: formatMoney(totalBuy),
      totalSell: totalSell,
      totalSellStr: formatMoney(totalSell),
      totalProfit: totalProfit,
      totalProfitStr: totalProfit >= 0 ? '+¥' + formatMoney(totalProfit) : '-¥' + formatMoney(Math.abs(totalProfit)),
      profitClass: totalProfit >= 0 ? 'profit' : 'loss'
    }
  },

  _filterHistory: function (list, type) {
    if (type === 'buy' || type === 'sell') {
      return list.filter(item => item.direction === type)
    }
    return list
  },

  setFilter: function (e) {
    const type = e.currentTarget.dataset.type
    this.setData({
      filterType: type,
      filteredHistory: this._filterHistory(this.data.tradeHistory, type)
    })
  },

  goToDetail: function (e) {
    const code = e.currentTarget.dataset.code
    const name = e.currentTarget.dataset.name
    wx.navigateTo({
      url: `/pages/etf/detail?code=${code}&name=${encodeURIComponent(name)}`
    })
  }
})
