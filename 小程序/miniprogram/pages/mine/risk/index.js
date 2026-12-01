const app = getApp()
const storage = require('../../../utils/storage.js')

// 8 题 × 4 选项，每题选项分 1-4，总分 8-32
const QUESTIONS = [
  {
    id: 1,
    title: '您的投资目标更接近以下哪种？',
    options: [
      { text: '保住本金，略有收益', score: 1 },
      { text: '稳健增值，可接受小幅波动', score: 2 },
      { text: '追求较高收益，能承受一定波动', score: 3 },
      { text: '追求高收益，能承受大幅波动', score: 4 }
    ]
  },
  {
    id: 2,
    title: '您计划的投资期限是？',
    options: [
      { text: '1年以内', score: 1 },
      { text: '1-3年', score: 2 },
      { text: '3-5年', score: 3 },
      { text: '5年以上', score: 4 }
    ]
  },
  {
    id: 3,
    title: '如果持仓短期内下跌20%，您会怎么做？',
    options: [
      { text: '立即全部卖出，避免更大损失', score: 1 },
      { text: '卖出部分，降低仓位', score: 2 },
      { text: '继续持有，等待回升', score: 3 },
      { text: '逢低加仓，摊低成本', score: 4 }
    ]
  },
  {
    id: 4,
    title: '您的投资经验是？',
    options: [
      { text: '几乎没有投资经验', score: 1 },
      { text: '买过货币基金/银行理财', score: 2 },
      { text: '投资过股票或基金1-3年', score: 3 },
      { text: '投资经验丰富（3年以上）', score: 4 }
    ]
  },
  {
    id: 5,
    title: '您用于投资的资金占家庭资产的比例是？',
    options: [
      { text: '10%以下', score: 1 },
      { text: '10%-30%', score: 2 },
      { text: '30%-50%', score: 3 },
      { text: '50%以上', score: 4 }
    ]
  },
  {
    id: 6,
    title: '您能接受的最大年度亏损幅度是？',
    options: [
      { text: '5%以内', score: 1 },
      { text: '5%-10%', score: 2 },
      { text: '10%-20%', score: 3 },
      { text: '20%以上', score: 4 }
    ]
  },
  {
    id: 7,
    title: '面对市场波动，您的情绪通常是？',
    options: [
      { text: '非常焦虑，难以入睡', score: 1 },
      { text: '有些担心，但能保持理性', score: 2 },
      { text: '比较平静，认为是正常现象', score: 3 },
      { text: '兴奋，觉得是投资机会', score: 4 }
    ]
  },
  {
    id: 8,
    title: '您更偏好哪种投资风格？',
    options: [
      { text: '以稳健收益为主', score: 1 },
      { text: '稳健为主，适当进取', score: 2 },
      { text: '进取为主，兼顾稳健', score: 3 },
      { text: '激进进取，追求高弹性', score: 4 }
    ]
  }
]

const LEVEL_META = {
  1: { label: '保守型', riskLevel: '保守型', desc: '适合低波动、高流动性的宽基ETF，注重本金安全。' },
  2: { label: '稳健型', riskLevel: '稳健型', desc: '适合以宽基ETF为主，适当配置行业ETF，控制整体波动。' },
  3: { label: '积极型', riskLevel: '积极型', desc: '可配置更多行业/主题ETF，追求更高收益并承担相应波动。' },
  4: { label: '激进型', riskLevel: '激进型', desc: '可参与高弹性品种，但需严格控制仓位与风险。' }
}

Page({
  data: {
    questions: QUESTIONS,
    answers: {}, // questionId -> optionIndex
    result: null, // { score, level, meta }
    isSubmitting: false
  },

  selectOption: function (e) {
    const questionId = e.currentTarget.dataset.questionId
    const optionIndex = e.currentTarget.dataset.optionIndex
    this.setData({
      [`answers.${questionId}`]: optionIndex
    })
  },

  allAnswered: function () {
    return QUESTIONS.every(q => this.data.answers[q.id] !== undefined)
  },

  submitAssessment: function () {
    if (this.data.isSubmitting) {
      return
    }
    if (!this.allAnswered()) {
      wx.showToast({ title: '请先完成全部题目', icon: 'none' })
      return
    }

    // 计分：8-32 分映射 1保守 / 2稳健 / 3积极 / 4激进
    let totalScore = 0
    QUESTIONS.forEach(q => {
      const optionIndex = this.data.answers[q.id]
      totalScore += q.options[optionIndex].score
    })
    let level = 2
    if (totalScore <= 13) level = 1
    else if (totalScore <= 19) level = 2
    else if (totalScore <= 25) level = 3
    else level = 4

    this.setData({ isSubmitting: true })
    wx.showLoading({ title: '提交中...' })

    const openid = app.globalData.openid || 'local_user'
    app.request({
      url: '/user/risk',
      method: 'POST',
      data: {
        openid: openid,
        risk_preference: level
      }
    }).then(() => {
      wx.hideLoading()
      // 同步本地档案风险等级
      const userInfo = storage.getUserInfo()
      userInfo.riskLevel = LEVEL_META[level].riskLevel
      storage.saveUserInfo(userInfo)
      app.globalData.riskPreference = level

      this.setData({
        isSubmitting: false,
        result: {
          score: totalScore,
          level: level,
          meta: LEVEL_META[level]
        }
      })
    }).catch((err) => {
      wx.hideLoading()
      this.setData({ isSubmitting: false })
      // 后端不可达：结果仍展示，但提示未同步
      const userInfo = storage.getUserInfo()
      userInfo.riskLevel = LEVEL_META[level].riskLevel
      storage.saveUserInfo(userInfo)
      app.globalData.riskPreference = level

      this.setData({
        result: {
          score: totalScore,
          level: level,
          meta: LEVEL_META[level],
          synced: false
        }
      })
      wx.showToast({
        title: '结果已生成（服务器暂不可用，未同步）',
        icon: 'none',
        duration: 2500
      })
    })
  },

  retake: function () {
    this.setData({
      answers: {},
      result: null
    })
  },

  goBack: function () {
    wx.navigateBack()
  }
})
