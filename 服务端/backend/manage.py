from backend.app import create_app, db
from backend.app.models import ETFBasicInfo, ETFDailyQuotes, ETFFactors
from datetime import date
from sqlalchemy import inspect, text

app = create_app()


def check_runtime_config():
    with app.app_context():
        if app.config.get('DEEPSEEK_API_KEY'):
            print("DeepSeek API Key 已配置，问答将优先尝试云端模型。")
        else:
            app.logger.warning("DEEPSEEK_API_KEY 未配置，问答请求会自动回退到本地兜底回答。")
            print("警告：DEEPSEEK_API_KEY 未配置，问答请求会自动回退到本地兜底回答。")

def migrate_user_info():
    """轻量迁移：为已存在的 user_info 表补齐新增列（不删库、不丢数据）。"""
    columns = {col['name'] for col in inspect(db.engine).get_columns('user_info')}
    with db.engine.begin() as conn:
        if 'password_hash' not in columns:
            conn.execute(text('ALTER TABLE user_info ADD COLUMN password_hash VARCHAR(255)'))
            print("user_info 表已补充 password_hash 列")
        if 'profile_data' not in columns:
            conn.execute(text('ALTER TABLE user_info ADD COLUMN profile_data TEXT'))
            print("user_info 表已补充 profile_data 列")

def init_db():
    with app.app_context():
        db.create_all()
        print("数据库表创建成功")
        migrate_user_info()

        # ETF 基础数据：按代码补齐缺失项（幂等，兼容已存在的旧库）
        # 与小程序详情/筛选/收藏页支持的 16 只 ETF 保持一致，否则收藏接口会返回 404
        etfs = [
            {'etf_code': '510300', 'etf_name': '沪深300ETF', 'index_type': '宽基', 'management_fee_rate': 0.15, 'scale': 500.5},
            {'etf_code': '510050', 'etf_name': '上证50ETF', 'index_type': '宽基', 'management_fee_rate': 0.15, 'scale': 450.2},
            {'etf_code': '159915', 'etf_name': '创业板ETF', 'index_type': '宽基', 'management_fee_rate': 0.15, 'scale': 320.8},
            {'etf_code': '512000', 'etf_name': '证券ETF', 'index_type': '行业', 'management_fee_rate': 0.50, 'scale': 58.0},
            {'etf_code': '515050', 'etf_name': '5G通信ETF', 'index_type': '主题', 'management_fee_rate': 0.45, 'scale': 42.0},
            {'etf_code': '512660', 'etf_name': '军工ETF', 'index_type': '行业', 'management_fee_rate': 0.50, 'scale': 65.0},
            {'etf_code': '510880', 'etf_name': '红利ETF', 'index_type': '宽基', 'management_fee_rate': 0.50, 'scale': 98.0},
            {'etf_code': '515000', 'etf_name': '科技ETF', 'index_type': '主题', 'management_fee_rate': 0.50, 'scale': 68.0},
            {'etf_code': '159928', 'etf_name': '消费ETF', 'index_type': '行业', 'management_fee_rate': 0.60, 'scale': 52.0},
            {'etf_code': '159901', 'etf_name': '深证100ETF', 'index_type': '宽基', 'management_fee_rate': 0.50, 'scale': 72.0},
            {'etf_code': '513100', 'etf_name': '纳指ETF', 'index_type': '海外', 'management_fee_rate': 0.80, 'scale': 38.0},
            {'etf_code': '512880', 'etf_name': '证券ETF', 'index_type': '行业', 'management_fee_rate': 0.50, 'scale': 180.3},
            {'etf_code': '512760', 'etf_name': '半导体ETF', 'index_type': '行业', 'management_fee_rate': 0.50, 'scale': 210.6},
            {'etf_code': '513050', 'etf_name': '中概互联ETF', 'index_type': '行业', 'management_fee_rate': 0.80, 'scale': 150.4},
            {'etf_code': '510500', 'etf_name': '中证500ETF', 'index_type': '宽基', 'management_fee_rate': 0.15, 'scale': 280.9},
            {'etf_code': '512480', 'etf_name': '生物医药ETF', 'index_type': '行业', 'management_fee_rate': 0.50, 'scale': 165.7}
        ]

        existing_codes = {item.etf_code for item in ETFBasicInfo.query.all()}
        missing_etfs = [item for item in etfs if item['etf_code'] not in existing_codes]
        for etf_data in missing_etfs:
            db.session.add(ETFBasicInfo(**etf_data))
        if missing_etfs:
            db.session.commit()
            print(f"ETF基础数据补充 {len(missing_etfs)} 条")
        
        if not ETFFactors.query.first():
            today = date.today()
            factors = [
                {'etf_code': '510300', 'date': today, 'momentum_factor': 0.85, 'volatility_factor': 0.72, 'liquidity_factor': 0.91, 'tracking_error_factor': 0.88, 'fund_flow_factor': 0.78, 'composite_score': 0.83},
                {'etf_code': '510050', 'date': today, 'momentum_factor': 0.78, 'volatility_factor': 0.85, 'liquidity_factor': 0.95, 'tracking_error_factor': 0.92, 'fund_flow_factor': 0.82, 'composite_score': 0.86},
                {'etf_code': '159915', 'date': today, 'momentum_factor': 0.92, 'volatility_factor': 0.45, 'liquidity_factor': 0.85, 'tracking_error_factor': 0.78, 'fund_flow_factor': 0.75, 'composite_score': 0.75},
                {'etf_code': '512880', 'date': today, 'momentum_factor': 0.65, 'volatility_factor': 0.52, 'liquidity_factor': 0.88, 'tracking_error_factor': 0.85, 'fund_flow_factor': 0.68, 'composite_score': 0.72},
                {'etf_code': '512760', 'date': today, 'momentum_factor': 0.95, 'volatility_factor': 0.38, 'liquidity_factor': 0.82, 'tracking_error_factor': 0.72, 'fund_flow_factor': 0.85, 'composite_score': 0.76},
                {'etf_code': '513050', 'date': today, 'momentum_factor': 0.72, 'volatility_factor': 0.42, 'liquidity_factor': 0.78, 'tracking_error_factor': 0.68, 'fund_flow_factor': 0.65, 'composite_score': 0.67},
                {'etf_code': '510500', 'date': today, 'momentum_factor': 0.88, 'volatility_factor': 0.62, 'liquidity_factor': 0.85, 'tracking_error_factor': 0.82, 'fund_flow_factor': 0.76, 'composite_score': 0.79},
                {'etf_code': '512480', 'date': today, 'momentum_factor': 0.68, 'volatility_factor': 0.48, 'liquidity_factor': 0.80, 'tracking_error_factor': 0.75, 'fund_flow_factor': 0.70, 'composite_score': 0.71}
            ]
            
            for factor_data in factors:
                factor = ETFFactors(**factor_data)
                db.session.add(factor)

            db.session.commit()
            print("ETF因子数据添加成功")

        # 行情种子：价格/涨跌幅与小程序前端静态数据保持一致（按代码补齐缺失项）
        today = date.today()
        quotes = [
            {'etf_code': '510300', 'nav': 4.12, 'change_rate': 1.68},
            {'etf_code': '510050', 'nav': 2.78, 'change_rate': 4.91},
            {'etf_code': '159915', 'nav': 2.35, 'change_rate': -2.08},
            {'etf_code': '512000', 'nav': 1.22, 'change_rate': 3.39},
            {'etf_code': '515050', 'nav': 1.18, 'change_rate': -1.67},
            {'etf_code': '512660', 'nav': 1.25, 'change_rate': 5.04},
            {'etf_code': '510880', 'nav': 2.56, 'change_rate': 3.22},
            {'etf_code': '515000', 'nav': 0.925, 'change_rate': -4.05},
            {'etf_code': '159928', 'nav': 5.68, 'change_rate': 2.16},
            {'etf_code': '159901', 'nav': 4.85, 'change_rate': 3.19},
            {'etf_code': '513100', 'nav': 2.158, 'change_rate': -3.19},
            {'etf_code': '512880', 'nav': 1.01, 'change_rate': -1.17},
            {'etf_code': '512760', 'nav': 1.25, 'change_rate': 5.04},
            {'etf_code': '513050', 'nav': 1.28, 'change_rate': 4.03},
            {'etf_code': '510500', 'nav': 2.85, 'change_rate': 3.22},
            {'etf_code': '512480', 'nav': 1.22, 'change_rate': 3.39},
        ]

        existing_quote_codes = {item.etf_code for item in ETFDailyQuotes.query.all()}
        missing_quotes = [item for item in quotes if item['etf_code'] not in existing_quote_codes]
        for quote_data in missing_quotes:
            db.session.add(ETFDailyQuotes(date=today, **quote_data))

        # 旧版本把 512880 种子写成 1.05/1.94，与前端静态数据不一致，做一次性校正
        legacy_fixed = False
        legacy_quote = ETFDailyQuotes.query.filter_by(etf_code='512880').first()
        if (legacy_quote and round(float(legacy_quote.nav or 0), 3) == 1.05
                and round(float(legacy_quote.change_rate or 0), 2) == 1.94):
            legacy_quote.nav = 1.01
            legacy_quote.change_rate = -1.17
            legacy_fixed = True

        if missing_quotes or legacy_fixed:
            db.session.commit()
            print(f"ETF行情种子数据补充 {len(missing_quotes)} 条")

if __name__ == '__main__':
    check_runtime_config()
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)
