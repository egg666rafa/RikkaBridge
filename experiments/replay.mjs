// Run the existing gateway policy against recorded, isolated MCP results only.
import { readFileSync } from 'node:fs';
import { prepareMessages, recall, reviewReply } from '../recall.mjs';

const rows = JSON.parse(readFileSync(0, 'utf8'));
const cards = [{ phrases: ['我又纠结旧事了'], candidates: [] }];
// R2 uses the same reminder exemptions; only the synthetic card's triggers change.
const expanded = [{ ...cards[0], match: [['又', '反复'], ['老事', '旧事', '以前那件'], ['纠结']] }];
const outputs = [];
for (const { question, reminded, hits } of rows) {
  const messages = [{ role: 'user', content: question }];
  if (reminded) messages.unshift({ role: 'assistant', content: '先回看一下：以前的文章。' });
  const lookup = (query) => {
    if (!Object.hasOwn(hits, query)) throw new Error('Missing recorded query: ' + query);
    return hits[query];
  };
  const { reply, decision } = await recall(messages, { lookup, cards });
  const prompt = prepareMessages(messages, decision).at(-1).content;
  outputs.push({ reply, prompt, review: !reminded && reviewReply(question, cards),
    reviewR2: !reminded && reviewReply(question, expanded) });
}
process.stdout.write(JSON.stringify(outputs));
