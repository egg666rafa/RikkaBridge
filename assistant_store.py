"""Local assistant store. All memory and revision history lives in PowerContext."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from unicodedata import normalize
from unittest.mock import patch

from filelock import FileLock
from starlette.testclient import TestClient

import context

HOME = context.ROOT / 'assistant-lab'
MARKER = 'RikkaBridge assistant v1'
KINDS = {'fact': '事实', 'preference': '偏好', 'decision': '决定', 'constraint': '约束',
         'working_note': '待核实笔记'}
PAGE = 100


class Conflict(ValueError):
    """The user needs to refresh the item or preview."""


def clean(text):
    return normalize('NFC', text.strip())


def key(text):
    return normalize('NFKC', clean(text)).casefold()


@dataclass(frozen=True)
class Memory:
    scope: str
    id: str
    revision: int
    state: str
    state_version: int
    kind: str
    topic: str
    body: str
    confirmed: bool
    stamp: str
    origin: tuple = ()
    aliases: tuple[str, ...] = ()

    @property
    def transferable(self):
        return self.state == 'active' and self.kind == 'fact' and self.confirmed is True

    @property
    def url(self):
        return f'/v1/scopes/{self.scope}/artifacts/atomic-memory/{self.id}'

    @classmethod
    def read(cls, scope, row):
        ref = row['artifact']
        data = json.loads(row['text'])
        return cls(scope, ref['artifact_id'], ref['revision'], row['state'], row['state_version'],
                   row['kind'], data['topic'], data['body'], data['confirmed'], data['stamp'],
                   tuple(data.get('origin', ())), tuple(data.get('aliases', ())))


def encode(topic, body, kind, confirmed, origin=(), stamp=None, aliases=()):
    topic, body = clean(topic), clean(body)
    if not 2 <= len(topic) <= 64 or not body or len(topic.splitlines()) != 1:
        raise ValueError('请用 2 至 64 字的单行主题，并填写正文')
    if kind not in KINDS or type(confirmed) is not bool or (confirmed and kind != 'fact'):
        raise ValueError('只有事实可以标为已确认')
    text = json.dumps(dict(topic=topic, body=body, confirmed=confirmed, origin=origin, aliases=aliases,
                           stamp=stamp or datetime.now(timezone.utc).isoformat(timespec='microseconds')),
                      ensure_ascii=False, separators=(',', ':'))
    if len(text.encode()) > 8192:
        raise ValueError('单条记忆超过 PowerContext 的 8192 字节限制，请缩短正文')
    return text


def occupied_names(items):
    return {key(name) for m in items for name in (m.topic, *m.aliases)}


def checked_aliases(topic, aliases, occupied):
    names = []
    seen = {key(topic)}
    for alias in aliases:
        alias = clean(alias)
        if not 2 <= len(alias) <= 64 or len(alias.splitlines()) != 1:
            raise ValueError('每种问法请填写 2 至 64 字的短语')
        if key(alias) in occupied:
            raise Conflict('这种问法已属于其他主题，请使用更具体的短语')
        if key(alias) not in seen:
            names.append(alias)
            seen.add(key(alias))
    return tuple(names)


@dataclass(frozen=True)
class Preview:
    source: str
    target: str
    ready: tuple[Memory, ...]
    skipped: tuple[str, ...]


class Lab:
    def __init__(self, client, home):
        self.client = client
        # Serialize check+create and cross-scope transfers between local windows.
        self.lock = FileLock(home / 'assistants.lock', timeout=15)

    def post(self, path, **body):
        result = self.client.post('/v1/' + path, json=body)
        if result.status_code in (409, 412):
            raise Conflict('记录已变化，请刷新后重试')
        result.raise_for_status()
        return result.json()

    def assistants(self):
        return self.scopes(MARKER)

    def scopes(self, marker):
        spaces = {}
        params = {'limit': PAGE}
        while True:
            result = self.client.get('/v1/scopes', params=params)
            result.raise_for_status()
            page = result.json()
            for item in page['items']:
                if item['summary'] == marker:
                    spaces[item['title']] = item['scope_id']
            if not page.get('next_cursor'):
                return dict(sorted(spaces.items()))
            params['cursor'] = page['next_cursor']

    def create(self, name):
        name = clean(name)
        if not 1 <= len(name) <= 64 or len(name.splitlines()) != 1:
            raise ValueError('请用 1 至 64 字的单行助手名')
        with self.lock:
            if key(name) in map(key, self.assistants()):
                raise Conflict('助手已存在，请直接选择')
            return self.post('scopes', title=name, summary=MARKER,
                             idempotency_key='lab-' + sha256(key(name).encode()).hexdigest())['scope_id']

    def entries(self, scope, inactive=False):
        rows, cursor = [], None
        with self.lock:
            while True:
                page = self.post('memory/entries/list', scope_id=scope, limit=PAGE,
                                 include_inactive=inactive, cursor=cursor)
                rows.extend(Memory.read(scope, item) for item in page['entries'])
                cursor = page.get('next_cursor')
                if not cursor:
                    return rows

    def heads(self, scope):
        current = {}
        for item in self.entries(scope):
            if item.state == 'active':
                topic = key(item.topic)
                if topic in current:
                    raise Conflict('同主题存在多个有效版本，请核查数据')
                current[topic] = item
        return current

    def _insert(self, scope, topic, body, kind, confirmed, origin=(), stamp=None, aliases=()):
        text = encode(topic, body, kind, confirmed, origin, stamp, aliases)
        result = self.post('memory/remember', scope_id=scope, kind=kind, text=text)
        row, = result['records']
        if row['text'] != text or row['state'] != 'active' or row['kind'] != kind:
            raise RuntimeError('PowerContext 写入回执不符')
        return Memory.read(scope, row)

    def add(self, scope, topic, body, kind, confirmed=False, *, aliases=()):
        with self.lock:
            occupied = occupied_names(self.heads(scope).values())
            if key(topic) in occupied:
                raise Conflict('已有同名主题或问法，请使用更正')
            aliases = checked_aliases(topic, aliases, occupied)
            return self._insert(scope, topic, body, kind, confirmed, aliases=aliases)

    def _check_current(self, item):
        heads = self.heads(item.scope)
        if heads.get(key(item.topic)) != item:
            raise Conflict('该版本已更正或撤销，请刷新后重试')
        return heads

    def edit(self, item, body, kind, confirmed=False, *, aliases=None):
        # A correction needs fresh confirmation. Revision 1 preserves the original import.
        with self.lock:
            heads = self._check_current(item)
            if aliases is None:
                aliases = item.aliases
            else:
                others = (m for m in heads.values() if m.id != item.id)
                aliases = checked_aliases(item.topic, aliases, occupied_names(others))
            same = (clean(body), kind, confirmed) == (item.body, item.kind, item.confirmed)
            if same and aliases == item.aliases:
                return item
            text = encode(item.topic, body, kind, confirmed, item.origin if same else (),
                          item.stamp if same else None, aliases)
            result = self.client.put(item.url, headers={'If-Match': f'"revision:{item.revision}"'},
                                     json={'content': {'schema': 'powercontext.atomic-memory.v1',
                                                       'kind': kind, 'text': text}})
            if result.status_code == 412:
                raise Conflict('原版本已发生变化，请刷新后重试')
            result.raise_for_status()
            updated = self.heads(item.scope)[key(item.topic)]
            if updated.id != item.id or updated.revision != item.revision + 1:
                raise RuntimeError('PowerContext 版本回执不符')
            return updated

    def forget(self, item):
        with self.lock:
            self._check_current(item)
            ref = dict(family='atomic-memory', artifact_id=item.id, revision=item.revision)
            result = self.post('atomic-memory/lifecycle', scope_id=item.scope, state='forgotten',
                               target=dict(artifact=ref, state_version=item.state_version))
            if result['records'][0]['state'] != 'forgotten':
                raise RuntimeError('撤销未生效')

    def history(self, item, *, limit=None):
        # Explicit history only. A raw GET also returns text for a forgotten record.
        versions = []
        stop = 0 if limit is None else max(0, item.revision - limit)
        for revision in range(item.revision, stop, -1):
            result = self.client.get(f'{item.url}/revisions/{revision}')
            result.raise_for_status()
            data = result.json()['content']
            versions.append(dict(json.loads(data['text']), kind=data['kind'], revision=revision))
        return versions

    def preview(self, source, target):
        if source == target:
            raise ValueError('请选择不同的来源和目标助手')
        with self.lock:
            occupied = occupied_names(self.entries(target, inactive=True))
            ready, skipped = [], []
            for topic, m in self.heads(source).items():
                if not m.transferable:
                    continue
                if topic in occupied:
                    skipped.append(m.topic)
                else:
                    ready.append(m)
            return Preview(source, target, tuple(ready), tuple(skipped))

    def copy(self, plan, selected):
        ids = set(selected)
        chosen = [m for m in plan.ready if m.id in ids]
        if not ids or len(chosen) != len(ids) or plan.source == plan.target:
            raise ValueError('请从预览中选择要复制的事实')
        with self.lock:
            source = self.heads(plan.source)
            occupied = occupied_names(self.entries(plan.target, inactive=True))
            # Validate the entire selection before the first write. Never upgrade a stale preview.
            for m in chosen:
                if not m.transferable or source.get(key(m.topic)) != m:
                    raise Conflict('原事实已更正或撤销，请重新预览')
            copied = []
            for m in chosen:
                if key(m.topic) not in occupied:
                    origin = (m.scope, m.id, m.revision)
                    copied.append(self._insert(plan.target, m.topic, m.body, 'fact', True, origin, m.stamp))
                    occupied.add(key(m.topic))
            return copied

    def search_ids(self, scope, question):
        result = self.post('memory/search', scope_id=scope, query=question, mode='fts', limit=6)
        return [hit['memory']['artifact']['artifact_id'] for hit in result['hits']]


@contextmanager
def open_lab(home):
    home = Path(home).resolve()
    if home == context.ROOT.resolve():
        raise ValueError('禁止使用日常项目库')
    home.mkdir(parents=True, exist_ok=True)
    with patch.dict(os.environ, POWERCONTEXT_HOME=str(home), TEMP=str(home), TMP=str(home)), \
            patch.object(tempfile, 'tempdir', str(home)):
        with TestClient(context.local_powercontext(home), base_url='http://127.0.0.1') as client:
            yield Lab(client, home)
