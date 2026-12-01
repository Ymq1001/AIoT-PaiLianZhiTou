// 模拟交易数据存储工具类
const sinaQuote = require('../../utils/sinaQuote.js')

// 存储键名常量
const STORAGE_KEYS = {
  SIMULATION_ACCOUNT: 'simulationAccount',
  SIMULATION_POSITIONS: 'simulationPositions',
  SIMULATION_TRADE_HISTORY: 'simulationTradeHistory'
}

// 交易历史上限（防止本地存储无界增长）
const HISTORY_LIMIT = 500

// 交易记录 id 计数器（避免同一毫秒两笔交易 id 碰撞）
let tradeIdCounter = 0

// 初始资金（账户盈亏的计算基准）
const INITIAL_CAPITAL = 100000

// 默认账户信息
const DEFAULT_ACCOUNT = {
  balance: INITIAL_CAPITAL,
  profit: 0,
  profitRate: 0,
  totalAssets: INITIAL_CAPITAL
}

function _round2(value) {
  return Math.round(value * 100) / 100
}

function _toNumber(value, fallback) {
  const num = Number(value)
  return Number.isFinite(num) ? num : fallback
}

/**
 * 获取账户信息（返回副本，避免外部修改污染默认值）
 */
function getAccount() {
  try {
    const account = wx.getStorageSync(STORAGE_KEYS.SIMULATION_ACCOUNT)
    if (!account || typeof account !== 'object') {
      return { ...DEFAULT_ACCOUNT }
    }
    // 返回规范化副本，避免旧存储里的字符串/缺失字段导致金额计算出 NaN
    return {
      balance: _toNumber(account.balance, DEFAULT_ACCOUNT.balance),
      profit: _toNumber(account.profit, 0),
      profitRate: _toNumber(account.profitRate, 0),
      totalAssets: _toNumber(account.totalAssets, DEFAULT_ACCOUNT.totalAssets)
    }
  } catch (e) {
    console.error('获取账户信息失败', e)
    return { ...DEFAULT_ACCOUNT }
  }
}

/**
 * 保存账户信息
 */
function saveAccount(account) {
  try {
    wx.setStorageSync(STORAGE_KEYS.SIMULATION_ACCOUNT, account)
    return true
  } catch (e) {
    console.error('保存账户信息失败', e)
    return false
  }
}

/**
 * 获取持仓列表
 */
function getPositions() {
  try {
    const positions = wx.getStorageSync(STORAGE_KEYS.SIMULATION_POSITIONS)
    if (!Array.isArray(positions)) return []
    // 返回规范化副本：旧存储里的数量/价格可能是字符串，
    // 直接参与运算会变成字符串拼接（如 "1000" + 100 = "1000100"）
    return positions
      .filter(position => position && typeof position === 'object')
      .map(position => {
        const costPrice = _toNumber(position.cost_price, 0)
        return {
          ...position,
          quantity: _toNumber(position.quantity, 0),
          cost_price: costPrice,
          current_price: _toNumber(position.current_price, costPrice)
        }
      })
  } catch (e) {
    console.error('获取持仓列表失败', e)
    return []
  }
}

/**
 * 保存持仓列表
 */
function savePositions(positions) {
  try {
    wx.setStorageSync(STORAGE_KEYS.SIMULATION_POSITIONS, positions)
    return true
  } catch (e) {
    console.error('保存持仓列表失败', e)
    return false
  }
}

/**
 * 获取交易历史
 */
function getTradeHistory() {
  try {
    const history = wx.getStorageSync(STORAGE_KEYS.SIMULATION_TRADE_HISTORY)
    return Array.isArray(history) ? history : []
  } catch (e) {
    console.error('获取交易历史失败', e)
    return []
  }
}

/**
 * 保存交易历史
 */
function saveTradeHistory(history) {
  try {
    wx.setStorageSync(STORAGE_KEYS.SIMULATION_TRADE_HISTORY, history)
    return true
  } catch (e) {
    console.error('保存交易历史失败', e)
    return false
  }
}

/**
 * 参数校验：价格必须为有限正数，数量必须为正整数且为 100 的整数倍
 */
function _validateTradeArgs(code, name, price, quantity) {
  if (typeof code !== 'string' || !code.trim() || typeof name !== 'string' || !name.trim()) {
    return '参数不合法'
  }
  if (!Number.isFinite(price) || price <= 0) {
    return '价格不合法'
  }
  if (!Number.isInteger(quantity) || quantity <= 0 || quantity % 100 !== 0) {
    return '数量必须是100的整数倍'
  }
  return null
}

/**
 * 保存交易三件套（历史/持仓/账户），任一失败则尽力回滚并返回 false
 */
function _commitTrade(history, positions, account, before) {
  const savedHistory = saveTradeHistory(history)
  const savedPositions = savePositions(positions)
  const savedAccount = saveAccount(account)

  if (savedHistory && savedPositions && savedAccount) {
    return true
  }
  // 尽力回滚，避免账户/持仓/历史三者不一致
  if (!savedHistory && before.history !== null) saveTradeHistory(before.history)
  if (!savedPositions && before.positions !== null) savePositions(before.positions)
  if (!savedAccount && before.account !== null) saveAccount(before.account)
  return false
}

/**
 * 买入ETF
 */
function buyETF(code, name, price, quantity) {
  const invalidMessage = _validateTradeArgs(code, name, price, quantity)
  if (invalidMessage) {
    return { success: false, message: invalidMessage }
  }

  const account = getAccount()
  const positions = getPositions()
  const history = getTradeHistory()
  const before = {
    account: JSON.parse(JSON.stringify(account)),
    positions: JSON.parse(JSON.stringify(positions)),
    history: JSON.parse(JSON.stringify(history))
  }

  const totalCost = _round2(price * quantity)

  // 检查余额
  if (totalCost > account.balance) {
    return { success: false, message: '余额不足' }
  }

  // 更新账户余额
  account.balance = _round2(account.balance - totalCost)

  // 更新持仓
  const existingPosition = positions.find(p => p.etf_code === code)
  if (existingPosition) {
    // 加仓：计算新的成本价（加权平均）
    const existingCost = existingPosition.quantity * existingPosition.cost_price
    const newCost = existingCost + totalCost
    const newQuantity = existingPosition.quantity + quantity
    existingPosition.cost_price = parseFloat((newCost / newQuantity).toFixed(3))
    existingPosition.quantity = newQuantity
    existingPosition.current_price = price
    existingPosition.price_source = 'trade'
  } else {
    // 新建持仓
    positions.push({
      etf_code: code,
      etf_name: name,
      quantity: quantity,
      cost_price: price,
      current_price: price,
      price_source: 'trade'
    })
  }

  // 添加交易记录
  const newTrade = {
    id: Date.now() * 1000 + (tradeIdCounter++),
    code: code,
    name: name,
    direction: 'buy',
    quantity: quantity,
    price: price,
    amount: totalCost,
    profit: 0,
    time: formatTime(new Date())
  }
  history.unshift(newTrade)
  if (history.length > HISTORY_LIMIT) {
    history.splice(HISTORY_LIMIT)
  }

  // 重新计算盈亏
  updateAccountProfit(positions, account)

  // 保存数据（任一失败则回滚）
  if (!_commitTrade(history, positions, account, before)) {
    return { success: false, message: '本地存储失败，交易未完成' }
  }

  return { success: true, message: '买入成功' }
}

/**
 * 卖出ETF
 */
function sellETF(code, name, price, quantity) {
  const invalidMessage = _validateTradeArgs(code, name, price, quantity)
  if (invalidMessage) {
    return { success: false, message: invalidMessage }
  }

  const account = getAccount()
  const positions = getPositions()
  const history = getTradeHistory()
  const before = {
    account: JSON.parse(JSON.stringify(account)),
    positions: JSON.parse(JSON.stringify(positions)),
    history: JSON.parse(JSON.stringify(history))
  }

  // 查找持仓
  const positionIndex = positions.findIndex(p => p.etf_code === code)
  if (positionIndex === -1) {
    return { success: false, message: '持仓不存在' }
  }

  const position = positions[positionIndex]

  // 检查数量
  if (quantity > position.quantity) {
    return { success: false, message: '持仓数量不足' }
  }

  const totalIncome = _round2(price * quantity)
  const cost = position.cost_price * quantity
  const profit = parseFloat((totalIncome - cost).toFixed(2))

  // 更新账户余额和盈亏
  account.balance = _round2(account.balance + totalIncome)

  // 更新持仓
  if (quantity === position.quantity) {
    // 全部卖出
    positions.splice(positionIndex, 1)
  } else {
    // 部分卖出
    position.quantity -= quantity
    position.current_price = price
    position.price_source = 'trade'
  }

  // 添加交易记录
  const newTrade = {
    id: Date.now() * 1000 + (tradeIdCounter++),
    code: code,
    name: name,
    direction: 'sell',
    quantity: quantity,
    price: price,
    amount: totalIncome,
    profit: profit,
    time: formatTime(new Date())
  }
  history.unshift(newTrade)
  if (history.length > HISTORY_LIMIT) {
    history.splice(HISTORY_LIMIT)
  }

  // 重新计算盈亏
  updateAccountProfit(positions, account)

  // 保存数据（任一失败则回滚）
  if (!_commitTrade(history, positions, account, before)) {
    return { success: false, message: '本地存储失败，交易未完成' }
  }

  return { success: true, message: '卖出成功', profit: profit }
}

/**
 * 更新账户盈亏
 */
function updateAccountProfit(positions, account) {
  let totalPositionValue = 0
  let totalCost = 0

  positions.forEach(position => {
    const positionValue = position.quantity * position.current_price
    const positionCost = position.quantity * position.cost_price
    totalPositionValue += positionValue
    totalCost += positionCost
  })

  account.balance = _round2(account.balance)
  account.totalAssets = _round2(account.balance + totalPositionValue)
  account.profit = _round2(account.totalAssets - INITIAL_CAPITAL)
  account.profitRate = _round2((account.profit / INITIAL_CAPITAL) * 100)
}

/**
 * 把行情结果合并进持仓（只改价格字段，绝不影响交易导致的持仓/账户变化）
 */
function _applyPriceUpdates(results) {
  // 完成时重读存储，避免覆盖刷新期间新发生的买卖
  const positions = getPositions()
  const account = getAccount()

  results.forEach(result => {
    const position = positions.find(p => p.etf_code === result.code)
    if (!position) return
    if (result.price !== null) {
      position.current_price = parseFloat(result.price.toFixed(3))
      position.price_source = result.source || 'realtime'
    } else {
      // 行情失败：模拟波动并打标记（±1%）
      const change = (Math.random() - 0.5) * 0.02
      const base = Number(position.current_price) || Number(position.cost_price) || 1
      position.current_price = parseFloat((base * (1 + change)).toFixed(3))
      position.price_source = 'simulated'
    }
  })

  updateAccountProfit(positions, account)
  savePositions(positions)
  saveAccount(account)
}

/**
 * 更新当前价格（优先新浪真实行情，失败时模拟波动并标记）
 * 返回 Promise，所有请求结束后 resolve，供页面在 .finally 中刷新展示
 */
function updateCurrentPrices() {
  const codes = getPositions().map(p => p.etf_code)

  if (codes.length === 0) {
    return Promise.resolve()
  }

  const tasks = codes.map(code =>
    sinaQuote.getRealTimePrice(code).then(
      // 缓存行情（source=cache）不是实时价，标记为 cache 供 UI 提示
      data => ({ code: code, price: data.price, source: data.source === 'cache' ? 'cache' : 'realtime' }),
      err => {
        console.log(`获取 ${code} 价格失败，使用模拟数据:`, err && err.message)
        return { code: code, price: null, source: null }
      }
    )
  )

  return new Promise((resolve) => {
    let settled = 0
    const results = []
    tasks.forEach(task => {
      task.then(result => {
        results.push(result)
        settled++
        if (settled === tasks.length) {
          _applyPriceUpdates(results)
          resolve()
        }
      })
    })
  })
}

/**
 * 获取某个ETF的持仓
 */
function getPosition(code) {
  const positions = getPositions()
  return positions.find(p => p.etf_code === code) || null
}

/**
 * 格式化时间
 */
function formatTime(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  const hour = String(date.getHours()).padStart(2, '0')
  const minute = String(date.getMinutes()).padStart(2, '0')
  const second = String(date.getSeconds()).padStart(2, '0')
  return `${year}-${month}-${day} ${hour}:${minute}:${second}`
}

/**
 * 清除所有模拟交易数据
 */
function clearAllData() {
  try {
    wx.removeStorageSync(STORAGE_KEYS.SIMULATION_ACCOUNT)
    wx.removeStorageSync(STORAGE_KEYS.SIMULATION_POSITIONS)
    wx.removeStorageSync(STORAGE_KEYS.SIMULATION_TRADE_HISTORY)
    return true
  } catch (e) {
    console.error('清除模拟交易数据失败', e)
    return false
  }
}

/**
 * 一次性修正旧版示例账户。
 * 旧种子用「初始资金 - 持仓市值」倒推现金，导致总资产恒为 100000，
 * 与显示的收益（-52）口径矛盾。仅当账户/持仓/历史都还是旧示例数据时才重建，
 * 用户产生过交易或行情刷新后不会命中。
 */
function _migrateLegacySample() {
  const account = getAccount()
  const positions = getPositions()
  const history = getTradeHistory()

  const isLegacyAccount =
    account.balance === 94542 &&
    account.totalAssets === 100000 &&
    account.profit === -52 &&
    account.profitRate === -0.05
  const isSeedPositions =
    positions.length === 2 &&
    positions.some(p => p.etf_code === '510300' && p.quantity === 1000 && p.cost_price === 4.12) &&
    positions.some(p => p.etf_code === '510050' && p.quantity === 500 && p.cost_price === 2.78)
  const isSeedHistory =
    history.length === 5 &&
    history.some(h => h.code === '512000' && h.direction === 'sell' && h.profit === 28)

  if (isLegacyAccount && isSeedPositions && isSeedHistory) {
    initSampleData()
    return true
  }
  return false
}

/**
 * 按需初始化：账户数据不存在时播种示例数据（覆盖 App.onLaunch 未重新触发的场景，
 * 如开发者工具清缓存后热重载），已存在则不动用户数据
 */
function ensureInitialized() {
  try {
    const hasAccount = wx.getStorageSync(STORAGE_KEYS.SIMULATION_ACCOUNT)
    if (!hasAccount) {
      initSampleData()
      return true
    }
    if (_migrateLegacySample()) {
      return true
    }
  } catch (e) {
    console.error('检查模拟账户失败', e)
  }
  return false
}

/**
 * 初始化示例数据（初始资金 100,000，账户口径自洽）
 */
function initSampleData() {
  // 定义持仓配置（现价与成本略有差异，用于展示盈亏）
  const positions = [
    { etf_code: '510300', etf_name: '沪深300ETF', quantity: 1000, cost_price: 4.12, current_price: 4.06, price_source: 'trade' },
    { etf_code: '510050', etf_name: '上证50ETF', quantity: 500, cost_price: 2.78, current_price: 2.796, price_source: 'trade' }
  ]

  // 构建交易历史（买入交易 profit 为 0，卖出交易记录已实现盈亏）
  const now = Date.now()
  const history = [
    { id: now - 1000, code: '510300', name: '沪深300ETF', direction: 'buy', quantity: 1000, price: 4.12, amount: 4120, profit: 0, time: '2024-01-15 10:30:25' },
    { id: now - 2000, code: '510050', name: '上证50ETF', direction: 'buy', quantity: 500, price: 2.78, amount: 1390, profit: 0, time: '2024-01-14 14:20:18' },
    { id: now - 3000, code: '159915', name: '创业板ETF', direction: 'sell', quantity: 200, price: 2.50, amount: 500, profit: 10, time: '2024-01-12 09:45:33' },
    { id: now - 4000, code: '159915', name: '创业板ETF', direction: 'buy', quantity: 200, price: 2.45, amount: 490, profit: 0, time: '2024-01-11 11:15:42' }
  ]

  // 现金 = 初始资金 - 历次买入 + 历次卖出，与交易记录、当前持仓三者自洽。
  // 不能用「初始资金 - 持仓市值」倒推：那样收益与总资产口径会矛盾；
  // 也不能只减当前持仓成本：会漏掉示例中已卖出 159915 的已实现盈亏。
  let totalBought = 0
  let totalSold = 0
  history.forEach(item => {
    const amount = Number(item.amount) || 0
    if (item.direction === 'buy') totalBought += amount
    else totalSold += amount
  })
  const account = {
    balance: _round2(INITIAL_CAPITAL - totalBought + totalSold),
    profit: 0,
    profitRate: 0,
    totalAssets: INITIAL_CAPITAL
  }
  // 统一按「余额 + 持仓市值」重算总资产与盈亏，与交易/刷新行情后的口径完全一致
  updateAccountProfit(positions, account)

  saveAccount(account)
  savePositions(positions)
  saveTradeHistory(history)
}

module.exports = {
  getAccount,
  saveAccount,
  getPositions,
  savePositions,
  getTradeHistory,
  saveTradeHistory,
  buyETF,
  sellETF,
  updateCurrentPrices,
  getPosition,
  clearAllData,
  initSampleData,
  ensureInitialized,
  updateAccountProfit
}
