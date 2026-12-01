const app = getApp()
const simulationStorage = require('./simulationStorage.js')
const sinaQuote = require('../../utils/sinaQuote.js')
const { formatMoney } = require('../../utils/numberFormat.js')

// ETF类型映射
const etfTypeMap = {
  '510300': '宽基指数',
  '510050': '宽基指数',
  '159915': '宽基指数',
  '510880': '宽基指数',
  '159901': '宽基指数',
  '510500': '宽基指数',
  '512000': '行业指数',
  '512660': '行业指数',
  '159928': '行业指数',
  '512880': '行业指数',
  '512760': '行业指数',
  '513050': '行业指数',
  '512480': '行业指数',
  '515050': '主题指数',
  '515000': '主题指数',
  '513100': '海外指数'
}

Page({
  data: {
    etfInfo: null,
    currentPrice: 4.12,
    currentPriceFixed: '4.12',
    orderType: 'buy',
    quantity: 100,
    quantityInput: '100',
    availableBalance: 0,
    availableBalanceStr: '0',
    maxBuyQuantity: 0,
    maxSellQuantity: 0,
    estimatedAmount: 0,
    estimatedAmountFixed: '0.00',
    currentPosition: null,
    isLoading: true,
    priceSource: 'fallback' // 'realtime' | 'fallback'：fallback 表示当前为参考价
  },

  onLoad: function (options) {
    const code = options.code || '510300'
    const defaultName = options.name ? decodeURIComponent(options.name) : '沪深300ETF'
    const defaultPrice = parseFloat(options.price) || 4.12
    // 支持从持仓页跳转时直接进入卖出模式
    const orderType = options.type === 'sell' ? 'sell' : 'buy'

    this._code = code
    this._defaultName = defaultName
    this._defaultPrice = defaultPrice
    this.setData({ isLoading: true, orderType: orderType })

    sinaQuote.getRealTimePrice(code).then(realTimeData => {
      const price = realTimeData.price || defaultPrice
      this._applyQuote({
        price: price,
        change: realTimeData.change != null ? realTimeData.change : 0,
        changeRate: realTimeData.changeRate != null ? realTimeData.changeRate : 0,
        // 缓存行情视为参考价（非实时），提交时给用户提示
        priceSource: realTimeData.source === 'cache' ? 'fallback' : 'realtime'
      })
    }).catch(err => {
      console.log('获取真实价格失败，使用默认数据:', err && err.message)
      this._applyQuote({ price: defaultPrice, change: 0, changeRate: 0, priceSource: 'fallback' })
    })
  },

  _applyQuote: function (quote) {
    const account = simulationStorage.getAccount()
    const position = simulationStorage.getPosition(this._code)
    const price = quote.price
    const balance = Number(account.balance) || 0

    const etfInfo = {
      etf_code: this._code,
      etf_name: this._defaultName,
      current_price: price,
      change: quote.change,
      change_rate: quote.changeRate,
      index_type: etfTypeMap[this._code] || '宽基指数'
    }

    const maxBuyQuantity = Math.floor(balance / price / 100) * 100
    const maxSellQuantity = position ? position.quantity : 0

    this.setData({
      etfInfo: etfInfo,
      currentPrice: price,
      currentPriceFixed: price.toFixed(2),
      availableBalance: balance,
      availableBalanceStr: formatMoney(balance),
      maxBuyQuantity: maxBuyQuantity,
      maxSellQuantity: maxSellQuantity,
      currentPosition: position,
      priceSource: quote.priceSource,
      isLoading: false
    })

    // 行情可能在用户输入数量之后才返回：按最新价格重算预估金额并重新夹取上限，
    // 避免出现「数量 500、预估金额却按 100 股计算」的不一致
    this._setQuantity(this.data.quantity || 100, { silent: true })
  },

  onShow: function () {
    // 如果 etfInfo 还未初始化（异步加载未完成），直接返回
    if (!this.data.etfInfo) {
      return
    }

    // 重新加载账户信息
    const account = simulationStorage.getAccount()
    const position = simulationStorage.getPosition(this._code)
    const balance = Number(account.balance) || 0
    const maxBuyQuantity = Math.floor(balance / this.data.currentPrice / 100) * 100
    const maxSellQuantity = position ? position.quantity : 0

    this.setData({
      availableBalance: balance,
      availableBalanceStr: formatMoney(balance),
      maxBuyQuantity: maxBuyQuantity,
      maxSellQuantity: maxSellQuantity,
      currentPosition: position
    })

    // 卖出模式下数量不超过当前持仓
    if (this.data.orderType === 'sell' && this.data.quantity > maxSellQuantity) {
      this._setQuantity(Math.floor(maxSellQuantity / 100) * 100)
    }
  },

  setOrderType: function (e) {
    const type = e.currentTarget.dataset.type
    this.setData({ orderType: type })
    // 切换买卖时数量重置，避免沿用另一模式的数量
    this._setQuantity(100)
  },

  onQuantityInput: function (e) {
    // 只保存原始输入字符串，规范化放在失焦/提交时（避免逐键覆盖输入）
    this.setData({ quantityInput: e.detail.value })
  },

  onQuantityBlur: function () {
    this._normalizeQuantityInput()
  },

  _normalizeQuantityInput: function () {
    const parsed = parseInt(this.data.quantityInput, 10)
    if (!Number.isFinite(parsed) || parsed <= 0) {
      this._setQuantity(100)
      return
    }
    this._setQuantity(parsed, { silent: true })
  },

  _clampQuantity: function (value) {
    const limit = this.data.orderType === 'buy' ? this.data.maxBuyQuantity : this.data.maxSellQuantity
    let clamped = Math.floor(value / 100) * 100
    if (clamped > limit) {
      clamped = Math.floor(limit / 100) * 100
    }
    if (clamped <= 0) {
      clamped = 0
    }
    return clamped
  },

  _setQuantity: function (value, options) {
    const opts = options || {}
    const quantity = this._clampQuantity(value)
    const estimatedAmount = quantity * this.data.currentPrice
    this.setData({
      quantity: quantity,
      quantityInput: String(quantity),
      estimatedAmount: estimatedAmount,
      estimatedAmountFixed: estimatedAmount.toFixed(2)
    })
    if (!opts.silent && quantity === 0 && value > 0) {
      wx.showToast({
        title: this.data.orderType === 'buy' ? '可买数量不足' : '当前无持仓可卖',
        icon: 'none',
        duration: 1500
      })
    }
  },

  increaseQuantity: function () {
    this._setQuantity(this.data.quantity + 100)
  },

  decreaseQuantity: function () {
    if (this.data.quantity > 100) {
      this._setQuantity(this.data.quantity - 100)
    }
  },

  setQuantity: function (e) {
    const quantity = e.currentTarget.dataset.quantity
    let newQuantity

    if (quantity === 'all') {
      if (this.data.orderType === 'buy') {
        newQuantity = this.data.maxBuyQuantity
      } else {
        newQuantity = this.data.maxSellQuantity
      }
      wx.showToast({
        title: '已设置为最大数量',
        icon: 'none',
        duration: 1500
      })
    } else if (quantity === 'half') {
      if (this.data.orderType === 'buy') {
        newQuantity = Math.floor(this.data.maxBuyQuantity / 2 / 100) * 100
      } else {
        newQuantity = Math.floor(this.data.maxSellQuantity / 2 / 100) * 100
      }
      wx.showToast({
        title: '已设置为一半数量',
        icon: 'none',
        duration: 1500
      })
    } else {
      newQuantity = parseInt(quantity, 10)
    }

    this._setQuantity(newQuantity)
  },

  submitOrder: function () {
    // 防重入：确认弹窗期间再次点击不再触发
    if (this._submitting) {
      return
    }
    if (!this.data.etfInfo) {
      wx.showToast({ title: '行情加载中，请稍候', icon: 'none' })
      return
    }
    // 数字键盘输入后可能尚未失焦：先按输入框的值校验/规范化，避免按旧数量下单
    const inputQuantity = parseInt(this.data.quantityInput, 10)
    if (!Number.isFinite(inputQuantity) || inputQuantity <= 0) {
      wx.showToast({ title: '请输入有效数量', icon: 'none' })
      return
    }
    this._normalizeQuantityInput()
    if (this.data.quantity <= 0) {
      wx.showToast({
        title: this.data.orderType === 'buy' ? '可用余额不足' : '当前无持仓可卖',
        icon: 'none'
      })
      return
    }
    // 数量必须是100的倍数
    if (this.data.quantity % 100 !== 0) {
      wx.showToast({
        title: (this.data.orderType === 'buy' ? '买入' : '卖出') + '数量必须是100的整数倍',
        icon: 'none'
      })
      return
    }
    if (this.data.orderType === 'buy' && this.data.quantity > this.data.maxBuyQuantity) {
      wx.showToast({ title: '余额不足', icon: 'none' })
      return
    }
    if (this.data.orderType === 'sell' && this.data.quantity > this.data.maxSellQuantity) {
      wx.showToast({ title: '持仓数量不足', icon: 'none' })
      return
    }

    const code = this.data.etfInfo.etf_code
    const name = this.data.etfInfo.etf_name
    const price = this.data.currentPrice
    const quantity = this.data.quantity
    const priceNote = this.data.priceSource === 'realtime' ? '' : '（当前为参考价，非实时行情）'

    this._submitting = true
    wx.showModal({
      title: this.data.orderType === 'buy' ? '确认买入' : '确认卖出',
      content: `${this.data.orderType === 'buy' ? '买入' : '卖出'} ${name} ${quantity} 股，${this.data.orderType === 'buy' ? '预计支出' : '预计收入'} ${this.data.estimatedAmount.toFixed(2)} 元${priceNote}`,
      success: (res) => {
        if (res.confirm) {
          wx.showLoading({ title: '交易中...' })

          let result
          if (this.data.orderType === 'buy') {
            result = simulationStorage.buyETF(code, name, price, quantity)
          } else {
            result = simulationStorage.sellETF(code, name, price, quantity)
          }

          wx.hideLoading()

          if (result.success) {
            wx.showToast({
              title: result.message,
              icon: 'success',
              duration: 2000
            })

            // 成功后保持防重入，直到页面返回，避免 1.5 秒内重复下单
            setTimeout(() => {
              wx.navigateBack()
            }, 1500)
          } else {
            this._submitting = false
            wx.showToast({
              title: result.message,
              icon: 'none',
              duration: 2000
            })
          }
        } else {
          this._submitting = false
        }
      },
      fail: () => {
        this._submitting = false
      }
    })
  }
})
