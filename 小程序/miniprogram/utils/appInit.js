// 应用启动时初始化数据

const simulationStorage = require('../pages/simulation/simulationStorage.js')

// 存储键名常量
const STORAGE_KEYS = {
  USER_INFO: 'userInfo',
  FAVORITES: 'favorites',
  TRADE_HISTORY: 'tradeHistory',
  LEARNING_PROGRESS: 'learningProgress',
  SIMULATION_ACCOUNT: 'simulationAccount',
  SIMULATION_POSITIONS: 'simulationPositions',
  SIMULATION_TRADE_HISTORY: 'simulationTradeHistory'
}

/**
 * 获取用户信息（从本地存储）
 */
function getUserInfo() {
  try {
    const userInfo = wx.getStorageSync(STORAGE_KEYS.USER_INFO)
    return userInfo || null
  } catch (e) {
    return null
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
 * 清除所有用户数据
 */
function clearAllData() {
  try {
    wx.clearStorageSync()
    return true
  } catch (e) {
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

/**
 * 初始化应用数据
 * 检查本地存储是否有数据，如果没有则初始化示例数据
 * 注意：不播种假收藏/假学习进度/假交易历史——计数与列表必须反映用户真实操作
 */
function initAppData() {
  // 初始化用户信息
  if (!hasLocalData()) {
    console.log('首次使用，初始化示例数据...')

    // 初始化用户信息（邮箱/手机号留空，由用户自行填写）
    const defaultUserInfo = {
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
    saveUserInfo(defaultUserInfo)

    console.log('示例数据初始化完成')
  }

  // 模拟交易数据统一由 simulationStorage.initSampleData 播种（初始资金 10 万，账户口径自洽）
  try {
    const hasSimAccount = wx.getStorageSync(STORAGE_KEYS.SIMULATION_ACCOUNT)
    if (!hasSimAccount) {
      simulationStorage.initSampleData()
    }
  } catch (e) {
    console.error('初始化模拟交易数据失败', e)
  }
}

/**
 * 重置应用数据
 * 清除所有本地存储数据后重新初始化
 */
function resetAppData() {
  clearAllData()
  initAppData()
}

module.exports = {
  initAppData,
  resetAppData
}
