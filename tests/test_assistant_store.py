"""Integration tests against disposable, real PowerContext scopes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import assistant_store


class LabTest(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.home = Path(self.stack.enter_context(TemporaryDirectory(dir=Path(__file__).parent)))
        self.services = self.stack.enter_context(ExitStack())
        self.lab = self.services.enter_context(assistant_store.open_lab(self.home))
        self.a = self.lab.create('助手一')
        self.b = self.lab.create('助手二')

    def fact(self, name='毕业年份', value='2020 年', scope=None):
        return self.lab.add(scope or self.a, name, value, 'fact', True)

    def test_scope_and_topic_uniqueness(self):
        self.fact('ＡＢ项目')
        self.assertEqual(self.lab.heads(self.b), {})
        self.assertEqual(self.lab.search_ids(self.b, 'ＡＢ项目'), [])
        with self.assertRaises(assistant_store.Conflict):
            self.fact('ab项目')
        with self.assertRaises(assistant_store.Conflict):
            self.lab.create(' 助手一 ')
        self.fact('ab项目', '不同', self.b)
        self.assertEqual(self.lab.heads(self.a)['ab项目'].body, '2020 年')
        with self.assertRaises(ValueError):
            self.lab.preview(self.a, self.a)

    def test_two_windows_cannot_duplicate_a_topic(self):
        second = assistant_store.Lab(self.lab.client, self.home)

        def create(window):
            try:
                window.add(self.a, '开发顺序', '电脑优先', 'decision')
                return 'saved'
            except assistant_store.Conflict:
                return 'conflict'

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(create, [self.lab, second]), ['saved', 'conflict'])
        self.assertEqual(len(self.lab.entries(self.a)), 1)

    def test_two_clients_stale_edit_and_revoke(self):
        first = self.fact()
        with assistant_store.open_lab(self.home) as other:
            old = other.heads(self.a)['毕业年份']
            self.assertEqual(old, first)
            new = self.lab.edit(first, '2021 年', 'fact', True)
            self.assertEqual((new.id, new.revision), (old.id, 2))
            with self.assertRaises(assistant_store.Conflict):
                other.edit(old, '2022 年', 'fact', True)
            with self.assertRaises(assistant_store.Conflict):
                other.forget(old)
            self.assertEqual(other.heads(self.a)['毕业年份'], new)
            self.assertEqual([v['body'] for v in other.history(new)], ['2021 年', '2020 年'])
            other.forget(new)
            self.assertEqual(self.lab.heads(self.a), {})
            with self.assertRaises(assistant_store.Conflict):
                self.lab.edit(new, '2023 年', 'fact', True)
            forgotten, = self.lab.entries(self.a, inactive=True)
            self.assertEqual((forgotten.state, forgotten.state_version), ('forgotten', 1))
            self.assertEqual(self.lab.history(forgotten)[0]['body'], '2021 年')

    def test_server_rejects_race_after_check(self):
        first = self.fact()
        # Simulate an independent writer between compare and PUT.
        self.lab.edit(first, '2021 年', 'fact', True)
        responses = []
        self.lab.client.event_hooks['response'].append(responses.append)
        with patch.object(self.lab, '_check_current'):
            with self.assertRaisesRegex(assistant_store.Conflict, '原版本已发生变化'):
                self.lab.edit(first, '错误覆盖', 'fact', True)
        self.assertEqual(responses[-1].status_code, 412)
        self.assertEqual(responses[-1].json()['error']['code'], 'revision_conflict')
        self.assertEqual(self.lab.heads(self.a)['毕业年份'].body, '2021 年')

    def test_only_explicit_current_facts(self):
        old = self.fact()
        yes = self.lab.edit(old, '2021 年', 'fact', True)
        for kind in assistant_store.KINDS:
            self.lab.add(self.a, kind, '不迁移', kind)
        with self.assertRaises(ValueError):
            self.lab.add(self.a, '偏好', '不迁移', 'preference', True)
        self.lab.forget(self.fact('旧电脑'))
        self.lab.edit(self.fact('成绩单'), '更正后需重新确认', 'fact')
        plan = self.lab.preview(self.a, self.b)
        self.assertEqual(plan.ready, (yes,))
        self.assertEqual(self.lab.entries(self.b), [])
        with self.assertRaises(ValueError):
            self.lab.copy(plan, ['unknown'])
        new, = self.lab.copy(plan, [yes.id])
        self.assertEqual((new.body, new.origin), ('2021 年', (self.a, yes.id, 2)))
        self.assertEqual(new.stamp, yes.stamp)
        self.assertNotEqual(new.id, yes.id)
        self.assertEqual(self.lab.copy(plan, [yes.id]), [])
        self.assertEqual(self.lab.preview(self.a, self.b).skipped, ('毕业年份',))
        self.assertEqual(len(self.lab.entries(self.b, inactive=True)), 1)

    def test_partial_and_batch_import_are_independent(self):
        one, two, three = self.fact(), self.fact('专业名称'), self.fact('项目语言')
        plan = self.lab.preview(self.a, self.b)
        imported, = self.lab.copy(plan, [two.id])
        self.assertEqual(list(self.lab.heads(self.b)), [two.topic])
        self.lab.forget(two)
        self.assertEqual(self.lab.heads(self.b)[two.topic], imported)
        changed = self.lab.edit(imported, '目标更正', 'fact', True)
        self.assertEqual(self.lab.history(changed)[1]['origin'], [self.a, two.id, 1])
        self.assertNotIn(two.topic, self.lab.heads(self.a))
        plan = self.lab.preview(self.a, self.b)
        self.assertEqual(len(self.lab.copy(plan, [one.id, three.id])), 2)
        self.lab.forget(self.lab.heads(self.b)[one.topic])
        self.assertIn(one.topic, self.lab.heads(self.a))
        self.assertIn(one.topic, self.lab.preview(self.a, self.b).skipped)
        self.assertEqual(self.lab.copy(plan, [one.id]), [])

    def test_target_conflict_preexisting_or_after_preview(self):
        self.fact()
        self.fact(value='保留目标', scope=self.b)
        late = self.fact('项目语言')
        plan = self.lab.preview(self.a, self.b)
        self.assertEqual(plan.skipped, ('毕业年份',))
        self.lab.add(self.b, late.topic, '目标决定', 'decision')
        self.assertEqual(self.lab.copy(plan, [late.id]), [])
        self.assertEqual({m.body for m in self.lab.entries(self.b)}, {'保留目标', '目标决定'})

    def test_preview_invalidation_before_any_write(self):
        one, two = self.fact(), self.fact('专业名称')
        for action in ['edit', 'forget']:
            plan = self.lab.preview(self.a, self.b)
            if action == 'edit':
                two = self.lab.edit(two, '新专业', 'fact', True)
            else:
                self.lab.forget(two)
            with self.assertRaises(assistant_store.Conflict):
                self.lab.copy(plan, [one.id, two.id])
            self.assertEqual(self.lab.entries(self.b), [])
