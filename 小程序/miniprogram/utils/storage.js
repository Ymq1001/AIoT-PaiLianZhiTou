// 本地存储工具类

// 存储键名常量
const STORAGE_KEYS = {
  USER_INFO: 'userInfo',
  FAVORITES: 'favorites',
  TRADE_HISTORY: 'tradeHistory',
  LEARNING_PROGRESS: 'learningProgress'
}

// 默认用户信息（邮箱/手机号留空，避免掩码值卡死表单校验）
const DEFAULT_USER_INFO = {
  nickname: 'ETF投资者',
  avatar: '投',
  level: '初级投资者',
  registerDate: '2024-01-15',
  riskLevel: '稳健型',
  email: '',
  phone: '',
  investmentGoal: '资产增值',
  investmentTerm: '1-3年',
  availableFunds: '100,000元',
  experience: '1-3年'
}

// 默认统计数据
const DEFAULT_STATS = {
  totalAssets: '105,680',
  profitRate: '+5.68',
  tradeCount: 28,
  holdCount: 5
}

/**
 * 获取用户信息（从本地存储）
 */
function getUserInfo() {
  try {
    const userInfo = wx.getStorageSync(STORAGE_KEYS.USER_INFO)
    return userInfo || DEFAULT_USER_INFO
  } catch (e) {
    console.error('获取用户信息失败', e)
    return DEFAULT_USER_INFO
  }
}

/**
 * 保存用户信息（到本地存储）
 */
function saveUserInfo(userInfo) {
  try {
    wx.setStorageSync(STORAGE_KEYS.USER_INFO, userInfo)
    return true
  } catch (e) {
    console.error('保存用户信息失败', e)
    return false
  }
}

/**
 * 获取统计数据
 */
function getStats() {
  try {
    const stats = wx.getStorageSync('userStats')
    return stats || DEFAULT_STATS
  } catch (e) {
    console.error('获取统计数据失败', e)
    return DEFAULT_STATS
  }
}

/**
 * 保存统计数据
 */
function saveStats(stats) {
  try {
    wx.setStorageSync('userStats', stats)
    return true
  } catch (e) {
    console.error('保存统计数据失败', e)
    return false
  }
}

/**
 * 获取收藏列表
 */
function getFavorites() {
  try {
    const favorites = wx.getStorageSync(STORAGE_KEYS.FAVORITES)
    return favorites || []
  } catch (e) {
    console.error('获取收藏列表失败', e)
    return []
  }
}

/**
 * 保存收藏列表
 */
function saveFavorites(favorites) {
  try {
    wx.setStorageSync(STORAGE_KEYS.FAVORITES, favorites)
    return true
  } catch (e) {
    console.error('保存收藏列表失败', e)
    return false
  }
}

/**
 * 获取交易历史
 */
function getTradeHistory() {
  try {
    const history = wx.getStorageSync(STORAGE_KEYS.TRADE_HISTORY)
    return history || []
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
    wx.setStorageSync(STORAGE_KEYS.TRADE_HISTORY, history)
    return true
  } catch (e) {
    console.error('保存交易历史失败', e)
    return false
  }
}

/**
 * 获取学习进度
 */
function getLearningProgress() {
  try {
    const progress = wx.getStorageSync(STORAGE_KEYS.LEARNING_PROGRESS)
    return progress || []
  } catch (e) {
    console.error('获取学习进度失败', e)
    return []
  }
}

/**
 * 保存学习进度
 */
function saveLearningProgress(progress) {
  try {
    wx.setStorageSync(STORAGE_KEYS.LEARNING_PROGRESS, progress)
    return true
  } catch (e) {
    console.error('保存学习进度失败', e)
    return false
  }
}

/**
 * 清除所有用户数据
 */
function clearAllData() {
  try {
    wx.clearStorageSync()
    return true
  } catch (e) {
    console.error('清除数据失败', e)
    return false
  }
}

/**
 * 检查是否有本地数据
 */
function hasLocalData() {
  try {
    const userInfo = wx.getStorageSync(STORAGE_KEYS.USER_INFO)
    return !!userInfo
  } catch (e) {
    return false
  }
}

module.exports = {
  STORAGE_KEYS,
  DEFAULT_USER_INFO,
  DEFAULT_STATS,
  getUserInfo,
  saveUserInfo,
  getStats,
  saveStats,
  getFavorites,
  saveFavorites,
  getTradeHistory,
  saveTradeHistory,
  getLearningProgress,
  saveLearningProgress,
  clearAllData,
  hasLocalData
}