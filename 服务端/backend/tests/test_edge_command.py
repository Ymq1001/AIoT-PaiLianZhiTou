import unittest
from unittest.mock import patch

from backend.app import create_app
from backend.app.services import device_status_service as device_status
from backend.app.services import edge_command_service as commands


class EdgeCommandServiceTest(unittest.TestCase):
    def setUp(self):
        commands.reset_state()

    def tearDown(self):
        commands.reset_state()

    def test_send_device_command_always_queues(self):
        result = commands.send_device_command(
            'raspberrypi_5', 'show_message', {'text': '你好'}
        )

        self.assertTrue(result['queued'])
        self.assertEqual(result['device_id'], 'raspberrypi_5')

        command = commands.poll_commands('raspberrypi_5')
        self.assertIsNotNone(command)
        self.assertEqual(command['command_id'], result['command_id'])
        self.assertEqual(command['command'], 'show_message')
        self.assertEqual(command['payload'], {'text': '你好'})
        self.assertEqual(command['type'], 'command')

        # 已入队的指令可被 ack 移出队列
        acked = commands.ack_command(result['command_id'], result='消息已显示')
        self.assertEqual(acked['result'], '消息已显示')
        self.assertIsNone(commands.poll_commands('raspberrypi_5'))

    def test_poll_returns_oldest_pending_then_waits_for_ack(self):
        first_id = commands.enqueue_command('dev1', 'show_message', {'text': '1'})
        second_id = commands.enqueue_command('dev1', 'refresh_quote')

        polled = commands.poll_commands('dev1')
        self.assertEqual(polled['command_id'], first_id)

        # 第一条已下发未 ack，立即轮询不重复返回它，而是取下一条
        second = commands.poll_commands('dev1')
        self.assertEqual(second['command_id'], second_id)

        # 两条都处于「已下发待 ack」窗口内，不会再次下发
        self.assertIsNone(commands.poll_commands('dev1'))

        acked = commands.ack_command(first_id, status='acknowledged', result='消息已显示')
        self.assertEqual(acked['status'], 'acknowledged')
        self.assertEqual(acked['result'], '消息已显示')

    def test_delivered_command_redelivered_after_timeout(self):
        command_id = commands.enqueue_command('dev1', 'show_message')
        self.assertEqual(commands.poll_commands('dev1')['command_id'], command_id)

        with patch.object(commands, 'REDELIVER_SECONDS', 0):
            again = commands.poll_commands('dev1')

        self.assertEqual(again['command_id'], command_id)
        self.assertEqual(again['attempts'], 2)

    def test_ack_is_idempotent(self):
        command_id = commands.enqueue_command('dev1', 'show_message')
        commands.poll_commands('dev1')

        first = commands.ack_command(command_id, result='ok')
        second = commands.ack_command(command_id, status='failed', result='changed')

        self.assertEqual(first, second)
        self.assertEqual(second['result'], 'ok')
        self.assertIsNone(commands.ack_command('missing'))

    def test_expired_commands_are_pruned(self):
        commands.enqueue_command('dev1', 'show_message')

        with patch.object(commands, 'COMMAND_TTL_SECONDS', -1):
            self.assertIsNone(commands.poll_commands('dev1'))

    def test_queue_cap_drops_oldest(self):
        with patch.object(commands, 'MAX_PENDING_PER_DEVICE', 2):
            commands.enqueue_command('dev1', 'show_message', {'text': '1'})
            commands.enqueue_command('dev1', 'show_message', {'text': '2'})
            commands.enqueue_command('dev1', 'show_message', {'text': '3'})

        first = commands.poll_commands('dev1')
        self.assertEqual(first['payload']['text'], '2')


class EdgeCommandRouteTest(unittest.TestCase):
    def setUp(self):
        commands.reset_state()
        self.app = create_app()
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()
        # /api/mqtt/status 读的是进程内单例，测试前后隔离设备记录
        self._saved_devices = dict(device_status._devices)
        device_status._devices.clear()

    def tearDown(self):
        commands.reset_state()
        device_status._devices.clear()
        device_status._devices.update(self._saved_devices)

    def test_device_command_route_queues_and_polls(self):
        response = self.client.post('/api/mqtt/device-command', json={
            'device_id': 'raspberrypi_5',
            'command': 'show_message',
            'payload': {'text': '测试'},
        })

        body = response.get_json()
        self.assertEqual(body['code'], 200)
        self.assertTrue(body['data']['queued'])
        self.assertNotIn('published', body['data'])

        command = self.client.get(
            '/api/edge/commands?device_id=raspberrypi_5'
        ).get_json()['data']
        self.assertEqual(command['command'], 'show_message')

        response = self.client.post('/api/edge/commands/ack', json={
            'command_id': command['command_id'],
            'status': 'acknowledged',
            'result': '消息已显示',
        })
        self.assertEqual(response.get_json()['code'], 200)
        self.assertIsNone(
            self.client.get('/api/edge/commands?device_id=raspberrypi_5').get_json()['data']
        )

    def test_ack_unknown_command_returns_404(self):
        response = self.client.post(
            '/api/edge/commands/ack', json={'command_id': 'missing'}
        )
        self.assertEqual(response.status_code, 404)

    def test_edge_heartbeat_refreshes_status(self):
        response = self.client.post('/api/edge/heartbeat', json={
            'device_id': 'raspberrypi_5',
            'payload': {
                'v': 1,
                'ts': '2026-11-11T00:00:00Z',
                'type': 'heartbeat',
                'device_id': 'raspberry_pi_01',
                'voice_mode': 'local_asr',
                'gesture_enabled': True,
            },
        })
        self.assertEqual(response.get_json()['code'], 200)

        status = self.client.get('/api/mqtt/status').get_json()['data']
        record = status['devices']['raspberrypi_5']
        self.assertTrue(record['online'])
        self.assertEqual(record['device_id'], 'raspberry_pi_01')
        self.assertEqual(record['voice_mode'], 'local_asr')
        self.assertEqual(status['last_heartbeat'], record['received_at'])
        self.assertIn('mini_clients', status)
        self.assertNotIn('enabled', status)
        self.assertNotIn('connected', status)


if __name__ == '__main__':
    unittest.main()
