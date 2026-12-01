const app = getApp()
const storage = require('../../../utils/storage.js')
const educationFallback = require('../../../utils/educationFallback.js')

Page({
  data: {
    learningList: [],
    completedCount: 0,
    totalCount: 0,
    progressPercent: 0,
    totalTime: '0分钟',
    levelName: '新手'
  },

  onLoad: function () {
    this.loadLearning()
  },

  onShow: function () {
    // 首次显示由 onLoad 加载，避免双重加载
    if (this._loaded) {
      this.loadLearning()
    }
  },

  loadLearning: function () {
    // 文章列表以后端为准；进度来自本地学习记录
    app.request({
      url: '/education/list',
      method: 'GET',
      data: {}
    }).then((list) => {
      this._buildLearning(list || [])
    }).catch((err) => {
      console.warn('教育列表接口不可用，使用本地兜底:', err && err.message)
      this._buildLearning(educationFallback.MOCK_EDUCATION_LIST)
    })
  },

  _buildLearning: function (articleList) {
    const progressList = storage.getLearningProgress()
    const progressMap = {}
    progressList.forEach(item => {
      progressMap[String(item.id)] = item
    })

    // 展示完整课程目录：有进度记录用记录值，未学的课程 0% 进度、「未开始」
    const learningList = (articleList || []).map(item => {
      const record = progressMap[String(item.id)]
      const progress = record ? (record.progress || 0) : 0
      return {
        id: item.id,
        title: item.title,
        category: item.category || '基础知识',
        icon: this.getIconEmoji(item.category),
        progress: progress,
        time: record ? (record.time || '') : '未开始',
        progressText: progress + '%'
      }
    })

    // 已学完的课程排前面，其余保持目录顺序
    learningList.sort((a, b) => {
      const aDone = a.progress === 100 ? 0 : 1
      const bDone = b.progress === 100 ? 0 : 1
      return aDone - bDone
    })

    const completed = learningList.filter(item => item.progress === 100).length
    const total = learningList.length
    const progress = total > 0 ? Math.round((completed / total) * 100) : 0
    const totalMinutes = completed * 25 // 每门课程约25分钟
    const hours = Math.floor(totalMinutes / 60)
    const minutes = totalMinutes % 60
    const totalTime = hours > 0 ? `${hours}小时${minutes}分钟` : `${minutes}分钟`

    // 等级阈值适配 6 篇课程目录（离线兜底 10 篇时同样适用）
    let levelName = '新手'
    if (completed >= 5) levelName = '初级投资者'
    else if (completed >= 3) levelName = '入门投资者'

    this._loaded = true
    this.setData({
      learningList: learningList,
      completedCount: completed,
      totalCount: total,
      progressPercent: progress,
      totalTime: totalTime,
      levelName: levelName
    })
  },

  getIconEmoji: function (category) {
    const icons = {
      '基础知识': '📚',
      '投资策略': '🎯',
      '风险教育': '🛡️'
    }
    return icons[category] || '📖'
  },

  goToDetail: function (e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({
      url: `/pages/education/detail?id=${id}`
    })
  },

  goToEducation: function () {
    wx.switchTab({
      url: '/pages/education/index'
    })
  }
})
