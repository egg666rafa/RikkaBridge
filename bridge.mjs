import { createServer } from 'node:http';
import { randomBytes } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { pipeline } from 'node:stream/promises';
import { once } from 'node:events';
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { prepareMessages, recall } from './recall.mjs';

const port = 18791;
const base = `http://127.0.0.1:${port}`;
const code = randomBytes(8).toString('hex');
function loadConfig() {
  const api_key = process.env.DEEPSEEK_API_KEY;
  if (!api_key) throw new Error('Set DEEPSEEK_API_KEY to run the optional online gateway.');
  return { api_key, model: 'deepseek-flash', reasoning_effort: 'high' };
}

function localReply(res, body, content) {
  const common = {
    id: `chatcmpl-${randomBytes(8).toString('hex')}`,
    model: body.model,
    created: Math.floor(Date.now() / 1000),
  };
  const message = { role: 'assistant', content };
  if (!body.stream) {
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    return res.end(
      JSON.stringify({
        ...common,
        object: 'chat.completion',
        choices: [{ index: 0, message, finish_reason: 'stop' }],
      })
    );
  }
  res.writeHead(200, { 'Content-Type': 'text/event-stream; charset=utf-8', 'Cache-Control': 'no-store' });
  for (const [delta, finish_reason] of [
    [message, null],
    [{}, 'stop'],
  ]) {
    res.write(
      `data: ${JSON.stringify({ ...common, object: 'chat.completion.chunk', choices: [{ index: 0, delta, finish_reason }] })}\n\n`
    );
  }
  res.end('data: [DONE]\n\n');
}

export function createBridge(config, code, { lookup, cards, forward = fetch } = {}) {
  return createServer(async (req, res) => {
    const send = (status, data) =>
      res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' }).end(JSON.stringify(data));
    const fail = (status, message) => send(status, { error: { message } });
    if (req.url === '/health' && req.method === 'GET') return send(200, { service: 'RikkaBridge', ok: true });
    if (req.headers.authorization !== `Bearer ${code}`) return fail(401, '请检查本次启动的连接码');
    if (req.url === '/v1/models' && req.method === 'GET') {
      return send(200, {
        object: 'list',
        data: [{ id: config.model, object: 'model', created: 0, owned_by: 'deepseek' }],
      });
    }
    if (req.url !== '/v1/chat/completions' || req.method !== 'POST')
      return fail(404, '请关闭 Response API，使用 /chat/completions');
    const controller = new AbortController();
    res.once('close', () => controller.abort());
    try {
      const chunks = [];
      let bytes = 0;
      for await (const chunk of req) {
        bytes += chunk.length;
        if (bytes > 2 * 1024 * 1024) return fail(413, '请求超过 2 MB');
        chunks.push(chunk);
      }
      let body;
      try {
        body = JSON.parse(Buffer.concat(chunks).toString('utf8'));
      } catch {
        return fail(400, 'JSON 格式错误');
      }
      if (body?.model !== config.model || !Array.isArray(body.messages) || !body.messages.length) {
        return fail(400, '请选择 deepseek-flash 并提供 messages');
      }
      let memory;
      try {
        memory = await recall(body.messages, { lookup, cards, signal: controller.signal });
      } catch {
        if (res.destroyed) return;
        return fail(503, '本机记忆暂时不可用，请检查 PowerContext 和回看配置。未向模型发送问题。');
      }
      if (memory.reply) return localReply(res, body, memory.reply);
      if (memory.offline) {
        res.setHeader('X-Rikka-Context', 'unavailable');
        console.warn('PowerContext 暂时不可用，本轮普通对话未读取记忆。');
      }
      body.messages = prepareMessages(body.messages, memory.decision);
      body.thinking = { type: 'enabled' };
      body.reasoning_effort = config.reasoning_effort;
      const result = await forward('https://api.deepseek.com/chat/completions', {
        method: 'POST',
        redirect: 'error',
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(180000)]),
        headers: { Authorization: `Bearer ${config.api_key}`, 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!result.ok) {
        await result.body?.cancel();
        return fail(result.status, `DeepSeek HTTP ${result.status}：请检查请求参数、余额或服务状态`);
      }
      res.writeHead(200, {
        'Content-Type': result.headers.get('content-type') || 'application/json',
        'Cache-Control': 'no-store',
      });
      await pipeline(result.body, res);
    } catch {
      if (res.destroyed) return;
      if (res.headersSent) res.destroy();
      else fail(502, 'DeepSeek 网络连接失败或超时');
    }
  });
}

async function test(config) {
  const headers = { Authorization: `Bearer ${code}`, 'Content-Type': 'application/json' };
  assert.equal((await fetch(`${base}/v1/models`)).status, 401);
  assert.equal((await (await fetch(`${base}/v1/models`, { headers })).json()).data[0].id, config.model);
  const post = (body) =>
    fetch(`${base}/v1/chat/completions`, { method: 'POST', headers, body: JSON.stringify(body) });
  assert.equal((await post({ model: 'other' })).status, 400);
  console.log('鉴权、模型列表、请求校验通过');
  const result = await post({
    model: config.model,
    messages: [{ role: 'user', content: 'Reply only OK' }],
    stream: true,
    max_tokens: 128,
  });
  assert.equal(result.status, 200);
  const text = await result.text();
  const events = text.split(/\r?\n/).filter((s) => s.startsWith('data:') && !s.includes('[DONE]'));
  const answer = events.map((s) => JSON.parse(s.slice(5)).choices?.[0]?.delta?.content || '').join('');
  assert.ok(text.includes('[DONE]') && answer.includes('OK'), '未收到完整流式回复');
  console.log('DeepSeek 流式对话通过');
}

function usb() {
  const adb = (...args) =>
    spawnSync('adb', ['-d', ...args], {
      timeout: 7000,
      encoding: 'utf8',
      windowsHide: true,
    });
  const spec = `tcp:${port}`;
  const link = adb('reverse', '--no-rebind', spec, spec);
  if (link.status !== 0 && !adb('reverse', '--list').stdout?.includes(`${spec} ${spec}`)) {
    console.error('未连接 USB，请连接一部手机并允许 USB 调试，再按回车重试。', link.stderr?.trim());
    process.stdin.once('data', usb);
    return;
  }
  console.log('USB 已连接。手机浏览器可测试：' + base + '/health');
  if (link.status === 0) process.on('exit', () => adb('reverse', '--remove', spec));
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const config = loadConfig();
  const server = createBridge(config, code);
  server.listen(port, '127.0.0.1');
  await once(server, 'listening');
  if (process.argv.includes('--test')) {
    try {
      await test(config);
    } finally {
      server.close();
    }
  } else {
    if (!process.stdout.isTTY) throw new Error('请在独立终端中启动，避免记录连接码。');
    console.log(
      `RikkaBridge | 本机接口已启动，按 Ctrl+C 停止\nAPI Base Url: ${base}/v1\nAPI Key（本次临时连接码）: ${code}\n关闭 Response API，路径 /chat/completions，模型 ${config.model}`
    );
    process.on('SIGINT', () => process.exit(0));
    process.on('SIGHUP', () => process.exit(0));
    if (process.argv.includes('--usb')) usb();
  }
}
