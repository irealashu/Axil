#!/usr/bin/env python3
"""axil_lsp — Zero-dependency JSON-RPC 2.0 Language Server Protocol (LSP) server for Axil."""
import json
import os
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import axillint

OPERATOR_DOCS = {
    '|': 'Stream pipe: forwards ACC left-to-right.',
    '>': 'Store operator: saves ACC into identifier without clobbering ACC.',
    '$': 'Stdout sink: prints ACC (integer or length-prefixed string) and preserves ACC.',
    '!$': 'Error sink: writes error string to stderr and exits with code 1.',
    '!!': 'Exit sink: exits process immediately with code ACC & 0xFF.',
    '?': 'Conditional branch or multi-arm pattern match aperture.',
    '@': 'Loop aperture: pre-test loop executing while condition holds.',
    '::': 'Subroutine or compile-time struct offset map definition.',
    '->': 'Subroutine call: invokes ::name passing and returning ACC.',
    '$$': 'Raw OS syscall (up to 6 ABI arguments; syscall number in ACC).',
    '/+': 'Unsigned 64-bit integer division.',
    '%+': 'Unsigned 64-bit integer remainder.',
}


def handle_message(msg, docs):
    """Pure JSON-RPC message handler (also unit-testable directly without stdio)."""
    method = msg.get('method')
    req_id = msg.get('id')
    params = msg.get('params') or {}
    responses = []

    if method == 'initialize':
        responses.append({
            'jsonrpc': '2.0',
            'id': req_id,
            'result': {
                'capabilities': {
                    'textDocumentSync': 1,
                    'hoverProvider': True,
                },
                'serverInfo': {'name': 'axil-lsp', 'version': '3.0.0'},
            },
        })
    elif method in ('textDocument/didOpen', 'textDocument/didChange'):
        td = params.get('textDocument', {})
        uri = td.get('uri', '')
        text = td.get('text') if method == 'textDocument/didOpen' else (params.get('contentChanges') or [{}])[-1].get('text', '')
        docs[uri] = text
        diags = []
        for d in axillint.lint_source(text):
            ln = max(0, d['line'] - 1)
            cl = max(0, d['col'] - 1)
            diags.append({
                'range': {'start': {'line': ln, 'character': cl}, 'end': {'line': ln, 'character': cl + 1}},
                'severity': 1 if d['severity'] == 'error' else 2,
                'source': 'axil-lsp',
                'message': d['message'],
            })
        responses.append({
            'jsonrpc': '2.0',
            'method': 'textDocument/publishDiagnostics',
            'params': {'uri': uri, 'diagnostics': diags},
        })
    elif method == 'textDocument/hover':
        uri = (params.get('textDocument') or {}).get('uri', '')
        pos = params.get('position') or {}
        lines = docs.get(uri, '').splitlines()
        ln = pos.get('line', 0)
        ch = pos.get('character', 0)
        hover_text = None
        if 0 <= ln < len(lines):
            line = lines[ln]
            for op, desc in OPERATOR_DOCS.items():
                if line[ch:ch + len(op)] == op:
                    hover_text = f"`{op}` — {desc}"
                    break
        responses.append({
            'jsonrpc': '2.0',
            'id': req_id,
            'result': {'contents': {'kind': 'markdown', 'value': hover_text}} if hover_text else None,
        })
    elif method == 'shutdown':
        responses.append({'jsonrpc': '2.0', 'id': req_id, 'result': None})
    return responses


def _write_rpc(payload):
    body = json.dumps(payload).encode('utf-8')
    header = f"Content-Length: {len(body)}\r\n\r\n".encode('ascii')
    sys.stdout.buffer.write(header + body)
    sys.stdout.buffer.flush()


def main():
    docs = {}
    stdin = sys.stdin.buffer
    while True:
        headers = {}
        while True:
            line = stdin.readline()
            if not line:
                return
            if line in (b'\r\n', b'\n'):
                break
            k, _, v = line.decode('ascii', errors='ignore').partition(':')
            headers[k.strip().lower()] = v.strip()
        length = int(headers.get('content-length', '0'))
        if length <= 0:
            continue
        msg = json.loads(stdin.read(length).decode('utf-8'))
        if msg.get('method') == 'exit':
            return
        for resp in handle_message(msg, docs):
            _write_rpc(resp)


if __name__ == '__main__':
    main()
