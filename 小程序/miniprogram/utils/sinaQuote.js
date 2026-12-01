// 新浪财经 ETF 实时行情工具（共享模块）
// 说明：
// - 行情获取顺序：后端代理（服务端带 Referer 抓取并正确解码 GBK）→ 直连新浪（真机环境
//   微信自带 servicewechat.com Referer 可放行）→ 最近一次成功行情的本地缓存。
// - 新浪行情接口按 GBK 编码返回中文名称，小程序 wx.request 文本模式解码会乱码，
//   因此这里只解析数值字段，名称一律由调用方从本地静态表 / URL 参数 / 后端获取。
// - 市场前缀按 ETF 代码规则推断：5 开头为上海（sh），其余（15/16 开头）为深圳（sz）。

const REQUEST_TIMEOUT = 6000
const CACHE_KEY_PREFIX = 'sinaQuoteCache_'
const CACHE_TTL_MS = 10 * 60 * 1000 // 缓存有效期 10 分钟

function getMarketPrefix(code) {
  return String(code).charAt(0) === '5' ? 'sh' : 'sz'
}

function parseSinaResponse(rawData) {
  if (typeof rawData !== 'string') {
    return null
  }
  // 只取双引号内的数据段，按逗号切分
  const match = rawData.match(/"([^"]+)"/)
  if (!match || match[1].trim() === '') {
    return null // 未知代码：新浪返回空串
  }
  const fields = match[1].split(',')
  if (fields.length < 10) {
    return null
  }
  const price = parseFloat(fields[3])
  if (!Number.isFinite(price) || price <= 0) {
    return null // 停牌/无效价格
  }
  const prevClose = parseFloat(fields[2])
  return {
    price: price,
    open: Number.isFinite(parseFloat(fields[1])) ? parseFloat(fields[1]) : null,
    prevClose: Number.isFinite(prevClose) && prevClose > 0 ? prevClose : null,
    high: Number.isFinite(parseFloat(fields[4])) ? parseFloat(fields[4]) : null,
    low: Number.isFinite(parseFloat(fields[5])) ? parseFloat(fields[5]) : null,
    volume: parseInt(fields[8], 10) || 0,
    turnover: Number.isFinite(parseFloat(fields[9])) ? parseFloat(fields[9]) : 0,
    // 昨收为 0 时（新上市/停牌）涨跌无意义，返回 null 由 UI 显示 '--'
    change: prevClose > 0 ? parseFloat((price - prevClose).toFixed(3)) : null,
    changeRate: prevClose > 0 ? parseFloat(((price - prevClose) / prevClose * 100).toFixed(2)) : null
  }
}

/**
 * 获取实时行情。
 * 返回的 quote 带 source 字段：'backend'（后端代理）| 'sina'（直连）| 'cache'（本地缓存兜底）。
 */
function getRealTimePrice(code) {
  return getQuoteFromBackend(code)
    .catch(() => getQuoteFromSina(code))
    .then((quote) => {
      saveCachedQuote(code, quote)
      return quote
    })
    .catch(() => {
      const cached = loadCachedQuote(code)
      if (cached) {
        cached.source = 'cache'
        return cached
      }
      throw new Error('行情获取失败且无缓存')
    })
}

function getQuoteFromBackend(code) {
  return new Promise((resolve, reject) => {
    let app = null
    try {
      app = getApp()
    } catch (e) {
      reject(new Error('app未初始化'))
      return
    }
    if (!app || !app.request) {
      reject(new Error('app未初始化'))
      return
    }
    app.request({
      url: '/quote/realtime',
      method: 'GET',
      data: { etf_code: code }
    }).then((quote) => {
      if (!quote || quote.current_price == null || quote.current_price <= 0) {
        reject({ reason: 'empty', message: '行情为空' })
        return
      }
      resolve({
        price: quote.current_price,
        open: quote.open != null ? quote.open : null,
        prevClose: quote.previous_close != null && quote.previous_close > 0 ? quote.previous_close : null,
        high: quote.high != null ? quote.high : null,
        low: quote.low != null ? quote.low : null,
        volume: quote.volume || 0,
        turnover: quote.amount || 0,
        change: quote.change != null ? quote.change : null,
        changeRate: quote.change_rate != null ? quote.change_rate : null,
        source: 'backend'
      })
    }).catch(reject)
  })
}

function getQuoteFromSina(code) {
  return new Promise((resolve, reject) => {
    const url = `https://hq.sinajs.cn/list=${getMarketPrefix(code)}${code}`
    wx.request({
      url: url,
      method: 'GET',
      timeout: REQUEST_TIMEOUT,
      header: {
        'Content-Type': 'text/plain;charset=GBK'
      },
      success: (res) => {
        const parsed = parseSinaResponse(res.data)
        if (parsed) {
          parsed.source = 'sina'
          resolve(parsed)
        } else if (typeof res.data === 'string' && res.data.indexOf('"') >= 0) {
          reject({ reason: 'empty', message: '未知证券代码或停牌' })
        } else {
          reject({ reason: 'parse', message: '行情解析失败' })
        }
      },
      fail: (err) => {
        reject(err)
      }
    })
  })
}

function saveCachedQuote(code, quote) {
  if (!quote || quote.price == null) {
    return
  }
  try {
    wx.setStorageSync(CACHE_KEY_PREFIX + code, {
      price: quote.price,
      open: quote.open,
      prevClose: quote.prevClose,
      high: quote.high,
      low: quote.low,
      volume: quote.volume,
      turnover: quote.turnover,
      change: quote.change,
      changeRate: quote.changeRate,
      cachedAt: Date.now()
    })
  } catch (e) {
    console.warn('行情缓存写入失败', e)
  }
}

function loadCachedQuote(code) {
  try {
    const cached = wx.getStorageSync(CACHE_KEY_PREFIX + code)
    if (!cached || !cached.price || !cached.cachedAt) {
      return null
    }
    if (Date.now() - cached.cachedAt > CACHE_TTL_MS) {
      return null
    }
    return {
      price: cached.price,
      open: cached.open,
      prevClose: cached.prevClose,
      high: cached.high,
      low: cached.low,
      volume: cached.volume,
      turnover: cached.turnover,
      change: cached.change,
      changeRate: cached.changeRate,
      cachedAt: cached.cachedAt
    }
  } catch (e) {
    return null
  }
}

module.exports = {
  REQUEST_TIMEOUT,
  getMarketPrefix,
  parseSinaResponse,
  getRealTimePrice
}
