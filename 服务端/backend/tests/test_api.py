import unittest
import sys
import os
import threading
import time
import wave
from io import BytesIO
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from werkzeug.serving import make_server
from simple_websocket import Client as WSClient

from backend.app import create_app, db
from backend.app.models import ETFBasicInfo, ETFDailyQuotes, ETFFactors, FeedbackLog, UserFavorite, UserInfo
from backend.app.services import ws_bridge
import json
from datetime import date

class TestETFAPI(unittest.TestCase):
    def setUp(self):
        # 必须在 create_app() 之前改配置：Flask-SQLAlchemy 3.x 在 init_app 时
        # 就创建引擎，之后再改 SQLALCHEMY_DATABASE_URI 不会生效（会误用 dev 库）。
        from backend.config import Config
        self._orig_db_uri = Config.SQLALCHEMY_DATABASE_URI
        Config.SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
        try:
            self.app = create_app()
        finally:
            Config.SQLALCHEMY_DATABASE_URI = self._orig_db_uri
        self.app.config['TESTING'] = True
        self.app.config['DEBUG'] = True
        self.app.config['DEEPSEEK_API_KEY'] = ''
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()
    
    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
    
    def test_etf_list(self):
        """测试ETF列表接口"""
        response = self.client.get('/api/etf/list')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIn('code', data)
        self.assertEqual(data['code'], 200)
    
    def test_etf_recommend(self):
        """测试ETF推荐接口"""
        response = self.client.get('/api/etf/recommend')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIn('code', data)
        self.assertEqual(data['code'], 200)
    
    def test_education_list(self):
        """测试教育内容列表接口"""
        response = self.client.get('/api/education/list')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIn('code', data)
        self.assertEqual(data['code'], 200)

    def test_risk_score_returns_emfr_payload(self):
        """测试EMFR统一风险接口返回标准结构"""
        with self.app.app_context():
            db.session.add(ETFBasicInfo(
                etf_code='510300',
                etf_name='沪深300ETF',
                index_type='宽基',
            ))
            db.session.add(ETFFactors(
                etf_code='510300',
                date=date.today(),
                momentum_factor=0.85,
                volatility_factor=0.72,
                liquidity_factor=0.91,
                tracking_error_factor=0.88,
                fund_flow_factor=0.78,
                composite_score=0.83,
            ))
            db.session.commit()

        response = self.client.get('/api/risk/score?symbol=510300')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['symbol'], '510300')
        self.assertIn('score', data['data'])
        self.assertIn('risk_level', data['data'])
        self.assertIn('risk_vector', data['data'])
        self.assertIn('factor_breakdown', data['data'])
    
    def test_user_risk_assessment(self):
        """测试用户风险测评接口"""
        response = self.client.post('/api/user/risk', 
            data=json.dumps({'openid': 'test_user', 'risk_preference': 2}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIn('code', data)
        self.assertEqual(data['code'], 200)

    def test_remove_favorite_is_idempotent_when_missing(self):
        """测试未收藏时取消收藏仍返回成功"""
        response = self.client.post('/api/user/favorite/remove',
            data=json.dumps({'openid': 'favorite_user', 'etf_code': '510300'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['removed'], False)

    def test_remove_favorite_returns_success_after_existing(self):
        """测试已收藏后取消收藏返回成功"""
        with self.app.app_context():
            db.session.add(ETFBasicInfo(etf_code='510300', etf_name='沪深300ETF'))
            db.session.commit()

        add_response = self.client.post('/api/user/favorite/add',
            data=json.dumps({'openid': 'favorite_user', 'etf_code': '510300'}),
            content_type='application/json'
        )
        self.assertEqual(add_response.status_code, 200)

        remove_response = self.client.post('/api/user/favorite/remove',
            data=json.dumps({'openid': 'favorite_user', 'etf_code': '510300'}),
            content_type='application/json'
        )
        self.assertEqual(remove_response.status_code, 200)
        data = json.loads(remove_response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['removed'], True)
    
    def test_qa_ask(self):
        """测试AI问答接口"""
        response = self.client.post('/api/qa/ask',
            data=json.dumps({'question': '什么是ETF?'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIn('code', data)
        self.assertEqual(data['code'], 200)
        self.assertIn('answer', data['data'])
        self.assertEqual(data['data']['mode'], 'fallback')
        self.assertIn('debug_reason', data['data'])
        self.assertIn('DEEPSEEK_API_KEY', data['data']['debug_reason'])
        self.assertIn('education_articles', data['data'])

    def test_qa_ask_uses_education_content(self):
        """测试AI问答优先复用投教内容"""
        response = self.client.post('/api/qa/ask',
            data=json.dumps({'question': '宽基ETF和行业ETF有什么区别？', 'mode': 'local'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertIn('宽基ETF', data['data']['answer'])
        self.assertTrue(data['data']['education_articles'])

    def test_edge_query(self):
        """测试树莓派统一查询接口"""
        response = self.client.post('/api/edge/query',
            data=json.dumps({'query': '请介绍一下510300的风险'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIn('code', data)
        self.assertEqual(data['code'], 200)
        self.assertIn('intent', data['data'])
        self.assertIn('answer', data['data'])
        self.assertIn('display_payload', data['data'])
        self.assertIn('education_articles', data['data'])

    def test_edge_query_with_session_context(self):
        """测试树莓派查询接口携带会话字段"""
        response = self.client.post('/api/edge/query',
            data=json.dumps({
                'query': '请介绍一下沪深300ETF',
                'source': 'raspberry_pi',
                'session_id': 'demo-session',
                'openid': 'voice_user',
                'current_etf_code': '510300',
                'mode': 'auto'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['display_payload']['session_id'], 'demo-session')
        self.assertEqual(data['data']['display_payload']['source'], 'raspberry_pi')
        self.assertEqual(data['data']['display_payload']['openid'], 'voice_user')

    def test_edge_query_risk_uses_education_evidence(self):
        """测试树莓派风险解释场景携带投教证据"""
        response = self.client.post('/api/edge/query',
            data=json.dumps({'query': 'ETF风险与收益怎么看？', 'mode': 'local'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertIn('risk_level', data['data']['display_payload'])
        self.assertTrue(any('投教主题' in item for item in data['data']['evidence']))

    def test_gesture_action_creates_log_only(self):
        """测试手势动作仅写日志"""
        response = self.client.post('/api/gesture/action',
            data=json.dumps({
                'openid': 'gesture_user',
                'action': 'zoom_in',
                'page': 'etf_detail',
                'etf_code': '510300',
                'enqueue_control': False,
                'detail': '已放大K线'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertIn('log', data['data'])
        self.assertNotIn('command', data['data'])
        self.assertEqual(data['data']['log']['action'], 'zoom_in')

    def test_gesture_action_creates_log_and_command(self):
        """测试手势动作写日志并入队命令"""
        response = self.client.post('/api/gesture/action',
            data=json.dumps({
                'openid': 'gesture_user',
                'action': 'next_period',
                'page': 'etf_detail',
                'etf_code': '510300',
                'enqueue_control': True,
                'payload': {'period': 'month'}
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertIn('command', data['data'])
        self.assertEqual(data['data']['command']['command'], 'next_period')
        self.assertEqual(data['data']['command']['status'], 'pending')

    def test_remote_control_pending_returns_matching_command(self):
        """测试远程命令拉取返回匹配ETF的最早命令"""
        self.client.post('/api/remote-control/command',
            data=json.dumps({
                'openid': 'remote_user',
                'command': 'zoom_in',
                'page': 'etf_detail',
                'etf_code': '159915'
            }),
            content_type='application/json'
        )
        self.client.post('/api/remote-control/command',
            data=json.dumps({
                'openid': 'remote_user',
                'command': 'prev_period',
                'page': 'etf_detail',
                'etf_code': '510300'
            }),
            content_type='application/json'
        )

        response = self.client.get('/api/remote-control/pending?openid=remote_user&page=etf_detail&etf_code=510300')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['command'], 'prev_period')
        self.assertEqual(data['data']['etf_code'], '510300')

    def test_remote_control_ack_updates_status(self):
        """测试远程命令回执更新状态"""
        create_response = self.client.post('/api/remote-control/command',
            data=json.dumps({
                'openid': 'remote_user',
                'command': 'toggle_favorite',
                'page': 'etf_detail',
                'etf_code': '510300'
            }),
            content_type='application/json'
        )
        command_id = json.loads(create_response.data)['data']['id']

        response = self.client.post('/api/remote-control/ack',
            data=json.dumps({
                'command_id': command_id,
                'status': 'acknowledged',
                'result': '执行成功',
                'detail': '远程接管：已收藏当前ETF'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['status'], 'acknowledged')
        self.assertIsNotNone(data['data']['acknowledged_at'])

    def test_gesture_logs_can_be_filtered(self):
        """测试手势日志按用户和ETF过滤"""
        self.client.post('/api/gesture/action',
            data=json.dumps({
                'openid': 'filter_user',
                'action': 'zoom_out',
                'page': 'etf_detail',
                'etf_code': '510300',
                'enqueue_control': False,
                'detail': '已缩小K线'
            }),
            content_type='application/json'
        )
        self.client.post('/api/gesture/action',
            data=json.dumps({
                'openid': 'other_user',
                'action': 'zoom_in',
                'page': 'etf_detail',
                'etf_code': '159915',
                'enqueue_control': False
            }),
            content_type='application/json'
        )

        response = self.client.get('/api/gesture/logs?openid=filter_user&page=etf_detail&etf_code=510300&limit=10')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(len(data['data']), 1)
        self.assertEqual(data['data'][0]['action'], 'zoom_out')

    def test_invalid_gesture_action_rejected(self):
        """测试非法手势动作被拒绝"""
        response = self.client.post('/api/gesture/action',
            data=json.dumps({'openid': 'invalid_user', 'action': 'invalid_action'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 400)

    def test_page_context_sync(self):
        """测试详情页上下文同步接口"""
        response = self.client.post('/api/page-context/sync',
            data=json.dumps({
                'openid': 'detail_user',
                'page': 'etf_detail',
                'etf_code': '510300',
                'etf_name': '沪深300ETF',
                'detail_payload': {
                    'etf_code': '510300',
                    'etf_name': '沪深300ETF',
                    'management_fee': 0.5,
                    'tracking_index': '沪深300指数'
                },
                'synced_at': '2026-07-22T10:00:00'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['openid'], 'detail_user')
        self.assertEqual(data['data']['detail_payload']['tracking_index'], '沪深300指数')

    @patch('backend.app.services.edge_query_service.fetch_realtime_quote')
    def test_edge_query_prefers_page_snapshot(self, mock_fetch_realtime_quote):
        """测试树莓派查询优先使用详情页快照与实时行情"""
        mock_fetch_realtime_quote.return_value = {
            'etf_code': '510300',
            'current_price': 4.56,
            'change': 0.12,
            'change_rate': 2.70,
            'open': 4.40,
            'high': 4.60,
            'low': 4.30,
            'previous_close': 4.44,
            'volume': 88000000,
            'amount': 365000000,
            'quote_source': 'sina',
            'quote_time': '2026-07-22 10:30:00'
        }
        self.client.post('/api/page-context/sync',
            data=json.dumps({
                'openid': 'voice_user',
                'page': 'etf_detail',
                'etf_code': '510300',
                'etf_name': '沪深300ETF',
                'detail_payload': {
                    'etf_code': '510300',
                    'etf_name': '沪深300ETF',
                    'management_fee': 0.5,
                    'tracking_index': '沪深300指数',
                    'fund_company': '华夏基金管理有限公司'
                }
            }),
            content_type='application/json'
        )

        response = self.client.post('/api/edge/query',
            data=json.dumps({
                'query': '现在这只ETF多少钱？',
                'openid': 'voice_user',
                'mode': 'local'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['etf']['etf_code'], '510300')
        self.assertEqual(data['data']['etf']['current_price'], 4.56)
        self.assertIn('4.56', data['data']['answer'])
        self.assertEqual(data['data']['context_snapshot']['answer_scope'], 'page_strict')
        self.assertNotIn('emfr_result', data['data']['context_snapshot'])
        self.assertNotIn('rdec_payload', data['data']['context_snapshot'])

    @patch('backend.app.services.edge_query_service.fetch_realtime_quote')
    def test_edge_query_answers_page_composite_score(self, mock_fetch_realtime_quote):
        """测试综合评分优先使用页面同步值"""
        mock_fetch_realtime_quote.return_value = None
        self.client.post('/api/page-context/sync',
            data=json.dumps({
                'openid': 'score_user',
                'page': 'etf_detail',
                'etf_code': '510300',
                'etf_name': '沪深300ETF',
                'detail_payload': {
                    'etf_code': '510300',
                    'etf_name': '沪深300ETF',
                    'composite_score': 85
                }
            }),
            content_type='application/json'
        )

        response = self.client.post('/api/edge/query',
            data=json.dumps({
                'query': '这只ETF的综合评分多少？',
                'openid': 'score_user',
                'mode': 'local'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertIn('85分', data['data']['answer'])
        self.assertNotIn('68.5', data['data']['answer'])
        self.assertNotIn('0.83', data['data']['answer'])

    @patch('backend.app.services.edge_query_service.fetch_realtime_quote')
    def test_edge_query_rejects_model_risk_score(self, mock_fetch_realtime_quote):
        """测试页面未展示风险分时拒绝输出模型风险分"""
        mock_fetch_realtime_quote.return_value = None
        self.client.post('/api/page-context/sync',
            data=json.dumps({
                'openid': 'risk_user',
                'page': 'etf_detail',
                'etf_code': '510300',
                'etf_name': '沪深300ETF',
                'detail_payload': {
                    'etf_code': '510300',
                    'etf_name': '沪深300ETF',
                    'composite_score': 85
                }
            }),
            content_type='application/json'
        )

        response = self.client.post('/api/edge/query',
            data=json.dumps({
                'query': '这只ETF的风险分是多少？',
                'openid': 'risk_user',
                'mode': 'local'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertIn('当前页面没有展示实时风险分', data['data']['answer'])
        self.assertNotIn('68.5', data['data']['answer'])

    @patch('backend.app.services.edge_query_service.fetch_realtime_quote')
    def test_edge_query_uses_page_factor_values(self, mock_fetch_realtime_quote):
        """测试因子问题优先使用页面同步因子值"""
        mock_fetch_realtime_quote.return_value = None
        self.client.post('/api/page-context/sync',
            data=json.dumps({
                'openid': 'factor_user',
                'page': 'etf_detail',
                'etf_code': '510300',
                'etf_name': '沪深300ETF',
                'detail_payload': {
                    'etf_code': '510300',
                    'etf_name': '沪深300ETF',
                    'factors': {
                        'momentum_factor': 78,
                        'volatility_factor': 62,
                        'liquidity_factor': 100,
                        'tracking_error_factor': 46
                    }
                }
            }),
            content_type='application/json'
        )

        response = self.client.post('/api/edge/query',
            data=json.dumps({
                'query': '这只ETF的动量因子和流动性因子是多少？',
                'openid': 'factor_user',
                'mode': 'local'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertIn('78%', data['data']['answer'])
        self.assertIn('100%', data['data']['answer'])
        self.assertNotIn('0.85', data['data']['answer'])
        self.assertNotIn('0.91', data['data']['answer'])

    @patch('backend.app.services.edge_query_service.fetch_realtime_quote')
    def test_qa_ask_uses_latest_page_snapshot(self, mock_fetch_realtime_quote):
        """测试问答页也可复用最近详情页上下文"""
        mock_fetch_realtime_quote.return_value = None
        self.client.post('/api/page-context/sync',
            data=json.dumps({
                'openid': 'qa_user',
                'page': 'etf_detail',
                'etf_code': '510300',
                'etf_name': '沪深300ETF',
                'detail_payload': {
                    'etf_code': '510300',
                    'etf_name': '沪深300ETF',
                    'management_fee': 0.5,
                    'tracking_index': '沪深300指数'
                }
            }),
            content_type='application/json'
        )

        response = self.client.post('/api/qa/ask',
            data=json.dumps({
                'question': '这只ETF跟踪什么指数？',
                'openid': 'qa_user',
                'mode': 'local'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['etf']['tracking_index'], '沪深300指数')
        self.assertIn('沪深300指数', data['data']['answer'])

    @patch('backend.app.services.edge_query_service.fetch_realtime_quote')
    def test_edge_query_realtime_failure_gracefully_degrades(self, mock_fetch_realtime_quote):
        """测试实时行情失败时仍可基于快照回答"""
        mock_fetch_realtime_quote.side_effect = RuntimeError('新浪接口超时')
        self.client.post('/api/page-context/sync',
            data=json.dumps({
                'openid': 'fallback_user',
                'page': 'etf_detail',
                'etf_code': '510300',
                'etf_name': '沪深300ETF',
                'detail_payload': {
                    'etf_code': '510300',
                    'etf_name': '沪深300ETF',
                    'management_fee': 0.5
                }
            }),
            content_type='application/json'
        )

        response = self.client.post('/api/edge/query',
            data=json.dumps({
                'query': '这只ETF的管理费是多少？',
                'openid': 'fallback_user',
                'mode': 'local'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertIn('0.5%', data['data']['answer'])
        self.assertTrue(any('实时行情暂不可用' in item for item in data['data']['evidence']))

    @patch('backend.app.routes.synthesize_answer_audio_bytes')
    def test_edge_answer_audio_returns_wav_bytes(self, mock_synthesize_answer_audio_bytes):
        """测试后端答案音频接口返回音频流"""
        mock_synthesize_answer_audio_bytes.return_value = b'RIFFdemo-wav'
        response = self.client.post('/api/edge/answer-audio',
            data=json.dumps({'answer': '当前沪深300ETF现价4.765元'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'audio/wav')
        self.assertEqual(response.data, b'RIFFdemo-wav')

    def test_edge_answer_audio_requires_answer(self):
        """测试后端答案音频接口缺少 answer 时返回 400"""
        response = self.client.post('/api/edge/answer-audio',
            data=json.dumps({}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 400)

    @patch('backend.app.routes.synthesize_answer_audio_bytes')
    def test_edge_answer_audio_returns_readable_error_message(self, mock_synthesize_answer_audio_bytes):
        """测试后端答案音频接口在语音包缺失时返回可读错误"""
        mock_synthesize_answer_audio_bytes.side_effect = RuntimeError(
            '未找到可用中文语音，请先在 Windows 安装中文语音包。已检测语音：[]'
        )
        response = self.client.post('/api/edge/answer-audio',
            data=json.dumps({'answer': '测试中文播报'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 500)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 500)
        self.assertIn('中文语音包', data['message'])

    def test_normalize_answer_text_removes_markdown_noise(self):
        """测试答案文本标准化，避免中文播报夹杂英文缩写"""
        from backend.app.services.answer_audio_service import (
            normalize_answer_text,
            _map_rate_to_pyttsx3,
        )

        normalized = normalize_answer_text('**当前ETF** 跟踪 `[沪深300指数](x)`，AI 建议仅供参考')
        self.assertNotIn('**', normalized)
        self.assertNotIn('`', normalized)
        self.assertIn('当前基金', normalized)
        self.assertIn('沪深三百指数', normalized)
        self.assertIn('人工智能建议', normalized)
        self.assertGreaterEqual(_map_rate_to_pyttsx3(0), 100)

    def test_normalize_answer_text_makes_etf_answer_more_readable_for_chinese_tts(self):
        """测试基金名称、代码和百分号会转成更适合中文播报的形式"""
        from backend.app.services.answer_audio_service import normalize_answer_text

        normalized = normalize_answer_text('沪深300ETF华泰柏瑞（510300）的托管费为0.1 percent。')

        self.assertEqual(normalized, '当前基金的托管费为百分之零点一。')
        self.assertNotIn('510300', normalized)
        self.assertNotIn('percent', normalized.lower())

    def test_normalize_answer_text_reads_price_and_change_in_chinese(self):
        """测试价格和涨跌幅会转成中文口语化表达"""
        from backend.app.services.answer_audio_service import normalize_answer_text

        normalized = normalize_answer_text('当前现价4.68元，涨幅+0.58%。')

        self.assertIn('当前现价四点六八元', normalized)
        self.assertIn('涨幅上涨百分之零点五八', normalized)

    def test_normalize_answer_text_uses_shorter_speech_for_fee_answer(self):
        """测试播报会压成更短的中文短句"""
        from backend.app.services.answer_audio_service import normalize_answer_text

        normalized = normalize_answer_text('后端实时答案：沪深300ETF华泰柏瑞（510300）的托管费为0.1%。以上内容仅供学习参考，不构成投资建议。')

        self.assertEqual(normalized, '当前基金的托管费为百分之零点一。')

    def test_select_windows_voice_prefers_explicit_id_and_name(self):
        """测试 voice 选择支持精确 id 和 name"""
        from backend.app.services.answer_audio_service import _select_windows_voice

        class DummyVoice:
            def __init__(self, voice_id, name, languages=None):
                self.id = voice_id
                self.name = name
                self.languages = languages or []

        voices = [
            DummyVoice('HKEY_LOCAL_MACHINE\\Voice\\Token1', 'Microsoft Huihui', ['zh-CN']),
            DummyVoice('HKEY_LOCAL_MACHINE\\Voice\\Token2', 'Microsoft Xiaoxiao', ['zh-CN']),
        ]

        selected_by_id = _select_windows_voice(voices, voice_keyword='zh', preferred_id='hkey_local_machine\\voice\\token2')
        selected_by_name = _select_windows_voice(voices, voice_keyword='zh', preferred_name='xiaoxiao')

        self.assertEqual(selected_by_id.name, 'Microsoft Xiaoxiao')
        self.assertEqual(selected_by_name.name, 'Microsoft Xiaoxiao')

    @patch('backend.app.routes.list_available_voices')
    def test_edge_answer_audio_voices_returns_voice_list(self, mock_list_available_voices):
        """测试后端可返回当前可用 voice 列表"""
        mock_list_available_voices.return_value = [
            {'id': 'voice-1', 'name': 'Microsoft Xiaoxiao', 'culture': 'zh-CN'}
        ]

        response = self.client.get('/api/edge/answer-audio/voices')

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data'][0]['name'], 'Microsoft Xiaoxiao')

    @unittest.skipUnless(sys.platform.startswith('win'), '仅在 Windows 下验证系统中文语音合成')
    def test_synthesize_answer_audio_bytes_generates_valid_wav_on_windows(self):
        """测试 Windows 中文语音合成能生成合法 wav"""
        from backend.app.services.answer_audio_service import synthesize_answer_audio_bytes

        try:
            audio_bytes = synthesize_answer_audio_bytes('当前沪深300ETF现价4.765元，跌幅0.46%。')
        except ImportError as exc:
            self.skipTest('当前环境 vendored pywin32 不可加载：{}'.format(exc))
        self.assertGreater(len(audio_bytes), 44)
        with wave.open(BytesIO(audio_bytes), 'rb') as wav_file:
            self.assertGreater(wav_file.getnchannels(), 0)
            self.assertGreater(wav_file.getframerate(), 0)

    def test_favorites_include_quote_fields(self):
        """测试收藏列表返回行情字段（收藏页展示价格/涨跌幅用）"""
        with self.app.app_context():
            db.session.add(ETFBasicInfo(etf_code='510300', etf_name='沪深300ETF'))
            db.session.add(ETFDailyQuotes(etf_code='510300', date=date.today(), nav=4.12, change_rate=1.68))
            db.session.add(UserFavorite(openid='favorite_user', etf_code='510300'))
            db.session.commit()

        response = self.client.get('/api/user/favorite?openid=favorite_user')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(len(data['data']), 1)
        item = data['data'][0]
        self.assertEqual(item['etf_code'], '510300')
        self.assertEqual(item['current_price'], 4.12)
        self.assertEqual(item['change_rate'], 1.68)
        self.assertIsNotNone(item['change'])

    def test_favorites_without_quote_returns_null_fields(self):
        """测试无行情记录时收藏列表返回 null 行情字段（前端防御渲染）"""
        with self.app.app_context():
            db.session.add(ETFBasicInfo(etf_code='510300', etf_name='沪深300ETF'))
            db.session.add(UserFavorite(openid='favorite_user', etf_code='510300'))
            db.session.commit()

        response = self.client.get('/api/user/favorite?openid=favorite_user')
        data = json.loads(response.data)
        item = data['data'][0]
        self.assertIsNone(item['current_price'])
        self.assertIsNone(item['change_rate'])
        self.assertIsNone(item['change'])

    def test_change_password_first_set_without_old(self):
        """测试首次设置密码无需旧密码"""
        response = self.client.post('/api/user/change-password',
            data=json.dumps({'openid': 'pwd_user', 'new_password': 'abc12345'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertTrue(data['data']['has_password'])

    def test_change_password_wrong_old_rejected(self):
        """测试设置过密码后旧密码错误被拒绝"""
        self.client.post('/api/user/change-password',
            data=json.dumps({'openid': 'pwd_user', 'new_password': 'abc12345'}),
            content_type='application/json'
        )
        response = self.client.post('/api/user/change-password',
            data=json.dumps({'openid': 'pwd_user', 'old_password': 'wrong000', 'new_password': 'xyz67890'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertEqual(data['message'], '旧密码错误')

    def test_change_password_verify_roundtrip(self):
        """测试旧密码正确时修改成功且新密码可再次验证"""
        self.client.post('/api/user/change-password',
            data=json.dumps({'openid': 'pwd_user', 'new_password': 'abc12345'}),
            content_type='application/json'
        )
        response = self.client.post('/api/user/change-password',
            data=json.dumps({'openid': 'pwd_user', 'old_password': 'abc12345', 'new_password': 'xyz67890'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)

        wrong_new = self.client.post('/api/user/change-password',
            data=json.dumps({'openid': 'pwd_user', 'old_password': 'abc12345', 'new_password': 'xyz67890'}),
            content_type='application/json'
        )
        self.assertEqual(wrong_new.status_code, 400)
        self.assertEqual(json.loads(wrong_new.data)['message'], '旧密码错误')

    def test_change_password_weak_new_rejected(self):
        """测试纯数字或过短的新密码被拒绝"""
        response = self.client.post('/api/user/change-password',
            data=json.dumps({'openid': 'pwd_user', 'new_password': '123456'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)

    def test_feedback_creates_log(self):
        """测试反馈提交落库"""
        response = self.client.post('/api/feedback',
            data=json.dumps({'openid': 'fb_user', 'type': 'suggestion', 'content': '希望增加更多ETF'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        with self.app.app_context():
            log = FeedbackLog.query.filter_by(openid='fb_user').first()
            self.assertIsNotNone(log)
            self.assertEqual(log.type, 'suggestion')

    def test_feedback_invalid_type_rejected(self):
        """测试非法反馈类型被拒绝"""
        response = self.client.post('/api/feedback',
            data=json.dumps({'openid': 'fb_user', 'type': 'spam', 'content': 'x'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)

    def test_profile_upsert_roundtrip(self):
        """测试资料保存与读取"""
        response = self.client.post('/api/user/profile',
            data=json.dumps({'openid': 'profile_user', 'nickname': '小明', 'email': 'a@b.com', 'phone': '13800138000'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['data']['profile']['nickname'], '小明')

        with self.app.app_context():
            user = UserInfo.query.filter_by(openid='profile_user').first()
            self.assertIsNotNone(user)

    def test_profile_invalid_phone_rejected(self):
        """测试非法手机号被拒绝"""
        response = self.client.post('/api/user/profile',
            data=json.dumps({'openid': 'profile_user', 'phone': '138****8888'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)

    def test_auth_openid_missing_config_falls_back(self):
        """未配置小程序密钥时优雅回退 local_user，不再返回 503"""
        self.app.config['WX_APPID'] = ''
        self.app.config['WX_SECRET'] = ''
        response = self.client.post('/api/user/auth/openid',
            data=json.dumps({'code': 'fake-code'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['data']['openid'], 'local_user')
        self.assertTrue(data['data']['fallback'])

    @patch('backend.app.routes.requests.get')
    def test_auth_openid_exchange(self, mock_get):
        """测试 openid 交换成功路径"""
        self.app.config['WX_APPID'] = 'wx123'
        self.app.config['WX_SECRET'] = 'secret456'
        mock_get.return_value.json.return_value = {'openid': 'real-openid-1'}

        response = self.client.post('/api/user/auth/openid',
            data=json.dumps({'code': 'valid-code'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['data']['openid'], 'real-openid-1')

    @patch('backend.app.routes.requests.get')
    def test_auth_openid_exchange_failure(self, mock_get):
        """测试微信侧返回错误码时 openid 交换失败"""
        self.app.config['WX_APPID'] = 'wx123'
        self.app.config['WX_SECRET'] = 'secret456'
        mock_get.return_value.json.return_value = {'errcode': 40029, 'errmsg': 'invalid code'}

        response = self.client.post('/api/user/auth/openid',
            data=json.dumps({'code': 'bad-code'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 401)

    def test_mqtt_credential_disabled(self):
        """WS 桥接未启用时凭证接口返回 enabled=False，小程序据此走轮询"""
        self.app.config['WS_BRIDGE_ENABLED'] = False
        response = self.client.post('/api/mqtt/credential',
            data=json.dumps({'openid': 'local_user'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertFalse(data['data']['enabled'])

    def test_mqtt_credential_returns_ws_url(self):
        """凭证接口返回后端 WebSocket 桥接地址，不下发任何密钥"""
        self.app.config['WS_BRIDGE_ENABLED'] = True
        response = self.client.post('/api/mqtt/credential',
            data=json.dumps({'openid': 'user-A'}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)['data']
        self.assertTrue(data['enabled'])
        self.assertTrue(data['ws_url'].startswith('ws://'))
        self.assertIn('/ws/mqtt?openid=user-A', data['ws_url'])
        self.assertEqual(data['openid'], 'user-A')
        for secret_key in ('password', 'client_id', 'username'):
            self.assertNotIn(secret_key, data)

    def test_mqtt_credential_uses_external_wss_url(self):
        """生产域名覆盖时返回 wss 地址"""
        self.app.config.update({
            'WS_BRIDGE_ENABLED': True,
            'WS_BRIDGE_EXTERNAL_URL': 'https://api.example.com',
        })
        response = self.client.post('/api/mqtt/credential',
            data=json.dumps({'openid': 'user-A'}),
            content_type='application/json'
        )
        data = json.loads(response.data)['data']
        self.assertTrue(data['ws_url'].startswith('wss://api.example.com/ws/mqtt?openid='))

    def test_mqtt_status_route(self):
        """状态接口返回设备记录与小程序 WS 连接统计（无 OneNET 连接字段）"""
        response = self.client.get('/api/mqtt/status')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)['data']
        self.assertIn('devices', data)
        self.assertIn('last_heartbeat', data)
        self.assertIn('mini_clients', data)
        self.assertNotIn('enabled', data)
        self.assertNotIn('connected', data)

    def test_mqtt_ack_is_idempotent(self):
        """WS ack 重复到达时只落一条远程操作日志"""
        from backend.app.models import GestureOperationLog, RemoteControlCommand
        from backend.app.services.remote_control_service import enqueue_remote_command
        from backend.app.services.ws_bridge import process_mini_message

        with self.app.app_context():
            command = enqueue_remote_command('mqtt_user', 'zoom_in')
            command_id = command.id

        with self.app.app_context():
            process_mini_message({
                'type': 'ack', 'command_id': command_id, 'status': 'acknowledged', 'result': 'ok'
            })
            process_mini_message({
                'type': 'ack', 'command_id': command_id, 'status': 'acknowledged', 'result': 'ok-again'
            })
            self.assertEqual(db.session.get(RemoteControlCommand, command_id).status, 'acknowledged')
            self.assertEqual(
                GestureOperationLog.query.filter_by(source='remote_control').count(), 1
            )

    def test_risk_preference_update_existing_user(self):
        """测试已有用户更新风险偏好"""
        self.client.post('/api/user/risk',
            data=json.dumps({'openid': 'risk_user', 'risk_preference': 2}),
            content_type='application/json'
        )
        response = self.client.post('/api/user/risk',
            data=json.dumps({'openid': 'risk_user', 'risk_preference': 4}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['data']['risk_preference'], 4)

    @patch('backend.app.routes.fetch_realtime_quote')
    def test_realtime_quote_proxy(self, mock_fetch):
        """测试实时行情代理接口"""
        mock_fetch.return_value = {
            'etf_code': '510300',
            'current_price': 4.12,
            'change': 0.06,
            'change_rate': 1.63,
            'open': 4.10,
            'high': 4.15,
            'low': 4.05,
            'previous_close': 4.06,
            'volume': 8560000,
            'amount': 352000000,
        }
        response = self.client.get('/api/quote/realtime?etf_code=510300')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['code'], 200)
        self.assertEqual(data['data']['current_price'], 4.12)

    @patch('backend.app.routes.fetch_realtime_quote')
    def test_realtime_quote_proxy_failure(self, mock_fetch):
        """测试行情代理失败返回404"""
        mock_fetch.return_value = None
        response = self.client.get('/api/quote/realtime?etf_code=999999')
        self.assertEqual(response.status_code, 404)

class TestWSBridge(unittest.TestCase):
    """后端 WebSocket 桥接集成测试。

    flask-sock 0.7.0 没有 test_client，因此用真实 Werkzeug 服务器
    （threaded=True）+ simple-websocket 客户端。数据库用临时文件而非
    :memory:，保证 HTTP 线程与 WS 处理线程看到同一份数据。
    """

    def setUp(self):
        import tempfile
        from backend.config import Config

        # 必须在 create_app() 之前改配置：引擎在 db.init_app() 时创建。
        # 用临时文件库而非 :memory:：内存库强制 StaticPool，所有线程共享同一个
        # sqlite3 连接，HTTP 线程与 WS 处理线程并发时事务可见性不稳定（曾偶发
        # WS 线程读不到 HTTP 线程刚提交的指令）。文件库让每个线程从连接池取
        # 独立连接，提交后对其他线程立即可见。
        fd, self._db_path = tempfile.mkstemp(suffix='.sqlite3')
        os.close(fd)
        self._orig_db_uri = Config.SQLALCHEMY_DATABASE_URI
        Config.SQLALCHEMY_DATABASE_URI = 'sqlite:///' + self._db_path.replace('\\', '/')
        try:
            self.app = create_app()
        finally:
            Config.SQLALCHEMY_DATABASE_URI = self._orig_db_uri

        self.app.config['TESTING'] = True
        self.app.config['DEBUG'] = False
        self.app.config['DEEPSEEK_API_KEY'] = ''
        self.app.config['WS_BRIDGE_ENABLED'] = True

        with self.app.app_context():
            db.create_all()

        self.client = self.app.test_client()
        self.server = make_server('127.0.0.1', 0, self.app, threaded=True)
        self.port = self.server.server_port
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()
        self.ws_url = f'ws://127.0.0.1:{self.port}/ws/mqtt'
        self._sockets = []

    def tearDown(self):
        for ws in self._sockets:
            try:
                ws.close()
            except Exception:
                pass
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=5)

        # 等 WS 处理线程在 finally 中注销连接，避免全局注册表泄漏到下一个用例
        deadline = time.time() + 2
        while time.time() < deadline and ws_bridge.status()['total']:
            time.sleep(0.05)
        if ws_bridge.status()['total']:
            ws_bridge._reset_for_tests()

        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

        # Windows 上文件句柄释放可能滞后，短重试后忽略残留
        for suffix in ('', '-journal'):
            path = self._db_path + suffix
            for _ in range(20):
                try:
                    os.unlink(path)
                    break
                except FileNotFoundError:
                    break
                except OSError:
                    time.sleep(0.05)

    # ------------------------------------------------------------------ helpers
    def _connect_and_wait(self, openid):
        ws = WSClient.connect(f'{self.ws_url}?openid={openid}')
        self._sockets.append(ws)
        welcome = ws.receive(timeout=3)
        self.assertIsNotNone(welcome, '未收到 WebSocket 欢迎帧')
        message = json.loads(welcome)
        self.assertEqual(message['type'], 'connected')
        return ws

    def _receive_json(self, ws, timeout=3):
        raw = ws.receive(timeout=timeout)
        self.assertIsNotNone(raw, '等待 WebSocket 消息超时')
        return json.loads(raw)

    def _wait_for(self, predicate, timeout=5, interval=0.05):
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self.app.app_context():
                if predicate():
                    return True
            time.sleep(interval)
        return False

    def _post_command(self, openid, command='zoom_in'):
        response = self.client.post('/api/remote-control/command',
            data=json.dumps({'openid': openid, 'command': command}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        return json.loads(response.data)['data']

    # ------------------------------------------------------------------ tests
    def test_two_clients_same_openid_both_receive_push(self):
        """同一 openid 的多条连接都能收到实时指令推送"""
        ws1 = self._connect_and_wait('u1')
        ws2 = self._connect_and_wait('u1')

        command = self._post_command('u1', 'zoom_in')

        for ws in (ws1, ws2):
            message = self._receive_json(ws)
            self.assertEqual(message['type'], 'command')
            self.assertEqual(message['command']['id'], command['id'])
            self.assertEqual(message['command']['command'], 'zoom_in')

    def test_ack_over_ws_updates_db_and_logs_once(self):
        """WS ack 落库且重复 ack 只写一条远程操作日志"""
        from backend.app.models import GestureOperationLog, RemoteControlCommand

        command = self._post_command('u1', 'next_period')
        ws = self._connect_and_wait('u1')

        ws.send(json.dumps({
            'v': 1, 'type': 'ack', 'command_id': command['id'],
            'status': 'acknowledged', 'result': '执行成功',
        }))
        self.assertTrue(self._wait_for(
            lambda: db.session.get(RemoteControlCommand, command['id']).status == 'acknowledged'
        ), 'ack 未落库')

        # 重复 ack 幂等：先等第二个 ack 确实被处理（apply_ack 会覆盖 result），
        # 再断言日志仍只有 1 条
        ws.send(json.dumps({
            'v': 1, 'type': 'ack', 'command_id': command['id'],
            'status': 'acknowledged', 'result': '再次执行',
        }))
        ok = self._wait_for(
            lambda: db.session.get(RemoteControlCommand, command['id']).result == '再次执行'
            and GestureOperationLog.query.filter_by(source='remote_control').count() == 1
        )
        with self.app.app_context():
            count = GestureOperationLog.query.filter_by(source='remote_control').count()
            all_logs = [item.to_dict() for item in GestureOperationLog.query.all()]
        self.assertTrue(ok, f'远程操作日志条数不为 1：count={count}, logs={all_logs}')

    def test_ws_push_works_without_onenet_mqtt(self):
        """后端无 OneNET/MQTT 依赖时 WS 实时推送照常工作"""
        ws = self._connect_and_wait('u1')

        command = self._post_command('u1', 'zoom_out')

        message = self._receive_json(ws)
        self.assertEqual(message['type'], 'command')
        self.assertEqual(message['command']['id'], command['id'])

    def test_no_connection_broadcast_returns_false(self):
        """无 WS 连接时推送返回 False，由 HTTP 轮询兜底"""
        from backend.app.services.ws_bridge import notify_command_created

        with self.app.app_context():
            delivered = notify_command_created({
                'id': 1, 'openid': 'u1', 'command': 'zoom_in', 'payload': '{}',
            })
        self.assertFalse(delivered)

    def test_device_command_over_ws_forwards_to_device(self):
        """小程序经 WS 发送的 device_command 进入 HTTP 指令队列"""
        ws = self._connect_and_wait('u1')

        with patch(
            'backend.app.services.edge_command_service.send_device_command',
            return_value={'device_id': 'pi1', 'command': 'refresh_quote',
                          'command_id': 'x', 'queued': True},
        ) as mock_send:
            ws.send(json.dumps({
                'v': 1, 'type': 'device_command', 'device_id': 'pi1',
                'command': 'refresh_quote', 'payload': {},
            }))
            deadline = time.time() + 5
            while time.time() < deadline and not mock_send.called:
                time.sleep(0.05)

        self.assertTrue(mock_send.called, 'device_command 未被转发')
        args, _kwargs = mock_send.call_args
        self.assertEqual(args[0], 'pi1')
        self.assertEqual(args[1], 'refresh_quote')


if __name__ == '__main__':
    unittest.main()
