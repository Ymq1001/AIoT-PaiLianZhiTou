import base64
import hashlib
import hmac
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs

from edge_terminal.clients.mqtt_client import (
    EdgeMqttClient,
    build_property_post,
    connack_hint,
    generate_onenet_token,
    parse_property_set,
)


RAW_KEY = b'device-secret-key'
PRODUCT_ID = 'test_product_id'  # 已脱敏：真实产品 ID 不入包
DEVICE_NAME = 'raspberrypi_5'
ACCESS_KEY = base64.b64encode(RAW_KEY).decode()


def make_config(**overrides):
    config = SimpleNamespace(
        EDGE_MQTT_ENABLED=True,
        EDGE_MQTT_PRODUCT_ID=PRODUCT_ID,
        EDGE_MQTT_DEVICE_NAME=DEVICE_NAME,
        EDGE_MQTT_ACCESS_KEY=ACCESS_KEY,
        EDGE_MQTT_HOST='studio-mqtts.heclouds.com',
        EDGE_MQTT_PORT=8883,
        EDGE_MQTT_TLS=True,
        DEVICE_ID='raspberry_pi_01',
        EDGE_OPENID='local_user',
        VOICE_INPUT_MODE='local_asr',
        GESTURE_ENABLED=True,
        EDGE_CURRENT_ETF_CODE='510300',
    )
    for key, value in overrides.items():
        setattr(config, key, value)
    return config


class EdgeTokenTest(unittest.TestCase):
    def expected_sign(self, res, et, version='2018-10-31', key=RAW_KEY):
        source = f'{et}\nsha1\n{res}\n{version}'
        return base64.b64encode(hmac.new(key, source.encode('utf-8'), hashlib.sha1).digest()).decode()

    def test_device_token_follows_official_algorithm(self):
        res = f'products/{PRODUCT_ID}/devices/{DEVICE_NAME}'
        token = generate_onenet_token(ACCESS_KEY, res, expires_seconds=600)

        self.assertTrue(token.startswith('version=2018-10-31&res='), token)
        self.assertIn('res=products%2Ftest_product_id%2Fdevices%2Fraspberrypi_5', token)
        decoded = parse_qs(token)
        self.assertEqual(
            decoded['sign'][0],
            self.expected_sign(res, decoded['et'][0]),
        )


class ConnackHintTest(unittest.TestCase):
    def test_rc4_hint_points_at_key_and_device_name(self):
        hint = connack_hint(4)

        self.assertIn('EDGE_MQTT_ACCESS_KEY', hint)
        self.assertIn('EDGE_MQTT_DEVICE_NAME', hint)
        self.assertIn('设备密钥', hint)

    def test_rc0_has_no_hint(self):
        self.assertEqual(connack_hint(0), '')

    def test_unknown_rc_falls_back_to_generic_hint(self):
        self.assertIn('凭据', connack_hint(99))

    def test_on_connect_rejection_emits_hint(self):
        errors = []
        client = EdgeMqttClient(make_config(), on_error=errors.append)

        client._on_connect(Mock(), None, {}, 4)

        self.assertFalse(client._connected)
        self.assertIn('rc=4', errors[0])
        self.assertIn('EDGE_MQTT_ACCESS_KEY', errors[0])


class EdgeOneJsonTest(unittest.TestCase):
    def test_build_property_post_envelope(self):
        message = {'v': 1, 'type': 'heartbeat', 'device_id': 'raspberry_pi_01'}
        envelope = build_property_post(message, identifier='status')

        self.assertTrue(envelope['id'].isdigit())
        self.assertLessEqual(len(envelope['id']), 13)
        self.assertEqual(envelope['version'], '1.0')
        entry = envelope['params']['status']
        self.assertEqual(json.loads(entry['value']), message)
        self.assertIsInstance(entry['time'], int)

    def test_parse_property_set_extracts_cmd_dict(self):
        command = {'type': 'command', 'command': 'show_message', 'payload': {'text': 'hi'}}
        payload = {'id': '1700000000001', 'version': '1.0', 'params': {'cmd': json.dumps(command)}}

        msg_id, parsed = parse_property_set(payload)

        self.assertEqual(msg_id, '1700000000001')
        self.assertEqual(parsed, command)

    def test_parse_property_set_tolerates_wrapped_value(self):
        command = {'command': 'refresh_quote'}
        payload = {'id': '2', 'params': {'cmd': {'value': json.dumps(command), 'time': 1}}}

        _, parsed = parse_property_set(payload)

        self.assertEqual(parsed, command)

    def test_parse_property_set_returns_none_for_invalid_cmd(self):
        self.assertEqual(parse_property_set({'id': '3', 'params': {'cmd': 'not-json'}}), ('3', None))
        self.assertEqual(parse_property_set({'id': '4', 'params': {}}), ('4', None))


class EdgeMqttFlowTest(unittest.TestCase):
    def _connected_client(self, **kwargs):
        client = EdgeMqttClient(make_config(), **kwargs)
        paho = Mock()
        paho.publish.return_value = Mock(rc=0)
        client._client = paho
        client._connected = True
        return client, paho

    def test_publish_event_wraps_status_property(self):
        client, paho = self._connected_client()

        self.assertTrue(client.publish_event('heartbeat', {'uptime_s': 5}))

        topic, body = paho.publish.call_args[0][:2]
        self.assertEqual(topic, f'$sys/{PRODUCT_ID}/{DEVICE_NAME}/thing/property/post')
        envelope = json.loads(body)
        data = json.loads(envelope['params']['status']['value'])
        self.assertEqual(data['type'], 'heartbeat')
        self.assertEqual(data['device_id'], 'raspberry_pi_01')
        self.assertEqual(data['uptime_s'], 5)
        self.assertEqual(data['openid'], 'local_user')

    def test_downlink_command_executes_and_replies(self):
        executed = []
        client, paho = self._connected_client(on_command=lambda cmd: executed.append(cmd) or '已执行')
        command = {'type': 'command', 'command_id': 'c1', 'command': 'show_message', 'payload': {'text': 'hi'}}
        msg = SimpleNamespace(
            topic=client._topic_down,
            payload=json.dumps({
                'id': '1700000000001',
                'version': '1.0',
                'params': {'cmd': json.dumps(command, ensure_ascii=False)},
            }).encode('utf-8'),
        )

        client._on_message(paho, None, msg)

        self.assertEqual(executed, [command])
        reply_topic, reply_body = paho.publish.call_args_list[0][0][:2]
        self.assertEqual(reply_topic, f'$sys/{PRODUCT_ID}/{DEVICE_NAME}/thing/property/set_reply')
        reply = json.loads(reply_body)
        self.assertEqual(reply['id'], '1700000000001')
        self.assertEqual(reply['code'], 200)
        # 第二条发布是上行 command_ack 事件
        ack_topic, ack_body = paho.publish.call_args_list[1][0][:2]
        self.assertEqual(ack_topic, f'$sys/{PRODUCT_ID}/{DEVICE_NAME}/thing/property/post')
        ack = json.loads(json.loads(ack_body)['params']['status']['value'])
        self.assertEqual(ack['type'], 'command_ack')
        self.assertEqual(ack['command_id'], 'c1')

    def test_downlink_execution_error_replies_500(self):
        def boom(_cmd):
            raise RuntimeError('handler exploded')

        client, paho = self._connected_client(on_command=boom)
        msg = SimpleNamespace(
            topic=client._topic_down,
            payload=json.dumps({
                'id': '9',
                'params': {'cmd': json.dumps({'command': 'show_message'})},
            }).encode('utf-8'),
        )

        client._on_message(paho, None, msg)

        reply = json.loads(paho.publish.call_args_list[0][0][1])
        self.assertEqual(reply['code'], 500)
        self.assertEqual(reply['id'], '9')

    def test_ignores_unrelated_topic(self):
        client, paho = self._connected_client(on_command=Mock())

        client._on_message(paho, None, SimpleNamespace(topic='other/topic', payload=b'{}'))

        paho.publish.assert_not_called()
        client.on_command.assert_not_called()

    def _post_reply_msg(self, code, msg):
        return SimpleNamespace(
            topic=f'$sys/{PRODUCT_ID}/{DEVICE_NAME}/thing/property/post/reply',
            payload=json.dumps({'id': '1794306034001', 'code': code, 'msg': msg}).encode('utf-8'),
        )

    def test_post_reply_error_surfaces_to_error_callback(self):
        errors = []
        client, paho = self._connected_client(on_error=errors.append)

        client._on_message(paho, None, self._post_reply_msg(
            2306, 'identifier not exist:identifier:status'))

        self.assertEqual(len(errors), 1)
        self.assertIn('2306', errors[0])
        paho.publish.assert_not_called()

    def test_post_reply_success_stays_silent(self):
        errors = []
        client, paho = self._connected_client(on_error=errors.append)

        client._on_message(paho, None, self._post_reply_msg(200, 'success'))

        self.assertEqual(errors, [])
        paho.publish.assert_not_called()


if __name__ == '__main__':
    unittest.main()
