const app = getApp()

Page({
  data: {
    activeTab: 'all',
    filterForm: {
      minScale: '',
      maxFee: ''
    },
    etfList: [],
    sortBy: 'score',
    originalList: [],
    isDemo: true // 筛选数据为演示数据，页面展示标识
  },

  onLoad: function (options) {
    if (options.type) {
      this.setData({
        activeTab: options.type === '宽基' ? 'wide' : 'industry'
      })
    }
    this.loadETFList()
  },

  setTab: function (e) {
    const tab = e.currentTarget.dataset.tab
    this.setData({ activeTab: tab })
    this.applyFilterAndSort()
  },

  loadETFList: function () {
    const mockETFList = [
      { 
        code: '510300', 
        name: '沪深300ETF', 
        price: 4.12, 
        change: 0.68, 
        changeRate: 1.68,
        type: '宽基指数',
        scale: 2560000,
        fee: 0.60,
        risk: '中风险',
        score: 85
      },
      { 
        code: '510050', 
        name: '上证50ETF', 
        price: 2.78, 
        change: 0.13, 
        changeRate: 4.91,
        type: '宽基指数',
        scale: 1850000,
        fee: 0.60,
        risk: '中风险',
        score: 82
      },
      { 
        code: '159915', 
        name: '创业板ETF易方达', 
        price: 2.35, 
        change: -0.05, 
        changeRate: -2.08,
        type: '宽基指数',
        scale: 1250000,
        fee: 0.50,
        risk: '中高风险',
        score: 78
      },
      { 
        code: '512000', 
        name: '证券ETF', 
        price: 1.22, 
        change: 0.04, 
        changeRate: 3.39,
        type: '行业指数',
        scale: 580000,
        fee: 0.50,
        risk: '高风险',
        score: 72
      },
      { 
        code: '515050', 
        name: '5G通信ETF', 
        price: 1.18, 
        change: -0.02, 
        changeRate: -1.67,
        type: '主题指数',
        scale: 420000,
        fee: 0.45,
        risk: '高风险',
        score: 68
      },
      {
        code: '512660',
        name: '军工ETF',
        price: 1.25,
        change: 0.06,
        changeRate: 5.04,
        type: '行业指数',
        scale: 650000,
        fee: 0.50,
        risk: '高风险',
        score: 70
      },
      { 
        code: '515000',
        name: '科技ETF',
        price: 0.925,
        change: -0.04,
        changeRate: -4.05,
        type: '主题指数',
        scale: 680000,
        fee: 0.50,
        risk: '高风险',
        score: 70
      },
      { 
        code: '159928', 
        name: '消费ETF', 
        price: 5.68, 
        change: 0.12, 
        changeRate: 2.16,
        type: '行业指数',
        scale: 520000,
        fee: 0.60,
        risk: '中高风险',
        score: 75
      },
      { 
        code: '510880', 
        name: '红利ETF', 
        price: 2.56, 
        change: 0.08, 
        changeRate: 3.22,
        type: '宽基指数',
        scale: 980000,
        fee: 0.50,
        risk: '中风险',
        score: 80
      },
      { 
        code: '159901', 
        name: '深证100ETF', 
        price: 4.85, 
        change: 0.15, 
        changeRate: 3.19,
        type: '宽基指数',
        scale: 720000,
        fee: 0.50,
        risk: '中高风险',
        score: 76
      },
      { 
        code: '513100',
        name: '纳指ETF',
        price: 2.158,
        change: -0.07,
        changeRate: -3.19,
        type: '海外指数',
        scale: 380000,
        fee: 0.80,
        risk: '高风险',
        score: 73
      },
      {
        code: '512880',
        name: '证券ETF',
        price: 1.01,
        change: -0.01,
        changeRate: -1.17,
        type: '行业指数',
        scale: 480000,
        fee: 0.50,
        risk: '中风险',
        score: 71
      },
      {
        code: '512760',
        name: '半导体ETF',
        price: 1.25,
        change: 0.06,
        changeRate: 5.04,
        type: '行业指数',
        scale: 2106000,
        fee: 0.50,
        risk: '高风险',
        score: 76
      },
      {
        code: '513050',
        name: '中概互联ETF',
        price: 1.28,
        change: 0.05,
        changeRate: 4.03,
        type: '行业指数',
        scale: 1504000,
        fee: 0.60,
        risk: '中高风险',
        score: 74
      },
      {
        code: '510500',
        name: '中证500ETF',
        price: 2.85,
        change: 0.09,
        changeRate: 3.22,
        type: '宽基指数',
        scale: 2809000,
        fee: 0.50,
        risk: '中风险',
        score: 79
      },
      {
        code: '512480',
        name: '生物医药ETF',
        price: 1.22,
        change: 0.04,
        changeRate: 3.39,
        type: '行业指数',
        scale: 1657000,
        fee: 0.50,
        risk: '中高风险',
        score: 69
      }
    ]

    const formattedList = mockETFList.map(item => {
      return {
        ...item,
        scale_str: item.scale ? (item.scale / 10000).toFixed(0) + '亿' : '--'
      }
    })

    this.setData({
      etfList: formattedList,
      originalList: formattedList
    })

    this.applyFilterAndSort()
  },

  onMinScaleInput: function (e) {
    this.setData({
      'filterForm.minScale': e.detail.value
    })
  },

  onMaxFeeInput: function (e) {
    this.setData({
      'filterForm.maxFee': e.detail.value
    })
  },

  applyFilter: function () {
    this.applyFilterAndSort()
    wx.showToast({
      title: '筛选完成',
      icon: 'success',
      duration: 1500
    })
  },

  applyFilterAndSort: function () {
    let result = [...this.data.originalList]

    const { activeTab, filterForm, sortBy } = this.data

    if (activeTab === 'wide') {
      result = result.filter(item => item.type === '宽基指数')
    } else if (activeTab === 'industry') {
      result = result.filter(item => item.type === '行业指数' || item.type === '主题指数')
    }

    if (filterForm.minScale) {
      const minScale = parseFloat(filterForm.minScale) * 10000
      result = result.filter(item => item.scale >= minScale)
    }

    if (filterForm.maxFee) {
      const maxFee = parseFloat(filterForm.maxFee)
      result = result.filter(item => item.fee <= maxFee)
    }

    if (sortBy === 'score') {
      result.sort((a, b) => b.score - a.score)
    } else {
      result.sort((a, b) => b.scale - a.scale)
    }

    this.setData({
      etfList: result
    })
  },

  toggleSort: function () {
    const newSort = this.data.sortBy === 'score' ? 'scale' : 'score'
    this.setData({
      sortBy: newSort
    })
    this.applyFilterAndSort()
    wx.showToast({
      title: '按' + (newSort === 'score' ? '评分' : '规模') + '排序',
      icon: 'none',
      duration: 1500
    })
  },

  goToDetail: function (e) {
    const code = e.currentTarget.dataset.code
    wx.navigateTo({
      url: `/pages/etf/detail?code=${code}`
    })
  },

  goToTrade: function (e) {
    const code = e.currentTarget.dataset.code
    const name = e.currentTarget.dataset.name
    const price = e.currentTarget.dataset.price
    // 价格转字符串传参，避免浮点精度问题
    const priceStr = Number(price).toFixed(2)
    wx.navigateTo({
      url: `/pages/simulation/trade?code=${code}&name=${encodeURIComponent(name)}&price=${priceStr}`
    })
  }
})