import { test } from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';
import { createBridge } from './bridge.mjs';
import { recall, reviewReply, selectDecision } from './recall.mjs';

const user = (content) => ({ role: 'user', content });
const card = {
  phrases: ['我又纠结旧事了'],
  match: [['老问题'], ['又', '以前']],
  candidates: [
    { title: '测试文章', file: fileURLToPath(import.meta.url) },
    { title: '不存在的文章', file: 'missing.md' },
  ],
};
const older = '[2026-10-01T00:00:00+00:00] 【共用结论｜语音|说话】先做语音。';
const newer = '[2026-12-14T00:00:00+00:00] 【共用结论｜语音|说话】先做文字聊天。';
const other = '[2026-12-01T00:00:00+00:00] 语音内部调试资料';

test('only explicitly marked decisions, with newest version first', () => {
  assert.equal(selectDecision('说话', [newer, older, other]).fact, '先做文字聊天。');
  assert.equal(selectDecision('语音', [other]), undefined);
  assert.equal(selectDecision('散步', [older, newer]), undefined);
});

test('no false reminder for read, new information, support, or translation', () => {
  for (const text of [
    '以前的老问题已经读过了',
    '我又纠结旧事了，有新进展',
    '我又纠结旧事了，只想倾诉',
    '我又纠结旧事了，直接聊吧',
    '翻译：我又纠结旧事了',
    '我又纠结旧事了，不想活了',
    '老问题是什么',
  ]) {
    assert.equal(reviewReply(text, [card]), undefined, text);
  }
  assert.match(reviewReply('我又遇到了老问题', [card]), /测试文章/);
  assert.doesNotMatch(reviewReply('我又遇到了老问题', [card]), /不存在的文章/);
});

test('skip tool follow-ups, do not search the whole thread', async () => {
  const lookup = () => assert.fail('unexpected lookup');
  assert.deepEqual(
    await recall([user('我又纠结旧事了'), { role: 'tool', content: 'ok' }], { cards: [card], lookup }),
    {}
  );
  const queries = [];
  await recall([user('过去的长对话'.repeat(10000)), user('本次提问')], {
    cards: [],
    lookup: (q) => {
      queries.push(q);
      return [];
    },
  });
  assert.deepEqual(queries, ['共用结论', '本次提问']);
});

test('fresh chat sees a just-saved conclusion; reminder is local and does not loop', async (t) => {
  const calls = [];
  let notes = [other];
  const server = createBridge({ model: 'mock' }, 'local-test', {
    cards: [card],
    lookup: async () => notes,
    forward: async (_, req) => {
      calls.push(JSON.parse(req.body));
      return new Response('forwarded');
    },
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => server.close());
  const post = (messages, stream = false) =>
    fetch(`http://127.0.0.1:${server.address().port}/v1/chat/completions`, {
      method: 'POST',
      headers: { Authorization: 'Bearer local-test', 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: 'mock', stream, messages }),
    });
  notes = [other, older, newer];
  const response = await (await post([user('上次说的和 AI 说话功能呢？')])).json();
  assert.match(response.choices[0].message.content, /先做文字聊天/);
  const question = user('我又纠结旧事了');
  const stream = await (await post([question], true)).text();
  assert.match(stream, /data: \[DONE\]/);
  const [reply, end] = stream
    .split('\n')
    .filter((s) => s.startsWith('data: {'))
    .map((s) => JSON.parse(s.slice(6)).choices[0]);
  assert.equal(end.finish_reason, 'stop');
  assert.match(reply.delta.content, /测试文章/);
  assert.equal(calls.length, 0);
  assert.equal(await (await post([question, reply.delta, question])).text(), 'forwarded');
  assert.equal(calls.length, 1);
  assert.doesNotMatch(JSON.stringify(calls[0]), /file:|测试文章|内部调试资料/);
  const text = '根据上次的语音决定，帮我安排任务';
  await (await post([user([{ type: 'text', text }])])).text();
  assert.equal(calls.length, 2);
  assert.match(calls[1].messages[0].content[0].text, /先做文字聊天/);
  assert.equal(calls[1].messages[0].content[1].text, text);
  assert.doesNotMatch(JSON.stringify(calls[1]), /内部调试资料|先做语音/);
});

test('offline: review works, no fabricated memory, normal chat still available', async () => {
  const opts = {
    cards: [card],
    lookup: async () => {
      throw new Error('offline');
    },
    signal: new AbortController().signal,
  };
  assert.match((await recall([user('我又纠结旧事了')], opts)).reply, /先回看/);
  await assert.rejects(recall([user('上次怎么定的？')], opts), /offline/);
  assert.deepEqual(await recall([user('早上好')], opts), { offline: true });
});
