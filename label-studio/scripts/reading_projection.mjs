import { readFileSync, writeFileSync } from 'node:fs';
import { prepareClinicalText } from '../../arena/src/clinicalTextProjection.mjs';

const records = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const result = records.map(record => {
  const fields = {};
  for (const [name, raw] of Object.entries(record.fields)) {
    const p = prepareClinicalText(raw);
    fields[name] = { text: p.text, positions: p.positions, warnings: p.notationWarnings };
  }
  return { key: record.key, fields };
});
writeFileSync(process.argv[3], JSON.stringify(result));
