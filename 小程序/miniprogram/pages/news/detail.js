const app = getApp()

Page({
  data: {
    news: null,
    isCollected: false,
    isLoading: true,
    realNewsUrl: '',
    isRealNews: false
  },

  onLoad: function (options) {
    const id = options.id
    const url = options.url
    const title = options.title

    // 恢复收藏状态（独立于 ETF 收藏的 collectedNews 键）
    this._restoreCollectState(id)

    if (url && title) {
      // 如果有真实URL和标题，说明是真实新闻
      this.setData({
        realNewsUrl: decodeURIComponent(url),
        news: {
          title: decodeURIComponent(title),
          time: '刚刚',
          source: '来源网络',
          tag: '资讯',
          summary: '点击下方按钮查看完整新闻内容',
          content: '正在加载新闻内容...\n\n请点击底部"阅读原文"按钮访问原始网页查看完整新闻报道。\n\n由于技术限制，无法直接在应用内显示第三方网页的完整内容。'
        },
        isRealNews: true,
        isLoading: false
      })
    } else if (id) {
      this.loadNewsDetail(id)
    } else {
      this.setData({
        news: this.generateNewsDetail(1),
        isLoading: false
      })
    }
  },

  // 根据新闻ID加载详情
  loadNewsDetail: function (id) {
    // 尝试从缓存获取新闻列表，找到对应新闻
    try {
      const cachedNews = wx.getStorageSync('finance_news')
      if (cachedNews) {
        const newsList = JSON.parse(cachedNews)
        const newsItem = newsList.find(item => item.id === parseInt(id))
        if (newsItem) {
          this.setData({
            news: newsItem,
            realNewsUrl: newsItem.url || '',
            isRealNews: !!newsItem.url,
            isLoading: false
          })
          return
        }
      }
    } catch (e) {
      console.error('加载缓存失败:', e)
    }

    // 如果没有找到，使用模拟详情内容
    this.setData({
      news: this.generateNewsDetail(id),
      isLoading: false
    })
  },

  // 生成新闻详情内容
  generateNewsDetail: function (id) {
    const newsDetailMap = {
      '1': {
        title: 'A股三大指数集体高开，科技板块领涨',
        time: '刚刚',
        source: '新浪财经',
        tag: '热',
        summary: '今日A股三大指数集体高开，沪指涨0.52%，深成指涨0.78%，创业板指涨1.02%。科技板块表现活跃，半导体、人工智能等板块领涨。',
        content: `【今日市场概况】
今日A股三大指数集体高开，沪指涨0.52%，深成指涨0.78%，创业板指涨1.02%。市场成交额突破9000亿元，较昨日明显放量。

【热点板块】
科技板块表现活跃，半导体、人工智能、算力等方向领涨。消息面上，英伟达发布超预期财报，AI芯片需求持续旺盛，带动了整个科技板块的情绪。

【资金动向】
北向资金今日净流入超过80亿元，其中沪股通净流入45亿元，深股通净流入35亿元。外资对A股市场的配置意愿持续增强。

【市场分析】
市场人士认为，当前市场整体处于震荡上行格局，科技成长方向仍是主线。建议关注业绩确定性强的龙头企业，如芯片设计、半导体设备等细分领域。

【操作建议】
投资者可关注：
1. 半导体产业链龙头
2. AI应用端优质企业
3. 算力基础设施相关标的

风险提示：投资有风险，入市需谨慎。`
      },
      '2': {
        title: '央行宣布下调存款准备金率0.25个百分点',
        time: '刚刚',
        source: '央行官网',
        tag: '重磅',
        summary: '中国人民银行决定下调金融机构存款准备金率0.25个百分点，释放长期资金约8000亿元。',
        content: `【政策发布】
中国人民银行决定下调金融机构存款准备金率0.25个百分点（不含已执行5%存款准备金率的金融机构）。

【释放资金】
此次降准共计释放长期资金约8000亿元，有助于保持流动性合理充裕，支持实体经济发展。

【政策背景】
1. 经济复苏基础尚需巩固
2. 企业融资需求有待进一步激发
3. 房地产市场平稳健康发展需要金融支持

【市场影响】
降准有利于降低实体经济融资成本，提振市场信心，对A股市场形成正面支撑。`
      },
      '3': {
        title: '新能源ETF资金净流入创近期新高',
        time: '5分钟前',
        source: '证券时报',
        tag: '资金',
        summary: '近期新能源ETF持续获得资金青睐，净流入规模创近期新高，市场看好新能源板块后市表现。',
        content: `【资金流向】
Wind数据显示，近一周新能源主题ETF合计净流入超过50亿元，创近三个月新高。

【板块表现】
新能源板块近期表现强势，光伏、储能等细分领域涨幅居前。

【机构观点】
多家机构认为，新能源板块估值处于低位，随着行业基本面改善，具备较好的投资机会。

【相关标的】
可关注新能源产业链龙头企业，包括光伏组件、动力电池、储能设备等细分领域。`
      },
      '4': {
        title: '券商看好下半年消费复苏行情',
        time: '10分钟前',
        source: '中国证券报',
        tag: '研报',
        summary: '多家券商发布研报看好下半年消费复苏行情，建议关注消费ETF相关标的。',
        content: `【研报观点】
多家券商近期发布研报指出，随着经济复苏和消费信心回暖，下半年消费板块有望迎来估值修复行情。

【消费数据】
最新数据显示，社会消费品零售总额同比增速持续回升，消费市场稳步复苏。

【投资建议】
建议关注：
1. 必选消费品龙头
2. 可选消费品优质标的
3. 消费服务相关企业

【风险提示】
消费复苏进程可能受到多种因素影响，需密切关注宏观经济数据变化。`
      },
      '5': {
        title: '半导体ETF连续三日获大额资金申购',
        time: '15分钟前',
        source: '上海证券报',
        tag: '热',
        summary: '半导体ETF连续三日获得大额资金净申购，市场对半导体板块关注度持续提升。',
        content: `【资金动向】
半导体ETF连续三日获得资金净申购，合计净流入超过30亿元。

【行业动态】
1. 国产替代进程加速
2. AI芯片需求持续旺盛
3. 产业链去库存接近尾声

【市场分析】
机构认为，半导体板块基本面正在改善，随着AI产业快速发展，芯片需求有望持续增长。

【相关ETF】
可关注半导体相关ETF产品，分享行业增长红利。`
      },
      '6': {
        title: '港股ETF互联互通额度扩容利好落地',
        time: '20分钟前',
        source: '证券日报',
        tag: '政策',
        summary: '港股ETF互联互通额度正式扩容，南向投资港股ETF额度大幅提升，利好港股市场。',
        content: `【政策利好】
中国证监会宣布，港股ETF互联互通南向投资额度由原来的500亿元大幅提升至2000亿元。

【市场影响】
1. 增加南向资金配置港股ETF的空间
2. 提升港股市场流动性
3. 促进两地资本市场互联互通

【投资机会】
港股市场估值处于历史低位，随着政策利好落地，有望吸引更多资金关注。`
      },
      '7': {
        title: '黄金ETF持仓量创年内新高',
        time: '30分钟前',
        source: 'Wind资讯',
        tag: '热',
        summary: '黄金ETF持仓量持续攀升，创年内新高，市场避险情绪升温推动金价走强。',
        content: `【持仓数据】
全球最大黄金ETF持仓量突破1000吨，创年内新高。

【金价走势】
国际金价突破2000美元/盎司关口，创近三个月新高。

【驱动因素】
1. 地缘政治不确定性增加
2. 市场对美联储降息预期升温
3. 全球央行持续增持黄金储备

【投资建议】
黄金作为避险资产，可作为资产配置的重要组成部分。`
      },
      '8': {
        title: '公募ETF总规模突破3.5万亿元',
        time: '40分钟前',
        source: '中国基金报',
        tag: '数据',
        summary: '公募ETF总规模突破3.5万亿元大关，ETF市场持续快速发展。',
        content: `【规模数据】
截至目前，公募ETF总规模突破3.5万亿元，较年初增长超过15%。

【产品创新】
ETF产品类型不断丰富，覆盖股票、债券、商品、跨境等多个领域。

【发展趋势】
1. 被动投资理念逐步普及
2. 机构投资者占比持续提升
3. 产品创新持续推进

【投资优势】
ETF具有透明度高、成本低、流动性好等优势，适合各类投资者配置。`
      },
      '9': {
        title: '北向资金连续5日净流入',
        time: '50分钟前',
        source: '每日经济新闻',
        tag: '资金',
        summary: '北向资金连续5日净流入，累计净流入超过200亿元，外资持续看好A股后市。',
        content: `【资金数据】
Wind数据显示，北向资金连续5日净流入，累计净流入超过200亿元。

【行业偏好】
外资主要增持消费、金融、科技等板块龙头企业。

【市场观点】
外资持续流入反映了国际投资者对中国经济复苏和A股市场的信心。

【投资机会】
关注外资重仓股及相关ETF产品。`
      },
      '10': {
        title: '证监会发布ETF产品创新指引',
        time: '1小时前',
        source: '证监会官网',
        tag: '政策',
        summary: '证监会发布《ETF产品创新指引》，进一步规范ETF产品发展，保护投资者合法权益。',
        content: `【政策发布】
证监会发布《ETF产品创新指引》，旨在规范ETF产品创新活动，保护投资者合法权益。

【主要内容】
1. 明确ETF产品创新的基本原则
2. 规范产品设计和运作流程
3. 强化信息披露要求
4. 加强风险防控

【市场意义】
指引的发布有利于推动ETF市场健康发展，提升行业规范化水平。`
      },
      '11': {
        title: '科创50ETF期权合约即将上市交易',
        time: '1小时前',
        source: '上海证券报',
        tag: '重磅',
        summary: '科创50ETF期权合约即将在上交所上市交易，为投资者提供新的风险管理工具。',
        content: `【上市安排】
科创50ETF期权合约即将在上交所上市交易，首批挂牌合约包括多个到期月份。

【产品特点】
1. 以科创50ETF为标的
2. 采用欧式期权设计
3. 合约乘数为10000份

【市场影响】
期权工具的推出有助于完善科创板市场风险管理体系，吸引更多长期资金入市。`
      },
      '12': {
        title: 'ESG主题ETF规模突破500亿元',
        time: '2小时前',
        source: '证券时报',
        tag: '数据',
        summary: 'ESG主题ETF规模突破500亿元，绿色投资理念逐渐深入人心。',
        content: `【规模数据】
ESG主题ETF总规模突破500亿元，较去年同期增长超过50%。

【投资理念】
ESG投资注重环境、社会和公司治理因素，追求可持续发展。

【发展趋势】
1. 政策支持力度加大
2. 投资者环保意识提升
3. ESG信息披露逐步完善

【产品选择】
市场上已有多只ESG主题ETF可供选择，涵盖不同策略和风格。`
      },
      '13': {
        title: '海外市场波动加剧，黄金ETF受追捧',
        time: '2小时前',
        source: 'Wind资讯',
        tag: '热',
        summary: '海外市场波动加剧，避险情绪升温，黄金ETF受到投资者追捧。',
        content: `【市场环境】
海外市场近期波动加剧，主要指数出现明显调整。

【避险需求】
市场避险情绪升温，黄金作为传统避险资产受到青睐。

【投资建议】
在市场波动较大时，适当配置黄金ETF有助于分散风险。

【相关产品】
可关注上海金ETF、黄金QDII等相关产品。`
      },
      '14': {
        title: '券商ETF份额创历史新高',
        time: '3小时前',
        source: '中国证券报',
        tag: '资金',
        summary: '券商ETF份额创历史新高，市场看好证券行业后市表现。',
        content: `【份额数据】
券商ETF份额突破500亿份，创历史新高。

【行业前景】
随着资本市场改革深化和交易活跃度提升，券商行业基本面有望改善。

【投资逻辑】
1. 资本市场改革红利
2. 成交量回暖预期
3. 估值处于相对低位

【风险提示】
券商板块受市场波动影响较大，需注意投资风险。`
      },
      '15': {
        title: 'ETF互联互通机制持续优化',
        time: '3小时前',
        source: '证券日报',
        tag: '政策',
        summary: 'ETF互联互通机制持续优化，跨境投资便利性进一步提升。',
        content: `【机制优化】
ETF互联互通机制持续优化，标的范围逐步扩大。

【投资便利】
投资者可以通过互联互通渠道投资境内外优质ETF产品。

【发展方向】
1. 扩大标的范围
2. 优化交易机制
3. 提升流动性

【投资机会】
跨境ETF为投资者提供了多元化配置选择。`
      },
      '16': {
        title: '行业ETF分化明显，新能源板块领涨',
        time: '4小时前',
        source: '每日经济新闻',
        tag: '热',
        summary: '行业ETF分化明显，新能源板块领涨，部分传统行业表现较弱。',
        content: `【板块分化】
行业ETF近期分化明显，新能源、科技等成长板块表现强势。

【领涨板块】
新能源ETF涨幅居前，光伏、储能等细分领域表现亮眼。

【市场风格】
市场风格偏向成长股，高景气赛道受到资金青睐。

【投资建议】
关注行业景气度变化，灵活调整配置。`
      }
    }

    // 根据ID返回对应的新闻详情；ID 非法（NaN）时兜底返回第一条，避免空白页
    const keys = Object.keys(newsDetailMap)
    const parsedId = parseInt(id, 10)
    if (isNaN(parsedId)) {
      return newsDetailMap[keys[0]]
    }
    const index = ((parsedId - 1) % keys.length + keys.length) % keys.length
    return newsDetailMap[keys[index]]
  },

  // 复制新闻链接
  copyNewsUrl: function () {
    const url = this.data.realNewsUrl
    if (url) {
      wx.setClipboardData({
        data: url,
        success: () => {
          wx.showToast({
            title: '链接已复制，请在浏览器打开',
            icon: 'none',
            duration: 2500
          })
        }
      })
    } else {
      wx.showToast({
        title: '暂无原文链接',
        icon: 'none'
      })
    }
  },

  // 在浏览器打开链接
  openInBrowser: function () {
    const url = this.data.realNewsUrl
    if (url) {
      wx.setClipboardData({
        data: url,
        success: () => {
          wx.showModal({
            title: '提示',
            content: '链接已复制，请在浏览器中粘贴打开查看完整新闻内容',
            showCancel: false,
            confirmText: '我知道了'
          })
        }
      })
    } else {
      wx.showToast({
        title: '暂无原文链接',
        icon: 'none'
      })
    }
  },

  // 切换收藏状态（持久化到 collectedNews，重开页面不丢失）
  toggleCollect: function () {
    const newsId = this._newsId
    const newsTitle = this.data.news && this.data.news.title
    if (!newsId) return

    const nextState = !this.data.isCollected
    this.setData({ isCollected: nextState })

    try {
      const collectedNews = wx.getStorageSync('collectedNews') || []
      if (nextState) {
        if (!collectedNews.some(item => item.id === newsId)) {
          collectedNews.push({ id: newsId, title: newsTitle, time: this.formatNow() })
        }
      } else {
        const index = collectedNews.findIndex(item => item.id === newsId)
        if (index >= 0) {
          collectedNews.splice(index, 1)
        }
      }
      wx.setStorageSync('collectedNews', collectedNews)
    } catch (e) {
      console.error('保存新闻收藏失败', e)
    }

    wx.showToast({
      title: nextState ? '已收藏' : '取消收藏',
      icon: 'none'
    })
  },

  _restoreCollectState: function (id) {
    this._newsId = id ? String(id) : ''
    try {
      const collectedNews = wx.getStorageSync('collectedNews') || []
      this.setData({
        isCollected: collectedNews.some(item => String(item.id) === this._newsId)
      })
    } catch (e) {
      this.setData({ isCollected: false })
    }
  },

  formatNow: function () {
    const now = new Date()
    const year = now.getFullYear()
    const month = String(now.getMonth() + 1).padStart(2, '0')
    const day = String(now.getDate()).padStart(2, '0')
    return `${year}-${month}-${day}`
  },

  goBack: function () {
    wx.navigateBack()
  }
})