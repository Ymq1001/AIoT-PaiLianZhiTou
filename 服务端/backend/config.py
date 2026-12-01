import os

class Config:
    # Flask配置
    DEBUG = True
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'etf_secret_key_2024'
    
    # 数据库配置
    basedir = os.path.abspath(os.path.dirname(__file__))
    SQLALCHEMY_DATABASE_URI = 'sqlite:///' + os.path.join(basedir, 'data', 'etf.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # 数据配置
    DATA_DIR = os.path.join(basedir, 'data')
    
    # 大模型API配置
    LLAMA_API_KEY = os.environ.get('LLAMA_API_KEY') or ''
    DEEPSEEK_API_KEY = os.environ.get('DEEPSEEK_API_KEY') or ''
    DEEPSEEK_API_BASE = os.environ.get('DEEPSEEK_API_BASE') or 'https://api.deepseek.com/v1'
    DEEPSEEK_MODEL = os.environ.get('DEEPSEEK_MODEL') or 'deepseek-chat'
    DEEPSEEK_TIMEOUT = int(os.environ.get('DEEPSEEK_TIMEOUT', '30'))

    # 微信小程序配置（wx.login code 换 openid 用）
    WX_APPID = os.environ.get('WX_APPID') or ''
    WX_SECRET = os.environ.get('WX_SECRET') or ''

    # 树莓派逻辑设备号：HTTP 指令队列/心跳的默认键，须与树莓派 EDGE_DEVICE_ID 一致
    EDGE_DEFAULT_DEVICE_ID = os.environ.get('EDGE_DEFAULT_DEVICE_ID', 'raspberry_pi_01')
    # 未指定 openid 时的默认值（小程序 WS 桥接 / 远程指令）
    WS_DEFAULT_OPENID = os.environ.get('WS_DEFAULT_OPENID', 'local_user')

    # 小程序 WebSocket 桥接（后端进程内实时推送，不经过 MQTT broker）
    WS_BRIDGE_ENABLED = os.environ.get('WS_BRIDGE_ENABLED', '1') == '1'
    WS_BRIDGE_PATH = os.environ.get('WS_BRIDGE_PATH', '/ws/mqtt')
    # 生产/域名部署时的小程序可达地址（绝对前缀，如 https://api.example.com）；留空则按请求推导
    WS_BRIDGE_EXTERNAL_URL = os.environ.get('WS_BRIDGE_EXTERNAL_URL', '')
    # 传给 simple-websocket.Server：25s 协议层 ping，防微信/网关空闲断连
    SOCK_SERVER_OPTIONS = {'ping_interval': 25}

    # 缓存配置
    CACHE_TYPE = 'simple'
    CACHE_DEFAULT_TIMEOUT = 300
