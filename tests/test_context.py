"""Use a temporary PowerContext database; no device, network or model required."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

import context


class ContextTest(unittest.TestCase):
    def test_handoff(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, POWERCONTEXT_HOME=folder, TMP=folder, TEMP=folder):
            home = Path(folder)
            headers = {'Accept': 'application/json, text/event-stream', 'Authorization': 'Bearer ' + context.token(home)}

            def rpc(client, method, **params):
                response = client.post('/mcp', headers=headers, json={
                    'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params,
                })
                response.raise_for_status()
                return response.json()['result']

            def read(client, query=''):
                return json.loads(context.call(client, 'read', query, headers))

            with TestClient(context.make_app(home), base_url=context.URL.removesuffix('/mcp')) as first:
                self.assertEqual(first.post('/mcp').status_code, 401)
                self.assertEqual(first.post('/mcp', headers=dict(headers, Origin='https://example.org')).status_code, 401)
                names = {t['name'] for t in rpc(first, 'tools/list')['tools']}
                self.assertEqual(names, {'read_context', 'save_context'})
                with self.assertRaisesRegex(RuntimeError, 'save_context failed'):
                    context.call(first, 'save', ' ', headers)
                for note in ['首次断流'] + [f'update {i}' for i in range(6)]:
                    self.assertTrue(context.call(first, 'save', note, headers).endswith(note))

            with TestClient(context.make_app(home), base_url=context.URL.removesuffix('/mcp')) as second:
                self.assertEqual([n.split('] ', 1)[1] for n in read(second)], [f'update {i}' for i in range(6)])
                self.assertTrue(read(second, query='断流')[0].endswith('首次断流'))
                self.assertEqual(read(second, query='nonexistentxyz'), [])


if __name__ == '__main__':
    unittest.main()
