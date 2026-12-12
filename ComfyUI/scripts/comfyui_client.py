"""Portable ComfyUI HTTP client. No runtime, model API, queue mutation or retries."""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
from http.client import HTTPException
import io
import json
import math
from pathlib import Path
import struct
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen
import uuid
import zlib

ROOT = Path(__file__).resolve().parents[2]


class ComfyError(RuntimeError):
    def __init__(self, message, detail=None):
        super().__init__(message)
        self.detail = detail


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path, data):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def validate_graph(graph):
    if not isinstance(graph, dict) or not graph or 'nodes' in graph or 'links' in graph:
        raise ValueError('Expected API node-id graph; UI workflow JSON is not executable. Export API format.')
    for node_id, node in graph.items():
        if not isinstance(node_id, str) or not isinstance(node, dict) or not isinstance(node.get('class_type'), str) or not isinstance(node.get('inputs'), dict):
            raise ValueError(f'Invalid API node {node_id!r}: class_type/inputs required')
    return graph


def bind_parameters(graph, bindings=None, parameters=None):
    """bindings: {parameter: {node_id: '6', input: 'text'}} (or list of targets)."""
    result = copy.deepcopy(validate_graph(graph))
    bindings, parameters = bindings or {}, parameters or {}
    if not isinstance(bindings, dict) or not isinstance(parameters, dict):
        raise ValueError('Bindings and parameters must be JSON objects')
    for name, value in parameters.items():
        if name not in bindings:
            raise ValueError(f'Unbound parameter: {name}')
        targets = bindings[name] if isinstance(bindings[name], list) else [bindings[name]]
        if not targets:
            raise ValueError(f'No targets for parameter: {name}')
        for target in targets:
            if not isinstance(target, dict) or set(target) != {'node_id', 'input'}:
                raise ValueError(f'Binding {name} requires node_id/input')
            node_id, field = str(target['node_id']), target['input']
            if node_id not in result or field not in result[node_id]['inputs']:
                raise ValueError(f'Binding target absent: {node_id}.{field}')
            result[node_id]['inputs'][field] = copy.deepcopy(value)
    return result


def image_extension(data):
    """Verify image bytes, preserving the original payload. Pillow is optional."""
    try:
        from PIL import Image
    except ImportError:
        Image = None
    if Image:
        try:
            with Image.open(io.BytesIO(data)) as image:
                fmt = image.format
                image.verify()
            with Image.open(io.BytesIO(data)) as image:
                image.load()
            extensions = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp', 'GIF': '.gif'}
            if fmt in extensions:
                return extensions[fmt]
        except (OSError, ValueError, SyntaxError) as exc:
            raise ComfyError('Invalid image payload', str(exc)) from exc
        raise ComfyError('Unsupported image format')
    # Dependency-free fallback for ComfyUI's default PNG outputs.
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ComfyError('Without Pillow only PNG is supported')
    offset, chunks, compressed = 8, [], bytearray()
    while offset + 12 <= len(data):
        length = struct.unpack('>I', data[offset:offset + 4])[0]
        kind = data[offset + 4:offset + 8]
        end = offset + 12 + length
        if end > len(data):
            raise ComfyError('Truncated PNG')
        payload = data[offset + 8:offset + 8 + length]
        crc = struct.unpack('>I', data[end - 4:end])[0]
        if zlib.crc32(kind + payload) & 0xffffffff != crc:
            raise ComfyError('PNG checksum mismatch')
        chunks.append(kind)
        if kind == b'IHDR':
            if length != 13 or not all(struct.unpack('>II', payload[:8])):
                raise ComfyError('Invalid PNG dimensions')
        if kind == b'IDAT':
            compressed.extend(payload)
        offset = end
        if kind == b'IEND':
            break
    if not chunks or chunks[0] != b'IHDR' or chunks[-1] != b'IEND' or not compressed:
        raise ComfyError('Incomplete PNG')
    try:
        decoder = zlib.decompressobj()
        pixels = decoder.decompress(compressed)
        if not decoder.eof or not pixels:
            raise ValueError('Incomplete pixel stream')
    except (zlib.error, ValueError) as exc:
        raise ComfyError('Invalid PNG pixel stream', str(exc)) from exc
    return '.png'


class ComfyClient:
    def __init__(self, base_url='http://127.0.0.1:8188', timeout=30):
        parsed = urlsplit(base_url)
        if parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.query or parsed.fragment or parsed.username or parsed.password:
            raise ValueError('Expected HTTP(S) base URL without credentials/query/fragment')
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('HTTP timeout must be positive and finite')
        self.base_url, self.timeout = base_url.rstrip('/'), timeout

    def request(self, path, payload=None, content_type='application/json', raw=False):
        body = payload if isinstance(payload, bytes) else (json.dumps(payload).encode() if payload is not None else None)
        request = Request(self.base_url + path, data=body,
                          headers={'Content-Type': content_type} if body is not None else {})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                data = response.read()
            return data if raw else json.loads(data)
        except HTTPError as exc:
            with exc:
                detail = exc.read().decode('utf-8', errors='replace')
            try:
                detail = json.loads(detail)
            except ValueError:
                pass
            raise ComfyError(f'HTTP {exc.code} {request.get_method()} {path}', detail) from exc
        except (URLError, OSError, ValueError, HTTPException) as exc:
            raise ComfyError(f'{request.get_method()} {path}: {exc}', {'submission_may_have_succeeded': path == '/prompt'}) from exc

    def health(self):
        return {'base_url': self.base_url, 'system_stats': self.request('/system_stats'),
                'object_info': self.request('/object_info')}

    def upload_image(self, path, subfolder=''):
        data = Path(path).read_bytes()
        extension = image_extension(data)
        boundary = 'comfy-' + uuid.uuid4().hex
        # Independent UUID name avoids concurrent caller collisions; use returned name.
        filename = uuid.uuid4().hex + extension
        parts = []
        for name, value in {'type': 'input', 'overwrite': 'false', 'subfolder': subfolder}.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        parts.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode(), data, f'\r\n--{boundary}--\r\n'.encode()])
        result = self.request('/upload/image', b''.join(parts), 'multipart/form-data; boundary=' + boundary)
        if not isinstance(result, dict) or not isinstance(result.get('name'), str) or result.get('type') != 'input':
            raise ComfyError('Malformed upload response', result)
        result['load_image_name'] = '/'.join(part for part in (result.get('subfolder', ''), result['name']) if part)
        return result

    def submit(self, graph, client_id):
        response = self.request('/prompt', {'prompt': validate_graph(graph), 'client_id': client_id})
        if not isinstance(response, dict) or not isinstance(response.get('prompt_id'), str) or not response['prompt_id']:
            raise ComfyError('Prompt rejected or response missing prompt_id', response)
        return response

    def status(self, prompt_id):
        history = self.request('/history/' + quote(prompt_id, safe=''))
        if prompt_id in history:
            item = history[prompt_id]
            status = item.get('status', {})
            if status.get('status_str') == 'error' or any(message[0] in {'execution_error', 'execution_interrupted'} for message in status.get('messages', [])):
                return {'state': 'failed', 'history': item}
            if status.get('completed') is True:
                return {'state': 'completed', 'history': item}
        queue = self.request('/queue')
        for key, state in [('queue_running', 'running'), ('queue_pending', 'queued')]:
            if any(len(item) > 1 and item[1] == prompt_id for item in queue.get(key, [])):
                return {'state': state}
        return {'state': 'unknown', 'note': 'Absent from queue/history; not evidence of success.'}

    def download_outputs(self, history, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        outputs = []
        for node_id, node in history.get('outputs', {}).items():
            for image in node.get('images', []):
                query = {key: image[key] for key in ('filename', 'subfolder', 'type') if key in image}
                if not query.get('filename'):
                    raise ComfyError('History image missing filename', image)
                data = self.request('/view?' + urlencode(query), raw=True)
                extension = image_extension(data)
                path = directory / (f'{len(outputs):03d}-' + uuid.uuid4().hex + extension)
                path.write_bytes(data)
                outputs.append({'path': str(path.resolve()), 'role': 'raw', 'node_id': node_id,
                                'remote': image, 'sha256': hashlib.sha256(data).hexdigest()})
        return outputs


def new_record(request, client):
    # Same required fields/states as templates/generation_record.yaml. JSON is YAML 1.2.
    return dict(schema_version=1, task_id=str(uuid.uuid4()), created_at=datetime.now(timezone.utc).isoformat(),
                request=request, prompt='', character_id=None, style_id=None, pose_id=None,
                asset_versions={}, references=[], engine='comfyui-http', tool_arguments={'base_url': client.base_url},
                seed=None, model=None, steps=None, outputs=[], postprocessing=[], status='prepared', error=None,
                user_confirmed=False, reviewed_at=None, approval_note=None, client_id=str(uuid.uuid4()),
                prompt_id=None, execution_state='prepared')


def follow_task(client, task_directory, wait_timeout=600, poll_interval=1, root=ROOT):
    """Resume ONLY observation/download of a recorded prompt; never resubmit."""
    if not math.isfinite(wait_timeout) or wait_timeout < 0 or not math.isfinite(poll_interval) or poll_interval <= 0:
        raise ValueError('wait_timeout must be finite >= 0 and poll_interval finite > 0')
    directory = Path(task_directory)
    record_path = directory / 'generation_record.json'
    record = read_json(record_path)
    if not record.get('prompt_id'):
        raise ValueError('No acknowledged prompt_id; cannot resume. Inspect submission error before any new submission.')
    if record['tool_arguments']['base_url'] != client.base_url:
        raise ValueError('Resume base URL differs from recorded service')
    deadline = time.monotonic() + wait_timeout
    try:
        while True:
            status = client.status(record['prompt_id'])
            write_json(directory / 'status.json', status)
            record.update(execution_state=status['state'], status='running', error=None)
            write_json(record_path, record)
            if status['state'] == 'failed':
                raise ComfyError('ComfyUI execution failed', status['history'])
            if status['state'] == 'completed':
                write_json(directory / 'history.json', status['history'])
                record['status'] = 'generated'
                write_json(record_path, record)
                outputs = client.download_outputs(status['history'], directory / 'raw')
                for output in outputs:
                    path = Path(output['path'])
                    try:
                        output['path'] = path.relative_to(Path(root).resolve()).as_posix()
                    except ValueError:
                        pass  # Standalone destinations retain absolute paths; project validator is optional.
                record.update(outputs=outputs, status='saved' if outputs else 'generated', execution_state='completed')
                write_json(record_path, record)
                return record
            if time.monotonic() >= deadline:
                raise TimeoutError('Polling timed out; task may still run. Resume using the saved prompt_id; do not resubmit.')
            time.sleep(min(poll_interval, max(0, deadline - time.monotonic())))
    except (ComfyError, OSError, ValueError, TimeoutError) as exc:
        record.update(status='blocked' if isinstance(exc, TimeoutError) else 'failed',
                      error={'type': type(exc).__name__, 'message': str(exc), 'detail': getattr(exc, 'detail', None)})
        if isinstance(exc, TimeoutError):
            record['execution_state'] = 'timeout'
        write_json(directory / 'error.json', record['error'])
        write_json(record_path, record)
        return record


def run_task(client, workflow, bindings=None, parameters=None, output_dir=None, request='ComfyUI generation', wait_timeout=600, poll_interval=1, root=ROOT):
    """Submit exactly once and record every request/error. workflow is a parsed API graph."""
    record = new_record(request, client)
    directory = Path(output_dir or Path(root) / 'ComfyUI/outputs/drafts') / record['task_id']
    directory.mkdir(parents=True, exist_ok=False)
    record['task_directory'] = str(directory.resolve())
    record_path = directory / 'generation_record.json'
    write_json(record_path, record)
    write_json(directory / 'request.json', {'workflow': workflow, 'bindings': bindings or {}, 'parameters': parameters or {}})
    try:
        # Validate observation options before sending anything to the server.
        if not math.isfinite(wait_timeout) or wait_timeout < 0 or not math.isfinite(poll_interval) or poll_interval <= 0:
            raise ValueError('Invalid polling timeout/interval')
        graph = bind_parameters(workflow, bindings, parameters)
        for node in graph.values():
            if node['class_type'] == 'SaveImage' and isinstance(node['inputs'].get('filename_prefix'), str):
                node['inputs']['filename_prefix'] += '-' + record['task_id']
        write_json(directory / 'graph.json', graph)
        payload = {'prompt': graph, 'client_id': record['client_id']}
        write_json(directory / 'submission.json', payload)
        record.update(prompt=json.dumps(graph, ensure_ascii=False), status='running', execution_state='submitting')
        write_json(record_path, record)
        response = client.submit(graph, record['client_id'])
        write_json(directory / 'submission_response.json', response)
        record.update(prompt_id=response['prompt_id'], execution_state='submitted')
        write_json(record_path, record)
    except (ComfyError, OSError, ValueError, TypeError) as exc:
        record.update(status='failed', execution_state='submission_failed',
                      error={'type': type(exc).__name__, 'message': str(exc), 'detail': getattr(exc, 'detail', None)})
        write_json(directory / 'error.json', record['error'])
        write_json(record_path, record)
        return record
    return follow_task(client, directory, wait_timeout, poll_interval, root)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8188')
    parser.add_argument('--http-timeout', type=float, default=30)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('health')
    status = sub.add_parser('status')
    status.add_argument('prompt_id')
    upload = sub.add_parser('upload')
    upload.add_argument('image', type=Path)
    upload.add_argument('--subfolder', default='')
    run = sub.add_parser('run')
    run.add_argument('workflow', type=Path)
    run.add_argument('--bindings', type=Path)
    run.add_argument('--parameters', type=Path)
    run.add_argument('--output-dir', type=Path)
    run.add_argument('--request', default='ComfyUI generation')
    resume = sub.add_parser('resume')
    resume.add_argument('task_directory', type=Path)
    for command in (run, resume):
        command.add_argument('--wait-timeout', type=float, default=600)
        command.add_argument('--poll-interval', type=float, default=1)
    args = parser.parse_args(argv)
    try:
        client = ComfyClient(args.base_url, args.http_timeout)
        if args.command == 'health':
            result = client.health()
        elif args.command == 'status':
            result = client.status(args.prompt_id)
        elif args.command == 'upload':
            result = client.upload_image(args.image, args.subfolder)
        elif args.command == 'resume':
            result = follow_task(client, args.task_directory, args.wait_timeout, args.poll_interval)
        else:
            result = run_task(client, read_json(args.workflow), read_json(args.bindings) if args.bindings else None,
                              read_json(args.parameters) if args.parameters else None, args.output_dir,
                              args.request, args.wait_timeout, args.poll_interval)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get('status') in {'failed', 'blocked'} or result.get('state') == 'failed' else 0
    except (ComfyError, OSError, ValueError, TypeError) as exc:
        print(json.dumps({'error': str(exc), 'detail': getattr(exc, 'detail', None)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
