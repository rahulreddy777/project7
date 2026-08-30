"""
tests/test_protocol.py
=========================
Tests for mobile/protocol.py — message building, encoding/decoding,
and rejection of unsupported/malformed messages.
"""

import unittest

from mobile import protocol


class TestCommandBuilding(unittest.TestCase):
    def test_build_command_valid_action(self):
        msg = protocol.build_command("SCROLL_UP", confidence=0.92)
        self.assertEqual(msg["type"], "command")
        self.assertEqual(msg["action"], "SCROLL_UP")
        self.assertAlmostEqual(msg["confidence"], 0.92)
        self.assertIn("id", msg)
        self.assertTrue(msg["id"].startswith("cmd_"))

    def test_build_command_rejects_unsupported_action(self):
        with self.assertRaises(protocol.ProtocolError):
            protocol.build_command("SHUTDOWN_PHONE")

    def test_every_supported_action_is_buildable(self):
        for action in protocol.SUPPORTED_ACTIONS:
            msg = protocol.build_command(action)
            self.assertEqual(msg["action"], action)


class TestEncodeDecode(unittest.TestCase):
    def test_roundtrip(self):
        original = protocol.build_command("CLICK", confidence=1.0)
        encoded = protocol.encode(original)
        decoded = protocol.decode(encoded)
        self.assertEqual(original["action"], decoded["action"])
        self.assertEqual(original["id"], decoded["id"])

    def test_decode_rejects_invalid_json(self):
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode("{not valid json")

    def test_decode_rejects_missing_type(self):
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode('{"action": "CLICK"}')


class TestAuxMessages(unittest.TestCase):
    def test_ack_message_shape(self):
        ack = protocol.build_ack("cmd_abc123", status="success")
        self.assertEqual(ack["type"], "ack")
        self.assertEqual(ack["id"], "cmd_abc123")
        self.assertEqual(ack["status"], "success")

    def test_auth_result_success_includes_token(self):
        result = protocol.build_auth_result(True, session_token="tok_xyz")
        self.assertTrue(result["success"])
        self.assertEqual(result["session_token"], "tok_xyz")
        self.assertNotIn("reason", result)

    def test_auth_result_failure_includes_reason(self):
        result = protocol.build_auth_result(False, reason="invalid_code")
        self.assertFalse(result["success"])
        self.assertEqual(result["reason"], "invalid_code")
        self.assertNotIn("session_token", result)


if __name__ == "__main__":
    unittest.main()
