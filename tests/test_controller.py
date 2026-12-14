import contextlib
import http.server
import io
import json
from pathlib import Path
import socket
import struct
import tempfile
import threading
import os
import stat
import subprocess
import sys
import time
import unittest
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import controller as c

QUERY = b'\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07example\x03com\x00\x00\x01\x00\x01'
ANSWER = QUERY[:2] + b'\x81\x80' + QUERY[4:]

class DoH(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        data = self.rfile.read(int(self.headers['Content-Length']))
        self.send_response(200)
        self.send_header('Content-Type', 'application/dns-message')
        self.end_headers()
        self.wfile.write(data[:2] + b'\x81\x80' + data[4:])
    def log_message(self, *args):
        pass

class Tests(unittest.TestCase):
    def setUp(self):
        c.stopping.clear()
        c.auto_reconnect.clear()
        c.reconnect_settings_changed.clear()
        c.runtime_status.clear()
    def tearDown(self):
        c.stopping.clear()
        c.auto_reconnect.clear()
        c.reconnect_settings_changed.clear()
        c.runtime_status.clear()
    def test_dns_udp_tcp_and_fallback(self):
        upstream = http.server.ThreadingHTTPServer(('127.0.0.1', 0), DoH)
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        port = c.free_port()
        # HTTP is used only in this isolated fake endpoint. Production uses HTTPS.
        bridge = c.DNSBridge(['http://127.0.0.1:1/', 'http://127.0.0.1:%d/' % upstream.server_port], port)
        bridge.start()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(4)
                s.sendto(QUERY, ('127.0.0.1', port))
                self.assertEqual(s.recv(4096), ANSWER)
            with socket.create_connection(('127.0.0.1', port), timeout=4) as s:
                s.sendall(struct.pack('!H', len(QUERY)) + QUERY)
                size = struct.unpack('!H', c.recv_exact(s, 2))[0]
                self.assertEqual(c.recv_exact(s, size), ANSWER)
            self.assertIsNone(bridge.answer(b'x'))
        finally:
            bridge.close()
            upstream.shutdown()
            upstream.server_close()

    def test_dns_failure_returns_servfail(self):
        bridge = c.DNSBridge(['http://127.0.0.1:1/'], c.free_port())
        try:
            result = bridge.answer(QUERY)
            self.assertEqual(result[:2], QUERY[:2])
            self.assertEqual(result[3] & 15, 2)
            self.assertEqual(result[6:12], bytes(6))
        finally:
            bridge.udp.server_close()
            bridge.tcp.server_close()

    def test_preserves_static_dns_and_automatic_dns(self):
        for original in ([], ['9.9.9.9', '149.112.112.112']):
            state = {'dns_changed': True, 'service': 'Wi-Fi', 'dns': original}
            with mock.patch.object(c, 'dns_servers', return_value=['127.0.0.1']), mock.patch.object(c, 'set_dns') as setter:
                c.restore_dns(state)
                setter.assert_called_once_with('Wi-Fi', original)

    def test_external_dns_changes_are_preserved(self):
        state = {'dns_changed': True, 'service': 'Wi-Fi', 'dns': []}
        with mock.patch.object(c, 'dns_servers', return_value=['9.9.9.9']), mock.patch.object(c, 'set_dns') as setter:
            with contextlib.redirect_stdout(io.StringIO()):
                c.restore_dns(state)
            setter.assert_not_called()

    def test_no_dns_mutation_when_start_fails_before_dns(self):
        with mock.patch.object(c, 'dns_servers') as getter, mock.patch.object(c, 'set_dns') as setter:
            c.restore_dns({'dns_changed': False})
            getter.assert_not_called()
            setter.assert_not_called()

    def test_pid_reuse_does_not_kill_unrelated_process(self):
        with mock.patch.object(c, 'fingerprint', return_value='different process'), mock.patch.object(c.os, 'kill') as kill:
            c.stop_owned_engine({'engine_pid': 1234, 'engine_fp': 'original process'})
            kill.assert_not_called()

    def test_durable_backup_is_private(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'backup.json'
            data = {'dns': [], 'service': 'Wi-Fi'}
            c.atomic_json(path, data)
            self.assertEqual(json.loads(path.read_text()), data)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_engine_integrity(self):
        path = Path(__file__).resolve().parents[1] / 'vendor' / 'spoofdpi'
        if not path.exists():
            self.skipTest('Pinned engine has not been fetched yet')
        with mock.patch.object(c, 'ENGINE', path):
            c.verify_engine()

    def test_restrictive_umask_does_not_hide_public_status(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(c, 'STATE', Path(d) / 'state'), mock.patch.object(c, 'STATE_OWNER_UID', os.getuid()):
            old = os.umask(0o077)
            try:
                c.ensure_state_directory()
                self.assertEqual(c.STATE.stat().st_mode & 0o777, 0o755)
                c.atomic_json(c.STATE / 'status.json', {'state': 'connected'}, 0o644)
                c.atomic_json(c.STATE / 'backup.json', {'dns': ['1.2.3.4']})
                self.assertEqual((c.STATE / 'status.json').stat().st_mode & 0o777, 0o644)
                self.assertEqual((c.STATE / 'backup.json').stat().st_mode & 0o777, 0o600)
                os.chmod(c.STATE, 0o700)
                c.ensure_state_directory()
                self.assertEqual(c.STATE.stat().st_mode & 0o777, 0o755)
            finally:
                os.umask(old)

    def test_stale_heartbeat_is_not_connected(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(c, 'STATE', Path(d)):
            c.atomic_json(Path(d) / 'status.json', {'schema': 2, 'state': 'connected', 'pid': os.getpid(), 'updated_at': time.time() - 20}, 0o644)
            self.assertEqual(c.status()['state'], 'recoveryRequired')

    def test_permission_error_is_not_disconnected(self):
        with mock.patch.object(Path, 'read_text', side_effect=PermissionError()):
            value = c.status()
            self.assertEqual(value['state'], 'unknown')
            self.assertTrue(value['requires_sync'])

    def test_control_rejects_another_user_and_unknown_actions(self):
        class Client:
            def settimeout(self, _): pass
            def recv(self, _): return b'{"action":"stop"}\n'
        server = object.__new__(c.ControlServer)
        server.owner_uid = 123
        with mock.patch.object(c, 'peer_uid', return_value=456):
            self.assertFalse(server.handle(Client())['ok'])
        class Unknown(Client):
            def recv(self, _): return b'{"action":"shell"}\n'
        with mock.patch.object(c, 'peer_uid', return_value=123):
            self.assertFalse(server.handle(Unknown())['ok'])

    def test_background_session_survives_launcher_and_stops_over_ipc(self):
        # Isolated fake network backend. The real supervisor, inherited lock,
        # detach, public status, heartbeat, peer-UID socket and stop path run.
        # No DNS, routes, credentials or root privileges are touched.
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            state = temp / 'state'
            wrapper = temp / 'controller.py'
            src = Path(c.__file__).resolve().parent
            wrapper.write_text('''import sys,os,time
from pathlib import Path
sys.path.insert(0, %r)
import controller as c
c.STATE=Path(%r)
c.STATE_OWNER_UID=os.getuid()
c.HERE=Path(__file__).parent
c.verify_engine=lambda:None
c.os.geteuid=lambda:0
def fake_serve(profile):
    c.atomic_json(c.STATE/'backup.json', {'dns_changed':False})
    c.publish_status('connected', service='Test Wi-Fi', profile='Test profile')
    while not c.stopping.wait(.1): c.heartbeat()
    c.publish_status('stopping')
    c.clear_state()
c.serve=fake_serve
c.main()
''' % (str(src), str(state)))
            try:
                launched = subprocess.run([sys.executable, str(wrapper), 'start', '--owner-uid', str(os.getuid()), '--auto-reconnect', 'on'], capture_output=True, text=True, timeout=10)
                self.assertEqual(launched.returncode, 0, launched.stderr)
                pid = json.loads(launched.stdout)['pid']
                self.assertTrue(c.process_alive(pid))
                value = json.loads((state / 'status.json').read_text())
                self.assertEqual(value['state'], 'connected')
                self.assertTrue(value['auto_reconnect'])
                self.assertEqual(state.stat().st_mode & 0o777, 0o755)
                self.assertEqual((state / 'backup.json').stat().st_mode & 0o777, 0o600)
                configured = subprocess.run([sys.executable, str(wrapper), 'configure', '--auto-reconnect', 'off'], capture_output=True, text=True, timeout=5)
                self.assertEqual(configured.returncode, 0, configured.stderr)
                self.assertFalse(json.loads(configured.stdout)['auto_reconnect'])
                stopped = subprocess.run([sys.executable, str(wrapper), 'stop'], capture_output=True, text=True, timeout=10)
                self.assertEqual(stopped.returncode, 0, stopped.stderr)
                self.assertEqual(json.loads(stopped.stdout)['state'], 'stopped')
                self.assertFalse((state / 'backup.json').exists())
            finally:
                # Graceful cleanup even if an assertion failed.
                with mock.patch.object(c, 'STATE', state):
                    with contextlib.suppress(OSError, ValueError, RuntimeError):
                        c.control_request('stop')
                time.sleep(.3)

    def test_network_signature_handles_ipv4_ipv6_and_no_link(self):
        text = '<dictionary> {\n PrimaryInterface : en0\n PrimaryService : wifi-id\n Router : 192.0.2.1\n}\n<dictionary> {\nPrimaryInterface : en0\nPrimaryService : wifi-id\nRouter : fe80::1\n}'
        self.assertEqual(len(c.parse_network_signature(text)), 2)
        self.assertEqual(c.parse_network_signature('No such key'), ())

    def test_health_checks_tolerate_transient_failures(self):
        h = c.HealthState(('wifi',))
        self.assertIsNone(h.observe(('wifi',), False))
        self.assertIsNone(h.observe(('wifi',), True))
        self.assertIsNone(h.observe(('wifi',), False))
        self.assertIsNone(h.observe(('wifi',), False))
        self.assertIn('kontrolleri', h.observe(('wifi',), False))
        h.reset()
        self.assertIsNone(h.observe(None, False))
        self.assertIn('Ağ bağlantısı', h.observe(None, False))
        h.reset()
        self.assertIsNone(h.observe(('ethernet',), True))
        self.assertIsNotNone(h.observe(('ethernet',), True))

    def test_retry_backoff_is_bounded(self):
        self.assertEqual([c.retry_delay(i) for i in range(1, 9)], [2, 4, 8, 16, 30, 30, 30, 30])

    def test_health_probe_validates_dns_reply_and_transaction(self):
        for result in ('healthy', 'wrong_id', 'servfail'):
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
                server.bind(('127.0.0.1', 0))
                server.settimeout(2)
                port = server.getsockname()[1]
                def respond():
                    query, peer = server.recvfrom(4096)
                    reply = query[:2] + b'\x81\x80' + query[4:6] + b'\x00\x01\x00\x00\x00\x00' + query[12:] + b'\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04\xc0\x00\x02\x01'
                    if result == 'wrong_id': reply = bytes([reply[0] ^ 1]) + reply[1:]
                    if result == 'servfail': reply = reply[:3] + b'\x82' + reply[4:]
                    server.sendto(reply, peer)
                thread = threading.Thread(target=respond)
                thread.start()
                self.assertEqual(c.dns_reachable(port), result == 'healthy')
                thread.join(timeout=2)

    def test_supervisor_reconnects_only_when_enabled(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(c, 'STATE', Path(d)):
            calls = []
            def interrupted(profile):
                calls.append(profile)
                if len(calls) == 1:
                    c.runtime_status['connected_at'] = time.monotonic()
                    raise c.ConnectionInterrupted('engine stopped')
            c.auto_reconnect.set()
            with mock.patch.object(c, 'serve', side_effect=interrupted), mock.patch.object(c, 'publish_status'), mock.patch.object(c, 'wait_for_retry', return_value=True) as waiting:
                c.supervise('strong')
                self.assertEqual(calls, ['strong', 'strong'])
                waiting.assert_called_once_with(1)
            c.auto_reconnect.clear()
            with mock.patch.object(c, 'serve', side_effect=c.ConnectionInterrupted('engine stopped')) as serve, mock.patch.object(c, 'wait_for_retry') as waiting:
                with self.assertRaises(c.ConnectionInterrupted): c.supervise('strong')
                self.assertEqual(serve.call_count, 1)
                waiting.assert_not_called()

    def test_initial_setup_or_unsafe_cleanup_never_retries(self):
        c.auto_reconnect.set()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(c, 'STATE', Path(d)), mock.patch.object(c, 'wait_for_retry') as waiting:
            with mock.patch.object(c, 'serve', side_effect=c.ConnectionInterrupted('initial setup failed')):
                with self.assertRaises(c.ConnectionInterrupted): c.supervise('strong')
            c.runtime_status['connected_at'] = time.monotonic()
            (Path(d) / 'backup.json').write_text('{}')
            with mock.patch.object(c, 'serve', side_effect=c.ConnectionInterrupted('cleanup incomplete')):
                with self.assertRaises(c.ConnectionInterrupted): c.supervise('strong')
            with mock.patch.object(c, 'serve', side_effect=RuntimeError('invalid configuration')):
                with self.assertRaises(RuntimeError): c.supervise('strong')
            waiting.assert_not_called()

    def test_manual_stop_wins_over_a_simultaneous_disconnect(self):
        c.auto_reconnect.set()
        def interrupted(_):
            c.stopping.set()
            raise c.ConnectionInterrupted('engine stopped')
        with mock.patch.object(c, 'serve', side_effect=interrupted), mock.patch.object(c, 'wait_for_retry') as waiting:
            c.supervise('strong')
            waiting.assert_not_called()

    def test_stop_and_disabling_cancel_the_retry_wait(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(c, 'STATE', Path(d)):
            for cancel in (c.stopping.set, c.auto_reconnect.clear):
                c.stopping.clear()
                c.auto_reconnect.set()
                timer = threading.Timer(.05, cancel)
                timer.start()
                before = time.monotonic()
                self.assertFalse(c.wait_for_retry(8))
                self.assertLess(time.monotonic() - before, .8)
                timer.join()

    def test_live_setting_requires_the_owner_and_a_boolean(self):
        class Client:
            def __init__(self, value): self.value = value
            def settimeout(self, _): pass
            def recv(self, _): return json.dumps({'action': 'configure', 'auto_reconnect': self.value}).encode() + b'\n'
        server = object.__new__(c.ControlServer)
        server.owner_uid = os.getuid()
        with mock.patch.object(c, 'peer_uid', return_value=os.getuid()):
            self.assertTrue(server.handle(Client(True))['auto_reconnect'])
            self.assertTrue(c.auto_reconnect.is_set())
            self.assertFalse(server.handle(Client('false'))['ok'])
            self.assertTrue(c.auto_reconnect.is_set())
            self.assertFalse(server.handle(Client(False))['auto_reconnect'])
        with mock.patch.object(c, 'peer_uid', return_value=os.getuid() + 1):
            self.assertFalse(server.handle(Client(True))['ok'])
            self.assertFalse(c.auto_reconnect.is_set())

    def test_background_supervisor_recovers_without_reauthorization(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            state = temp / 'state'
            wrapper = temp / 'controller.py'
            src = Path(c.__file__).resolve().parent
            wrapper.write_text('''import sys,os,time
from pathlib import Path
sys.path.insert(0, %r)
import controller as c
c.STATE=Path(%r)
c.STATE_OWNER_UID=os.getuid()
c.HERE=Path(__file__).parent
c.verify_engine=lambda:None
c.os.geteuid=lambda:0
attempts=0
def fake_serve(profile):
    global attempts
    attempts+=1
    (c.STATE/'attempts').write_text(str(attempts))
    c.atomic_json(c.STATE/'backup.json', {'dns_changed':False})
    c.publish_status('connected', connected_at=time.monotonic(), service='Test network')
    try:
        while not c.stopping.wait(.05):
            c.heartbeat()
            if attempts==1 and (c.STATE/'interrupt').exists():
                raise c.ConnectionInterrupted('simulated dropped connection')
    finally: c.clear_state()
c.serve=fake_serve
c.main()
''' % (str(src), str(state)))
            try:
                launched = subprocess.run([sys.executable, str(wrapper), 'start', '--owner-uid', str(os.getuid()), '--auto-reconnect', 'on'], capture_output=True, text=True, timeout=10)
                self.assertEqual(launched.returncode, 0, launched.stderr)
                pid = json.loads(launched.stdout)['pid']
                (state / 'interrupt').touch()
                deadline = time.monotonic() + 8
                saw_retry = False
                while time.monotonic() < deadline:
                    value = json.loads((state / 'status.json').read_text())
                    saw_retry |= value['state'] == 'reconnecting'
                    if (state / 'attempts').read_text() == '2' and value['state'] == 'connected': break
                    time.sleep(.05)
                else: self.fail('Background session did not reconnect')
                self.assertTrue(saw_retry)
                self.assertEqual(value['pid'], pid)
                with mock.patch.object(c, 'STATE', state): c.control_request('stop')
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if json.loads((state / 'status.json').read_text())['state'] == 'stopped': break
                    time.sleep(.05)
                self.assertEqual((state / 'attempts').read_text(), '2')
                self.assertFalse((state / 'backup.json').exists())
            finally:
                with mock.patch.object(c, 'STATE', state):
                    with contextlib.suppress(OSError, ValueError, RuntimeError): c.control_request('stop')
                time.sleep(.3)

if __name__ == '__main__':
    unittest.main(verbosity=2)
