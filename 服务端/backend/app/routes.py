import json
import re
from urllib.parse import quote

import requests
from flask import Blueprint, request, jsonify, current_app, Response
from werkzeug.security import generate_password_hash, check_password_hash

from backend.app import db
from backend.app.models import (
    ETFBasicInfo,
    ETFDailyQuotes,
    ETFFactors,
    UserInfo,
    UserFavorite,
    FeedbackLog,
    GestureOperationLog,
    RemoteControlCommand,
)
from backend.app.services.edge_query_service import handle_edge_query, build_query_context
from backend.app.services.emfr_service import build_emfr_result
from backend.app.services.education_content_service import get_education_detail_content, get_education_detail_list
from backend.app.services.page_context_service import upsert_page_context_snapshot
from backend.app.services.qa_service import ask_question as ask_question_with_model
from backend.app.services.answer_audio_service import synthesize_answer_audio_bytes, list_available_voices
from backend.app.services.realtime_quote_service import fetch_realtime_quote
from backend.app.services.remote_control_service import (
    VALID_GESTURE_ACTIONS,
    apply_ack,
    create_gesture_log,
    enqueue_remote_command,
)
from backend.app.services.edge_command_service import (
    ack_command as ack_edge_command,
    poll_commands as poll_edge_commands,
    send_device_command,
)
from backend.app.services.device_status_service import (
    get_status as get_device_status,
    record_device_http_heartbeat,
)
from backend.app.services.ws_bridge import (
    is_available as ws_bridge_available,
    notify_command_created,
    sanitize_name,
)

api_bp = Blueprint('api', __name__)


def _get_request_openid(payload=None):
    payload = payload or {}
    return payload.get('openid') or request.args.get('openid') or 'local_user'


def _build_ws_url(openid):
    """构造小程序可达的 WebSocket 地址。

    优先使用 WS_BRIDGE_EXTERNAL_URL（生产域名/反代场景）；否则按当前请求的
    scheme+host+port 推导（request.url_root 不含 /api 路径，与 WS 路由挂载点一致）。
    """
    config = current_app.config
    external = (config.get('WS_BRIDGE_EXTERNAL_URL') or '').strip()
    path = config.get('WS_BRIDGE_PATH') or '/ws/mqtt'
    if not path.startswith('/'):
        path = '/' + path
    base = external.rstrip('/') if external else request.url_root.rstrip('/')
    scheme = 'wss' if base.startswith('https://') else 'ws'
    host_part = base.split('://', 1)[-1]
    return f'{scheme}://{host_part}{path}?openid={quote(openid)}'


def _create_gesture_log(*args, **kwargs):
    return create_gesture_log(*args, **kwargs)

@api_bp.route('/quote/realtime', methods=['GET'])
def get_realtime_quote():
    """实时行情代理：服务端带 Referer 抓取新浪行情并正确解码 GBK，供小程序调用。

    小程序直连 hq.sinajs.cn 会因无 Referer 被 403，且 wx.request 文本模式无法正确解码 GBK，
    统一改走本代理后行情展示/模拟交易/详情页刷新共用同一可靠数据源。
    """
    etf_code = request.args.get('etf_code') or request.args.get('symbol')
    if not etf_code:
        return jsonify({'code': 400, 'message': '缺少etf_code'}), 400

    quote = fetch_realtime_quote(etf_code)
    if not quote:
        return jsonify({'code': 404, 'message': '行情获取失败'}), 404

    return jsonify({'code': 200, 'data': quote})


@api_bp.route('/etf/list', methods=['GET'])
def get_etf_list():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    index_type = request.args.get('index_type')
    
    query = ETFBasicInfo.query
    if index_type:
        query = query.filter(ETFBasicInfo.index_type == index_type)
    
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    return jsonify({
        'code': 200,
        'data': {
            'items': [etf.to_dict() for etf in pagination.items],
            'total': pagination.total,
            'page': pagination.page,
            'per_page': pagination.per_page
        }
    })

@api_bp.route('/etf/detail/<etf_code>', methods=['GET'])
def get_etf_detail(etf_code):
    etf = ETFBasicInfo.query.filter_by(etf_code=etf_code).first()
    if not etf:
        return jsonify({'code': 404, 'message': 'ETF不存在'}), 404
    
    factors = ETFFactors.query.filter_by(etf_code=etf_code).order_by(ETFFactors.date.desc()).first()
    
    result = etf.to_dict()
    if factors:
        result['factors'] = factors.to_dict()
    
    return jsonify({'code': 200, 'data': result})

@api_bp.route('/etf/recommend', methods=['GET'])
def get_recommend():
    """获取ETF推荐列表"""
    risk_preference = request.args.get('risk_preference', 2, type=int)
    
    # 获取最新因子数据
    subquery = db.session.query(
        ETFFactors.etf_code,
        db.func.max(ETFFactors.date).label('latest_date')
    ).group_by(ETFFactors.etf_code).subquery()
    
    # 根据风险偏好调整权重
    if risk_preference <= 2:  # 保守/稳健
        query = ETFFactors.query.join(subquery, 
            (ETFFactors.etf_code == subquery.c.etf_code) & 
            (ETFFactors.date == subquery.c.latest_date)
        ).order_by(ETFFactors.volatility_factor.asc(), ETFFactors.composite_score.desc())
    else:  # 积极/激进
        query = ETFFactors.query.join(subquery,
            (ETFFactors.etf_code == subquery.c.etf_code) &
            (ETFFactors.date == subquery.c.latest_date)
        ).order_by(ETFFactors.composite_score.desc())
    
    top_etfs = query.limit(10).all()
    
    etf_codes = [e.etf_code for e in top_etfs]
    etfs = ETFBasicInfo.query.filter(ETFBasicInfo.etf_code.in_(etf_codes)).all()
    
    etf_dict = {e.etf_code: e.to_dict() for e in etfs}
    for factor in top_etfs:
        if factor.etf_code in etf_dict:
            etf_dict[factor.etf_code]['composite_score'] = factor.composite_score
    
    return jsonify({
        'code': 200,
        'data': list(etf_dict.values())
    })

@api_bp.route('/etf/filter', methods=['POST'])
def filter_etf():
    data = request.get_json()
    
    query = ETFBasicInfo.query
    
    if 'min_scale' in data:
        query = query.filter(ETFBasicInfo.scale >= data['min_scale'])
    if 'max_fee' in data:
        query = query.filter(ETFBasicInfo.management_fee_rate <= data['max_fee'])
    if 'index_types' in data:
        query = query.filter(ETFBasicInfo.index_type.in_(data['index_types']))
    
    etfs = query.all()
    
    return jsonify({
        'code': 200,
        'data': [etf.to_dict() for etf in etfs]
    })

@api_bp.route('/user/risk', methods=['POST'])
def save_risk_preference():
    data = request.get_json()
    openid = data.get('openid')
    risk_preference = data.get('risk_preference')
    
    if not openid or risk_preference not in [1, 2, 3, 4]:
        return jsonify({'code': 400, 'message': '参数错误'}), 400
    
    user = UserInfo.query.filter_by(openid=openid).first()
    if user:
        user.risk_preference = risk_preference
    else:
        user = UserInfo(openid=openid, risk_preference=risk_preference)
        db.session.add(user)
    
    db.session.commit()
    
    return jsonify({'code': 200, 'message': '保存成功', 'data': user.to_dict()})

@api_bp.route('/user/favorite', methods=['GET'])
def get_favorites():
    openid = request.args.get('openid')
    if not openid:
        return jsonify({'code': 400, 'message': '缺少openid'}), 400

    favorites = UserFavorite.query.filter_by(openid=openid).all()
    etf_codes = [f.etf_code for f in favorites]
    etfs = ETFBasicInfo.query.filter(ETFBasicInfo.etf_code.in_(etf_codes)).all()

    # 补全最新行情字段（收藏页展示价格/涨跌幅用）
    latest_quotes = {}
    if etf_codes:
        quotes = (
            ETFDailyQuotes.query
            .filter(ETFDailyQuotes.etf_code.in_(etf_codes))
            .order_by(ETFDailyQuotes.date.desc())
            .all()
        )
        for quote in quotes:
            latest_quotes.setdefault(quote.etf_code, quote)

    result = []
    for etf in etfs:
        item = etf.to_dict()
        quote = latest_quotes.get(etf.etf_code)
        if quote and quote.nav is not None:
            item['current_price'] = quote.nav
            item['change_rate'] = quote.change_rate
            item['change'] = round(quote.nav * quote.change_rate / 100, 3) if quote.change_rate is not None else None
        else:
            item['current_price'] = None
            item['change_rate'] = None
            item['change'] = None
        result.append(item)

    return jsonify({
        'code': 200,
        'data': result
    })

@api_bp.route('/user/favorite/add', methods=['POST'])
def add_favorite():
    data = request.get_json()
    openid = data.get('openid')
    etf_code = data.get('etf_code')
    
    if not openid or not etf_code:
        return jsonify({'code': 400, 'message': '参数错误'}), 400
    
    if not ETFBasicInfo.query.filter_by(etf_code=etf_code).first():
        return jsonify({'code': 404, 'message': 'ETF不存在'}), 404
    
    favorite = UserFavorite.query.filter_by(openid=openid, etf_code=etf_code).first()
    if favorite:
        return jsonify({'code': 200, 'message': '已收藏', 'data': favorite.to_dict()})
    
    favorite = UserFavorite(openid=openid, etf_code=etf_code)
    db.session.add(favorite)
    db.session.commit()
    
    return jsonify({'code': 200, 'message': '收藏成功', 'data': favorite.to_dict()})

@api_bp.route('/user/favorite/remove', methods=['POST'])
def remove_favorite():
    data = request.get_json()
    openid = data.get('openid')
    etf_code = data.get('etf_code')
    
    if not openid or not etf_code:
        return jsonify({'code': 400, 'message': '参数错误'}), 400
    
    favorite = UserFavorite.query.filter_by(openid=openid, etf_code=etf_code).first()
    if not favorite:
        return jsonify({
            'code': 200,
            'message': '当前本就未收藏',
            'data': {
                'openid': openid,
                'etf_code': etf_code,
                'removed': False
            }
        })
    
    db.session.delete(favorite)
    db.session.commit()
    
    return jsonify({
        'code': 200,
        'message': '取消收藏成功',
        'data': {
            'openid': openid,
            'etf_code': etf_code,
            'removed': True
        }
    })


@api_bp.route('/user/info', methods=['GET'])
def get_user_info():
    openid = request.args.get('openid')
    if not openid:
        return jsonify({'code': 400, 'message': '缺少openid'}), 400

    user = UserInfo.query.filter_by(openid=openid).first()
    if not user:
        return jsonify({
            'code': 200,
            'data': {
                'openid': openid,
                'risk_preference': None,
                'has_password': False,
                'profile': {}
            }
        })

    return jsonify({'code': 200, 'data': user.to_dict()})


@api_bp.route('/user/change-password', methods=['POST'])
def change_password():
    data = request.get_json() or {}
    openid = data.get('openid')
    old_password = data.get('old_password') or ''
    new_password = data.get('new_password') or ''

    if not openid:
        return jsonify({'code': 400, 'message': '缺少openid'}), 400
    if not (6 <= len(new_password) <= 20) or not re.search(r'[A-Za-z]', new_password) or not re.search(r'\d', new_password):
        return jsonify({'code': 400, 'message': '新密码需6-20位且同时包含字母和数字'}), 400

    user = UserInfo.query.filter_by(openid=openid).first()
    if not user:
        user = UserInfo(openid=openid)
        db.session.add(user)

    if user.password_hash:
        # 已设置过密码：必须验证旧密码
        if not old_password or not check_password_hash(user.password_hash, old_password):
            return jsonify({'code': 400, 'message': '旧密码错误'}), 400
    # 首次设置：免旧密码

    user.password_hash = generate_password_hash(new_password)
    db.session.commit()

    return jsonify({'code': 200, 'message': '密码修改成功', 'data': user.to_dict()})


@api_bp.route('/feedback', methods=['POST'])
def submit_feedback():
    data = request.get_json() or {}
    openid = _get_request_openid(data)
    feedback_type = data.get('type') or 'feedback'
    content = (data.get('content') or '').strip()

    if feedback_type not in ('feedback', 'suggestion', 'question'):
        return jsonify({'code': 400, 'message': '反馈类型不合法'}), 400
    if not content:
        return jsonify({'code': 400, 'message': '反馈内容不能为空'}), 400
    if len(content) > 2000:
        return jsonify({'code': 400, 'message': '反馈内容过长'}), 400

    feedback = FeedbackLog(openid=openid, type=feedback_type, content=content)
    db.session.add(feedback)
    db.session.commit()

    return jsonify({'code': 200, 'message': '反馈提交成功', 'data': feedback.to_dict()})


@api_bp.route('/user/profile', methods=['POST'])
def update_user_profile():
    data = request.get_json() or {}
    openid = data.get('openid')
    if not openid:
        return jsonify({'code': 400, 'message': '缺少openid'}), 400

    allowed_fields = ('nickname', 'email', 'phone', 'investment_goal', 'investment_term', 'available_funds', 'experience')
    profile = {key: data.get(key) for key in allowed_fields if key in data}

    email = (profile.get('email') or '').strip()
    phone = (profile.get('phone') or '').strip()
    if email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return jsonify({'code': 400, 'message': '邮箱格式不正确'}), 400
    if phone and not re.match(r'^1[3-9]\d{9}$', phone):
        return jsonify({'code': 400, 'message': '手机号格式不正确'}), 400

    user = UserInfo.query.filter_by(openid=openid).first()
    if not user:
        user = UserInfo(openid=openid)
        db.session.add(user)
    user.profile_data = json.dumps(profile, ensure_ascii=False)
    db.session.commit()

    return jsonify({'code': 200, 'message': '资料保存成功', 'data': user.to_dict()})


@api_bp.route('/user/auth/openid', methods=['POST'])
def auth_openid():
    data = request.get_json() or {}
    code = data.get('code')
    if not code:
        return jsonify({'code': 400, 'message': '缺少code'}), 400

    appid = current_app.config.get('WX_APPID')
    secret = current_app.config.get('WX_SECRET')
    if not appid or not secret:
        # 未配置小程序密钥时优雅降级：小程序用 local_user 继续本地功能，避免控制台 503 噪音
        return jsonify({
            'code': 200,
            'message': '未配置小程序密钥，使用本地 openid',
            'data': {'openid': 'local_user', 'fallback': True},
        })

    try:
        resp = requests.get(
            'https://api.weixin.qq.com/sns/jscode2session',
            params={
                'appid': appid,
                'secret': secret,
                'js_code': code,
                'grant_type': 'authorization_code',
            },
            timeout=5,
        )
        payload = resp.json()
    except Exception:
        return jsonify({'code': 502, 'message': '微信登录接口调用失败'}), 502

    openid = payload.get('openid')
    if not openid:
        return jsonify({'code': 401, 'message': '登录失败'}), 401

    return jsonify({'code': 200, 'message': '登录成功', 'data': {'openid': openid}})


@api_bp.route('/gesture/action', methods=['POST'])
def record_gesture_action():
    data = request.get_json() or {}
    action = data.get('action')
    if not action:
        return jsonify({'code': 400, 'message': '缺少action'}), 400
    if action not in VALID_GESTURE_ACTIONS:
        return jsonify({'code': 400, 'message': '非法action'}), 400

    openid = _get_request_openid(data)
    page = data.get('page', 'etf_detail')
    etf_code = data.get('etf_code')
    source = data.get('source', 'gesture')
    detail = data.get('detail')

    log_item = _create_gesture_log(
        openid=openid,
        action=action,
        page=page,
        etf_code=etf_code,
        source=source,
        detail=detail,
        device_id=data.get('device_id'),
        status=data.get('status', 'success'),
        action_label=data.get('action_label'),
    )

    command = None
    if data.get('enqueue_control', True):
        command = RemoteControlCommand(
            openid=openid,
            page=page,
            etf_code=etf_code,
            command=action,
            payload=json.dumps(data.get('payload') or {}, ensure_ascii=False),
            source=source,
            status='pending',
        )
        db.session.add(command)

    db.session.commit()

    if command:
        # WebSocket 桥接实时推送（失败仅记日志，小程序 3s 轮询照常兜底）
        notify_command_created(command.to_dict())

    response_data = {'log': log_item.to_dict()}
    if command:
        response_data['command'] = command.to_dict()
    return jsonify({'code': 200, 'data': response_data})


@api_bp.route('/gesture/logs', methods=['GET'])
def get_gesture_logs():
    openid = _get_request_openid()
    page = request.args.get('page')
    etf_code = request.args.get('etf_code')
    limit = request.args.get('limit', 20, type=int)

    query = GestureOperationLog.query.filter_by(openid=openid)
    if page:
        query = query.filter_by(page=page)
    if etf_code:
        query = query.filter_by(etf_code=etf_code)

    items = query.order_by(GestureOperationLog.created_at.desc()).limit(limit).all()
    return jsonify({'code': 200, 'data': [item.to_dict() for item in items]})


@api_bp.route('/remote-control/command', methods=['POST'])
def create_remote_control_command():
    data = request.get_json() or {}
    command_name = data.get('command')
    if not command_name:
        return jsonify({'code': 400, 'message': '缺少command'}), 400
    if command_name not in VALID_GESTURE_ACTIONS:
        return jsonify({'code': 400, 'message': '非法command'}), 400

    openid = _get_request_openid(data)
    command = enqueue_remote_command(
        openid=openid,
        command_name=command_name,
        page=data.get('page', 'etf_detail'),
        etf_code=data.get('etf_code'),
        payload=data.get('payload') or {},
        source=data.get('source', 'backend'),
    )

    # WebSocket 桥接实时推送（失败仅记日志，小程序 3s 轮询照常兜底）
    notify_command_created(command.to_dict())

    return jsonify({'code': 200, 'data': command.to_dict()})


@api_bp.route('/remote-control/pending', methods=['GET'])
def get_pending_remote_control_command():
    openid = _get_request_openid()
    page = request.args.get('page', 'etf_detail')
    etf_code = request.args.get('etf_code')

    query = RemoteControlCommand.query.filter_by(openid=openid, page=page, status='pending')
    commands = query.order_by(RemoteControlCommand.created_at.asc()).all()

    selected = None
    for command in commands:
        if command.etf_code in (None, '', etf_code):
            selected = command
            break

    if not selected:
        return jsonify({'code': 200, 'data': None})

    return jsonify({'code': 200, 'data': selected.to_dict()})


@api_bp.route('/remote-control/ack', methods=['POST'])
def acknowledge_remote_control_command():
    data = request.get_json() or {}
    command_id = data.get('command_id')
    if not command_id:
        return jsonify({'code': 400, 'message': '缺少command_id'}), 400

    command = apply_ack(
        command_id,
        status=data.get('status', 'acknowledged'),
        result=data.get('result'),
        detail=data.get('detail'),
    )
    if not command:
        return jsonify({'code': 404, 'message': '命令不存在'}), 404

    return jsonify({'code': 200, 'data': command.to_dict()})


@api_bp.route('/mqtt/credential', methods=['POST'])
def issue_mqtt_credential():
    """为小程序签发 WebSocket 桥接地址（桥接不经过 OneNET，无密钥下发）。"""
    data = request.get_json() or {}
    openid = data.get('openid') or _get_request_openid()
    config = current_app.config

    if not config.get('WS_BRIDGE_ENABLED'):
        return jsonify({'code': 200, 'data': {'enabled': False, 'reason': '服务端未启用 WebSocket 桥接'}})
    if not ws_bridge_available():
        return jsonify({'code': 200, 'data': {'enabled': False, 'reason': '服务端未安装 flask-sock'}})

    safe_openid = sanitize_name(openid, 'user')
    return jsonify({
        'code': 200,
        'data': {
            'enabled': True,
            'ws_url': _build_ws_url(safe_openid),
            'openid': safe_openid,
        },
    })


@api_bp.route('/mqtt/status', methods=['GET'])
def mqtt_status():
    """设备在线状态与小程序 WS 连接统计（历史命名，演示/排障用）。"""
    return jsonify({'code': 200, 'data': get_device_status()})


@api_bp.route('/mqtt/device-command', methods=['POST'])
def send_mqtt_device_command():
    """向树莓派下发指令（演示/联调入口，历史命名）。

    统一走 ``send_device_command`` 进入 HTTP 指令队列，由树莓派轮询
    ``/api/edge/commands`` 取走执行。
    """
    data = request.get_json() or {}
    command_name = data.get('command')
    if not command_name:
        return jsonify({'code': 400, 'message': '缺少command'}), 400

    device_id = data.get('device_id') or current_app.config.get(
        'EDGE_DEFAULT_DEVICE_ID', 'raspberry_pi'
    )
    result = send_device_command(
        device_id,
        command_name,
        data.get('payload') or {},
        command_id=data.get('command_id'),
    )

    return jsonify({'code': 200, 'data': result})


@api_bp.route('/edge/commands', methods=['GET'])
def get_edge_commands():
    """树莓派轮询：返回该设备最早的可执行指令（无指令时 data=null）。"""
    device_id = sanitize_name(
        request.args.get('device_id')
        or current_app.config.get('EDGE_DEFAULT_DEVICE_ID')
        or 'raspberry_pi'
    )
    return jsonify({'code': 200, 'data': poll_edge_commands(device_id)})


@api_bp.route('/edge/commands/ack', methods=['POST'])
def acknowledge_edge_command():
    """树莓派执行完 HTTP 指令后的回执。"""
    data = request.get_json() or {}
    command_id = data.get('command_id')
    if not command_id:
        return jsonify({'code': 400, 'message': '缺少command_id'}), 400

    record = ack_edge_command(
        command_id,
        status=data.get('status') or 'acknowledged',
        result=data.get('result'),
        detail=data.get('detail'),
    )
    if record is None:
        return jsonify({'code': 404, 'message': '指令不存在'}), 404

    return jsonify({'code': 200, 'data': record})


@api_bp.route('/edge/heartbeat', methods=['POST'])
def edge_http_heartbeat():
    """树莓派 HTTP 心跳：刷新 /api/mqtt/status 的设备在线状态。

    请求体 ``{device_id, openid?, payload?}``；``payload`` 与树莓派 MQTT 心跳
    消息同构（v/ts/type/device_id/openid/voice_mode/...），不传时整个请求体即消息。
    """
    data = request.get_json() or {}
    payload = data.get('payload') if isinstance(data.get('payload'), dict) else None
    message = dict(payload) if payload else dict(data)
    message.pop('payload', None)
    message.setdefault('type', 'heartbeat')
    message.setdefault('openid', _get_request_openid(data))

    device_name = sanitize_name(
        data.get('device_id')
        or message.get('device_id')
        or current_app.config.get('EDGE_DEFAULT_DEVICE_ID')
        or 'raspberry_pi'
    )
    record_device_http_heartbeat(device_name, message)

    return jsonify({
        'code': 200,
        'data': {'device_id': device_name, 'recorded': True},
    })


@api_bp.route('/page-context/sync', methods=['POST'])
def sync_page_context():
    data = request.get_json() or {}
    openid = data.get('openid')
    etf_code = data.get('etf_code')
    detail_payload = data.get('detail_payload') or {}

    if not openid or not etf_code:
        return jsonify({'code': 400, 'message': '缺少openid或etf_code'}), 400

    snapshot = upsert_page_context_snapshot(
        openid=openid,
        page=data.get('page', 'etf_detail'),
        etf_code=etf_code,
        etf_name=data.get('etf_name'),
        detail_payload=detail_payload,
        synced_at=data.get('synced_at'),
    )
    return jsonify({'code': 200, 'data': snapshot.to_dict()})


@api_bp.route('/qa/ask', methods=['POST'])
def ask_question_route():
    data = request.get_json()
    question = data.get('question')
    openid = data.get('openid')
    mode = data.get('mode', 'cloud')
    current_etf_code = data.get('current_etf_code')
    
    if not question:
        return jsonify({'code': 400, 'message': '请输入问题'}), 400
    
    # 保存问题记录
    feedback = FeedbackLog(openid=openid, content=question, type='question')
    db.session.add(feedback)
    db.session.commit()

    context = build_query_context(question, current_etf_code=current_etf_code, openid=openid)
    result = ask_question_with_model(question, context, mode=mode)

    response_data = {
        'question': question,
        'answer': result['answer'],
        'note': result['disclaimer'],
        'mode': result['mode'],
        'risk_level': context['risk_level'],
        'risk_color': context['risk_color'],
        'etf': context['etf'],
        'evidence': context['evidence'],
        'education_articles': context.get('education_articles', []),
    }

    if current_app.debug and result.get('debug_reason'):
        response_data['debug_reason'] = result['debug_reason']

    return jsonify({
        'code': 200,
        'data': response_data
    })


@api_bp.route('/edge/query', methods=['POST'])
def edge_query():
    data = request.get_json() or {}
    query = data.get('query')
    openid = data.get('openid')

    if not query:
        return jsonify({'code': 400, 'message': '请输入查询内容'}), 400

    result = handle_edge_query(
        query=query,
        source=data.get('source', 'raspberry_pi'),
        session_id=data.get('session_id'),
        openid=openid,
        current_etf_code=data.get('current_etf_code'),
        mode=data.get('mode', 'auto'),
    )

    return jsonify({'code': 200, 'data': result})


@api_bp.route('/edge/answer-audio', methods=['POST'])
def edge_answer_audio():
    data = request.get_json() or {}
    answer = (data.get('answer') or '').strip()
    if not answer:
        return jsonify({'code': 400, 'message': '缺少answer'}), 400

    try:
        audio_bytes = synthesize_answer_audio_bytes(
            answer,
            voice_keyword=data.get('voice_keyword'),
            voice_name=data.get('voice_name'),
            voice_id=data.get('voice_id'),
        )
    except ValueError as exc:
        return jsonify({'code': 400, 'message': str(exc)}), 400
    except Exception as exc:
        current_app.logger.exception("中文音频生成失败")
        error_message = str(exc)
        if '中文语音包' in error_message or '已检测语音' in error_message:
            error_message = f'未检测到可用中文语音包：{error_message}'
        elif 'ParserError' in error_message or 'EncodedCommand' in error_message:
            error_message = f'PowerShell 中文音频脚本执行失败：{error_message}'
        else:
            error_message = f'中文音频生成失败：{error_message}'
        return jsonify({'code': 500, 'message': error_message}), 500

    return Response(
        audio_bytes,
        mimetype='audio/wav',
        headers={
            'Content-Disposition': 'inline; filename="edge-answer.wav"',
            'Cache-Control': 'no-store',
        },
    )


@api_bp.route('/edge/answer-audio/voices', methods=['GET'])
def edge_answer_audio_voices():
    try:
        voices = list_available_voices()
    except Exception as exc:
        current_app.logger.exception("中文语音列表读取失败")
        return jsonify({'code': 500, 'message': f'中文语音列表读取失败：{exc}'}), 500
    return jsonify({'code': 200, 'data': voices})

@api_bp.route('/education/list', methods=['GET'])
def get_education_list():
    return jsonify({'code': 200, 'data': get_education_detail_list()})


@api_bp.route('/risk/score', methods=['GET'])
def get_risk_score():
    symbol = request.args.get('symbol') or request.args.get('etf_code')
    if not symbol:
        return jsonify({'code': 400, 'message': '缺少symbol'}), 400

    etf = ETFBasicInfo.query.filter_by(etf_code=symbol).first()
    if not etf:
        return jsonify({'code': 404, 'message': 'ETF不存在'}), 404

    emfr_result = build_emfr_result(etf_code=symbol)
    return jsonify({
        'code': 200,
        'data': {
            'symbol': symbol,
            'etf_name': etf.etf_name,
            'score': emfr_result['score'],
            'risk_level': emfr_result['risk_level'],
            'risk_color': emfr_result['risk_color'],
            'risk_vector': emfr_result['risk_vector'],
            'factor_breakdown': emfr_result['factor_breakdown'],
        }
    })

@api_bp.route('/education/detail/<int:id>', methods=['GET'])
def get_education_detail(id):
    detail = get_education_detail_content(id)
    if not detail:
        return jsonify({'code': 404, 'message': '内容不存在'}), 404
    
    return jsonify({'code': 200, 'data': detail})

@api_bp.route('/simulation/start', methods=['POST'])
def start_simulation():
    data = request.get_json()
    openid = data.get('openid')
    
    if not openid:
        return jsonify({'code': 400, 'message': '参数错误'}), 400
    
    return jsonify({
        'code': 200,
        'data': {
            'virtual_balance': 100000,
            'message': '模拟账户已创建，初始资金10万元'
        }
    })

@api_bp.route('/simulation/portfolio', methods=['GET'])
def get_portfolio():
    openid = request.args.get('openid')
    if not openid:
        return jsonify({'code': 400, 'message': '缺少openid'}), 400
    
    # 模拟持仓数据
    portfolio = {
        'total_assets': 105680,
        'profit': 5680,
        'profit_rate': 5.68,
        'positions': [
            {'etf_code': '510300', 'etf_name': '沪深300ETF', 'quantity': 500, 'cost_price': 3.80, 'current_price': 4.12, 'profit': 160},
            {'etf_code': '510050', 'etf_name': '上证50ETF', 'quantity': 300, 'cost_price': 2.65, 'current_price': 2.78, 'profit': 39}
        ]
    }
    
    return jsonify({'code': 200, 'data': portfolio})

@api_bp.route('/simulation/trade', methods=['POST'])
def simulation_trade():
    data = request.get_json()
    openid = data.get('openid')
    etf_code = data.get('etf_code')
    direction = data.get('direction')  # 'buy' or 'sell'
    quantity = data.get('quantity', 0)
    
    if not openid or not etf_code or direction not in ['buy', 'sell'] or quantity <= 0:
        return jsonify({'code': 400, 'message': '参数错误'}), 400
    
    etf = ETFBasicInfo.query.filter_by(etf_code=etf_code).first()
    if not etf:
        return jsonify({'code': 404, 'message': 'ETF不存在'}), 404
    
    return jsonify({
        'code': 200,
        'data': {
            'message': f'{direction}成功',
            'etf_code': etf_code,
            'quantity': quantity,
            'price': 4.00  # 模拟价格
        }
    })
