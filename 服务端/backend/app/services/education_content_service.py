EDUCATION_DETAILS = {
    1: {
        "id": 1,
        "title": "什么是ETF",
        "category": "基础知识",
        "duration": "5分钟",
        "content": (
            "ETF（Exchange Traded Fund）即交易所交易基金，是一种在证券交易所上市交易的开放式基金产品。"
            "它结合了封闭式基金和开放式基金的特点：像封闭式基金一样在交易所交易，"
            "又像开放式基金一样可以申购赎回。"
        ),
        "key_points": [
            "ETF追踪特定指数",
            "实时交易，流动性强",
            "分散投资，风险较低",
            "管理费用相对低廉",
        ],
    },
    2: {
        "id": 2,
        "title": "宽基ETF与行业ETF的区别",
        "category": "基础知识",
        "duration": "8分钟",
        "content": (
            "宽基ETF追踪大盘指数，如沪深300、上证50、中证500等，覆盖多个行业，分散化程度高。"
            "行业ETF则专注于特定行业或主题，如科技、消费、医药等，行业集中度高。"
        ),
        "key_points": [
            "宽基ETF风险分散，适合长期投资",
            "行业ETF收益弹性大，风险相对较高",
            "根据风险偏好选择合适类型",
        ],
    },
    3: {
        "id": 3,
        "title": "ETF定投策略详解",
        "category": "投资策略",
        "duration": "10分钟",
        "content": (
            "定投是定期定额投资的简称，指在固定的时间以固定的金额投资于指定的ETF。"
            "这种方式可以有效平滑市场波动，降低择时风险。"
        ),
        "key_points": [
            "定期定额，纪律性强",
            "下跌时买入更多份额",
            "长期坚持效果更佳",
            "可根据市场情况调整金额",
        ],
    },
    4: {
        "id": 4,
        "title": "如何选择适合自己的ETF",
        "category": "投资策略",
        "duration": "12分钟",
        "content": (
            "选择ETF时可从跟踪指数、费率水平、基金规模、流动性和自身风险承受能力等角度综合考虑。"
            "宽基ETF通常更适合作为入门和长期配置学习对象。"
        ),
        "key_points": [
            "先看跟踪指数与投资范围",
            "关注规模、流动性和费率",
            "结合自身风险承受能力",
            "优先选择规则清晰、透明度高的产品",
        ],
    },
    5: {
        "id": 5,
        "title": "ETF风险与收益分析",
        "category": "风险教育",
        "duration": "6分钟",
        "content": (
            "ETF收益与其跟踪指数表现密切相关，但并不意味着没有风险。"
            "理解ETF风险时，应重点关注波动性、流动性、跟踪误差、回撤水平以及市场环境变化。"
        ),
        "key_points": [
            "收益与指数表现相关",
            "风险要看波动、回撤和流动性",
            "跟踪误差会影响投资体验",
            "应结合个人风险承受能力理解产品",
        ],
    },
    6: {
        "id": 6,
        "title": "常见投资误区",
        "category": "风险教育",
        "duration": "7分钟",
        "content": (
            "常见误区包括只看短期涨跌、忽视跟踪误差和流动性、把ETF当作无风险产品，"
            "以及在不了解自身风险承受能力的情况下盲目跟风。"
        ),
        "key_points": [
            "不要只看短期涨跌",
            "ETF并非无风险产品",
            "要重视流动性与跟踪误差",
            "避免盲目跟风和情绪化决策",
        ],
    },
}


def get_education_detail_content(item_id):
    return EDUCATION_DETAILS.get(item_id)


def get_education_detail_list():
    return [
        {
            "id": item["id"],
            "title": item["title"],
            "category": item["category"],
            "duration": item["duration"],
        }
        for item in EDUCATION_DETAILS.values()
    ]


def get_all_education_details():
    return list(EDUCATION_DETAILS.values())
