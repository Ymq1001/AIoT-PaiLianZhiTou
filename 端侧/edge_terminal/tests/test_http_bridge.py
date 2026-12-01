import unittest
from unittest.mock import Mock

from edge_terminal.app import http_poll_device_name
from edge_terminal.clients.mqtt_client import EdgeMqttClient
from edge_terminal.services.edge_http_bridge import EdgeHttpBridgeService


class HeartbeatConfig:
    DEVICE_ID = 'raspberry_pi_01'
    EDGE_OPENID = 'local_user'
    VOICE_INPUT_MODE = 'local_asr'
    GESTURE_ENABLED = True
    EDGE_CURRENT_ETF_CODE = '510300'


class BridgeConfig:
    COMMAND_POLL_ENABLED = True
    COMMAND_POLL_INTERVAL = 0.5
    HTTP_HEARTBEAT_ENABLED = True
    HTTP_HEARTBEAT_INTERVAL = 20


class DisabledBridgeConfig:
    COMMAND_POLL_ENABLED = False
    HTTP_HEARTBEAT_ENABLED = False


def make_bridge(client=None, handler=None, config=None):
    return EdgeHttpBridgeService(
        backend_client=client or Mock(),
        config=config or BridgeConfig(),
        device_name='raspberrypi_5',
        build_heartbeat_message=lambda: {'v': 1, 'type': 'heartbeat'},
        on_command=handler,
    )


class EdgeHttpBridgeTest(unittest.TestCase):
    def test_poll_executes_command_and_acks(self):
        client = Mock()
        client.poll_commands.return_value = {
            'command_id': 'c1',
            'command': 'show_message',
            'payload': {'text': '你好'},
        }
        handled = []

        def handler(command):
            handled.append(command)
            return '消息已显示'

        bridge = make_bridge(client=client, handler=handler)

        self.assertIsNotNone(bridge.poll_once())
        client.poll_commands.assert_called_once_with('raspberrypi_5')
        self.assertEqual(handled[0]['command'], 'show_message')
        client.ack_command.assert_called_once_with(
            'c1', status='acknowledged', result='消息已显示'
        )

    def test_poll_acks_failed_status_when_handler_raises(self):
        client = Mock()
        client.poll_commands.return_value = {'command_id': 'c2', 'command': 'boom'}

        def handler(_command):
            raise RuntimeError('执行失败')

        bridge = make_bridge(client=client, handler=handler)
        bridge.poll_once()

        client.ack_command.assert_called_once_with(
            'c2', status='failed', result='执行失败'
        )

    def test_poll_noop_without_command(self):
        client = Mock()
        client.poll_commands.return_value = None
        bridge = make_bridge(client=client, handler=Mock())

        self.assertIsNone(bridge.poll_once())
        client.ack_command.assert_not_called()

    def test_send_heartbeat_posts_built_message(self):
        client = Mock()
        bridge = make_bridge(client=client)

        self.assertTrue(bridge.send_heartbeat_once())
        client.post_heartbeat.assert_called_once_with(
            'raspberrypi_5', {'v': 1, 'type': 'heartbeat'}
        )

    def test_heartbeat_failure_is_swallowed(self):
        client = Mock()
        client.post_heartbeat.side_effect = RuntimeError('backend down')
        bridge = make_bridge(client=client)

        self.assertFalse(bridge.send_heartbeat_once())

    def test_disabled_loops_start_no_threads(self):
        bridge = make_bridge(config=DisabledBridgeConfig())

        self.assertFalse(bridge.start())
        self.assertEqual(bridge._threads, [])


class HeartbeatPayloadTest(unittest.TestCase):
    def test_http_heartbeat_matches_mqtt_message_structure(self):
        """HTTP 心跳与 MQTT 心跳共用同一结构，后端可复用同一套解析。"""
        client = EdgeMqttClient(config=HeartbeatConfig())

        message = client.build_heartbeat_message()

        self.assertEqual(message['v'], 1)
        self.assertEqual(message['type'], 'heartbeat')
        self.assertIn('ts', message)
        self.assertEqual(message['device_id'], 'raspberry_pi_01')
        self.assertEqual(message['openid'], 'local_user')
        self.assertEqual(message['voice_mode'], 'local_asr')
        self.assertTrue(message['gesture_enabled'])
        self.assertEqual(message['current_etf_code'], '510300')
        self.assertGreaterEqual(message['uptime_s'], 0)


class HttpPollDeviceNameTest(unittest.TestCase):
    def test_mqtt_device_name_does_not_change_poll_key(self):
        """启用 OneNET 设备侧 MQTT 后，HTTP 指令队列键仍是逻辑设备号。"""

        class Config:
            DEVICE_ID = 'raspberry_pi_01'
            EDGE_MQTT_DEVICE_NAME = 'raspberrypi_5'

        self.assertEqual(http_poll_device_name(Config()), 'raspberry_pi_01')

    def test_falls_back_when_device_id_missing(self):
        class Config:
            DEVICE_ID = ''

        self.assertEqual(http_poll_device_name(Config()), 'raspberry_pi')


if __name__ == '__main__':
    unittest.main()
