const app = getApp()
const simulationStorage = require('./simulationStorage.js')
const { formatMoney } = require('../../utils/numberFormat.js')

Page({
  data: {
    balance: 0,
    balance_str: '0',
    profit: 0,
    profit_abs: 0,
    profit_rate: 0,
    profit_rate_str: '+0.00%',
    profit_class: 'profit',
    computedTotalAssets: 0,
    computedTotalAssets_str: '0',
    positionCount: 0,
    positionCount_str: '0',
    winRate: 0,
    winRate_str: '0%',
    tips: [
      '定投可以有效分散择时风险，建议选择波动率较低的宽基ETF进行定投。',
      '市场波动时，定投可以拉低平均成本，这就是所谓的"微笑曲线"效应。',
      'ETF交易费用低，适合长期持有，建议至少持有3-6个月以上。',
      '分散投资是降低风险的有效方法，建议同时持有3-5只不同类型的ETF。',
      '学会止损，亏损超过15%时应该考虑是否需要调整投资策略。'
    ],
    currentTipIndex: 0,
    currentTip: '定投可以有效分散择时风险，建议选择波动率较低的宽基ETF进行定投。',
    tradeHistory: []
  },

  onLoad: function () {
    this.loadData()
  },

  onShow: function () {
    // 首次显示由 onLoad 加载，避免重复读取与重复播种
    if (this._hasShown) {
      this.loadData()
    } else {
      this._hasShown = true
    }
  },

  loadData: function () {
    try {
      // 按需播种：覆盖清缓存后 App.onLaunch 未重新触发的场景，保证页面不空
      simulationStorage.ensureInitialized()

      const account = simulationStorage.getAccount()
      const positions = simulationStorage.getPositions()
      const history = simulationStorage.getTradeHistory()

      // 防御：历史数据若为旧格式/缺字段，容忍处理
      const safeHistory = Array.isArray(history) ? history : []

      // 计算胜率
      const winRate = this.calculateWinRate(safeHistory)

      // 处理交易历史，添加显示所需的字段
      const processedHistory = safeHistory.slice(0, 5).map(item => {
        return {
          ...item,
          iconClass: item.direction === 'buy' ? 'buy' : 'sell',
          iconText: item.direction === 'buy' ? '买' : '卖',
          actionText: item.direction === 'buy' ? '买入' : '卖出',
          amount: item.quantity
        }
      })

      // 数值统一取数字，防止旧存储/异常类型导致 toFixed 抛错
      const balance = Number(account.balance) || 0
      const profit = Number(account.profit) || 0
      const profitRate = Number(account.profitRate) || 0
      const totalAssets = Number(account.totalAssets) || 0

      this.setData({
        balance: balance,
        balance_str: formatMoney(balance),
        profit: profit,
        profit_abs: Math.abs(profit),
        profit_abs_str: formatMoney(Math.abs(profit)),
        profit_rate: profitRate,
        profit_rate_str: (profitRate >= 0 ? '+' : '') + profitRate.toFixed(2) + '%',
        profit_class: profit >= 0 ? 'profit' : 'loss',
        computedTotalAssets: totalAssets,
        computedTotalAssets_str: formatMoney(totalAssets),
        positionCount: positions.length,
        positionCount_str: positions.length > 0 ? positions.length + '只ETF' : '暂无持仓',
        winRate: winRate,
        winRate_str: winRate.toFixed(1) + '%',
        tradeHistory: processedHistory
      })
    } catch (err) {
      // 任何异常都不应让页面空白：至少渲染出零值骨架
      console.error('模拟页数据加载失败', err)
      this.setData({
        balance: 0,
        balance_str: '0.00',
        profit: 0,
        profit_abs: 0,
        profit_abs_str: '0.00',
        profit_rate: 0,
        profit_rate_str: '+0.00%',
        profit_class: 'profit',
        computedTotalAssets: 0,
        computedTotalAssets_str: '0.00',
        positionCount: 0,
        positionCount_str: '暂无持仓',
        winRate: 0,
        winRate_str: '0.0%',
        tradeHistory: []
      })
      wx.showToast({ title: '数据加载失败', icon: 'none' })
    }
  },

  calculateWinRate: function (history) {
    // 统计卖出交易中的盈利次数
    const sellTrades = history.filter(item => item.direction === 'sell')
    if (sellTrades.length === 0) {
      return 0
    }
    const winCount = sellTrades.filter(item => item.profit > 0).length
    return (winCount / sellTrades.length) * 100
  },

  loadPortfolio: function () {
    wx.showLoading({
      title: '刷新中...',
      mask: true
    })

    // updateCurrentPrices 返回 Promise：全部请求结束后再刷新展示
    simulationStorage.updateCurrentPrices()
      .then(() => {
        wx.showToast({
          title: '刷新成功',
          icon: 'success',
          duration: 1500
        })
      })
      .catch(() => {
        wx.showToast({
          title: '刷新失败',
          icon: 'none',
          duration: 1500
        })
      })
      .finally(() => {
        wx.hideLoading()
        this.loadData()
      })
  },

  nextTip: function () {
    let nextIndex = (this.data.currentTipIndex + 1) % this.data.tips.length
    this.setData({
      currentTipIndex: nextIndex,
      currentTip: this.data.tips[nextIndex]
    })
  },

  goToTrade: function () {
    wx.navigateTo({
      url: '/pages/etf/filter'
    })
  },

  goToPortfolio: function () {
    wx.navigateTo({
      url: '/pages/simulation/portfolio'
    })
  },

  showRiskTest: function () {
    wx.navigateTo({
      url: '/pages/mine/risk/index'
    })
  },

  showHelp: function () {
    wx.showModal({
      title: '交易规则',
      content: '1. 模拟交易使用虚拟资金，不产生真实盈亏\n 2. 最小交易单位为100股\n 3. 买入卖出价格为当前净值\n 4. 加仓时成本价为加权平均',
      showCancel: false
    })
  },

  goToTradeDetail: function (e) {
    const code = e.currentTarget.dataset.code
    const name = e.currentTarget.dataset.name
    wx.navigateTo({
      url: `/pages/etf/detail?code=${code}&name=${encodeURIComponent(name)}`
    })
  },

  showAllHistory: function () {
    wx.navigateTo({
      url: '/pages/simulation/history'
    })
  },

  resetAccount: function () {
    wx.showModal({
      title: '重置账户',
      content: '确定要重置模拟交易账户吗？账户将恢复为初始示例状态（初始资金 100,000 元）。',
      success: (res) => {
        if (res.confirm) {
          simulationStorage.clearAllData()
          simulationStorage.initSampleData()
          this.loadData()
          wx.showToast({
            title: '重置成功',
            icon: 'success'
          })
        }
      }
    })
  }
})