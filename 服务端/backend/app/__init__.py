from flask import Flask
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

def create_app():
    app = Flask(__name__)
    
    # 配置
    app.config.from_object('backend.config.Config')
    
    # 初始化扩展
    db.init_app(app)
    CORS(app, supports_credentials=True)
    
    # 注册路由
    from backend.app.routes import api_bp
    app.register_blueprint(api_bp, url_prefix='/api')

    # 小程序 WebSocket 桥接（挂在 app 根，不在 /api 下）
    from backend.app.services import ws_bridge
    ws_bridge.init_app(app)

    return app
