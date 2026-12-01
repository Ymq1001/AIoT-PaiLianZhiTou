// 教育内容本地兜底数据
// 正常情况以后端 /education/list、/education/detail/<id> 为准（6 篇）；
// 后端不可达时用这里的 10 篇 mock 兜底展示。

const MOCK_EDUCATION_LIST = [
  { id: 1, title: '什么是ETF？', category: '基础知识', icon: '基础', description: '交易型开放式指数基金详解', difficulty: '入门' },
  { id: 2, title: '宽基指数ETF解读', category: '基础知识', icon: '基础', description: '沪深300、上证50等宽基ETF介绍', difficulty: '入门' },
  { id: 3, title: 'ETF交易规则', category: '基础知识', icon: '基础', description: 'T+1交易、涨跌停等规则', difficulty: '入门' },
  { id: 4, title: '定投策略详解', category: '投资策略', icon: '策略', description: '定期定额投资的原理与技巧', difficulty: '进阶' },
  { id: 5, title: '行业ETF配置指南', category: '投资策略', icon: '策略', description: '如何配置行业主题ETF', difficulty: '进阶' },
  { id: 6, title: '指数估值方法', category: '投资策略', icon: '策略', description: 'PE、PB等估值指标的应用', difficulty: '进阶' },
  { id: 7, title: '资产配置原理', category: '投资策略', icon: '策略', description: '如何构建ETF投资组合', difficulty: '进阶' },
  { id: 8, title: 'ETF风险评估', category: '风险教育', icon: '风险', description: '了解ETF投资的风险等级', difficulty: '重要' },
  { id: 9, title: '分散投资原则', category: '风险教育', icon: '风险', description: '如何通过ETF实现资产分散', difficulty: '重要' },
  { id: 10, title: '止损止盈策略', category: '风险教育', icon: '风险', description: '设定合理的投资止损点', difficulty: '重要' }
]

const MOCK_EDUCATION_DETAILS = {
  '1': {
    id: '1', title: '什么是ETF？', category: '基础知识', duration: '5分钟',
    content: 'ETF（Exchange Traded Fund）即交易型开放式指数基金，是一种在交易所上市交易的、基金份额可变的开放式基金。\n\nETF结合了封闭式基金和开放式基金的运作特点，投资者既可以向基金管理公司申购或赎回基金份额，也可以像买卖股票一样在二级市场上买卖ETF份额。\n\nETF通常采用被动式投资策略跟踪某一标的指数，具有分散投资、透明度高、成本低廉等特点。',
    key_points: ['交易所上市，像股票一样交易', '跟踪特定指数，被动管理', '分散投资，风险较低', '费用低廉，透明度高'],
    author: 'ETF学院', view_count: 12580, create_time: '2024-01-10'
  },
  '2': {
    id: '2', title: '宽基指数ETF解读', category: '基础知识', duration: '8分钟',
    content: '宽基指数ETF是指跟踪大盘指数的ETF产品，如沪深300ETF、上证50ETF、创业板ETF等。\n\n常见宽基指数：\n1. 沪深300指数：覆盖沪深两市300只优质股票\n2. 上证50指数：上海市场规模最大的50只股票\n3. 创业板指：创业板市场的代表性企业\n4. 中证500指数：沪深两市中等规模企业\n\n投资宽基ETF的优势：\n• 分散风险：覆盖众多优质股票\n• 成本低廉：管理费率通常在0.5%以下\n• 流动性好：交易活跃，买卖方便\n• 适合定投：平滑市场波动风险',
    key_points: ['宽基ETF风险分散，适合长期投资', '覆盖多个行业与龙头公司', '费率低、流动性好'],
    author: '投资顾问团队', view_count: 8920, create_time: '2024-01-15'
  },
  '3': {
    id: '3', title: 'ETF交易规则', category: '基础知识', duration: '7分钟',
    content: 'ETF交易规则与股票类似，但也有其独特之处。\n\n交易时间：\n• 周一至周五：上午9:30-11:30，下午13:00-15:00\n• 法定节假日不交易\n\n交易单位：\n• 最小交易单位为1手（100份）\n\n交易费用：\n• 佣金：买卖时券商收取的费用\n• 印花税：ETF交易免征印花税',
    key_points: ['最小交易单位为100份', 'ETF交易免征印花税', '关注成交量，避免流动性不足'],
    author: 'ETF学院', view_count: 10250, create_time: '2024-01-13'
  },
  '4': {
    id: '4', title: '定投策略详解', category: '投资策略', duration: '10分钟',
    content: '定投是指定期定额投资，是一种稳健的投资方式。\n\n定投的优势：\n1. 摊平成本：定期买入，自动在低点多买、高点少买\n2. 强制储蓄：养成良好的投资习惯\n3. 降低择时难度：无需判断市场高点低点\n4. 复利效应：长期坚持获得复利收益\n\n适合人群：上班族、新手投资者、风险偏好较低者',
    key_points: ['定期定额，纪律性强', '下跌时买入更多份额', '长期坚持效果更佳'],
    author: 'ETF研究中心', view_count: 6540, create_time: '2024-01-18'
  },
  '5': {
    id: '5', title: '行业ETF配置指南', category: '投资策略', duration: '9分钟',
    content: '行业ETF专注于特定行业或主题，是获取行业beta收益的工具。\n\n常见行业ETF分类：\n1. 金融地产：银行、保险、券商等\n2. 消费行业：食品饮料、家电、零售等\n3. 科技成长：半导体、软件服务、新能源等\n4. 医药健康：医药制造、医疗器械等\n\n配置建议：\n• 根据经济周期选择行业\n• 关注行业景气度变化\n• 控制单一行业仓位（建议不超过30%）',
    key_points: ['行业ETF收益弹性大，风险相对较高', '控制单一行业仓位', '结合宽基ETF进行配置'],
    author: '行业研究团队', view_count: 5680, create_time: '2024-01-22'
  },
  '6': {
    id: '6', title: '指数估值方法', category: '风险教育', duration: '8分钟',
    content: '指数估值是判断市场高低的重要方法。\n\n常用估值指标：\n1. PE（市盈率）：股价与盈利的比率\n2. PB（市净率）：股价与净资产的比率\n3. PS（市销率）：股价与销售额的比率\n4. 股息率：分红与股价的比率\n\n估值应用：\n• 低于历史均值时可逐步建仓\n• 高于历史均值时注意风险\n• 结合基本面分析，不单纯依赖估值',
    key_points: ['PE适合盈利稳定的行业', 'PB适合重资产行业', '估值需结合基本面分析'],
    author: '风险控制团队', view_count: 4520, create_time: '2024-01-20'
  },
  '7': {
    id: '7', title: '资产配置原理', category: '投资策略', duration: '11分钟',
    content: '资产配置是投资组合管理的核心。\n\n配置原则：\n1. 分散投资：不要把所有资金投入单一资产\n2. 风险匹配：根据风险承受能力配置\n3. 动态平衡：定期调整组合比例\n4. 长期视角：资产配置是长期策略\n\nETF配置建议：\n• 宽基ETF作为核心配置\n• 行业ETF作为卫星配置\n• 债券ETF作为防守配置',
    key_points: ['分散投资，不要押注单一资产', '风险与配置要匹配', '宽基打底、行业增强'],
    author: '量化研究团队', view_count: 4280, create_time: '2024-01-25'
  },
  '8': {
    id: '8', title: 'ETF风险评估', category: '投资策略', duration: '6分钟',
    content: '投资ETF同样存在风险，需要理性看待。\n\n主要风险类型：\n1. 市场风险：受大盘整体走势影响\n2. 跟踪误差：ETF净值与标的指数的偏差\n3. 流动性风险：部分ETF成交量较小\n4. 汇率风险：QDII ETF受汇率影响\n\n风险提示：过往业绩不代表未来表现，投资有风险，入市需谨慎。',
    key_points: ['收益与指数表现相关', '风险要看波动、回撤和流动性', '分散投资，不要押注单一品种'],
    author: '资产配置中心', view_count: 5120, create_time: '2024-01-28'
  },
  '9': {
    id: '9', title: '分散投资原则', category: '风险教育', duration: '7分钟',
    content: '分散投资是降低风险的有效方法。\n\n分散投资的维度：\n1. 资产类别分散：股票、债券、现金等\n2. 行业分散：不要集中在单一行业\n3. 地域分散：国内、海外市场\n4. 时间分散：通过定投实现\n\n分散投资误区：\n• 持有太多标的导致难以管理\n• 分散不代表风险消失\n• 同类资产分散效果有限',
    key_points: ['分散投资降低组合风险', '避免同类资产重复配置', '建议持有5-10只相关性较低的ETF'],
    author: '风险教育团队', view_count: 3890, create_time: '2024-02-01'
  },
  '10': {
    id: '10', title: '止损止盈策略', category: '风险教育', duration: '7分钟',
    content: '止损止盈是控制风险、保护收益的重要手段。\n\n止损策略：\n1. 固定比例止损：亏损达到一定比例（如10%）止损\n2. 均线止损：跌破重要均线止损\n3. 基本面止损：公司基本面恶化止损\n\n止盈策略：\n1. 目标止盈：达到预期收益（如20%）止盈\n2. 分批止盈：逐步减仓锁定收益\n3. 移动止盈：跟随价格上涨调整止盈点',
    key_points: ['预设止损止盈点', '严格执行，不情绪化', '根据市场情况调整'],
    author: '交易策略团队', view_count: 4650, create_time: '2024-02-05'
  }
}

module.exports = {
  MOCK_EDUCATION_LIST,
  MOCK_EDUCATION_DETAILS
}
