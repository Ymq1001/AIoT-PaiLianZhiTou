const app = getApp()
const storage = require('../../utils/storage.js')
const sinaQuote = require('../../utils/sinaQuote.js')
const mqttClient = require('../../utils/mqtt.js')

const VALID_GESTURE_ACTIONS = ['prev_period', 'next_period', 'zoom_in', 'zoom_out', 'toggle_favorite']

// 成交量单位：股；成交额单位：元。按 万/亿 进位展示。
function formatVolume(volume) {
  const value = Number(volume)
  if (!Number.isFinite(value) || value <= 0) return '--'
  if (value >= 100000000) return (value / 100000000).toFixed(2) + '亿'
  if (value >= 10000) return Math.round(value / 10000) + '万'
  return String(Math.round(value))
}

function formatAmount(amount) {
  const value = Number(amount)
  if (!Number.isFinite(value) || value <= 0) return '--'
  if (value >= 100000000) return (value / 100000000).toFixed(2) + '亿'
  if (value >= 10000) return (value / 10000).toFixed(2) + '万'
  return value.toFixed(2)
}

const DETAIL_FIELD_SOURCE_MAP = {
  etf_code: { label: 'ETF代码', sourceType: '静态' },
  etf_name: { label: 'ETF名称', sourceType: '静态' },
  index_type: { label: '指数类型', sourceType: '静态' },
  current_price: { label: '当前价', sourceType: '实时' },
  change: { label: '涨跌额', sourceType: '实时' },
  change_rate: { label: '涨跌幅', sourceType: '实时' },
  open: { label: '开盘价', sourceType: '实时' },
  high: { label: '最高价', sourceType: '实时' },
  low: { label: '最低价', sourceType: '实时' },
  previous_close: { label: '昨收价', sourceType: '实时' },
  volume: { label: '成交量', sourceType: '实时' },
  amount: { label: '成交额', sourceType: '实时' },
  management_fee: { label: '管理费率', sourceType: '静态' },
  custodian_fee: { label: '托管费率', sourceType: '静态' },
  market_cap: { label: '基金规模', sourceType: '静态' },
  tracking_index: { label: '跟踪指数', sourceType: '静态' },
  fund_company: { label: '基金公司', sourceType: '静态' },
  establishment_date: { label: '成立日期', sourceType: '静态' },
  pe_ttm: { label: '市盈率PE', sourceType: '静态' },
  pb: { label: '市净率PB', sourceType: '静态' },
  dividend_yield: { label: '股息率', sourceType: '静态' },
  composite_score: { label: '综合评分', sourceType: '静态' },
  factors: { label: '因子分析', sourceType: '计算派生' },
  compare_summary: { label: '收益风险指标对比', sourceType: '演示' },
  radar_summary: { label: '综合能力雷达图', sourceType: '计算派生' }
}

const ETF_FEATURES = {
  '510300': { annualReturn: 15.2, sharpRatio: 0.85, volatility: 18.5, maxDrawdown: 12.3, trackingError: 0.15, avgVolume: 8500 },
  '510050': { annualReturn: 12.8, sharpRatio: 0.88, volatility: 16.2, maxDrawdown: 10.5, trackingError: 0.12, avgVolume: 6200 },
  '159915': { annualReturn: 22.5, sharpRatio: 0.75, volatility: 28.5, maxDrawdown: 18.5, trackingError: 0.18, avgVolume: 4500 },
  '512000': { annualReturn: 28.5, sharpRatio: 0.82, volatility: 32.8, maxDrawdown: 22.3, trackingError: 0.15, avgVolume: 12000 },
  '515050': { annualReturn: 25.8, sharpRatio: 0.78, volatility: 30.2, maxDrawdown: 20.5, trackingError: 0.20, avgVolume: 8500 },
  '512660': { annualReturn: 32.5, sharpRatio: 0.85, volatility: 35.6, maxDrawdown: 25.2, trackingError: 0.22, avgVolume: 15000 },
  '510880': { annualReturn: 8.5, sharpRatio: 0.72, volatility: 12.5, maxDrawdown: 8.2, trackingError: 0.14, avgVolume: 4200 },
  '515000': { annualReturn: 24.5, sharpRatio: 0.78, volatility: 29.8, maxDrawdown: 19.8, trackingError: 0.16, avgVolume: 6500 },
  '159928': { annualReturn: 18.2, sharpRatio: 0.75, volatility: 22.5, maxDrawdown: 14.5, trackingError: 0.15, avgVolume: 3500 },
  '159901': { annualReturn: 20.8, sharpRatio: 0.78, volatility: 25.2, maxDrawdown: 16.2, trackingError: 0.12, avgVolume: 4200 },
  '513100': { annualReturn: 26.5, sharpRatio: 0.82, volatility: 28.8, maxDrawdown: 18.8, trackingError: 0.25, avgVolume: 3800 },
  '512880': { annualReturn: 6.8, sharpRatio: 0.68, volatility: 10.5, maxDrawdown: 6.8, trackingError: 0.10, avgVolume: 5800 },
  '512760': { annualReturn: 30.5, sharpRatio: 0.80, volatility: 34.2, maxDrawdown: 24.5, trackingError: 0.20, avgVolume: 13500 },
  '513050': { annualReturn: 22.5, sharpRatio: 0.75, volatility: 30.5, maxDrawdown: 22.0, trackingError: 0.28, avgVolume: 9800 },
  '510500': { annualReturn: 18.5, sharpRatio: 0.80, volatility: 22.8, maxDrawdown: 16.5, trackingError: 0.16, avgVolume: 7600 },
  '512480': { annualReturn: 14.2, sharpRatio: 0.68, volatility: 25.5, maxDrawdown: 19.8, trackingError: 0.18, avgVolume: 5200 }
}

const PRICE_HISTORY_DATA = {
  '510300': {
    basePrice: 4.12,
    week: [4.02, 4.05, 4.08, 4.10, 4.12],
    month: [3.85, 3.92, 3.98, 4.05, 4.08, 4.06, 4.09, 4.11, 4.12],
    year: [3.18, 3.42, 3.58, 3.72, 3.85, 3.98, 4.05, 4.12],
    benchmarkWeek: [3.98, 4.01, 4.04, 4.06, 4.08],
    benchmarkMonth: [3.80, 3.87, 3.93, 4.00, 4.03, 4.01, 4.04, 4.06, 4.08],
    benchmarkYear: [3.12, 3.35, 3.52, 3.66, 3.79, 3.92, 3.99, 4.08]
  },
  '510050': {
    basePrice: 2.78,
    week: [2.68, 2.71, 2.74, 2.76, 2.78],
    month: [2.62, 2.65, 2.68, 2.71, 2.73, 2.75, 2.76, 2.77, 2.78],
    year: [2.22, 2.35, 2.45, 2.52, 2.60, 2.68, 2.72, 2.78],
    benchmarkWeek: [2.64, 2.67, 2.70, 2.72, 2.74],
    benchmarkMonth: [2.58, 2.61, 2.64, 2.67, 2.69, 2.71, 2.72, 2.73, 2.74],
    benchmarkYear: [2.18, 2.30, 2.40, 2.47, 2.55, 2.63, 2.67, 2.74]
  },
  '159915': {
    basePrice: 2.35,
    week: [2.42, 2.40, 2.38, 2.36, 2.35],
    month: [2.58, 2.52, 2.48, 2.45, 2.42, 2.39, 2.37, 2.36, 2.35],
    year: [1.95, 2.05, 2.18, 2.25, 2.32, 2.40, 2.38, 2.35],
    benchmarkWeek: [2.38, 2.36, 2.34, 2.32, 2.31],
    benchmarkMonth: [2.52, 2.46, 2.42, 2.39, 2.36, 2.33, 2.31, 2.30, 2.31],
    benchmarkYear: [1.91, 2.01, 2.14, 2.21, 2.28, 2.36, 2.34, 2.31]
  },
  '512000': {
    basePrice: 1.22,
    week: [1.18, 1.19, 1.20, 1.21, 1.22],
    month: [1.12, 1.14, 1.16, 1.17, 1.18, 1.19, 1.20, 1.21, 1.22],
    year: [0.92, 0.98, 1.02, 1.06, 1.10, 1.15, 1.18, 1.22],
    benchmarkWeek: [1.15, 1.16, 1.17, 1.18, 1.19],
    benchmarkMonth: [1.09, 1.11, 1.13, 1.14, 1.15, 1.16, 1.17, 1.18, 1.19],
    benchmarkYear: [0.90, 0.95, 0.99, 1.03, 1.07, 1.12, 1.15, 1.19]
  },
  '515050': {
    basePrice: 1.18,
    week: [1.21, 1.20, 1.19, 1.18, 1.18],
    month: [1.30, 1.27, 1.24, 1.22, 1.20, 1.19, 1.18, 1.18, 1.18],
    year: [1.05, 1.08, 1.12, 1.15, 1.18, 1.22, 1.20, 1.18],
    benchmarkWeek: [1.18, 1.17, 1.16, 1.15, 1.15],
    benchmarkMonth: [1.26, 1.23, 1.20, 1.18, 1.16, 1.15, 1.14, 1.14, 1.15],
    benchmarkYear: [1.02, 1.05, 1.09, 1.12, 1.15, 1.19, 1.17, 1.15]
  },
  '512660': {
    basePrice: 1.25,
    week: [1.19, 1.21, 1.22, 1.24, 1.25],
    month: [1.12, 1.15, 1.17, 1.19, 1.21, 1.22, 1.23, 1.24, 1.25],
    year: [0.95, 1.02, 1.08, 1.12, 1.16, 1.20, 1.23, 1.25],
    benchmarkWeek: [1.16, 1.18, 1.19, 1.21, 1.22],
    benchmarkMonth: [1.09, 1.12, 1.14, 1.16, 1.18, 1.19, 1.20, 1.21, 1.22],
    benchmarkYear: [0.92, 0.99, 1.05, 1.09, 1.13, 1.17, 1.20, 1.22]
  },
  '510880': {
    basePrice: 2.85,
    week: [2.79, 2.81, 2.82, 2.84, 2.85],
    month: [2.72, 2.74, 2.76, 2.78, 2.80, 2.82, 2.83, 2.84, 2.85],
    year: [2.45, 2.52, 2.58, 2.64, 2.70, 2.76, 2.80, 2.85],
    benchmarkWeek: [2.75, 2.77, 2.78, 2.80, 2.81],
    benchmarkMonth: [2.68, 2.70, 2.72, 2.74, 2.76, 2.78, 2.79, 2.80, 2.81],
    benchmarkYear: [2.41, 2.48, 2.54, 2.60, 2.66, 2.72, 2.76, 2.81]
  },
  '515000': {
    basePrice: 0.925,
    week: [0.945, 0.94, 0.935, 0.93, 0.925],
    month: [0.96, 0.955, 0.95, 0.945, 0.94, 0.935, 0.93, 0.925, 0.925],
    year: [0.85, 0.88, 0.90, 0.92, 0.93, 0.935, 0.93, 0.925],
    benchmarkWeek: [0.94, 0.935, 0.93, 0.925, 0.92],
    benchmarkMonth: [0.955, 0.95, 0.945, 0.94, 0.935, 0.93, 0.925, 0.92, 0.92],
    benchmarkYear: [0.84, 0.87, 0.89, 0.91, 0.92, 0.925, 0.92, 0.92]
  },
  '159928': {
    basePrice: 5.68,
    week: [5.58, 5.61, 5.64, 5.66, 5.68],
    month: [5.48, 5.52, 5.55, 5.58, 5.61, 5.64, 5.66, 5.67, 5.68],
    year: [4.82, 5.05, 5.22, 5.35, 5.48, 5.58, 5.64, 5.68],
    benchmarkWeek: [5.50, 5.53, 5.56, 5.58, 5.60],
    benchmarkMonth: [5.40, 5.44, 5.47, 5.50, 5.53, 5.56, 5.58, 5.59, 5.60],
    benchmarkYear: [4.75, 4.97, 5.14, 5.27, 5.40, 5.50, 5.56, 5.60]
  },
  '159901': {
    basePrice: 4.85,
    week: [4.75, 4.78, 4.81, 4.83, 4.85],
    month: [4.65, 4.68, 4.71, 4.74, 4.77, 4.80, 4.82, 4.84, 4.85],
    year: [4.02, 4.25, 4.42, 4.55, 4.65, 4.75, 4.80, 4.85],
    benchmarkWeek: [4.68, 4.71, 4.74, 4.76, 4.78],
    benchmarkMonth: [4.58, 4.61, 4.64, 4.67, 4.70, 4.73, 4.75, 4.77, 4.78],
    benchmarkYear: [3.96, 4.18, 4.35, 4.48, 4.58, 4.68, 4.73, 4.78]
  },
  '513100': {
    basePrice: 2.16,
    week: [2.08, 2.10, 2.12, 2.14, 2.16],
    month: [2.00, 2.04, 2.08, 2.12, 2.15, 2.14, 2.15, 2.16, 2.16],
    year: [1.60, 1.72, 1.85, 1.95, 2.05, 2.12, 2.15, 2.16],
    benchmarkWeek: [2.05, 2.07, 2.09, 2.11, 2.13],
    benchmarkMonth: [1.97, 2.01, 2.05, 2.09, 2.12, 2.11, 2.12, 2.13, 2.13],
    benchmarkYear: [1.57, 1.69, 1.82, 1.92, 2.02, 2.09, 2.12, 2.13]
  },
  '512880': {
    basePrice: 1.01,
    week: [1.03, 1.025, 1.02, 1.015, 1.01],
    month: [1.06, 1.05, 1.04, 1.035, 1.03, 1.025, 1.02, 1.015, 1.01],
    year: [0.95, 0.97, 0.99, 1.00, 1.01, 1.02, 1.015, 1.01],
    benchmarkWeek: [1.02, 1.015, 1.01, 1.005, 1.00],
    benchmarkMonth: [1.05, 1.04, 1.03, 1.025, 1.02, 1.015, 1.01, 1.005, 1.00],
    benchmarkYear: [0.94, 0.96, 0.98, 0.99, 1.00, 1.01, 1.005, 1.00]
  },
  '512760': {
    basePrice: 1.25,
    week: [1.19, 1.21, 1.22, 1.24, 1.25],
    month: [1.12, 1.15, 1.17, 1.19, 1.21, 1.22, 1.23, 1.24, 1.25],
    year: [0.95, 1.02, 1.08, 1.12, 1.16, 1.20, 1.23, 1.25],
    benchmarkWeek: [1.16, 1.18, 1.19, 1.21, 1.22],
    benchmarkMonth: [1.09, 1.12, 1.14, 1.16, 1.18, 1.19, 1.20, 1.21, 1.22],
    benchmarkYear: [0.92, 0.99, 1.05, 1.09, 1.13, 1.17, 1.20, 1.22]
  },
  '513050': {
    basePrice: 1.28,
    week: [1.22, 1.24, 1.25, 1.27, 1.28],
    month: [1.16, 1.18, 1.20, 1.22, 1.24, 1.25, 1.26, 1.27, 1.28],
    year: [0.98, 1.05, 1.10, 1.14, 1.18, 1.22, 1.25, 1.28],
    benchmarkWeek: [1.19, 1.21, 1.22, 1.24, 1.25],
    benchmarkMonth: [1.13, 1.15, 1.17, 1.19, 1.21, 1.22, 1.23, 1.24, 1.25],
    benchmarkYear: [0.95, 1.02, 1.07, 1.11, 1.15, 1.19, 1.22, 1.25]
  },
  '510500': {
    basePrice: 2.85,
    week: [2.72, 2.75, 2.78, 2.82, 2.85],
    month: [2.58, 2.62, 2.66, 2.70, 2.74, 2.77, 2.80, 2.83, 2.85],
    year: [2.30, 2.42, 2.52, 2.60, 2.68, 2.75, 2.81, 2.85],
    benchmarkWeek: [2.68, 2.71, 2.74, 2.78, 2.81],
    benchmarkMonth: [2.54, 2.58, 2.62, 2.66, 2.70, 2.73, 2.76, 2.79, 2.81],
    benchmarkYear: [2.26, 2.38, 2.48, 2.56, 2.64, 2.71, 2.77, 2.81]
  },
  '512480': {
    basePrice: 1.22,
    week: [1.15, 1.17, 1.19, 1.21, 1.22],
    month: [1.05, 1.08, 1.11, 1.14, 1.16, 1.18, 1.19, 1.21, 1.22],
    year: [0.85, 0.92, 0.98, 1.04, 1.09, 1.14, 1.18, 1.22],
    benchmarkWeek: [1.12, 1.14, 1.16, 1.18, 1.19],
    benchmarkMonth: [1.02, 1.05, 1.08, 1.11, 1.13, 1.15, 1.16, 1.18, 1.19],
    benchmarkYear: [0.82, 0.89, 0.95, 1.01, 1.06, 1.11, 1.15, 1.19]
  }
}

Page({
  data: {
    etfData: null,
    factors: null,
    isFavorite: false,
    chartPeriod: 'week',
    chartZoomLevel: 1,
    priceChartData: null,
    radarData: null,
    compareData: null,
    isLoading: true,
    cachedPriceChartData: null,  // 缓存所有周期的价格数据
    gestureEnabled: true,
    remoteControlEnabled: true,
    mqttConnected: false,
    operationLogs: []
  },

  onLoad: function (options) {
    const code = options.code || '510300'
    const name = options.name ? decodeURIComponent(options.name) : null
    this._isUnloaded = false
    this._code = code
    this._name = name
    this.executingRemoteCommandIds = {}
    this._mqtt = null
    if (code) {
      this.loadDetail(code, name)
    }
    // 启动定时刷新（每60秒刷新一次数据）
    this.startDataRefresh()
  },

  onUnload: function () {
    // 标记页面已销毁：在途异步回调（行情/收藏/轮询）一律丢弃，防止幽灵定时器
    this._isUnloaded = true
    this.stopDataRefresh()
    this.stopRemoteControl()
  },

  onShow: function () {
    // 页面回到前台：恢复 60s 定时刷新
    if (this.data.etfData) {
      this.startDataRefresh()
      this.syncDetailContext()
      this.checkFavoriteStatus().finally(() => {
        this.loadOperationLogs()
        this.startRemoteControl()
      })
    }
  },

  onHide: function () {
    // 页面隐藏：停止 MQTT/远程轮询与 60s 定时刷新，避免后台空转请求
    this.stopRemoteControl()
    this.stopDataRefresh()
  },

  onPullDownRefresh: function () {
    console.log('下拉刷新')
    // 始终刷新当前页面持有的代码，错误态下也不回退到 510300
    const code = this._code || this.data.etfData?.etf_code || '510300'
    const name = this._name || this.data.etfData?.etf_name
    this.loadDetail(code, name).finally(() => {
      wx.stopPullDownRefresh()
    })
  },

  // 启动定时刷新
  startDataRefresh: function () {
    // 清除之前的定时器
    if (this.refreshTimer) {
      clearInterval(this.refreshTimer)
    }
    
    // 每60秒刷新一次实时数据
    this.refreshTimer = setInterval(() => {
      this.refreshRealTimeData()
    }, 60000)
  },

  stopDataRefresh: function () {
    if (this.refreshTimer) {
      clearInterval(this.refreshTimer)
      this.refreshTimer = null
    }
  },

  // 刷新实时数据
  refreshRealTimeData: function () {
    const code = this.data.etfData?.etf_code
    if (!code) return

    this.getSinaStockData(code).then(realTimeData => {
      // 页面已销毁：丢弃在途回调
      if (this._isUnloaded) return

      if (this.data.etfData && realTimeData) {
        // 更新ETF基本数据（数值字段用 null 检查，避免 0 值被旧值吞掉）
        const etfData = { ...this.data.etfData }
        if (realTimeData.price != null) etfData.current_price = realTimeData.price
        if (realTimeData.change != null) etfData.change = realTimeData.change
        if (realTimeData.changeRate != null) etfData.change_rate = realTimeData.changeRate
        if (realTimeData.open != null) etfData.open = realTimeData.open
        if (realTimeData.high != null) etfData.high = realTimeData.high
        if (realTimeData.low != null) etfData.low = realTimeData.low
        if (realTimeData.volume != null) etfData.volume = realTimeData.volume
        if (realTimeData.turnover != null) etfData.amount = realTimeData.turnover
        if (realTimeData.prevClose != null) etfData.previous_close = realTimeData.prevClose
        etfData.quote_source = realTimeData.quoteSource === 'cache' ? '缓存' : '实时'

        // 格式化显示（非有限值统一显示 '--'，避免 Infinity% 之类）
        const fmt = (v) => Number.isFinite(v) ? v.toFixed(2) : '--'
        etfData.open_str = etfData.open != null ? fmt(etfData.open) : '--'
        etfData.high_str = etfData.high != null ? fmt(etfData.high) : '--'
        etfData.low_str = etfData.low != null ? fmt(etfData.low) : '--'
        etfData.previous_close_str = etfData.previous_close != null ? fmt(etfData.previous_close) : '--'
        etfData.current_price_str = etfData.current_price != null ? fmt(etfData.current_price) : '--'
        etfData.change_str = etfData.change != null ? fmt(etfData.change) : '--'
        etfData.change_rate_str = etfData.change_rate != null ? fmt(etfData.change_rate) : '--'
        etfData.volume_str = formatVolume(etfData.volume)
        etfData.amount_str = formatAmount(etfData.amount)

        // 重新生成价格图表数据（使用最新实时价格）
        const priceChartData = this.buildPriceChartData(code, realTimeData)

        // 重新计算因子分析数据（使用最新实时成交量）
        const factors = this.buildFactorsData(code, etfData, realTimeData)

        // 缓存所有周期的数据
        this.setData({
          etfData: etfData,
          cachedPriceChartData: priceChartData,
          priceChartData: priceChartData[this.data.chartPeriod],
          factors: factors
        }, () => {
          this.syncDetailContext()
          this.drawPriceChart()
        })
      }
    }).catch(err => {
      console.log('定时刷新失败:', err)
    })
  },

  getSinaStockData: function (code) {
    // 统一走共享行情工具：规则化市场前缀、只解析数值字段、不取新浪名称（GBK 乱码）
    return sinaQuote.getRealTimePrice(code).then(data => ({
      open: data.open,
      prevClose: data.prevClose,
      price: data.price,
      high: data.high,
      low: data.low,
      volume: data.volume,
      turnover: data.turnover,
      change: data.change,
      changeRate: data.changeRate,
      quoteSource: data.source || 'sina'
    }))
  },

  buildFactorsData: function (etfCode, etfInfo, realTimeData) {
    const features = ETF_FEATURES[etfCode] || ETF_FEATURES['510300']
    const momentumScore = Math.round(40 + (features.annualReturn / 32.5) * 40 + (features.sharpRatio / 0.88) * 20)
    const momentum_factor = Math.max(30, Math.min(100, momentumScore))
    const volatilityScore = Math.round(20 + (features.volatility / 35.6) * 80)
    const volatility_factor = Math.max(20, Math.min(100, volatilityScore))

    let liquidityScore = Math.round(30 + (features.avgVolume / 15000) * 70)
    if (realTimeData && realTimeData.volume) {
      // 新浪 volume 单位为股；ETF_FEATURES.avgVolume 的量级按「万手」设定
      const realTimeVolume = realTimeData.volume / 1000000
      liquidityScore = Math.round(30 + ((features.avgVolume * 0.7 + realTimeVolume * 0.3) / 15000) * 70)
    }
    const liquidity_factor = Math.max(30, Math.min(100, liquidityScore))
    const trackingErrorScore = Math.round(100 - (features.trackingError / 0.25) * 90)
    const tracking_error_factor = Math.max(10, Math.min(90, trackingErrorScore))

    return {
      momentum_factor,
      volatility_factor,
      liquidity_factor,
      tracking_error_factor
    }
  },

  buildPriceChartData: function (etfCode, realTimeData) {
    const data = PRICE_HISTORY_DATA[etfCode] || PRICE_HISTORY_DATA['510300']
    const currentPrice = realTimeData?.price || data.basePrice

    const updateLastPrice = (prices) => {
      const updated = [...prices]
      updated[updated.length - 1] = parseFloat(currentPrice.toFixed(2))
      return updated
    }

    const weekEtfPrices = updateLastPrice(data.week)
    const monthEtfPrices = updateLastPrice(data.month)
    const yearEtfPrices = updateLastPrice(data.year)
    const weekBenchmarkPrices = updateLastPrice(data.benchmarkWeek)
    const monthBenchmarkPrices = updateLastPrice(data.benchmarkMonth)
    const yearBenchmarkPrices = updateLastPrice(data.benchmarkYear)
    const weekAllPrices = [...weekEtfPrices, ...weekBenchmarkPrices]
    const monthAllPrices = [...monthEtfPrices, ...monthBenchmarkPrices]
    const yearAllPrices = [...yearEtfPrices, ...yearBenchmarkPrices]

    return {
      week: {
        etfPrices: weekEtfPrices,
        benchmarkPrices: weekBenchmarkPrices,
        labels: ['周一', '周二', '周三', '周四', '周五'],
        minPrice: Math.min(...weekAllPrices) * 0.99,
        maxPrice: Math.max(...weekAllPrices) * 1.01
      },
      month: {
        etfPrices: monthEtfPrices,
        benchmarkPrices: monthBenchmarkPrices,
        labels: ['第1周', '第2周', '第3周', '第4周'],
        minPrice: Math.min(...monthAllPrices) * 0.99,
        maxPrice: Math.max(...monthAllPrices) * 1.01
      },
      year: {
        etfPrices: yearEtfPrices,
        benchmarkPrices: yearBenchmarkPrices,
        labels: ['1月', '4月', '7月', '10月'],
        minPrice: Math.min(...yearAllPrices) * 0.99,
        maxPrice: Math.max(...yearAllPrices) * 1.01
      }
    }
  },

  normalizeOperationSource: function (source) {
    if (source === 'remote' || source === 'remote_control') {
      return 'remote'
    }
    return source || 'gesture'
  },

  getOperationLogKey: function (log) {
    if (log.id) {
      return `server:${log.id}`
    }
    return [
      'client',
      this.normalizeOperationSource(log.source),
      log.action || '',
      log.detail || '',
      log.action_label || ''
    ].join('|')
  },

  normalizeOperationLog: function (log) {
    if (!log) return null
    return {
      ...log,
      source: this.normalizeOperationSource(log.source),
      created_at: log.created_at || this.formatNow(),
      clientEcho: !!log.clientEcho,
      _logKey: this.getOperationLogKey(log)
    }
  },

  mergeOperationLogs: function (serverLogs = [], localLogs = []) {
    const normalizedServerLogs = (serverLogs || [])
      .map((item) => this.normalizeOperationLog(item))
      .filter(Boolean)
    const serverSignatures = new Set(
      normalizedServerLogs.map((item) => [
        this.normalizeOperationSource(item.source),
        item.action || '',
        item.detail || '',
        item.action_label || ''
      ].join('|'))
    )

    const preservedLocalLogs = (localLogs || [])
      .map((item) => this.normalizeOperationLog(item))
      .filter((item) => {
        if (!item) return false
        if (!item.clientEcho) return true
        const signature = [
          this.normalizeOperationSource(item.source),
          item.action || '',
          item.detail || '',
          item.action_label || ''
        ].join('|')
        return !serverSignatures.has(signature)
      })

    const mergedMap = new Map()
    normalizedServerLogs.concat(preservedLocalLogs).forEach((item) => {
      if (item && !mergedMap.has(item._logKey)) {
        mergedMap.set(item._logKey, item)
      }
    })

    return Array.from(mergedMap.values()).slice(0, 10)
  },

  ackRemoteCommand: function (command, detail) {
    return app.request({
      url: '/remote-control/ack',
      method: 'POST',
      data: {
        command_id: command.id,
        status: 'acknowledged',
        result: '执行成功',
        detail
      }
    })
  },

  buildDetailSyncPayload: function () {
    const etfData = this.data.etfData
    if (!etfData) return null

    const compareData = (this.data.compareData || []).slice(0, 3).map(item => ({
      name: item.name,
      value: item.value,
      benchmark: item.benchmark,
      rating: item.rating
    }))
    const radarData = this.data.radarData ? {
      labels: this.data.radarData.labels,
      values: this.data.radarData.values
    } : null
    const factors = this.data.factors ? {
      momentum_factor: this.data.factors.momentum_factor,
      volatility_factor: this.data.factors.volatility_factor,
      liquidity_factor: this.data.factors.liquidity_factor,
      tracking_error_factor: this.data.factors.tracking_error_factor
    } : null
    const fieldSources = Object.keys(DETAIL_FIELD_SOURCE_MAP)
      .filter((key) => {
        if (['factors', 'compare_summary', 'radar_summary'].includes(key)) {
          return true
        }
        return etfData[key] !== undefined && etfData[key] !== null && etfData[key] !== ''
      })
      .map((key) => ({
        field: key,
        label: DETAIL_FIELD_SOURCE_MAP[key].label,
        source_type: DETAIL_FIELD_SOURCE_MAP[key].sourceType
      }))

    return {
      etf_code: etfData.etf_code,
      etf_name: etfData.etf_name,
      index_type: etfData.index_type,
      current_price: etfData.current_price,
      change: etfData.change,
      change_rate: etfData.change_rate,
      open: etfData.open,
      high: etfData.high,
      low: etfData.low,
      previous_close: etfData.previous_close,
      volume: etfData.volume,
      amount: etfData.amount,
      management_fee: etfData.management_fee,
      custodian_fee: etfData.custodian_fee,
      market_cap: etfData.market_cap,
      tracking_index: etfData.tracking_index,
      fund_company: etfData.fund_company,
      establishment_date: etfData.establishment_date,
      pe_ttm: etfData.pe_ttm,
      pb: etfData.pb,
      dividend_yield: etfData.dividend_yield,
      composite_score: etfData.composite_score,
      factors,
      compare_summary: compareData,
      radar_summary: radarData,
      field_sources: fieldSources
    }
  },

  syncDetailContext: function () {
    const payload = this.buildDetailSyncPayload()
    if (!payload) return Promise.resolve()

    return app.request({
      url: '/page-context/sync',
      method: 'POST',
      data: {
        openid: app.globalData.openid || 'local_user',
        page: 'etf_detail',
        etf_code: payload.etf_code,
        etf_name: payload.etf_name,
        detail_payload: payload,
        synced_at: new Date().toISOString()
      }
    }).catch((err) => {
      console.log('详情页上下文同步失败:', err)
    })
  },

  loadDetail: function (code, name) {
    this.setData({ isLoading: true })

    return this.getSinaStockData(code).then(realTimeData => {
      // 页面已销毁：丢弃在途回调
      if (this._isUnloaded) return
      this.processData(code, name, realTimeData)
    }).catch(err => {
      if (this._isUnloaded) return
      console.log('行情获取失败，使用演示数据:', err && err.message)
      if (err && err.reason === 'empty') {
        // 未知代码/停牌：不是网络问题，不误导用户
        this.processData(code, name, null)
      } else {
        wx.showToast({
          title: '网络异常，使用演示数据',
          icon: 'none',
          duration: 2000
        })
        this.processData(code, name, null)
      }
    })
  },

  processData: function (code, name, realTimeData) {
    // 页面已销毁：丢弃在途回调
    if (this._isUnloaded) return

    const etfDataMap = {
      '510300': {
        etf_code: '510300',
        etf_name: '沪深300ETF',
        index_type: '宽基指数',
        current_price: 4.12,
        change: 0.068,
        change_rate: 1.68,
        volume: 85600000,
        amount: 352000000,
        high: 4.15,
        low: 4.05,
        open: 4.06,
        previous_close: 4.052,
        market_cap: 256000000000,
        pe_ttm: 12.35,
        pb: 1.45,
        dividend_yield: 2.35,
        tracking_index: '沪深300指数',
        fund_company: '华夏基金管理有限公司',
        establishment_date: '2012-12-25',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 85
      },
      '510050': {
        etf_code: '510050',
        etf_name: '上证50ETF',
        index_type: '宽基指数',
        current_price: 2.78,
        change: 0.13,
        change_rate: 4.91,
        volume: 62000000,
        amount: 172000000,
        high: 2.80,
        low: 2.65,
        open: 2.66,
        previous_close: 2.65,
        market_cap: 185000000000,
        pe_ttm: 10.85,
        pb: 1.32,
        dividend_yield: 2.85,
        tracking_index: '上证50指数',
        fund_company: '华夏基金管理有限公司',
        establishment_date: '2004-12-30',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 82
      },
      '159915': {
        etf_code: '159915',
        etf_name: '创业板ETF易方达',
        index_type: '宽基指数',
        current_price: 2.35,
        change: -0.05,
        change_rate: -2.08,
        volume: 45000000,
        amount: 106000000,
        high: 2.42,
        low: 2.33,
        open: 2.40,
        previous_close: 2.40,
        market_cap: 125000000000,
        pe_ttm: 35.20,
        pb: 4.25,
        dividend_yield: 0.85,
        tracking_index: '创业板指数',
        fund_company: '易方达基金管理有限公司',
        establishment_date: '2011-09-20',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 78
      },
      '512000': {
        etf_code: '512000',
        etf_name: '证券ETF',
        index_type: '行业指数',
        current_price: 1.22,
        change: 0.04,
        change_rate: 3.39,
        volume: 120000000,
        amount: 146000000,
        high: 1.24,
        low: 1.18,
        open: 1.19,
        previous_close: 1.18,
        market_cap: 58000000000,
        pe_ttm: 18.50,
        pb: 2.15,
        dividend_yield: 1.55,
        tracking_index: '中证全指证券公司指数',
        fund_company: '华宝基金管理有限公司',
        establishment_date: '2016-05-06',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 72
      },
      '515050': {
        etf_code: '515050',
        etf_name: '5G通信ETF',
        index_type: '主题指数',
        current_price: 1.18,
        change: -0.02,
        change_rate: -1.67,
        volume: 85000000,
        amount: 100000000,
        high: 1.21,
        low: 1.17,
        open: 1.20,
        previous_close: 1.20,
        market_cap: 42000000000,
        pe_ttm: 45.80,
        pb: 5.20,
        dividend_yield: 0.35,
        tracking_index: '中证5G通信主题指数',
        fund_company: '华夏基金管理有限公司',
        establishment_date: '2019-09-17',
        management_fee: 0.45,
        custodian_fee: 0.08,
        composite_score: 68
      },
      '512660': {
        etf_code: '512660',
        etf_name: '军工ETF',
        index_type: '行业指数',
        current_price: 1.25,
        change: 0.06,
        change_rate: 5.04,
        volume: 150000000,
        amount: 188000000,
        high: 1.26,
        low: 1.19,
        open: 1.20,
        previous_close: 1.19,
        market_cap: 65000000000,
        pe_ttm: 68.50,
        pb: 3.85,
        dividend_yield: 0.45,
        tracking_index: '中证军工指数',
        fund_company: '国泰基金管理有限公司',
        establishment_date: '2016-07-26',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 70
      },
      '510880': {
        etf_code: '510880',
        etf_name: '红利ETF',
        index_type: '宽基指数',
        current_price: 2.56,
        change: 0.08,
        change_rate: 3.22,
        volume: 42000000,
        amount: 120000000,
        high: 2.88,
        low: 2.77,
        open: 2.78,
        previous_close: 2.48,
        market_cap: 98000000000,
        pe_ttm: 9.25,
        pb: 1.22,
        dividend_yield: 4.25,
        tracking_index: '上证红利指数',
        fund_company: '华泰柏瑞基金管理有限公司',
        establishment_date: '2006-11-16',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 80
      },
      '515000': {
        etf_code: '515000',
        etf_name: '科技ETF',
        index_type: '主题指数',
        current_price: 0.925,
        change: -0.04,
        change_rate: -4.05,
        volume: 154000000,
        amount: 143000000,
        high: 0.945,
        low: 0.911,
        open: 0.964,
        previous_close: 0.964,
        market_cap: 68000000000,
        pe_ttm: 42.50,
        pb: 4.85,
        dividend_yield: 0.45,
        tracking_index: '中证科技龙头指数',
        fund_company: '华夏基金管理有限公司',
        establishment_date: '2019-06-10',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 70
      },
      '159928': {
        etf_code: '159928',
        etf_name: '消费ETF',
        index_type: '行业指数',
        current_price: 5.68,
        change: 0.12,
        change_rate: 2.16,
        volume: 35000000,
        amount: 199000000,
        high: 5.72,
        low: 5.56,
        open: 5.58,
        previous_close: 5.56,
        market_cap: 52000000000,
        pe_ttm: 28.50,
        pb: 5.20,
        dividend_yield: 1.25,
        tracking_index: '中证消费指数',
        fund_company: '汇添富基金管理有限公司',
        establishment_date: '2013-08-23',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 75
      },
      '159901': {
        etf_code: '159901',
        etf_name: '深证100ETF',
        index_type: '宽基指数',
        current_price: 4.85,
        change: 0.15,
        change_rate: 3.19,
        volume: 42000000,
        amount: 204000000,
        high: 4.88,
        low: 4.70,
        open: 4.72,
        previous_close: 4.70,
        market_cap: 72000000000,
        pe_ttm: 25.80,
        pb: 3.65,
        dividend_yield: 0.95,
        tracking_index: '深证100指数',
        fund_company: '易方达基金管理有限公司',
        establishment_date: '2006-03-24',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 76
      },
      '513100': {
        etf_code: '513100',
        etf_name: '纳指ETF',
        index_type: '海外指数',
        current_price: 2.158,
        change: -0.07,
        change_rate: -3.19,
        volume: 190000000,
        amount: 412000000,
        high: 2.18,
        low: 2.146,
        open: 2.166,
        previous_close: 2.229,
        market_cap: 38000000000,
        pe_ttm: 28.20,
        pb: 4.15,
        dividend_yield: 1.20,
        tracking_index: '纳斯达克100指数',
        fund_company: '国泰基金管理有限公司',
        establishment_date: '2019-04-22',
        management_fee: 0.80,
        custodian_fee: 0.25,
        composite_score: 73
      },
      '512880': {
        etf_code: '512880',
        etf_name: '证券ETF',
        index_type: '行业指数',
        current_price: 1.01,
        change: -0.01,
        change_rate: -1.17,
        volume: 846000000,
        amount: 856000000,
        high: 1.02,
        low: 1.01,
        open: 1.01,
        previous_close: 1.02,
        market_cap: 48000000000,
        pe_ttm: 18.50,
        pb: 1.55,
        dividend_yield: 1.85,
        tracking_index: '中证全指证券公司指数',
        fund_company: '国泰基金管理有限公司',
        establishment_date: '2016-07-26',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 71
      },
      '512760': {
        etf_code: '512760',
        etf_name: '半导体ETF',
        index_type: '行业指数',
        current_price: 1.25,
        change: 0.06,
        change_rate: 5.04,
        volume: 150000000,
        amount: 188000000,
        high: 1.26,
        low: 1.19,
        open: 1.20,
        previous_close: 1.19,
        market_cap: 65000000000,
        pe_ttm: 68.50,
        pb: 3.85,
        dividend_yield: 0.45,
        tracking_index: '中华半导体芯片指数',
        fund_company: '国联安基金管理有限公司',
        establishment_date: '2019-05-08',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 76
      },
      '513050': {
        etf_code: '513050',
        etf_name: '中概互联ETF',
        index_type: '行业指数',
        current_price: 1.28,
        change: 0.05,
        change_rate: 4.03,
        volume: 88000000,
        amount: 112000000,
        high: 1.29,
        low: 1.23,
        open: 1.24,
        previous_close: 1.23,
        market_cap: 54000000000,
        pe_ttm: 22.50,
        pb: 2.35,
        dividend_yield: 0.25,
        tracking_index: '中证海外中国互联网50指数',
        fund_company: '易方达基金管理有限公司',
        establishment_date: '2017-01-04',
        management_fee: 0.60,
        custodian_fee: 0.15,
        composite_score: 74
      },
      '510500': {
        etf_code: '510500',
        etf_name: '中证500ETF',
        index_type: '宽基指数',
        current_price: 2.85,
        change: 0.09,
        change_rate: 3.22,
        volume: 72000000,
        amount: 205000000,
        high: 2.86,
        low: 2.76,
        open: 2.77,
        previous_close: 2.76,
        market_cap: 95000000000,
        pe_ttm: 25.60,
        pb: 1.95,
        dividend_yield: 1.35,
        tracking_index: '中证500指数',
        fund_company: '南方基金管理有限公司',
        establishment_date: '2013-02-06',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 79
      },
      '512480': {
        etf_code: '512480',
        etf_name: '生物医药ETF',
        index_type: '行业指数',
        current_price: 1.22,
        change: 0.04,
        change_rate: 3.39,
        volume: 45000000,
        amount: 55000000,
        high: 1.23,
        low: 1.18,
        open: 1.18,
        previous_close: 1.18,
        market_cap: 38000000000,
        pe_ttm: 32.50,
        pb: 3.20,
        dividend_yield: 0.65,
        tracking_index: '中证生物医药指数',
        fund_company: '国泰基金管理有限公司',
        establishment_date: '2019-03-20',
        management_fee: 0.50,
        custodian_fee: 0.10,
        composite_score: 69
      }
    }

    // 未知代码：显示错误态，而不是静默展示 510300 的数据
    if (!etfDataMap[code]) {
      this.setData({
        isLoading: false,
        etfData: null,
        factors: null,
        loadError: '未找到该ETF（' + code + '）'
      })
      return
    }

    const etfData = etfDataMap[code]

    // 如果传入了名称，使用传入的名称确保一致性
    if (name) {
      etfData.etf_name = name
    }
    
    etfData.management_fee_str = etfData.management_fee ? etfData.management_fee + '%' : '--'
    etfData.custodian_fee_str = etfData.custodian_fee ? etfData.custodian_fee + '%' : '--'
    etfData.market_cap_str = etfData.market_cap ? (etfData.market_cap / 100000000).toFixed(0) + '亿元' : '--'
    etfData.pe_ttm_str = etfData.pe_ttm ? etfData.pe_ttm.toFixed(2) : '--'
    etfData.pb_str = etfData.pb ? etfData.pb.toFixed(2) : '--'
    
    // 动态计算雷达图数据
    // 根据ETF的真实特征和实时数据计算五个维度值
    const calculateRadarData = (etfCode, etfInfo, realTimeData) => {
      const labels = ['收益能力', '风险控制', '流动性', '成本效率', '跟踪精度']
      const features = ETF_FEATURES[etfCode] || ETF_FEATURES['510300']
      
      // 1. 收益能力：基于年化收益率和夏普比率（越高越好）
      const returnScore = Math.min(100, 50 + features.annualReturn * 2)
      const sharpScore = Math.min(100, features.sharpRatio * 100)
      const incomeAbility = Math.round((returnScore * 0.6 + sharpScore * 0.4))
      
      // 2. 风险控制：基于波动率和最大回撤（越低越好）
      const volatilityScore = Math.max(20, 100 - features.volatility * 2)
      const drawdownScore = Math.max(20, 100 - features.maxDrawdown * 3)
      const riskControl = Math.round((volatilityScore * 0.5 + drawdownScore * 0.5))
      
      // 3. 流动性：基于成交量（越高越好），结合实时成交量调整
      let volumeScore = Math.min(100, features.avgVolume / 150)
      if (realTimeData && realTimeData.volume) {
        // 新浪 volume 单位为股；ETF_FEATURES.avgVolume 的量级按「万手」设定
        const realTimeVolume = realTimeData.volume / 1000000
        volumeScore = Math.min(100, (features.avgVolume * 0.7 + realTimeVolume * 0.3) / 150)
      }
      const liquidity = Math.round(volumeScore)
      
      // 4. 成本效率：基于管理费率和托管费率（越低越好）
      const totalFee = (etfInfo.management_fee || 0.5) + (etfInfo.custodian_fee || 0.1)
      const costEfficiency = Math.max(40, Math.round(100 - totalFee * 50))
      
      // 5. 跟踪精度：基于跟踪误差（越小越好）
      const trackingAccuracy = Math.max(40, Math.round(100 - features.trackingError * 300))
      
      // 添加随机波动模拟实时变化（±3%）
      const addRandomVariation = (value) => {
        const variation = (Math.random() - 0.5) * 6
        return Math.max(40, Math.min(100, Math.round(value + variation)))
      }
      
      return {
        labels: labels,
        values: [
          addRandomVariation(incomeAbility),
          addRandomVariation(riskControl),
          addRandomVariation(liquidity),
          costEfficiency, // 成本效率相对稳定
          addRandomVariation(trackingAccuracy)
        ]
      }
    }
    
    const radarData = calculateRadarData(code, etfData, realTimeData)
    
    // 为每个ETF定义独特的对比数据
    const compareMap = {
      '510300': [
        { name: '近一年收益率', value: '+15.2%', benchmark: '+12.8%', rating: 4 },
        { name: '年化波动率', value: '18.5%', benchmark: '20.3%', rating: 4 },
        { name: '夏普比率', value: '0.85', benchmark: '0.72', rating: 4 },
        { name: '最大回撤', value: '-12.3%', benchmark: '-15.6%', rating: 4 },
        { name: '信息比率', value: '0.68', benchmark: '0.55', rating: 5 },
        { name: '跟踪误差', value: '0.15%', benchmark: '0.22%', rating: 5 }
      ],
      '510050': [
        { name: '近一年收益率', value: '+12.8%', benchmark: '+10.5%', rating: 4 },
        { name: '年化波动率', value: '16.2%', benchmark: '18.1%', rating: 5 },
        { name: '夏普比率', value: '0.88', benchmark: '0.75', rating: 5 },
        { name: '最大回撤', value: '-10.5%', benchmark: '-13.2%', rating: 5 },
        { name: '信息比率', value: '0.72', benchmark: '0.58', rating: 5 },
        { name: '跟踪误差', value: '0.12%', benchmark: '0.18%', rating: 5 }
      ],
      '159915': [
        { name: '近一年收益率', value: '+22.5%', benchmark: '+18.8%', rating: 5 },
        { name: '年化波动率', value: '28.5%', benchmark: '25.2%', rating: 3 },
        { name: '夏普比率', value: '0.75', benchmark: '0.68', rating: 4 },
        { name: '最大回撤', value: '-18.5%', benchmark: '-15.8%', rating: 3 },
        { name: '信息比率', value: '0.58', benchmark: '0.52', rating: 4 },
        { name: '跟踪误差', value: '0.18%', benchmark: '0.25%', rating: 4 }
      ],
      '512000': [
        { name: '近一年收益率', value: '+28.5%', benchmark: '+22.3%', rating: 5 },
        { name: '年化波动率', value: '32.8%', benchmark: '28.5%', rating: 2 },
        { name: '夏普比率', value: '0.82', benchmark: '0.70', rating: 4 },
        { name: '最大回撤', value: '-22.3%', benchmark: '-18.5%', rating: 2 },
        { name: '信息比率', value: '0.62', benchmark: '0.48', rating: 4 },
        { name: '跟踪误差', value: '0.15%', benchmark: '0.20%', rating: 4 }
      ],
      '515050': [
        { name: '近一年收益率', value: '+25.8%', benchmark: '+20.5%', rating: 5 },
        { name: '年化波动率', value: '30.2%', benchmark: '26.8%', rating: 2 },
        { name: '夏普比率', value: '0.78', benchmark: '0.65', rating: 4 },
        { name: '最大回撤', value: '-20.5%', benchmark: '-17.2%', rating: 2 },
        { name: '信息比率', value: '0.55', benchmark: '0.45', rating: 4 },
        { name: '跟踪误差', value: '0.20%', benchmark: '0.28%', rating: 4 }
      ],
      '512660': [
        { name: '近一年收益率', value: '+32.5%', benchmark: '+26.8%', rating: 5 },
        { name: '年化波动率', value: '35.6%', benchmark: '30.2%', rating: 2 },
        { name: '夏普比率', value: '0.85', benchmark: '0.72', rating: 4 },
        { name: '最大回撤', value: '-25.2%', benchmark: '-20.8%', rating: 2 },
        { name: '信息比率', value: '0.52', benchmark: '0.42', rating: 4 },
        { name: '跟踪误差', value: '0.22%', benchmark: '0.30%', rating: 4 }
      ],
      '510880': [
        { name: '近一年收益率', value: '+8.5%', benchmark: '+6.2%', rating: 3 },
        { name: '年化波动率', value: '12.5%', benchmark: '14.8%', rating: 5 },
        { name: '夏普比率', value: '0.72', benchmark: '0.60', rating: 4 },
        { name: '最大回撤', value: '-8.2%', benchmark: '-10.5%', rating: 5 },
        { name: '信息比率', value: '0.68', benchmark: '0.55', rating: 5 },
        { name: '跟踪误差', value: '0.14%', benchmark: '0.20%', rating: 5 }
      ],
      '515000': [
        { name: '近一年收益率', value: '+24.5%', benchmark: '+19.2%', rating: 5 },
        { name: '年化波动率', value: '29.8%', benchmark: '26.5%', rating: 2 },
        { name: '夏普比率', value: '0.78', benchmark: '0.65', rating: 4 },
        { name: '最大回撤', value: '-19.8%', benchmark: '-16.5%', rating: 2 },
        { name: '信息比率', value: '0.58', benchmark: '0.48', rating: 4 },
        { name: '跟踪误差', value: '0.16%', benchmark: '0.22%', rating: 4 }
      ],
      '159928': [
        { name: '近一年收益率', value: '+18.2%', benchmark: '+15.5%', rating: 4 },
        { name: '年化波动率', value: '22.5%', benchmark: '20.8%', rating: 3 },
        { name: '夏普比率', value: '0.75', benchmark: '0.68', rating: 4 },
        { name: '最大回撤', value: '-14.5%', benchmark: '-12.2%', rating: 3 },
        { name: '信息比率', value: '0.65', benchmark: '0.55', rating: 4 },
        { name: '跟踪误差', value: '0.15%', benchmark: '0.20%', rating: 4 }
      ],
      '159901': [
        { name: '近一年收益率', value: '+20.8%', benchmark: '+17.5%', rating: 5 },
        { name: '年化波动率', value: '25.2%', benchmark: '23.5%', rating: 3 },
        { name: '夏普比率', value: '0.78', benchmark: '0.70', rating: 4 },
        { name: '最大回撤', value: '-16.2%', benchmark: '-14.5%', rating: 3 },
        { name: '信息比率', value: '0.68', benchmark: '0.58', rating: 5 },
        { name: '跟踪误差', value: '0.12%', benchmark: '0.18%', rating: 5 }
      ],
      '513100': [
        { name: '近一年收益率', value: '+26.5%', benchmark: '+22.8%', rating: 5 },
        { name: '年化波动率', value: '28.8%', benchmark: '25.5%', rating: 2 },
        { name: '夏普比率', value: '0.82', benchmark: '0.72', rating: 4 },
        { name: '最大回撤', value: '-18.8%', benchmark: '-16.2%', rating: 2 },
        { name: '信息比率', value: '0.52', benchmark: '0.42', rating: 4 },
        { name: '跟踪误差', value: '0.25%', benchmark: '0.32%', rating: 4 }
      ],
      '512880': [
        { name: '近一年收益率', value: '+6.8%', benchmark: '+5.2%', rating: 3 },
        { name: '年化波动率', value: '10.5%', benchmark: '12.2%', rating: 5 },
        { name: '夏普比率', value: '0.68', benchmark: '0.58', rating: 4 },
        { name: '最大回撤', value: '-6.8%', benchmark: '-8.5%', rating: 5 },
        { name: '信息比率', value: '0.72', benchmark: '0.60', rating: 5 },
        { name: '跟踪误差', value: '0.10%', benchmark: '0.15%', rating: 5 }
      ],
      '512760': [
        { name: '近一年收益率', value: '+30.5%', benchmark: '+24.8%', rating: 5 },
        { name: '年化波动率', value: '34.2%', benchmark: '29.5%', rating: 2 },
        { name: '夏普比率', value: '0.80', benchmark: '0.68', rating: 4 },
        { name: '最大回撤', value: '-24.5%', benchmark: '-19.8%', rating: 2 },
        { name: '信息比率', value: '0.55', benchmark: '0.45', rating: 4 },
        { name: '跟踪误差', value: '0.20%', benchmark: '0.26%', rating: 4 }
      ],
      '513050': [
        { name: '近一年收益率', value: '+22.5%', benchmark: '+18.8%', rating: 5 },
        { name: '年化波动率', value: '30.5%', benchmark: '26.5%', rating: 2 },
        { name: '夏普比率', value: '0.75', benchmark: '0.65', rating: 4 },
        { name: '最大回撤', value: '-22.0%', benchmark: '-18.2%', rating: 2 },
        { name: '信息比率', value: '0.52', benchmark: '0.44', rating: 4 },
        { name: '跟踪误差', value: '0.28%', benchmark: '0.35%', rating: 3 }
      ],
      '510500': [
        { name: '近一年收益率', value: '+18.5%', benchmark: '+15.2%', rating: 4 },
        { name: '年化波动率', value: '22.8%', benchmark: '24.5%', rating: 4 },
        { name: '夏普比率', value: '0.80', benchmark: '0.70', rating: 4 },
        { name: '最大回撤', value: '-16.5%', benchmark: '-18.8%', rating: 4 },
        { name: '信息比率', value: '0.65', benchmark: '0.55', rating: 4 },
        { name: '跟踪误差', value: '0.16%', benchmark: '0.21%', rating: 4 }
      ],
      '512480': [
        { name: '近一年收益率', value: '+14.2%', benchmark: '+11.5%', rating: 4 },
        { name: '年化波动率', value: '25.5%', benchmark: '22.8%', rating: 3 },
        { name: '夏普比率', value: '0.68', benchmark: '0.60', rating: 4 },
        { name: '最大回撤', value: '-19.8%', benchmark: '-16.5%', rating: 3 },
        { name: '信息比率', value: '0.58', benchmark: '0.50', rating: 4 },
        { name: '跟踪误差', value: '0.18%', benchmark: '0.24%', rating: 4 }
      ]
    }
    
    const priceChartData = this.buildPriceChartData(code, realTimeData)
    const factors = this.buildFactorsData(code, etfData, realTimeData)
    const compareData = compareMap[code] || compareMap['510300']

    // 如果获取到实时数据，更新ETF数据
    // 名称不取自新浪（GBK 文本模式会乱码），保持本地静态表 / URL 参数名称
    if (realTimeData) {
      if (realTimeData.price != null) etfData.current_price = realTimeData.price
      if (realTimeData.change != null) etfData.change = realTimeData.change
      if (realTimeData.changeRate != null) etfData.change_rate = realTimeData.changeRate
      if (realTimeData.open != null) etfData.open = realTimeData.open
      if (realTimeData.high != null) etfData.high = realTimeData.high
      if (realTimeData.low != null) etfData.low = realTimeData.low
      if (realTimeData.volume != null) etfData.volume = realTimeData.volume
      if (realTimeData.turnover != null) etfData.amount = realTimeData.turnover
      if (realTimeData.prevClose != null) etfData.previous_close = realTimeData.prevClose
      etfData.quote_source = realTimeData.quoteSource === 'cache' ? '缓存' : '实时'
    } else {
      etfData.quote_source = '演示'
    }

    // 格式化实时数据显示数据（非有限值显示 '--'，避免 Infinity%）
    const fmt = (v) => Number.isFinite(v) ? v.toFixed(2) : '--'
    etfData.open_str = etfData.open != null ? fmt(etfData.open) : '--'
    etfData.high_str = etfData.high != null ? fmt(etfData.high) : '--'
    etfData.low_str = etfData.low != null ? fmt(etfData.low) : '--'
    etfData.previous_close_str = etfData.previous_close != null ? fmt(etfData.previous_close) : '--'
    etfData.volume_str = formatVolume(etfData.volume)
    etfData.amount_str = formatAmount(etfData.amount)
    etfData.current_price_str = etfData.current_price != null ? fmt(etfData.current_price) : '--'
    etfData.change_str = etfData.change != null ? fmt(etfData.change) : '--'
    etfData.change_rate_str = etfData.change_rate != null ? fmt(etfData.change_rate) : '--'

    this.setData({
      etfData: etfData,
      factors: factors,
      priceChartData: priceChartData.week,
      cachedPriceChartData: priceChartData,  // 缓存所有周期的数据
      radarData: radarData,
      compareData: compareData,
      isLoading: false
    }, () => {
      this.syncDetailContext()
      // 数据加载完成后绘制图表
      setTimeout(() => {
        this.drawPriceChart()
        this.drawRadarChart()
      }, 100)
    })
    
    // 先同步收藏状态，再启动 MQTT（失败回退轮询），避免初始收藏态与远程命令竞态
    this.checkFavoriteStatus().finally(() => {
      this.loadOperationLogs()
      this.startRemoteControl()
    })
  },

  checkFavoriteStatus: function () {
    const code = this.data.etfData.etf_code
    const openid = app.globalData.openid || 'local_user'
    const localFavorites = storage.getFavorites()
    const localFavorite = localFavorites.some(item => item.code === code)

    // 请求序号：期间发生过收藏切换（或页面销毁）时丢弃过期结果，防止星星被回拨
    const seq = (this._favoriteCheckSeq || 0) + 1
    this._favoriteCheckSeq = seq
    const checkStartedAt = Date.now()

    return app.request({
      url: '/user/favorite',
      method: 'GET',
      data: { openid }
    }).then((favorites) => {
      if (this._isUnloaded || seq !== this._favoriteCheckSeq) return
      // 检查发起后用户刚切换过收藏：丢弃本次结果，避免覆盖用户操作
      if (this._lastFavoriteToggleAt && this._lastFavoriteToggleAt > checkStartedAt) return
      // 与收藏页/我的页口径一致：服务端或本地任一存在即视为已收藏
      const isFavorite = localFavorite || (favorites || []).some(item => item.etf_code === code)
      this.setData({ isFavorite })
    }).catch(() => {
      if (this._isUnloaded || seq !== this._favoriteCheckSeq) return
      if (this._lastFavoriteToggleAt && this._lastFavoriteToggleAt > checkStartedAt) return
      this.setData({ isFavorite: localFavorite })
    })
  },

  setChartPeriod: function (e) {
    const period = typeof e === 'string' ? e : e.currentTarget.dataset.period
    const cachedData = this.data.cachedPriceChartData
    
    this.setData({ chartPeriod: period })
    
    // 从缓存中快速获取数据
    if (cachedData && cachedData[period]) {
      this.setData({ priceChartData: cachedData[period] }, () => {
        setTimeout(() => {
          this.drawPriceChart()
        }, 100)
      })
    } else {
      // 如果没有缓存，则使用当前ETF数据重新生成
      const code = this.data.etfData.etf_code
      const priceChartData = this.buildPriceChartData(code, null)
      this.setData({
        priceChartData: priceChartData[period],
        cachedPriceChartData: priceChartData
      }, () => {
        setTimeout(() => {
          this.drawPriceChart()
        }, 100)
      })
    }
  },

  getPeriodOrder: function () {
    return ['week', 'month', 'year']
  },

  goPrevChartPeriod: function () {
    const periods = this.getPeriodOrder()
    const currentIndex = periods.indexOf(this.data.chartPeriod)
    const nextIndex = (currentIndex - 1 + periods.length) % periods.length
    const period = periods[nextIndex]
    this.setChartPeriod(period)
    return period
  },

  goNextChartPeriod: function () {
    const periods = this.getPeriodOrder()
    const currentIndex = periods.indexOf(this.data.chartPeriod)
    const nextIndex = (currentIndex + 1) % periods.length
    const period = periods[nextIndex]
    this.setChartPeriod(period)
    return period
  },

  getVisibleChartData: function (chartData) {
    if (!chartData) return null

    const zoomLevel = this.data.chartZoomLevel || 1
    if (zoomLevel <= 1) {
      return chartData
    }

    const windowRatio = zoomLevel >= 2 ? 0.5 : 0.7
    const visibleCount = Math.max(2, Math.round(chartData.etfPrices.length * windowRatio))
    const startIndex = Math.max(0, chartData.etfPrices.length - visibleCount)
    const etfPrices = chartData.etfPrices.slice(startIndex)
    const benchmarkPrices = chartData.benchmarkPrices.slice(startIndex)
    const labels = chartData.labels.slice(startIndex)
    const allPrices = etfPrices.concat(benchmarkPrices)

    return {
      etfPrices,
      benchmarkPrices,
      labels,
      minPrice: Math.min(...allPrices) * 0.99,
      maxPrice: Math.max(...allPrices) * 1.01
    }
  },

  applyChartZoom: function (direction) {
    const levels = [1, 1.5, 2]
    const currentIndex = levels.indexOf(this.data.chartZoomLevel)
    let nextIndex = currentIndex

    if (direction === 'zoom_in' && currentIndex < levels.length - 1) {
      nextIndex += 1
    } else if (direction === 'zoom_out' && currentIndex > 0) {
      nextIndex -= 1
    }

    const nextLevel = levels[nextIndex]
    this.setData({ chartZoomLevel: nextLevel }, () => {
      this.drawPriceChart()
    })
    return nextLevel
  },

  appendOperationLog: function (log) {
    const currentLogs = this.data.operationLogs || []
    const nextLog = this.normalizeOperationLog({
      ...log,
      clientEcho: log.clientEcho !== false
    })
    this.setData({
      operationLogs: this.mergeOperationLogs([], [nextLog].concat(currentLogs))
    })
  },

  formatNow: function () {
    const now = new Date()
    const pad = (value) => String(value).padStart(2, '0')
    return `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`
  },

  getActionText: function (action, payload = {}) {
    const periodLabelMap = {
      week: '近一周',
      month: '近一月',
      year: '近一年'
    }
    if (action === 'prev_period' || action === 'next_period') {
      return `已切换到${periodLabelMap[payload.period || this.data.chartPeriod] || '新的K线周期'}`
    }
    if (action === 'zoom_in') {
      return '已放大K线'
    }
    if (action === 'zoom_out') {
      return '已缩小K线'
    }
    if (action === 'toggle_favorite') {
      return this.data.isFavorite ? '已收藏当前ETF' : '已取消收藏'
    }
    return '已执行操作'
  },

  syncGestureLog: function (action, source, detail, payload = {}) {
    const etfCode = this.data.etfData?.etf_code
    app.request({
      url: '/gesture/action',
      method: 'POST',
      data: {
        openid: app.globalData.openid || 'local_user',
        action,
        source,
        page: 'etf_detail',
        etf_code: etfCode,
        detail,
        enqueue_control: false,
        payload
      }
    }).catch((err) => {
      console.warn('同步手势日志失败:', err)
    })
  },

  loadOperationLogs: function () {
    const etfCode = this.data.etfData?.etf_code
    if (!etfCode) return

    app.request({
      url: '/gesture/logs',
      method: 'GET',
      data: {
        openid: app.globalData.openid || 'local_user',
        page: 'etf_detail',
        etf_code: etfCode,
        limit: 10
      }
    }).then((logs) => {
      if (this._isUnloaded) return
      this.setData({
        operationLogs: this.mergeOperationLogs(logs || [], this.data.operationLogs || [])
      })
    }).catch((err) => {
      console.warn('加载操作日志失败:', err)
    })
  },

  startRemoteControl: function () {
    if (this._isUnloaded) {
      return
    }
    if (!this.data.remoteControlEnabled || !this.data.etfData?.etf_code) {
      return
    }

    // MQTT 优先；连接建立前先保持 3s 轮询兜底，连接成功后由 handleMqttStatus 停掉轮询
    this.startMqtt()
    this.startRemotePolling()
  },

  stopRemoteControl: function () {
    this.stopMqtt()
    this.stopRemotePolling()
    this.stopLogsRefresh()
  },

  startMqtt: function () {
    if (this._isUnloaded || this._mqtt) {
      return
    }
    this._mqtt = mqttClient.connect({
      openid: app.globalData.openid || 'local_user',
      onCommand: (command) => this.handleMqttCommand(command),
      onStatusChange: (status) => this.handleMqttStatus(status)
    })
  },

  stopMqtt: function () {
    if (this._mqtt) {
      this._mqtt.close()
      this._mqtt = null
    }
    if (this.data.mqttConnected && !this._isUnloaded) {
      this.setData({ mqttConnected: false })
    }
  },

  handleMqttStatus: function (status) {
    if (this._isUnloaded) {
      return
    }
    const connected = !!(status && status.mqtt)
    if (this.data.mqttConnected !== connected) {
      this.setData({ mqttConnected: connected })
    }
    if (connected) {
      // 实时通道就绪：停掉 3s 轮询，仅保留低频日志刷新
      this.stopRemotePolling()
      this.startLogsRefresh()
      this.loadOperationLogs()
    } else {
      // 未启用/连接失败/断开：回退 HTTP 轮询
      this.stopLogsRefresh()
      this.startRemotePolling()
    }
  },

  handleMqttCommand: function (command) {
    if (this._isUnloaded || !command) {
      return
    }
    if (!this.data.remoteControlEnabled || !this.data.etfData?.etf_code) {
      return
    }
    // 只执行当前页面、当前 ETF 的指令（etf_code 为空表示全局动作）
    if (command.page && command.page !== 'etf_detail') {
      return
    }
    if (command.etf_code && command.etf_code !== this.data.etfData.etf_code) {
      return
    }

    const commandId = command.id
    if (commandId !== undefined && this.executingRemoteCommandIds[commandId]) {
      return
    }
    if (commandId !== undefined) {
      this.executingRemoteCommandIds[commandId] = true
    }

    const result = this.applyGestureAction(command.command, {
      source: 'remote',
      payload: command.payload || {}
    })

    // MQTT ack 优先；发布失败回退 HTTP ack，保证闭环
    const ackSent = this._mqtt
      ? this._mqtt.publishAck(commandId, result.logText, result.logText)
      : false
    const ackPromise = ackSent
      ? Promise.resolve()
      : this.ackRemoteCommand(command, result.logText)

    ackPromise.then(() => {
      this.loadOperationLogs()
    }).catch((err) => {
      console.warn('远程接管回执失败:', err)
    }).finally(() => {
      // 延迟释放去重标记，覆盖 ack 落库前轮询仍返回同一指令的竞态窗口
      if (commandId !== undefined) {
        setTimeout(() => {
          delete this.executingRemoteCommandIds[commandId]
        }, 10000)
      }
    })
  },

  startLogsRefresh: function () {
    if (this._isUnloaded || this.logsRefreshTimer) {
      return
    }
    this.logsRefreshTimer = setInterval(() => {
      this.loadOperationLogs()
    }, 10000)
  },

  stopLogsRefresh: function () {
    if (this.logsRefreshTimer) {
      clearInterval(this.logsRefreshTimer)
      this.logsRefreshTimer = null
    }
  },

  startRemotePolling: function () {
    if (this._isUnloaded) {
      return
    }
    if (!this.data.remoteControlEnabled || !this.data.etfData?.etf_code) {
      return
    }

    this.stopRemotePolling()
    this.remotePollingTimer = setInterval(() => {
      this.pollRemoteCommands()
      this.loadOperationLogs()
    }, 3000)
  },

  stopRemotePolling: function () {
    if (this.remotePollingTimer) {
      clearInterval(this.remotePollingTimer)
      this.remotePollingTimer = null
    }
  },

  pollRemoteCommands: function () {
    if (!this.data.remoteControlEnabled || !this.data.etfData?.etf_code) {
      return
    }

    app.request({
      url: '/remote-control/pending',
      method: 'GET',
      data: {
        openid: app.globalData.openid || 'local_user',
        page: 'etf_detail',
        etf_code: this.data.etfData.etf_code
      }
    }).then((command) => {
      if (!command) return
      if (this._isUnloaded) return
      if (this.executingRemoteCommandIds[command.id]) {
        return
      }
      this.executingRemoteCommandIds[command.id] = true
      const result = this.applyGestureAction(command.command, {
        source: 'remote',
        payload: command.payload || {}
      })
      this.ackRemoteCommand(command, result.logText).then(() => {
        this.loadOperationLogs()
      }).catch((err) => {
        console.warn('远程接管回执失败:', err)
      }).finally(() => {
        delete this.executingRemoteCommandIds[command.id]
      })
    }).catch((err) => {
      console.warn('轮询远程控制命令失败:', err)
    })
  },

  applyGestureAction: function (action, options = {}) {
    const payload = options.payload || {}
    const source = options.source || 'gesture'
    if (!VALID_GESTURE_ACTIONS.includes(action)) {
      return { logText: '收到未知操作' }
    }
    let logText = ''

    if (action === 'prev_period') {
      const period = this.goPrevChartPeriod()
      logText = this.getActionText(action, { period })
    } else if (action === 'next_period') {
      const period = this.goNextChartPeriod()
      logText = this.getActionText(action, { period })
    } else if (action === 'zoom_in' || action === 'zoom_out') {
      this.applyChartZoom(action)
      logText = this.getActionText(action)
    } else if (action === 'toggle_favorite') {
      const isFavorite = this.toggleFavoriteWithOptions({
        silent: true,
        source: options.source || 'gesture'
      })
      logText = isFavorite ? '已收藏当前ETF' : '已取消收藏'
    } else {
      logText = '收到未知操作'
    }

    if (action !== 'toggle_favorite') {
      const prefix = source === 'remote' ? '远程接管' : '手势'
      this.appendOperationLog({
        action,
        action_label: logText,
        source,
        detail: `${prefix}：${logText}`
      })
    }

    if (source !== 'remote') {
      this.syncGestureLog(action, source, logText, payload)
    }

    return { logText }
  },

  getLinePoints: function (prices, minPrice, maxPrice) {
    const range = maxPrice - minPrice || 1
    return prices.map((price, index) => {
      const x = (index / (prices.length - 1)) * 100
      const y = 100 - ((price - minPrice) / range) * 100
      return `${x},${y}`
    }).join(' ')
  },

  getRadarPoints: function (values) {
    const centerX = 100
    const centerY = 100
    const maxValue = 100
    const points = values.map((value, index) => {
      const angle = (index * 72 - 90) * Math.PI / 180
      const radius = (value / maxValue) * 80
      const x = centerX + radius * Math.cos(angle)
      const y = centerY + radius * Math.sin(angle)
      return `${x},${y}`
    })
    return points.join(' ')
  },

  drawPriceChart: function () {
    const query = wx.createSelectorQuery().in(this)
    query.select('#priceChart').fields({ node: true, size: true }).exec((res) => {
      if (!res[0]) return
      const canvas = res[0].node
      const ctx = canvas.getContext('2d')
      const dpr = wx.getWindowInfo ? wx.getWindowInfo().pixelRatio : (wx.getSystemInfoSync ? wx.getSystemInfoSync().pixelRatio : 2)
      canvas.width = res[0].width * dpr
      canvas.height = res[0].height * dpr
      ctx.scale(dpr, dpr)
      
      const width = res[0].width
      const height = res[0].height
      const chartData = this.getVisibleChartData(this.data.priceChartData)
      if (!chartData) return
      
      // 清除画布
      ctx.clearRect(0, 0, width, height)
      
      const padding = { top: 20, right: 20, bottom: 20, left: 20 }
      const chartWidth = width - padding.left - padding.right
      const chartHeight = height - padding.top - padding.bottom
      
      const range = chartData.maxPrice - chartData.minPrice || 1
      
      // 绘制ETF线
      ctx.beginPath()
      ctx.strokeStyle = '#6366f1'
      ctx.lineWidth = 3
      ctx.lineJoin = 'round'
      ctx.lineCap = 'round'
      
      chartData.etfPrices.forEach((price, index) => {
        const x = padding.left + (index / (chartData.etfPrices.length - 1)) * chartWidth
        const y = padding.top + chartHeight - ((price - chartData.minPrice) / range) * chartHeight
        if (index === 0) {
          ctx.moveTo(x, y)
        } else {
          ctx.lineTo(x, y)
        }
      })
      ctx.stroke()
      
      // 绘制ETF点
      chartData.etfPrices.forEach((price, index) => {
        const x = padding.left + (index / (chartData.etfPrices.length - 1)) * chartWidth
        const y = padding.top + chartHeight - ((price - chartData.minPrice) / range) * chartHeight
        ctx.beginPath()
        ctx.fillStyle = '#6366f1'
        ctx.arc(x, y, 5, 0, Math.PI * 2)
        ctx.fill()
        // 白色边框
        ctx.beginPath()
        ctx.strokeStyle = '#ffffff'
        ctx.lineWidth = 2
        ctx.arc(x, y, 5, 0, Math.PI * 2)
        ctx.stroke()
      })
      
      // 绘制基准线
      ctx.beginPath()
      ctx.strokeStyle = '#9ca3af'
      ctx.lineWidth = 2
      ctx.setLineDash([5, 5])
      
      chartData.benchmarkPrices.forEach((price, index) => {
        const x = padding.left + (index / (chartData.benchmarkPrices.length - 1)) * chartWidth
        const y = padding.top + chartHeight - ((price - chartData.minPrice) / range) * chartHeight
        if (index === 0) {
          ctx.moveTo(x, y)
        } else {
          ctx.lineTo(x, y)
        }
      })
      ctx.stroke()
      ctx.setLineDash([])
      
      // 绘制基准点
      chartData.benchmarkPrices.forEach((price, index) => {
        const x = padding.left + (index / (chartData.benchmarkPrices.length - 1)) * chartWidth
        const y = padding.top + chartHeight - ((price - chartData.minPrice) / range) * chartHeight
        ctx.beginPath()
        ctx.fillStyle = '#9ca3af'
        ctx.arc(x, y, 4, 0, Math.PI * 2)
        ctx.fill()
        ctx.beginPath()
        ctx.strokeStyle = '#ffffff'
        ctx.lineWidth = 2
        ctx.arc(x, y, 4, 0, Math.PI * 2)
        ctx.stroke()
      })
    })
  },

  drawRadarChart: function () {
    const query = wx.createSelectorQuery().in(this)
    query.select('#radarChart').fields({ node: true, size: true }).exec((res) => {
      if (!res[0]) return
      const canvas = res[0].node
      const ctx = canvas.getContext('2d')
      const dpr = wx.getWindowInfo ? wx.getWindowInfo().pixelRatio : (wx.getSystemInfoSync ? wx.getSystemInfoSync().pixelRatio : 2)
      canvas.width = res[0].width * dpr
      canvas.height = res[0].height * dpr
      ctx.scale(dpr, dpr)
      
      const width = res[0].width
      const height = res[0].height
      const radarData = this.data.radarData
      if (!radarData) return
      
      ctx.clearRect(0, 0, width, height)
      
      const centerX = width / 2
      const centerY = height / 2 - 10
      const maxRadius = Math.min(width, height) / 2 - 60
      const numAxes = radarData.labels.length
      const angleStep = (Math.PI * 2) / numAxes
      
      // 绘制背景网格
      const gridLevels = [0.2, 0.4, 0.6, 0.8, 1.0]
      gridLevels.forEach(level => {
        ctx.beginPath()
        ctx.strokeStyle = '#e2e8f0'
        ctx.lineWidth = 1
        for (let i = 0; i <= numAxes; i++) {
          const angle = i * angleStep - Math.PI / 2
          const x = centerX + Math.cos(angle) * maxRadius * level
          const y = centerY + Math.sin(angle) * maxRadius * level
          if (i === 0) {
            ctx.moveTo(x, y)
          } else {
            ctx.lineTo(x, y)
          }
        }
        ctx.closePath()
        ctx.stroke()
      })
      
      // 绘制轴线
      for (let i = 0; i < numAxes; i++) {
        const angle = i * angleStep - Math.PI / 2
        ctx.beginPath()
        ctx.strokeStyle = '#e2e8f0'
        ctx.lineWidth = 1
        ctx.moveTo(centerX, centerY)
        ctx.lineTo(centerX + Math.cos(angle) * maxRadius, centerY + Math.sin(angle) * maxRadius)
        ctx.stroke()
      }
      
      // 绘制数据区域
      const values = radarData.values
      ctx.beginPath()
      ctx.fillStyle = 'rgba(99, 102, 241, 0.3)'
      ctx.strokeStyle = '#6366f1'
      ctx.lineWidth = 2
      
      values.forEach((value, index) => {
        const angle = index * angleStep - Math.PI / 2
        const radius = (value / 100) * maxRadius
        const x = centerX + Math.cos(angle) * radius
        const y = centerY + Math.sin(angle) * radius
        if (index === 0) {
          ctx.moveTo(x, y)
        } else {
          ctx.lineTo(x, y)
        }
      })
      ctx.closePath()
      ctx.fill()
      ctx.stroke()
      
      // 绘制数据点
      values.forEach((value, index) => {
        const angle = index * angleStep - Math.PI / 2
        const radius = (value / 100) * maxRadius
        const x = centerX + Math.cos(angle) * radius
        const y = centerY + Math.sin(angle) * radius
        ctx.beginPath()
        ctx.fillStyle = '#6366f1'
        ctx.arc(x, y, 6, 0, Math.PI * 2)
        ctx.fill()
        ctx.beginPath()
        ctx.strokeStyle = '#ffffff'
        ctx.lineWidth = 2
        ctx.arc(x, y, 6, 0, Math.PI * 2)
        ctx.stroke()
      })
      
      // 绘制标签
      ctx.font = '24rpx sans-serif'
      ctx.fillStyle = '#64748b'
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      
      radarData.labels.forEach((label, index) => {
        const angle = index * angleStep - Math.PI / 2
        const labelRadius = maxRadius + 35
        const x = centerX + Math.cos(angle) * labelRadius
        const y = centerY + Math.sin(angle) * labelRadius
        ctx.fillText(label, x, y)
      })
    })
  },

  toggleFavorite: function () {
    return this.toggleFavoriteWithOptions({})
  },

  toggleFavoriteWithOptions: function (options = {}) {
    const etfData = this.data.etfData
    const favorites = storage.getFavorites()
    const code = etfData.etf_code
    const openid = app.globalData.openid || 'local_user'
    const silent = !!options.silent
    const nextIsFavorite = !this.data.isFavorite

    // 记录切换时间，供 checkFavoriteStatus 丢弃过期响应
    this._lastFavoriteToggleAt = Date.now()

    if (!nextIsFavorite) {
      const previousFavorites = storage.getFavorites()
      const newFavorites = favorites.filter(item => item.code !== code)
      storage.saveFavorites(newFavorites)
      this.setData({ isFavorite: false })

      app.request({
        url: '/user/favorite/remove',
        method: 'POST',
        data: { openid, etf_code: code }
      }).catch((err) => {
        console.warn('后端取消收藏失败，已回滚本地状态:', err)
        // 回滚本地收藏，避免本地与服务端永久分歧
        storage.saveFavorites(previousFavorites)
        this.setData({ isFavorite: true })
        if (!silent) {
          wx.showToast({ title: '同步失败，已恢复收藏', icon: 'none' })
        }
      })

      if (!silent) {
        wx.showToast({
          title: '已取消收藏',
          icon: 'success'
        })
      }
    } else {
      const previousFavorites = storage.getFavorites()
      const favoriteItem = {
        code: etfData.etf_code,
        name: etfData.etf_name,
        price: etfData.current_price,
        change: etfData.change,
        changeRate: etfData.change_rate,
        type: etfData.index_type
      }
      if (!favorites.some(item => item.code === code)) {
        favorites.push(favoriteItem)
      }
      storage.saveFavorites(favorites)
      this.setData({ isFavorite: true })

      app.request({
        url: '/user/favorite/add',
        method: 'POST',
        data: { openid, etf_code: code }
      }).catch((err) => {
        console.warn('后端收藏失败，已回滚本地状态:', err)
        // 回滚本地收藏，避免本地与服务端永久分歧
        storage.saveFavorites(previousFavorites)
        this.setData({ isFavorite: false })
        if (!silent) {
          wx.showToast({ title: '同步失败，已取消收藏', icon: 'none' })
        }
      })

      if (!silent) {
        wx.showToast({
          title: '收藏成功',
          icon: 'success'
        })
      }
    }

    if (options.source === 'gesture' || options.source === 'remote') {
      this.appendOperationLog({
        action: 'toggle_favorite',
        action_label: nextIsFavorite ? '已收藏当前ETF' : '已取消收藏',
        source: options.source,
        detail: `${options.source === 'remote' ? '远程接管' : '手势'}：${nextIsFavorite ? '已收藏当前ETF' : '已取消收藏'}`
      })
    }

    return nextIsFavorite
  },

  goToTrade: function () {
    const code = this.data.etfData.etf_code
    const name = this.data.etfData.etf_name
    const price = this.data.etfData.current_price
    wx.navigateTo({
      url: `/pages/simulation/trade?code=${code}&name=${encodeURIComponent(name)}&price=${price}`
    })
  }
})
