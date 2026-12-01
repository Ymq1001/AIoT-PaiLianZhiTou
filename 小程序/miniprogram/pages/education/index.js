const app = getApp()
const educationFallback = require('../../utils/educationFallback.js')

// 后端类别 → 展示字段映射
const CATEGORY_META = {
  '基础知识': { icon: '基础', difficulty: '入门' },
  '投资策略': { icon: '策略', difficulty: '进阶' },
  '风险教育': { icon: '风险', difficulty: '必读' }
}

// 图标文本 → emoji（WXML 不支持函数调用，统一在 JS 里预计算）
const ICON_EMOJI = {
  '基础': '📚',
  '策略': '🎯',
  '风险': '🛡️',
  '其他': '📖'
}

Page({
  data: {
    activeCategory: 'all',
    educationList: [],
    filteredList: [],
    isLoading: true,
    fromFallback: false
  },

  onLoad: function () {
    this.loadEducationList()
  },

  onShow: function () {
    // 首次显示由 onLoad 加载，避免双重请求
    if (this._loaded) {
      this.loadEducationList()
    }
  },

  loadEducationList: function () {
    this.setData({ isLoading: true })

    app.request({
      url: '/education/list',
      method: 'GET',
      data: {}
    }).then((list) => {
      // 后端为准（6 篇），本地 meta 补齐展示字段
      const educationList = (list || []).map(item => {
        const meta = CATEGORY_META[item.category] || { icon: '其他', difficulty: '入门' }
        return {
          id: item.id,
          title: item.title,
          category: item.category,
          icon: meta.icon,
          description: item.duration || '',
          difficulty: meta.difficulty
        }
      })
      this._applyList(educationList, false)
    }).catch((err) => {
      console.warn('教育列表接口不可用，使用本地兜底数据:', err && err.message)
      this._applyList(educationFallback.MOCK_EDUCATION_LIST, true)
    })
  },

  _applyList: function (educationList, fromFallback) {
    // 统一补齐图标：后端映射值和离线兜底值都可能只有「基础/策略/风险」文本
    const normalizedList = (educationList || []).map(item => ({
      ...item,
      icon: ICON_EMOJI[item.icon] || item.icon || '📖'
    }))
    const activeCategory = this.data.activeCategory
    const filtered = this._filterByCategory(normalizedList, activeCategory)
    this._loaded = true
    this.setData({
      educationList: normalizedList,
      filteredList: filtered,
      isLoading: false,
      fromFallback: fromFallback
    })
  },

  _filterByCategory: function (list, category) {
    const categoryMap = {
      'basic': '基础知识',
      'strategy': '投资策略',
      'risk': '风险教育'
    }
    if (category === 'all') {
      return list
    }
    return list.filter(item => item.category === categoryMap[category])
  },

  setCategory: function (e) {
    const category = e.currentTarget.dataset.category
    this.setData({
      activeCategory: category,
      filteredList: this._filterByCategory(this.data.educationList, category)
    })
  },

  getIcon: function (category) {
    const icons = {
      '基础知识': '基础',
      '投资策略': '策略',
      '风险教育': '风险'
    }
    return icons[category] || '其他'
  },

  getIconEmoji: function (category) {
    const icons = {
      '基础知识': '📚',
      '投资策略': '🎯',
      '风险教育': '🛡️'
    }
    return icons[category] || '📖'
  },

  getDifficultyText: function (difficulty) {
    const texts = {
      '入门': '入门',
      '进阶': '进阶',
      '重要': '必读'
    }
    return texts[difficulty] || difficulty
  },

  goToDetail: function (e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({
      url: `/pages/education/detail?id=${id}`
    })
  },

  goToQA: function () {
    wx.navigateTo({
      url: '/pages/qa/index'
    })
  }
})
