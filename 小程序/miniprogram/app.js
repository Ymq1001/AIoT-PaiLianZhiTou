const appInit = require('./utils/appInit.js')
const networkConfig = require('./utils/networkConfig.js')

App({
  onLaunch: function () {
    console.log('ETF智能投顾小程序启动')

    // 初始化应用数据
    appInit.initAppData()

    // 从本地存储读取之前保存的 openid
    const storedOpenid = wx.getStorageSync('openid')
    if (storedOpenid) {
      this.globalData.openid = storedOpenid
    }

    // 尝试通过 wx.login 换取真实 openid（未配置后端密钥时自动回退 local_user）
    this.resolveOpenid()
  },

  resolveOpenid: function () {
    wx.login({
      success: (res) => {
        if (!res.code) {
          this.fallbackOpenid()
          return
        }
        this.request({
          url: '/user/auth/openid',
          method: 'POST',
          data: { code: res.code }
        }).then((data) => {
          if (data && data.openid) {
            this.globalData.openid = data.openid
            try {
              wx.setStorageSync('openid', data.openid)
            } catch (e) {
              console.warn('保存openid失败', e)
            }
            console.log('已通过wx.login获取openid:', data.openid)
          } else {
            this.fallbackOpenid()
          }
        }).catch(() => {
          console.warn('后端未启动或不可达，openid 回退为 local_user（不影响本地功能）')
          this.fallbackOpenid()
        })
      },
      fail: () => {
        this.fallbackOpenid()
      }
    })
  },

  fallbackOpenid: function () {
    if (!this.globalData.openid || this.globalData.openid === '') {
      this.globalData.openid = 'local_user'
    }
  },

  globalData: {
    userInfo: null,
    openid: '',
    riskPreference: 2,
    baseUrl: networkConfig.getConfiguredBaseUrl()
  },

  request: function(options) {
    const { url, method = 'GET', data = {}, header = {} } = options

    return new Promise((resolve, reject) => {
      wx.request({
        url: this.globalData.baseUrl + url,
        method: method,
        data: data,
        header: {
          'content-type': 'application/json',
          ...header
        },
        success: (res) => {
          // 统一检查 HTTP 状态码，避免把 500 等错误页当成正常响应
          if (res.statusCode >= 400) {
            const error = new Error((res.data && res.data.message) || '请求失败')
            error.statusCode = res.statusCode
            error.code = res.data && res.data.code
            reject(error)
            return
          }
          if (res.data && res.data.code === 200) {
            resolve(res.data.data)
          } else {
            const error = new Error((res.data && res.data.message) || '请求失败')
            error.code = res.data && res.data.code
            reject(error)
          }
        },
        fail: (err) => {
          // 统一 reject Error 对象，方便调用方统一读取 err.message
          const error = err instanceof Error ? err : new Error(err.errMsg || '网络请求失败')
          error.errMsg = err.errMsg
          reject(error)
        }
      })
    })
  }
})
