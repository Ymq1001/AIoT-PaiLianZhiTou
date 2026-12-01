const app = getApp()
const storage = require('../../utils/storage.js')

Page({
  data: {
    recommendList: [],
    newsList: [],
    newsLoading: false,
    riskLevel: '稳健型'
  },

  onLoad: function () {
    // 模拟数据测试模式
    this.loadRecommend()
    this.loadNews()
  },

  onShow: function () {
    // 风险测评/资料页更新后返回首页时，同步最新风险偏好
    const userInfo = storage.getUserInfo()
    const riskLevel = userInfo.riskLevel || '稳健型'
    if (riskLevel !== this.data.riskLevel) {
      this.setData({ riskLevel: riskLevel })
    }
  },

  loadRecommend: function () {
    // 模拟推荐数据
    const mockRecommend = [
      { 
        code: '510300', 
        name: '沪深300ETF', 
        price: 4.12, 
        change: 0.68, 
        changeRate: 1.68,
        type: '宽基指数',
        risk: '中风险',
        score: '85'
      },
      { 
        code: '510050', 
        name: '上证50ETF', 
        price: 2.78, 
        change: 0.13, 
        changeRate: 4.91,
        type: '宽基指数',
        risk: '中风险',
        score: '82'
      },
      { 
        code: '159915', 
        name: '创业板ETF易方达', 
        price: 2.35, 
        change: -0.05, 
        changeRate: -2.08,
        type: '宽基指数',
        risk: '中高风险',
        score: '78'
      },
      { 
        code: '512000', 
        name: '证券ETF', 
        price: 1.22, 
        change: 0.04, 
        changeRate: 3.39,
        type: '行业指数',
        risk: '高风险',
        score: '72'
      },
      { 
        code: '515050', 
        name: '5G通信ETF', 
        price: 1.18, 
        change: -0.02, 
        changeRate: -1.67,
        type: '主题指数',
        risk: '高风险',
        score: '68'
      }
    ]
    
    this.setData({
      recommendList: mockRecommend
    })
    
    // 实际API调用（注释掉）
    // app.request({
    //   url: '/etf/recommend',
    //   data: {
    //     risk_preference: app.globalData.riskPreference
    //   }
    // }).then(res => {
    //   this.setData({
    //     recommendList: res.slice(0, 5)
    //   })
    // }).catch(err => {
    //   console.error('加载推荐列表失败:', err)
    // })
  },

  // 获取新浪财经滚动新闻
  fetchSinaNews: function () {
    return new Promise((resolve, reject) => {
      wx.request({
        url: 'https://feed.mix.sina.com.cn/api/roll/get',
        method: 'GET',
        timeout: 6000,
        data: {
          pageid: '153',
          lid: '2516',
          num: 15,
          page: 1,
          callback: ''
        },
        success: (res) => {
          if (res.data && res.data.result && res.data.result.data) {
            resolve(res.data.result.data)
          } else if (res.data && res.data.data) {
            resolve(res.data.data)
          } else {
            reject(new Error('数据格式异常'))
          }
        },
        fail: (err) => {
          reject(err)
        }
      })
    })
  },

  // 获取同花顺财经新闻
  fetchTHSNews: function () {
    return new Promise((resolve, reject) => {
      wx.request({
        url: 'https://news.10jqka.com.cn/tapp/news/push/stock/',
        method: 'GET',
        timeout: 6000,
        data: {
          page: 1,
          tag: '',
          track: 'website',
          pageSize: 15
        },
        success: (res) => {
          if (res.data && res.data.data) {
            resolve(res.data.data)
          } else {
            reject(new Error('同花顺数据格式异常'))
          }
        },
        fail: (err) => {
          reject(err)
        }
      })
    })
  },

  // 获取东方财富新闻
  fetchEastMoneyNews: function () {
    return new Promise((resolve, reject) => {
      wx.request({
        url: 'https://np-anotice-stock.eastmoney.com/api/security/ann',
        method: 'GET',
        timeout: 6000,
        data: {
          sr: -1,
          page_size: 15,
          page_index: 1,
          ann_type: 'ALL',
          client_source: 'web'
        },
        success: (res) => {
          if (res.data && res.data.data) {
            resolve(res.data.data.list)
          } else {
            reject(new Error('东方财富数据格式异常'))
          }
        },
        fail: (err) => {
          reject(err)
        }
      })
    })
  },

  // 多个数据源并发竞速：取首个成功返回的数据（手写竞速，兼容老基础库，不用 Promise.any）
  fetchRealNews: function () {
    const fetchers = [
      { fetcher: () => this.fetchSinaNews(), source: '新浪财经', format: (d) => this.formatSinaNews(d, '新浪财经') },
      { fetcher: () => this.fetchTHSNews(), source: '同花顺', format: (d) => this.formatTHSNews(d, '同花顺') },
      { fetcher: () => this.fetchEastMoneyNews(), source: '东方财富', format: (d) => this.formatEastMoneyNews(d, '东方财富') }
    ]

    return new Promise((resolve, reject) => {
      let settled = false
      let pending = fetchers.length

      // 总时长上限：全部源都超时才算失败，避免 45s 白屏
      const capTimer = setTimeout(() => {
        if (!settled) {
          settled = true
          reject(new Error('所有数据源都超时'))
        }
      }, 7000)

      const finishWithError = (err) => {
        pending--
        if (pending === 0 && !settled) {
          settled = true
          clearTimeout(capTimer)
          reject(new Error('所有数据源都失败: ' + (err && err.message)))
        }
      }

      fetchers.forEach(({ fetcher, source, format }) => {
        fetcher().then(data => {
          if (settled) return
          const formatted = format(data)
          if (formatted.length > 0) {
            settled = true
            clearTimeout(capTimer)
            resolve({ data: formatted, source })
          } else {
            finishWithError(new Error(`${source} 格式化后无有效数据`))
          }
        }).catch(err => {
          if (!settled) {
            console.log(`${source} 获取失败:`, err && err.message)
          }
          finishWithError(err)
        })
      })
    })
  },

  // 格式化新浪新闻数据
  formatSinaNews: function (newsData, source) {
    return newsData.map((item, index) => ({
      id: Date.now() + index,
      title: item.title || item.wap_title || item.intro || '财经新闻',
      time: this.formatTime(item.ctime || item.create_time || item.update_time),
      tag: this.getTagFromTitle(item.title || item.wap_title || ''),
      source: source,
      url: item.url || item.wapurl || item.docurl || ''
    })).filter(item => item.title && item.title.length > 10)
  },

  // 格式化同花顺新闻数据
  formatTHSNews: function (newsData, source) {
    if (Array.isArray(newsData)) {
      return newsData.map((item, index) => ({
        id: Date.now() + index,
        title: item.title || item.news_title || '财经新闻',
        time: this.formatTime(item.publishtime || item.create_time),
        tag: this.getTagFromTitle(item.title || ''),
        source: source,
        url: item.url || item.link || ''
      })).filter(item => item.title && item.title.length > 10)
    }
    return []
  },

  // 格式化东方财富新闻数据
  formatEastMoneyNews: function (newsData, source) {
    if (Array.isArray(newsData)) {
      return newsData.map((item, index) => ({
        id: Date.now() + index,
        title: item.title || item.notice_title || '财经新闻',
        time: this.formatTime(item.publish_time || item.publish_dt),
        tag: this.getTagFromTitle(item.title || ''),
        source: source,
        url: item.doc_url || item.url || ''
      })).filter(item => item.title && item.title.length > 10)
    }
    return []
  },

  // 根据标题获取标签
  getTagFromTitle: function (title) {
    if (!title) return '资讯'
    
    const titleLower = title.toLowerCase()
    if (titleLower.includes('重磅') || titleLower.includes('突发') || titleLower.includes('紧急')) return '重磅'
    if (titleLower.includes('涨') || titleLower.includes('跌') || titleLower.includes('涨停') || titleLower.includes('跌停')) return '热'
    if (titleLower.includes('资金') || titleLower.includes('流入') || titleLower.includes('流出')) return '资金'
    if (titleLower.includes('政策') || titleLower.includes('央行') || titleLower.includes('证监会')) return '政策'
    if (titleLower.includes('研报') || titleLower.includes('分析') || titleLower.includes('策略')) return '研报'
    if (titleLower.includes('数据') || titleLower.includes('统计') || titleLower.includes('报告')) return '数据'
    return '资讯'
  },

  // 格式化时间
  formatTime: function (timestamp) {
    if (!timestamp) {
      const minutes = Math.floor(Math.random() * 30)
      return minutes === 0 ? '刚刚' : `${minutes}分钟前`
    }
    
    try {
      const now = Date.now()
      let diff
      
      if (typeof timestamp === 'string') {
        const date = new Date(timestamp)
        if (!isNaN(date.getTime())) {
          diff = now - date.getTime()
        } else {
          const ts = parseInt(timestamp)
          if (!isNaN(ts)) {
            diff = now - (ts.toString().length <= 10 ? ts * 1000 : ts)
          } else {
            return '刚刚'
          }
        }
      } else {
        // 数字时间戳：秒级（<1e12）先转毫秒，避免出现"20000天前"
        diff = now - (timestamp < 1e12 ? timestamp * 1000 : timestamp)
      }
      
      if (diff < 60000) return '刚刚'
      if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`
      if (diff < 86400000) return `${Math.floor(diff / 3600000)}小时前`
      return `${Math.floor(diff / 86400000)}天前`
    } catch (e) {
      return '刚刚'
    }
  },

  // 生成模拟真实新闻数据（备用）
  generateMockNews: function () {
    const tags = ['热', '重磅', '资金', '研报', '政策', '数据', '资讯']
    const sources = ['证券时报', '每日经济新闻', 'Wind资讯', '东方财富', '证券日报', '中国基金报', '上海证券报', '同花顺']
    const titles = [
      'A股三大指数集体高开，科技板块领涨',
      '央行宣布下调存款准备金率0.25个百分点',
      '新能源ETF资金净流入创近期新高',
      '券商看好下半年消费复苏行情',
      '半导体ETF连续三日获大额资金申购',
      '港股ETF互联互通额度扩容利好落地',
      '黄金ETF持仓量创年内新高',
      '公募ETF总规模突破3.5万亿元',
      '北向资金连续5日净流入，外资看好A股后市',
      '证监会发布ETF产品创新指引',
      '科创50ETF期权合约即将上市交易',
      'ESG主题ETF规模突破500亿元',
      '海外市场波动加剧，黄金ETF受追捧',
      '券商ETF份额创历史新高',
      'ETF互联互通机制持续优化',
      '行业ETF分化明显，新能源板块领涨'
    ]

    const newsList = []
    for (let i = 0; i < 8; i++) {
      const timeOffset = Math.floor(Math.random() * 180)
      let timeText = ''
      if (timeOffset < 60) {
        timeText = timeOffset === 0 ? '刚刚' : `${timeOffset}分钟前`
      } else {
        const hours = Math.floor(timeOffset / 60)
        timeText = `${hours}小时前`
      }

      newsList.push({
        id: Date.now() + i,
        title: titles[i % titles.length],
        time: timeText,
        tag: tags[Math.floor(Math.random() * tags.length)],
        source: sources[Math.floor(Math.random() * sources.length)],
        url: ''
      })
    }
    return newsList
  },

  loadNews: function () {
    // 先展示上次缓存的新闻，避免首屏空白
    const cached = this.getCachedNews()
    this.setData({
      newsList: cached.length > 0 ? cached.slice(0, 8) : this.data.newsList,
      newsLoading: cached.length === 0
    })

    // 获取真实新闻数据（并发竞速取首个成功源）
    this.fetchRealNews().then(({ data, source }) => {
      const newsList = data.slice(0, 8)
      this.setData({ newsList: newsList, newsLoading: false })
      this.saveCachedNews(newsList, source)
      console.log(`首页成功获取 ${data.length} 条来自 ${source} 的新闻`)
    }).catch(err => {
      console.log('所有API获取失败，使用模拟数据:', err && err.message)
      const mockNews = this.generateMockNews()
      this.setData({ newsList: mockNews, newsLoading: false })
      this.saveCachedNews(mockNews, '系统')
    })
  },

  getCachedNews: function () {
    try {
      const cached = wx.getStorageSync('finance_news')
      // 与 news 页共用同一缓存键，统一 JSON 字符串序列化
      if (typeof cached === 'string' && cached) {
        const parsed = JSON.parse(cached)
        return Array.isArray(parsed) ? parsed : []
      }
      return Array.isArray(cached) ? cached : []
    } catch (e) {
      return []
    }
  },

  saveCachedNews: function (list, source) {
    try {
      wx.setStorageSync('finance_news', JSON.stringify(list.slice(0, 8)))
      wx.setStorageSync('finance_news_time', Date.now())
      wx.setStorageSync('finance_news_source', source)
    } catch (e) {
      console.warn('新闻缓存保存失败', e)
    }
  },

  goToNewsDetail: function (e) {
    const id = e.currentTarget.dataset.id
    const newsItem = this.data.newsList.find(item => item.id === id)
    if (newsItem && newsItem.url) {
      // 如果有真实URL和标题，跳转到详情页并携带URL
      wx.navigateTo({
        url: `/pages/news/detail?id=${id}&url=${encodeURIComponent(newsItem.url)}&title=${encodeURIComponent(newsItem.title)}`
      })
    } else {
      // 否则跳转到详情页
      wx.navigateTo({
        url: `/pages/news/detail?id=${id}`
      })
    }
  },

  goToNewsList: function () {
    wx.navigateTo({
      url: '/pages/news/index'
    })
  },

  goToDetail: function (e) {
    const code = e.currentTarget.dataset.code
    wx.navigateTo({
      url: `/pages/etf/detail?code=${code}`
    })
  },

  goToFilter: function () {
    wx.navigateTo({
      url: '/pages/etf/filter'
    })
  },

  filterByType: function (e) {
    const type = e.currentTarget.dataset.type
    wx.navigateTo({
      url: `/pages/etf/filter?type=${type}`
    })
  },

  goToQA: function () {
    wx.navigateTo({
      url: '/pages/qa/index'
    })
  },

  goToSimulation: function () {
    wx.switchTab({
      url: '/pages/simulation/index'
    })
  },

  goToEducation: function () {
    wx.switchTab({
      url: '/pages/education/index'
    })
  }
})
