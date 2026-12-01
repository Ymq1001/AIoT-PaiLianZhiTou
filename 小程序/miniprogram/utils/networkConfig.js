const STORAGE_KEY = 'backendBaseUrl'
const DEFAULT_BASE_URL = 'http://127.0.0.1:5000/api'

function normalizeBaseUrl(baseUrl) {
  return String(baseUrl || '').trim().replace(/\/+$/, '')
}

function getConfiguredBaseUrl() {
  try {
    const storedBaseUrl = wx.getStorageSync(STORAGE_KEY)
    if (typeof storedBaseUrl === 'string' && storedBaseUrl.trim()) {
      return normalizeBaseUrl(storedBaseUrl)
    }
  } catch (error) {
    console.warn('Failed to read backendBaseUrl from storage:', error)
  }

  return DEFAULT_BASE_URL
}

function setConfiguredBaseUrl(baseUrl) {
  const normalized = normalizeBaseUrl(baseUrl)
  if (!normalized) {
    return false
  }
  try {
    wx.setStorageSync(STORAGE_KEY, normalized)
    return true
  } catch (error) {
    console.warn('Failed to save backendBaseUrl to storage:', error)
    return false
  }
}

module.exports = {
  STORAGE_KEY,
  DEFAULT_BASE_URL,
  getConfiguredBaseUrl,
  setConfiguredBaseUrl,
  normalizeBaseUrl
}
