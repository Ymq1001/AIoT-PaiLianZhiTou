const app = getApp()
const simulationStorage = require('./simulationStorage.js')
const { formatMoney } = require('../../utils/numberFormat.js')

Page({
  data: {
    portfolio: {
      total_assets: 0,
      total_assets_str: '0',
      profit: 0,
      profit_str: '+0',
      profit_rate: 0,
      profit_rate_str: '+0.00%',
      positions: []
    }
  },

  onLoad: function () {
    this.loadPortfolio()
  },

  onShow: function () {
    // 首次显示由 onLoad 加载，避免双重加载
    if (this._loaded) {
      this.loadPortfolio()
    }
  },

  loadPortfolio: function () {
    wx.showLoading({
      title: '加载中...',
      mask: true
    })

    setTimeout(() => {
      try {
        // 按需播种：覆盖清缓存后 App.onLaunch 未重新触发的场景
        simulationStorage.ensureInitialized()

        const account = simulationStorage.getAccount()
        let positions = simulationStorage.getPositions()

        // 计算每个持仓的盈亏
        positions = positions.map(position => {
          const marketValue = (position.quantity || 0) * (position.current_price || 0)
          const cost = (position.quantity || 0) * (position.cost_price || 0)
          const profit = parseFloat((marketValue - cost).toFixed(2))
          // 成本为 0 时收益率无意义，显示 0
          const profitRate = cost > 0 ? parseFloat(((profit / cost) * 100).toFixed(2)) : 0

          return {
            ...position,
            profit: profit,
            profit_str: (profit >= 0 ? '+' : '') + profit.toFixed(2),
            profit_rate: profitRate,
            profit_rate_str: (profitRate >= 0 ? '+' : '') + profitRate.toFixed(2) + '%',
            market_value: marketValue,
            market_value_str: '¥' + marketValue.toFixed(2),
            cost_price_str: '¥' + (position.cost_price || 0).toFixed(2),
            current_price_str: '¥' + (position.current_price || 0).toFixed(2),
            // 模拟波动价或缓存价都不是实时行情，需要徽标提示
            is_simulated: position.price_source === 'simulated' || position.price_source === 'cache',
            price_source_text: position.price_source === 'cache' ? '缓存价' : '模拟价'
          }
        })

        // 纯 JS 千分位格式化（不依赖 Intl 选项，iOS JavaScriptCore 安全）
        const totalAssets = Number(account.totalAssets) || 0
        const profit = Number(account.profit) || 0
        const profitRate = Number(account.profitRate) || 0

        this.setData({
          portfolio: {
            total_assets: totalAssets,
            total_assets_str: formatMoney(totalAssets),
            profit: profit,
            profit_str: (profit >= 0 ? '+' : '') + formatMoney(profit),
            profit_rate: profitRate,
            profit_rate_str: (profitRate >= 0 ? '+' : '') + profitRate.toFixed(2) + '%',
            positions: positions
          }
        })
      } catch (err) {
        console.error('加载持仓失败', err)
        wx.showToast({ title: '加载失败', icon: 'none' })
      } finally {
        wx.hideLoading()
        this._loaded = true
      }
    }, 300)
  },

  goToDetail: function (e) {
    const code = e.currentTarget.dataset.code
    wx.navigateTo({
      url: `/pages/etf/detail?code=${code}`
    })
  },

  sellETF: function (e) {
    const code = e.currentTarget.dataset.code
    const name = e.currentTarget.dataset.name
    const position = simulationStorage.getPosition(code)

    if (!position) {
      wx.showToast({
        title: '持仓不存在',
        icon: 'none'
      })
      return
    }

    // 跳转到交易页面，默认设置为卖出
    wx.navigateTo({
      url: `/pages/simulation/trade?code=${code}&name=${encodeURIComponent(name)}&price=${Number(position.current_price || 0).toFixed(2)}&type=sell`
    })
  },

  sellAllETF: function (e) {
    const code = e.currentTarget.dataset.code
    const name = e.currentTarget.dataset.name
    const position = simulationStorage.getPosition(code)

    if (!position) {
      wx.showToast({
        title: '持仓不存在',
        icon: 'none'
      })
      return
    }

    const simulatedNote = (position.price_source === 'simulated' || position.price_source === 'cache')
      ? '\n注意：当前价格为' + (position.price_source === 'cache' ? '缓存行情' : '模拟波动价格') + '，并非实时行情。'
      : ''

    wx.showModal({
      title: '确认全部卖出',
      content: `确定要卖出 ${name} 全部 ${position.quantity} 股吗？${simulatedNote}`,
      success: (res) => {
        if (res.confirm) {
          wx.showLoading({ title: '交易中...' })

          const result = simulationStorage.sellETF(
            code,
            name,
            position.current_price,
            position.quantity
          )

          wx.hideLoading()

          if (result.success) {
            wx.showToast({
              title: `卖出成功，${result.profit >= 0 ? '盈利' : '亏损'} ${Math.abs(result.profit)} 元`,
              icon: 'success',
              duration: 2000
            })
            this.loadPortfolio()
          } else {
            wx.showToast({
              title: result.message,
              icon: 'none',
              duration: 2000
            })
          }
        }
      }
    })
  },

  refreshPrices: function () {
    wx.showLoading({
      title: '刷新中...',
      mask: true
    })

    // updateCurrentPrices 返回 Promise：全部请求结束后再刷新展示
    simulationStorage.updateCurrentPrices()
      .then(() => {
        wx.showToast({
          title: '刷新成功',
          icon: 'success'
        })
      })
      .catch(() => {
        wx.showToast({
          title: '刷新失败',
          icon: 'none'
        })
      })
      .finally(() => {
        wx.hideLoading()
        this.loadPortfolio()
      })
  },

  goToTrade: function () {
    wx.navigateTo({
      url: '/pages/etf/filter'
    })
  }
})
