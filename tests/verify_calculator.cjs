const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {join} = require('node:path');
const {execFileSync} = require('node:child_process');

const [reference, snapshotPath] = process.argv.slice(2);
assert.ok(reference && snapshotPath, 'Usage: node tests/verify_calculator.cjs REFERENCE_DIR VALUES_JSON');

function readAsset(name, sha256) {
  const asset = fs.readFileSync(join(reference, name));
  assert.equal(createHash('sha256').update(asset).digest('hex'), sha256, name);
  return asset.toString('utf8');
}
const modules = {};
const context = vm.createContext({self: {webpackChunk_N_E: {
  push(chunk) { Object.assign(modules, chunk[1]); },
}}});
const sharedAssets = {
  '7919-b73c5343db844c93.js': '19d1546d5761c7d5c79117755f3e8ef4d8604b577b7436a476c94b3bff92d609',
  '6291-a44a59398c3a7eb8.js': 'db4feea13889c06a3bb14902a9647d8e28d5d2923b0a334e99e7ed187df784a6',
};
for (const [name, hash] of Object.entries(sharedAssets)) {
  vm.runInContext(readAsset(name, hash), context, {timeout: 1000});
}
const cache = {};
function load(id) {
  if (!cache[id]) {
    const module = {exports: {}};
    cache[id] = module;
    modules[id](module, module.exports, load);
  }
  return cache[id].exports;
}
load.d = (exports, descriptors) => {
  for (const [key, get] of Object.entries(descriptors)) {
    Object.defineProperty(exports, key, {get});
  }
};
const page = readAsset(
  'page-fa566ca64e80328a.js', 'fddb6c2ef248ca4be0924a84d9f6a9fc0671fe588bb3755310f56c2b2e75fd91'
);
const derived = page.match(/eD=\(0,l.useCallback\)\((.*?)\,\[w\]\),eI=/s)[1];
const price = page.match(/eB=\(0,l.useCallback\)\((.*?)\,\[_,eD\]\),eR=/s)[1];
Object.assign(context, {f: load(1017), y: load(36), w: load(134)});
const evaluate = vm.runInContext(`const eD = ${derived}; (${price})`, context, {timeout: 1000});
const snapshot = JSON.parse(fs.readFileSync(snapshotPath, 'utf8'));
const pets = new Map(snapshot.pets.map(pet => [pet.id, pet]));
const raw = JSON.parse(execFileSync('python3', ['-B', '-c', `
import json
import sys
from pathlib import Path
from scraper import walk
catalog = next(row for row in walk(Path(sys.argv[1]).read_bytes()) if "pets" in row and "foods" in row)
print(json.dumps(catalog["pets"]))
`, join(reference, 'calculator.rsc')], {cwd: join(__dirname, '..')}));
const forms = Object.keys(snapshot.pets[0].forms);
const Big = load(1017).A;
assert.equal(pets.size, raw.length);
let count = 0;
let tradeChecks = 0;
for (let offset = 0; offset < raw.length; offset += 18) {
  let expectedTotal = new Big(0);
  let actualTotal = new Big(0);
  for (const row of raw.slice(offset, offset + 18)) {
    for (const code of forms) {
      const expected = evaluate({...row, type: code === 'Normal' ? '' : code.toLowerCase()}, 'remove', {});
      const actual = pets.get(row.id).forms[code];
      assert.equal(actual, expected == null ? null : Number(expected), `${row.name} ${code}`);
      count++;
    }
    const code = forms[(offset + count / 12) % forms.length];
    expectedTotal = expectedTotal.plus(evaluate({...row, type: code === 'Normal' ? '' : code.toLowerCase()}, 'remove', {}) ?? 0);
    actualTotal = actualTotal.plus(pets.get(row.id).forms[code] ?? 0);
  }
  assert.equal(actualTotal.toString(), expectedTotal.toString());
  tradeChecks++;
}
const units = load(5558);
assert.equal(units.G, snapshot.currency.frost_in_baseless);
for (const [label, key] of Object.entries({Baseless:'baseless', 'Ride Potion':'ridePotion', Frost:'frostDragon'})) {
  assert.equal(snapshot.currency.units_per_baseless[label], units.ji(key));
}
console.log(`${raw.length} pets, ${count} per-form comparisons, ${tradeChecks} trade sums, all currency factors match.`);
