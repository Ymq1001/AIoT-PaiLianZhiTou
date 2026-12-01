from backend.app import db
from datetime import datetime
import json

class ETFBasicInfo(db.Model):
    __tablename__ = 'etf_basic_info'
    
    id = db.Column(db.Integer, primary_key=True)
    etf_code = db.Column(db.String(10), unique=True, nullable=False)
    etf_name = db.Column(db.String(100), nullable=False)
    index_type = db.Column(db.String(50))
    establish_date = db.Column(db.Date)
    management_fee_rate = db.Column(db.Float)
    tracking_index = db.Column(db.String(100))
    fund_manager = db.Column(db.String(100))
    scale = db.Column(db.Float)
    creation_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'etf_code': self.etf_code,
            'etf_name': self.etf_name,
            'index_type': self.index_type,
            'establish_date': self.establish_date.strftime('%Y-%m-%d') if self.establish_date else None,
            'management_fee_rate': self.management_fee_rate,
            'tracking_index': self.tracking_index,
            'fund_manager': self.fund_manager,
            'scale': self.scale
        }

class ETFDailyQuotes(db.Model):
    __tablename__ = 'etf_daily_quotes'
    
    id = db.Column(db.Integer, primary_key=True)
    etf_code = db.Column(db.String(10), db.ForeignKey('etf_basic_info.etf_code'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    nav = db.Column(db.Float)
    change_rate = db.Column(db.Float)
    volume = db.Column(db.Float)
    premium_rate = db.Column(db.Float)
    turnover_rate = db.Column(db.Float)
    
    __table_args__ = (
        db.UniqueConstraint('etf_code', 'date', name='_etf_date_unique'),
    )
    
    def to_dict(self):
        return {
            'id': self.id,
            'etf_code': self.etf_code,
            'date': self.date.strftime('%Y-%m-%d'),
            'nav': self.nav,
            'change_rate': self.change_rate,
            'volume': self.volume,
            'premium_rate': self.premium_rate,
            'turnover_rate': self.turnover_rate
        }

class ETFFactors(db.Model):
    __tablename__ = 'etf_factors'
    
    id = db.Column(db.Integer, primary_key=True)
    etf_code = db.Column(db.String(10), db.ForeignKey('etf_basic_info.etf_code'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    momentum_factor = db.Column(db.Float)
    volatility_factor = db.Column(db.Float)
    liquidity_factor = db.Column(db.Float)
    tracking_error_factor = db.Column(db.Float)
    fund_flow_factor = db.Column(db.Float)
    composite_score = db.Column(db.Float)
    
    __table_args__ = (
        db.UniqueConstraint('etf_code', 'date', name='_etf_factor_date_unique'),
    )
    
    def to_dict(self):
        return {
            'id': self.id,
            'etf_code': self.etf_code,
            'date': self.date.strftime('%Y-%m-%d'),
            'momentum_factor': self.momentum_factor,
            'volatility_factor': self.volatility_factor,
            'liquidity_factor': self.liquidity_factor,
            'tracking_error_factor': self.tracking_error_factor,
            'fund_flow_factor': self.fund_flow_factor,
            'composite_score': self.composite_score
        }

class UserInfo(db.Model):
    __tablename__ = 'user_info'

    id = db.Column(db.Integer, primary_key=True)
    openid = db.Column(db.String(100), unique=True, nullable=False)
    risk_preference = db.Column(db.Integer)  # 1-保守, 2-稳健, 3-积极, 4-激进
    password_hash = db.Column(db.String(255))
    profile_data = db.Column(db.Text)  # JSON: nickname/email/phone/投资偏好等
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    def profile_dict(self):
        if not self.profile_data:
            return {}
        try:
            return json.loads(self.profile_data)
        except (TypeError, ValueError):
            return {}

    def to_dict(self):
        return {
            'id': self.id,
            'openid': self.openid,
            'risk_preference': self.risk_preference,
            'has_password': bool(self.password_hash),
            'profile': self.profile_dict(),
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else None
        }

class UserFavorite(db.Model):
    __tablename__ = 'user_favorite'
    
    id = db.Column(db.Integer, primary_key=True)
    openid = db.Column(db.String(100), nullable=False)
    etf_code = db.Column(db.String(10), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        db.UniqueConstraint('openid', 'etf_code', name='_user_etf_unique'),
    )
    
    def to_dict(self):
        return {
            'id': self.id,
            'openid': self.openid,
            'etf_code': self.etf_code,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S')
        }

class FeedbackLog(db.Model):
    __tablename__ = 'feedback_log'
    
    id = db.Column(db.Integer, primary_key=True)
    openid = db.Column(db.String(100))
    content = db.Column(db.Text)
    type = db.Column(db.String(20))  # 'question', 'feedback', 'suggestion'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'openid': self.openid,
            'content': self.content,
            'type': self.type,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S')
        }


class GestureOperationLog(db.Model):
    __tablename__ = 'gesture_operation_log'

    id = db.Column(db.Integer, primary_key=True)
    openid = db.Column(db.String(100))
    source = db.Column(db.String(50), default='gesture')
    device_id = db.Column(db.String(100))
    page = db.Column(db.String(50), default='etf_detail')
    etf_code = db.Column(db.String(10))
    action = db.Column(db.String(50), nullable=False)
    action_label = db.Column(db.String(100))
    status = db.Column(db.String(20), default='success')
    detail = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'openid': self.openid,
            'source': self.source,
            'device_id': self.device_id,
            'page': self.page,
            'etf_code': self.etf_code,
            'action': self.action,
            'action_label': self.action_label,
            'status': self.status,
            'detail': self.detail,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S'),
        }


class RemoteControlCommand(db.Model):
    __tablename__ = 'remote_control_command'

    id = db.Column(db.Integer, primary_key=True)
    openid = db.Column(db.String(100), nullable=False)
    page = db.Column(db.String(50), default='etf_detail')
    etf_code = db.Column(db.String(10))
    command = db.Column(db.String(50), nullable=False)
    payload = db.Column(db.Text)
    source = db.Column(db.String(50), default='backend')
    status = db.Column(db.String(20), default='pending')
    result = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    acknowledged_at = db.Column(db.DateTime)

    def payload_dict(self):
        if not self.payload:
            return {}
        try:
            return json.loads(self.payload)
        except (TypeError, ValueError):
            return {}

    def to_dict(self):
        return {
            'id': self.id,
            'openid': self.openid,
            'page': self.page,
            'etf_code': self.etf_code,
            'command': self.command,
            'payload': self.payload_dict(),
            'source': self.source,
            'status': self.status,
            'result': self.result,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'acknowledged_at': self.acknowledged_at.strftime('%Y-%m-%d %H:%M:%S') if self.acknowledged_at else None
        }


class PageContextSnapshot(db.Model):
    __tablename__ = 'page_context_snapshot'

    id = db.Column(db.Integer, primary_key=True)
    openid = db.Column(db.String(100), nullable=False)
    page = db.Column(db.String(50), nullable=False, default='etf_detail')
    etf_code = db.Column(db.String(10), nullable=False)
    etf_name = db.Column(db.String(100))
    payload_json = db.Column(db.Text)
    synced_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('openid', 'page', name='_openid_page_unique'),
    )

    def payload_dict(self):
        if not self.payload_json:
            return {}
        try:
            return json.loads(self.payload_json)
        except (TypeError, ValueError):
            return {}

    def to_dict(self):
        return {
            'id': self.id,
            'openid': self.openid,
            'page': self.page,
            'etf_code': self.etf_code,
            'etf_name': self.etf_name,
            'detail_payload': self.payload_dict(),
            'synced_at': self.synced_at.strftime('%Y-%m-%d %H:%M:%S') if self.synced_at else None,
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else None,
        }
