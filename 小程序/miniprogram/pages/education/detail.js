const app = getApp()
const storage = require('../../utils/storage.js')
const educationFallback = require('../../utils/educationFallback.js')

Page({
  data: {
    detail: null,
    isLoading: true,
    loadError: ''
  },

  onLoad: function (options) {
    const id = options.id
    if (id) {
      this.loadDetail(id)
    } else {
      this.setData({ isLoading: false, loadError: '缺少文章ID' })
    }
  },

  loadDetail: function (id) {
    this.setData({ isLoading: true })

    app.request({
      url: '/education/detail/' + id,
      method: 'GET',
      data: {}
    }).then((detail) => {
      if (!detail) {
        throw new Error('内容不存在')
      }
      this._applyDetail(detail)
    }).catch((err) => {
      console.warn('教育详情接口不可用，使用本地兜底:', err && err.message)
      // 网络失败用本地 10 篇 mock 兜底；接口明确 404 则显示错误态
      if (err && err.statusCode === 404) {
        this.setData({ isLoading: false, detail: null, loadError: '内容不存在' })
        return
      }
      const fallback = educationFallback.MOCK_EDUCATION_DETAILS[String(id)]
      if (fallback) {
        this._applyDetail(fallback)
      } else {
        this.setData({ isLoading: false, detail: null, loadError: '内容不存在' })
      }
    })
  },

  _applyDetail: function (detail) {
    this.setData({
      detail: detail,
      isLoading: false,
      loadError: ''
    })

    // 学习进度落库：看完即记为已完成
    try {
      const progressList = storage.getLearningProgress()
      const existingIndex = progressList.findIndex(item => String(item.id) === String(detail.id))
      const entry = {
        id: detail.id,
        title: detail.title,
        category: detail.category,
        progress: 100,
        time: this.formatNow()
      }
      if (existingIndex >= 0) {
        progressList[existingIndex] = entry
      } else {
        progressList.push(entry)
      }
      storage.saveLearningProgress(progressList)
    } catch (err) {
      console.warn('保存学习进度失败:', err)
    }
  },

  formatNow: function () {
    const now = new Date()
    const year = now.getFullYear()
    const month = String(now.getMonth() + 1).padStart(2, '0')
    const day = String(now.getDate()).padStart(2, '0')
    return `${year}-${month}-${day}`
  }
})
