#!/usr/bin/env python3
"""lesil-lsp — Lightweight Language Server Protocol server for Lesil (.lesil)."""
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'compiler')))
import lesilc  # noqa: E402


def diagnose_lesil(src: str):
    diags = []
    try:
        lesilc.compile_lesil_to_axil(src)
    except Exception as e:
        diags.append({
            'severity': 1,
            'message': str(e),
            'source': 'lesilc',
        })
    return diags


def handle_request(req: dict):
    method = req.get('method', '')
    rid = req.get('id')
    if method == 'initialize':
        return {
            'jsonrpc': '2.0',
            'id': rid,
            'result': {
                'capabilities': {'textDocumentSync': 1, 'hoverProvider': True},
                'serverInfo': {'name': 'lesil-lsp', 'version': lesilc.VERSION},
            },
        }
    if method == 'textDocument/didOpen':
        text = req.get('params', {}).get('textDocument', {}).get('text', '')
        return {'jsonrpc': '2.0', 'method': 'textDocument/publishDiagnostics', 'params': {'diagnostics': diagnose_lesil(text)}}
    return {'jsonrpc': '2.0', 'id': rid, 'result': None}


if __name__ == '__main__':
    print(json.dumps(handle_request({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize'})))
