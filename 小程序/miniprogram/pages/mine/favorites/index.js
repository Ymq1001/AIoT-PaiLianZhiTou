const app = getApp()
const storage = require('../../../utils/storage.js')
const sinaQuote = require('../../../utils/sinaQuote.js')

// 收藏为空时展示的推荐 ETF（真实代码/价格，与筛选页、详情页静态表一致）
const RECOMMEND_ETFS = [
  { code: '510300', name: '沪深300ETF', price: 4.12, priceText: '4.12', changeRate: 1.68, type: '宽基指数' },
  { code: '510050', name: '上证50ETF', price: 2.78, priceText: '2.78', changeRate: 4.91, type: '宽基指数' },
  { code: '159915', name: '创业板ETF', price: 2.35, priceText: '2.35', changeRate: -2.08, type: '宽基指数' },
  { code: '512880', name: '证券ETF', price: 1.01, priceText: '1.01', changeRate: -1.17, type: '行业指数' },
  { code: '513100', name: '纳指ETF', price: 2.158, priceText: '2.16', changeRate: -3.19, type: '海外指数' }
]

// 后端 index_type 使用短标签（宽基/行业/主题/海外），页面展示统一为「XX指数」
const TYPE_LABELS = {
  '宽基': '宽基指数',
  '行业': '行业指数',
  '主题': '主题指数',
  '海外': '海外指数'
}

function normalizeLocalFavorites(list) {
  return (list || []).map(item => {
    const price = Number(item.price)
    const changeRate = Number(item.changeRate)
    const change = Number(item.change)
    return {
      code: item.code,
      name: item.name || '--',
      price: Number.isFinite(price) ? price : null,
      priceText: Number.isFinite(price) ? price.toFixed(2) : '--',
      change: Number.isFinite(change) ? change : null,
      changeRate: Number.isFinite(changeRate) ? changeRate : null,
      changeRateText: Number.isFinite(changeRate) ? changeRate.toFixed(2) : '--',
      type: TYPE_LABELS[item.type] || item.type || '--'
    }
  })
}

Page({
  data: {
    favoriteList: [],
    recommendList: []
  },

  onLoad: function () {
    this.loadFavorites()
  },

  onShow: function () {
    // 首次显示由 onLoad 加载，避免双重请求
    if (this._loaded) {
      this.loadFavorites()
    }
  },

  onUnload: function () {
    this._isUnloaded = true
  },

  loadFavorites: function () {
    const openid = app.globalData.openid || 'local_user'
    const localFavoriteList = storage.getFavorites()
    const localMap = {}
    localFavoriteList.forEach(item => {
      localMap[item.code] = item
    })

    app.request({
      url: '/user/favorite',
      method: 'GET',
      data: { openid }
    }).then((favoriteList) => {
      // 服务端优先；与本地收藏合并补全行情字段，字段缺失时用 null（WXML 防御渲染）
      const serverList = (favoriteList || []).map((item) => {
        const local = localMap[item.etf_code] || {}
        const currentPrice = typeof item.current_price === 'number' ? item.current_price : Number(local.price)
        const change = typeof item.change === 'number' ? item.change : Number(local.change)
        const changeRate = typeof item.change_rate === 'number' ? item.change_rate : Number(local.changeRate)
        const hasPrice = Number.isFinite(currentPrice)
        const hasRate = Number.isFinite(changeRate)
        return {
          code: item.etf_code,
          name: item.etf_name || local.name || '--',
          price: hasPrice ? currentPrice : null,
          priceText: hasPrice ? currentPrice.toFixed(2) : '--',
          change: Number.isFinite(change) ? change : null,
          changeRate: hasRate ? changeRate : null,
          changeRateText: hasRate ? changeRate.toFixed(2) : '--',
          type: TYPE_LABELS[item.index_type] || item.index_type || local.type || '--'
        }
      })

      // 本地已有、服务端未返回的收藏也保留（openid 切换/同步失败时不会“凭空消失”）
      const serverCodes = {}
      serverList.forEach(item => { serverCodes[item.code] = true })
      const mergedList = serverList.concat(
        normalizeLocalFavorites(localFavoriteList).filter(item => !serverCodes[item.code])
      )

      this._loaded = true
      this.setData({
        favoriteList: mergedList,
        recommendList: mergedList.length === 0 ? RECOMMEND_ETFS : []
      })
      this._refreshQuotes(mergedList)
    }).catch(() => {
      // 后端不可达：本地兜底
      const normalizedList = normalizeLocalFavorites(localFavoriteList)
      this._loaded = true
      this.setData({
        favoriteList: normalizedList,
        recommendList: normalizedList.length === 0 ? RECOMMEND_ETFS : []
      })
      this._refreshQuotes(normalizedList)
    })
  },

  // 收藏接口返回的是数据库行情（可能是种子/日线数据），再用实时行情刷新一次价格
  _refreshQuotes: function (list) {
    if (!list || list.length === 0) return

    const seq = (this._quoteSeq || 0) + 1
    this._quoteSeq = seq
    const updated = list.map(item => ({ ...item }))

    list.forEach((item, index) => {
      sinaQuote.getRealTimePrice(item.code).then(quote => {
        if (this._isUnloaded || seq !== this._quoteSeq) return
        const price = Number(quote.price)
        const changeRate = Number(quote.changeRate)
        const change = Number(quote.change)
        if (Number.isFinite(price) && price > 0) {
          updated[index].price = price
          updated[index].priceText = price.toFixed(2)
        }
        if (Number.isFinite(changeRate)) {
          updated[index].changeRate = changeRate
          updated[index].changeRateText = changeRate.toFixed(2)
        }
        if (Number.isFinite(change)) {
          updated[index].change = change
        }
        this.setData({ favoriteList: updated })
      }).catch(() => {})
    })
  },

  goToDetail: function (e) {
    const code = e.currentTarget.dataset.code
    const name = e.currentTarget.dataset.name
    wx.navigateTo({
      url: `/pages/etf/detail?code=${code}&name=${encodeURIComponent(name)}`
    })
  },

  goToDiscover: function () {
    wx.switchTab({
      url: '/pages/index/index'
    })
  }
})
