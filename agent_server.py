#!/usr/bin/env python3
import hmac
import json
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

MAX_BODY_BYTES = 1_000_000
MAX_FILE_BYTES = 1_000_000
MAX_OUTPUT_CHARS = 50_000
TEXT_EXTENSIONS = {
    '.py', '.txt', '.md', '.json', '.yaml', '.yml', '.toml', '.cfg', '.ini',
    '.js', '.ts', '.html', '.css',
}
SKIP_DIRS = {'.git', '__pycache__', 'node_modules', '.venv', 'venv', 'dist', 'build'}
SENSITIVE_NAMES = {'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519'}
SENSITIVE_EXTENSIONS = {'.pem', '.key', '.p12', '.pfx'}


class ToolError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def is_sensitive(path, workspace):
    try:
        relative = path.relative_to(workspace)
    except ValueError:
        return True
    if any(part == '.git' or part.startswith('.env') for part in relative.parts):
        return True
    return path.name in SENSITIVE_NAMES or path.name.startswith('.env') or path.suffix.lower() in SENSITIVE_EXTENSIONS


def resolve_path(workspace, raw_path):
    if not isinstance(raw_path, str):
        raise ToolError('Path must be a string')
    candidate = Path(raw_path or '.').expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (workspace / candidate).resolve()
    try:
        resolved.relative_to(workspace)
    except ValueError:
        raise ToolError('Path is outside the workspace', 403)
    if is_sensitive(resolved, workspace):
        raise ToolError('Sensitive paths are blocked', 403)
    return resolved


def required_string(args, key, allow_empty=False):
    value = args.get(key)
    if not isinstance(value, str) or (not allow_empty and not value):
        raise ToolError(f'{key} must be a non-empty string')
    return value


def read_file(workspace, args):
    path = resolve_path(workspace, args.get('path', '.'))
    if not path.is_file():
        raise ToolError('File not found', 404)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ToolError('File is too large', 413)
    return path.read_text(encoding='utf-8', errors='replace')


def write_file(workspace, args):
    path = resolve_path(workspace, required_string(args, 'path'))
    content = args.get('content')
    if not isinstance(content, str):
        raise ToolError('content must be a string')
    if len(content.encode('utf-8')) > MAX_FILE_BYTES:
        raise ToolError('Content is too large', 413)
    path.parent.mkdir(parents=True, exist_ok=True)
    path = resolve_path(workspace, str(path))
    path.write_text(content, encoding='utf-8')
    return f'Successfully wrote {len(content.encode("utf-8"))} bytes'


def list_directory(workspace, args):
    path = resolve_path(workspace, args.get('path', '.'))
    if not path.is_dir():
        raise ToolError('Directory not found', 404)
    entries = []
    for entry in sorted(path.iterdir(), key=lambda item: item.name):
        if entry.name in SKIP_DIRS or is_sensitive(entry.resolve(), workspace):
            continue
        kind = 'dir' if entry.is_dir() else 'file'
        entries.append(f'[{kind}] {entry.name}')
    return '\n'.join(entries) if entries else 'Directory is empty.'


def search_files(workspace, args):
    pattern = required_string(args, 'pattern')
    root = resolve_path(workspace, args.get('path', '.'))
    candidates = []
    if root.is_file():
        candidates.append(root)
    elif root.is_dir():
        for current, dirs, files in os.walk(root, followlinks=False):
            current_path = Path(current)
            dirs[:] = [name for name in dirs if name not in SKIP_DIRS and not is_sensitive((current_path / name).resolve(), workspace)]
            for name in files:
                path = current_path / name
                if path.is_symlink() or is_sensitive(path.resolve(), workspace):
                    continue
                if path.suffix.lower() in TEXT_EXTENSIONS:
                    candidates.append(path)
    else:
        raise ToolError('Path not found', 404)
    matches = []
    for path in candidates:
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
            for line_number, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                if pattern in line:
                    matches.append(f'{path.relative_to(workspace).as_posix()}:{line_number}:{line}')
                    if len(matches) >= 50:
                        return '\n'.join(matches) + '\n... (more matches)'
        except OSError:
            continue
    return '\n'.join(matches) if matches else f'No matches found for {pattern!r}.'


def command_environment(workspace):
    return {
        'PATH': os.environ.get('PATH', '/usr/local/bin:/usr/bin:/bin'),
        'HOME': str(workspace),
        'LANG': 'C.UTF-8',
    }


def run_command(workspace, args, commands_enabled):
    if not commands_enabled:
        raise ToolError('Command execution is disabled. Set BLAZE_ALLOW_COMMANDS=1 to enable it.', 403)
    command = required_string(args, 'command')
    timeout = args.get('timeout', 30)
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool):
        raise ToolError('timeout must be a number')
    timeout = max(1, min(int(timeout), 120))
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=workspace,
            env=command_environment(workspace),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise ToolError('Command timed out', 408)
    stdout = result.stdout[-MAX_OUTPUT_CHARS:]
    stderr = result.stderr[-MAX_OUTPUT_CHARS:]
    parts = []
    if stdout:
        parts.append(f'STDOUT:\n{stdout}')
    if stderr:
        parts.append(f'STDERR:\n{stderr}')
    parts.append(f'Return code: {result.returncode}')
    return '\n'.join(parts)


def dispatch_tool(name, args, workspace, commands_enabled):
    if not isinstance(args, dict):
        raise ToolError('args must be an object')
    if name == 'read_file':
        return read_file(workspace, args)
    if name == 'write_file':
        return write_file(workspace, args)
    if name == 'list_directory':
        return list_directory(workspace, args)
    if name == 'search_files':
        return search_files(workspace, args)
    if name == 'run_command':
        return run_command(workspace, args, commands_enabled)
    raise ToolError(f'Unknown tool {name!r}')


class AgentHTTPServer(ThreadingHTTPServer):
    def __init__(self, address, workspace, token, commands_enabled):
        self.workspace = workspace
        self.token = token
        self.commands_enabled = commands_enabled
        super().__init__(address, AgentHandler)


class AgentHandler(BaseHTTPRequestHandler):
    server_version = 'BlazeAgent/1.0'

    def log_message(self, format, *args):
        return

    def valid_host(self):
        host = self.headers.get('Host', '')
        try:
            hostname = urlsplit('//' + host).hostname
        except ValueError:
            return False
        return hostname in {'127.0.0.1', 'localhost'}

    def authorized(self):
        if not self.valid_host():
            return False
        authorization = self.headers.get('Authorization', '')
        if not authorization.startswith('Bearer '):
            return False
        provided = authorization[7:]
        return hmac.compare_digest(provided.encode('utf-8'), self.server.token.encode('utf-8'))

    def send_security_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status, message):
        self.send_json(status, {'error': {'message': message}})

    def do_GET(self):
        if not self.valid_host():
            self.send_error_json(403, 'Invalid host')
            return
        if self.path in {'/', '/Blaze.html'}:
            page = Path(__file__).with_name('Blaze.html')
            if not page.is_file():
                self.send_error_json(404, 'Blaze.html not found')
                return
            body = page.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_security_headers()
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == '/api/health':
            if not self.authorized():
                self.send_error_json(401, 'Authentication required')
                return
            self.send_json(200, {'status': 'ok', 'commands_enabled': self.server.commands_enabled})
            return
        self.send_error_json(404, 'Not found')

    def do_POST(self):
        if self.path != '/api/tools':
            self.send_error_json(404, 'Not found')
            return
        if not self.authorized():
            self.send_error_json(401, 'Authentication required')
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            self.send_error_json(400, 'Invalid Content-Length')
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            self.send_error_json(413, 'Invalid request size')
            return
        try:
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ToolError('Request body must be an object')
            name = payload.get('name')
            if not isinstance(name, str) or not name:
                raise ToolError('name is required')
            result = dispatch_tool(name, payload.get('args', {}), self.server.workspace, self.server.commands_enabled)
            self.send_json(200, {'result': result})
        except ToolError as error:
            self.send_error_json(error.status, str(error))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_error_json(400, 'Invalid JSON')
        except Exception:
            self.send_error_json(500, 'Internal server error')


def create_server(port=8765, workspace=None, token=None, commands_enabled=False):
    token = token or os.environ.get('BLAZE_AGENT_TOKEN')
    if not token:
        raise ValueError('BLAZE_AGENT_TOKEN is required')
    workspace = Path(workspace or os.environ.get('BLAZE_WORKSPACE', Path(__file__).parent)).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    return AgentHTTPServer(('127.0.0.1', port), workspace, token, commands_enabled)


def main():
    if not os.environ.get('BLAZE_AGENT_TOKEN'):
        print('BLAZE_AGENT_TOKEN is required', file=sys.stderr)
        return 2
    try:
        port = int(os.environ.get('BLAZE_AGENT_PORT', '8765'))
        if not 0 <= port <= 65535:
            raise ValueError
    except ValueError:
        print('BLAZE_AGENT_PORT must be between 0 and 65535', file=sys.stderr)
        return 2
    commands_enabled = os.environ.get('BLAZE_ALLOW_COMMANDS', '').lower() in {'1', 'true', 'yes', 'on'}
    try:
        server = create_server(port=port, commands_enabled=commands_enabled)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(f'Blaze agent listening on http://127.0.0.1:{server.server_port}; commands={commands_enabled}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
