import json
import os
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from agent_server import create_server


class AgentServerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tempdir.name)
        (self.workspace / 'sample.txt').write_text('hello\nworld', encoding='utf-8')
        self.server = create_server(port=0, workspace=self.workspace, token='test-token', commands_enabled=False)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tempdir.cleanup()

    def request(self, method, path, payload=None, token='test-token', host=None):
        connection = HTTPConnection('127.0.0.1', self.port, timeout=5)
        headers = {'Host': host or f'127.0.0.1:{self.port}'}
        if token is not None:
            headers['Authorization'] = f'Bearer {token}'
        body = None
        if payload is not None:
            body = json.dumps(payload)
            headers['Content-Type'] = 'application/json'
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, data

    def tool(self, name, args, token='test-token'):
        status, data = self.request('POST', '/api/tools', {'name': name, 'args': args}, token=token)
        return status, json.loads(data)

    def test_health_authentication_and_loopback(self):
        status, _ = self.request('GET', '/api/health', token=None)
        self.assertEqual(status, 401)
        status, data = self.request('GET', '/api/health')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)['status'], 'ok')
        self.assertEqual(self.server.server_address[0], '127.0.0.1')
        self.assertFalse(json.loads(data)['commands_enabled'])

    def test_file_tools(self):
        status, data = self.tool('write_file', {'path': 'nested/note.txt', 'content': 'hello\nworld'})
        self.assertEqual(status, 200)
        self.assertIn('Successfully wrote', data['result'])
        status, data = self.tool('read_file', {'path': 'nested/note.txt'})
        self.assertEqual(status, 200)
        self.assertEqual(data['result'], 'hello\nworld')
        status, data = self.tool('list_directory', {'path': 'nested'})
        self.assertEqual(status, 200)
        self.assertIn('[file] note.txt', data['result'])
        status, data = self.tool('search_files', {'pattern': 'world'})
        self.assertEqual(status, 200)
        self.assertIn('nested/note.txt:2:world', data['result'])

    def test_path_traversal_and_sensitive_files_are_blocked(self):
        (self.workspace / '.env').write_text('SECRET=value', encoding='utf-8')
        status, data = self.tool('read_file', {'path': '../outside.txt'})
        self.assertEqual(status, 403)
        self.assertIn('outside', data['error']['message'])
        status, data = self.tool('read_file', {'path': '.env'})
        self.assertEqual(status, 403)
        self.assertIn('Sensitive', data['error']['message'])
        status, data = self.tool('list_directory', {'path': '.'})
        self.assertEqual(status, 200)
        self.assertNotIn('.env', data['result'])

    def test_commands_are_disabled_by_default(self):
        status, data = self.tool('run_command', {'command': 'printf hello'})
        self.assertEqual(status, 403)
        self.assertIn('disabled', data['error']['message'])

    def test_commands_do_not_inherit_secret_environment(self):
        os.environ['BLAZE_TEST_SECRET'] = 'dummy-secret'
        self.server.commands_enabled = True
        try:
            status, data = self.tool('run_command', {
                'command': 'python3 -c "import os; print(os.getenv(\'BLAZE_TEST_SECRET\'))"',
                'timeout': 10,
            })
        finally:
            self.server.commands_enabled = False
            os.environ.pop('BLAZE_TEST_SECRET', None)
        self.assertEqual(status, 200)
        self.assertIn('None', data['result'])
        self.assertNotIn('dummy-secret', data['result'])

    def test_invalid_host_is_rejected(self):
        status, _ = self.request('GET', '/api/health', host='evil.example')
        self.assertEqual(status, 403)

    def test_security_headers(self):
        connection = HTTPConnection('127.0.0.1', self.port, timeout=5)
        connection.request('GET', '/api/health', headers={
            'Host': f'127.0.0.1:{self.port}',
            'Authorization': 'Bearer test-token',
        })
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader('Referrer-Policy'), 'no-referrer')
        self.assertEqual(response.getheader('X-Frame-Options'), 'DENY')
        self.assertEqual(response.getheader('X-Content-Type-Options'), 'nosniff')
        self.assertIn('camera=()', response.getheader('Permissions-Policy'))
        response.read()
        connection.close()

    def test_static_page_is_served(self):
        status, data = self.request('GET', '/', token=None)
        self.assertEqual(status, 200)
        self.assertIn(b'<!DOCTYPE html>', data)


if __name__ == '__main__':
    unittest.main()
