const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {join} = require('node:path');
const {execFileSync} = require('node:child_process');

const [reference, snapshotPath] = process.argv.slice(2);
assert.ok(reference && snapshotPath, 'Usage: node tests/verify_calculator.cjs REFERENCE_DIR VALUES_JSON');

function readAsset(name, expectedSha256 = null) {
  const asset = fs.readFileSync(join(reference, name));
  if (expectedSha256) {
    assert.equal(createHash('sha256').update(asset).digest('hex'), expectedSha256, name);
  }
  return asset.toString('utf8');
}
const assets = JSON.parse(fs.readFileSync(join(reference, 'assets.json'), 'utf8'));
assert.ok(assets.page && assets.rules && assets.decimal, 'Missing discovered AMVGG asset manifest');
const modules = {};
const context = vm.createContext({self: {webpackChunk_N_E: {
  push(chunk) { Object.assign(modules, chunk[1]); },
}}});
const decimal = readAsset(
  assets.decimal.split('/').pop(), '19d1546d5761c7d5c79117755f3e8ef4d8604b577b7436a476c94b3bff92d609'
);
const rules = execFileSync('python3', ['-B', '-c', `
import sys
from pathlib import Path
import json
from amvgg_rules import read_currency
directory = Path(sys.argv[1])
asset = json.loads((directory / "assets.json").read_text())["rules"]
bundle = (directory / Path(asset).name).read_bytes()
read_currency(bundle, asset)
sys.stdout.buffer.write(bundle)
`, reference], {cwd: join(__dirname, '..')});
for (const asset of [decimal, rules.toString('utf8')]) {
  vm.runInContext(asset, context, {timeout: 1000});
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
  assets.page.split('/').pop()
);
const derived = page.match(/eD=\(0,l.useCallback\)\((.*?)\,\[w\]\),eI=/s)[1];
const price = page.match(/eB=\(0,l.useCallback\)\((.*?)\,\[_,eD\]\),eR=/s)[1];
const demand = page.match(/eI=\(0,l.useCallback\)\((.*?)\,\[\]\),eB=/s)[1];
const starRenderer = page.match(/(function l\(e\)\{if\(!e\)return"";let t=e\.toLowerCase\(\),a=2;[^]*?\})a\(2115\)/)[1];
const renderNode = (_component, props) => props.children;
Object.assign(context, {f: load(1017), y: load(36), w: load(134), s: {jsx: renderNode, jsxs: renderNode}});
const evaluate = vm.runInContext(`const eD = ${derived}; (${price})`, context, {timeout: 1000});
const evaluateDemand = vm.runInContext(`(${demand})`, context, {timeout: 1000});
const renderStars = vm.runInContext(`(${starRenderer})`, context, {timeout: 1000});
const starCount = label => renderStars(label)?.[0]?.length ?? null;
// Reject duplicate keys before JSON.parse can silently overwrite them.
execFileSync('python3', ['-B', '-c',
  'from integrity import strict_loads; import sys; from pathlib import Path; strict_loads(Path(sys.argv[1]).read_bytes())',
  snapshotPath], {cwd: join(__dirname, '..')});
const snapshot = JSON.parse(fs.readFileSync(snapshotPath, 'utf8'));
const pets = new Map(snapshot.pets.map(pet => [pet.id, pet]));
const [catalog, categories] = JSON.parse(execFileSync('python3', ['-B', '-c', `
import json
import sys
from pathlib import Path
from scraper import CATEGORIES, walk
catalog = next(row for row in walk(Path(sys.argv[1]).read_bytes()) if "pets" in row and "foods" in row)
print(json.dumps([catalog, CATEGORIES]))
`, join(reference, 'calculator.rsc')], {cwd: join(__dirname, '..')}));
const forms = ['Normal', 'R', 'F', 'FR', 'N', 'NR', 'NF', 'NFR', 'M', 'MR', 'MF', 'MFR'];
assert.deepEqual(Object.keys(catalog).sort(), Object.values(categories).sort());
assert.equal(snapshot.counts.total,
  Object.keys(categories).reduce((total, category) => total + snapshot[category].length, 0));
const Big = load(1017).A;
const units = load(5558);
const formulaCases = [
  ...Object.keys(load(134)).map(category => ({category: Number(category), regularValue: '0.0153',
    neonValue: '0.0917', megaValue: '0.2031'})),
  ...[-1, 0, 1].map(delta => ({
    category: 11, regularValue: String((80000 + delta) / 1000000),
    neonValue: String((200000 + delta) / 1000000), megaValue: String((900000 + delta) / 1000000),
  })),
  ...['0.01749', '0.0175', '0.01751', '0.0001', '0', '1.997'].map(regularValue => ({
    category: 1, regularValue, neonValue: regularValue, megaValue: regularValue,
  })),
];
const [actualFormulaCases, table] = JSON.parse(execFileSync('python3', ['-B', '-c', `
import json
import sys
from amvgg_rules import FORM_FIELDS, MULTIPLIERS, calculator_value
prices = [[float(calculator_value(row, code)[0]) for code in FORM_FIELDS] for row in json.load(sys.stdin)]
print(json.dumps([prices, MULTIPLIERS]))
`], {cwd: join(__dirname, '..'), input: JSON.stringify(formulaCases)}));
assert.deepEqual(Object.fromEntries(Object.entries(table).map(([key, values]) => [key, values.map(Number)])),
  Object.fromEntries(Object.entries(load(134)).map(([key, values]) => [key, Object.values(values)])));
assert.deepEqual(actualFormulaCases, formulaCases.map(row => forms.map(code => Number(evaluate(
  {...row, type: code === 'Normal' ? '' : code.toLowerCase()}, 'remove', {}
)))));
const raw = catalog.pets;
const trades = [];
const allPairs = [];
const pairNames = [];
let maxBaseAbs=0,maxBaseRel=0,maxDisplayAbs=0,maxDisplayRel=0;
function distance(actual,expected,kind,label){
  if(actual===null||expected===null){assert.equal(actual,expected,label);return;}
  const abs=Math.abs(actual-expected),rel=expected===0?(abs===0?0:Infinity):abs/Math.abs(expected);
  if(kind==='base'){maxBaseAbs=Math.max(maxBaseAbs,abs);maxBaseRel=Math.max(maxBaseRel,rel);}else{maxDisplayAbs=Math.max(maxDisplayAbs,abs);maxDisplayRel=Math.max(maxDisplayRel,rel);}
  if(actual!==expected)console.error('PRICE_MISMATCH '+JSON.stringify({label,kind,actual,expected,abs,rel}));
  assert.equal(actual,expected,label);
}
assert.equal(pets.size, raw.length);
assert.equal(snapshot.counts.pets, pets.size);
let count = 0;
for (let offset = 0; offset < raw.length; offset += 18) {
  const exchange = [];
  for (const [index, row] of raw.slice(offset, offset + 18).entries()) {
    const pet = pets.get(row.id);
    assert.equal(pet.name,row.name,'pet name '+row.id);
    assert.deepEqual(Object.keys(pet.forms), forms);
    assert.deepEqual(Object.keys(pet.ride_potion_forms), forms);
    assert.deepEqual(Object.keys(pet.ride_potion_calculation_forms), forms);
    assert.deepEqual(Object.keys(pet.demand_forms), forms);
    assert.deepEqual(Object.keys(pet.demand_stars_forms), forms);
    for (const code of forms) {
      const expected = evaluate({...row, type: code === 'Normal' ? '' : code.toLowerCase()}, 'remove', {});
      const price = expected == null ? null : Number(expected);
      const label=`${row.id} ${row.name} ${code}`;
      distance(pet.forms[code], price, 'base', label+' Baseless');
      distance(pet.ride_potion_forms[code], price===null?null:Number(units.M$(price)), 'display', label+' Ride Potion');
      assert.equal(pet.ride_potion_calculation_forms[code],
        price === null ? null : new Big(price).times(units.ji('ridePotion')).toNumber(), label+' unrounded Ride Potion');
      const nativeDemand = evaluateDemand({...row, type: code === 'Normal' ? '' : code.toLowerCase()}) ?? null;
      assert.equal(pet.demand_forms[code], nativeDemand, label+' demand');
      assert.equal(pet.demand_stars_forms[code], starCount(nativeDemand), label+' demand stars');
      allPairs.push([pet.forms[code], expected, pet.ride_potion_forms[code]]);
      pairNames.push({id:row.id,name:row.name,form:code,category:'pets'});
      count++;
    }
    const code = forms[(offset + index) % forms.length];
    const expected = evaluate({...row, type: code === 'Normal' ? '' : code.toLowerCase()}, 'remove', {});
    assert.notEqual(pet.forms[code], null, `Unknown price cannot enter a complete trade: ${row.id} ${code}`);
    assert.notEqual(expected, null, `Unknown original price: ${row.id} ${code}`);
    assert.notEqual(expected, undefined);
    exchange.push([pet.forms[code], expected]);
    assert.equal(pet.ride_potion_value, pet.ride_potion_forms.Normal);
    assert.equal(pet.ride_potion_calculation_value, pet.ride_potion_calculation_forms.Normal);
    assert.equal(pet.demand_stars, starCount(pet.demand), row.id+' demand stars');
  }
  trades.push(exchange);
}

let itemChecks = 0;
const otherItems = [];
for (const [category, key] of Object.entries(categories)) {
  if (category === 'pets') continue;
  const items = new Map(snapshot[category].map(item => [item.id, item]));
  assert.equal(items.size, catalog[key].length);
  assert.equal(snapshot.counts[category], items.size);
  for (const row of catalog[key]) {
    const item = items.get(row.id);
    const expected = evaluate(row, 'remove', {});
    assert.equal(item.name,row.name,'item name '+row.id);
    assert.notEqual(expected,null,'Missing non-pet original price '+row.id);
    assert.notEqual(expected,undefined,'Missing non-pet original price '+row.id);
    distance(item.base_value,Number(expected),'base',row.id+' '+row.name+' Baseless');
    distance(item.ride_potion_value,Number(units.M$(Number(expected))),'display',row.id+' '+row.name+' Ride Potion');
    assert.equal(item.ride_potion_calculation_value, new Big(expected).times(units.ji('ridePotion')).toNumber(),
      row.id+' unrounded Ride Potion');
    assert.equal(item.demand_stars, starCount(evaluateDemand(row)), row.id+' demand stars');
    itemChecks++;
    otherItems.push([item.base_value, expected]);
    allPairs.push([item.base_value, expected, item.ride_potion_value]);
    pairNames.push({id:row.id,name:row.name,form:'Normal',category});
  }
}
if(process.env.ITEM_REPORT){
  const records=allPairs.map((pair,i)=>{
    const identity=pairNames[i];
    const exported=snapshot[identity.category].find(x=>x.id===identity.id);
    const source=identity.category==='pets'?exported.price_sources?.[identity.form]??exported.price_sources?.forms?.[identity.form]??null:null;
    return {...identity,original_base:Number(pair[1]),exported_base:pair[0],
      original_converted:Number(units.M$(Number(pair[1]))),exported_converted:pair[2],
      provenance:source,result:'equal'};
  });
  fs.writeFileSync(process.env.ITEM_REPORT,JSON.stringify({base:'Baseless',converted:'Ride Potion',records}));
}
const petTrades = trades.slice();
for (let offset = 0; offset < otherItems.length; offset += 3) {
  const petsInTrade = petTrades[offset % petTrades.length].slice(0, 15);
  trades.push([...petsInTrade, ...otherItems.slice(offset, offset + 3)]);
}

const tradeTotals = trades.map(trade => {
  let expectedTotal = 0;
  let actualTotal = new Big(0);
  for (const [actual, expected] of trade) {
    assert.ok(Number.isFinite(actual) && expected != null, 'Incomplete trade must not be valued as zero');
    expectedTotal = new Big(expectedTotal).plus(expected).toNumber();
    actualTotal = actualTotal.plus(actual);
  }
  assert.equal(actualTotal.toNumber(), expectedTotal);
  return expectedTotal;
});
// Regression: real trade with repeated identical items. Never sum display prices.
const apple = snapshot.food.find(item => item.name === 'Fire Horse Apple');
if (apple) {
  const rawApple = catalog[categories.food].find(item => item.id === apple.id);
  const original = evaluate(rawApple, 'remove', {});
  let originalSum = 0;
  let exportedSum = new Big(0);
  for (let i = 0; i < 18; i++) {
    originalSum = new Big(originalSum).plus(original).toNumber();
    exportedSum = exportedSum.plus(apple.base_value);
  }
  assert.equal(exportedSum.toNumber(), originalSum);
  tradeTotals.push(originalSum);
}
// Compare both sides using original item results, without assuming the UI's
// profit convention or rounding. Percentage below is relative to the given side.
const exactSum = (trade, side) => trade.reduce((sum, pair) => sum.plus(pair[side]), new Big(0));
for (let i = 1; i < trades.length; i++) {
  const actualA = exactSum(trades[i - 1], 0), actualB = exactSum(trades[i], 0);
  const expectedA = exactSum(trades[i - 1], 1), expectedB = exactSum(trades[i], 1);
  const actualDiff = actualB.minus(actualA), expectedDiff = expectedB.minus(expectedA);
  assert.equal(actualDiff.toNumber(), expectedDiff.toNumber());
  const actualPct = actualA.eq(0) ? null : actualDiff.div(actualA).times(100).toNumber();
  const expectedPct = expectedA.eq(0) ? null : expectedDiff.div(expectedA).times(100).toNumber();
  assert.equal(actualPct, expectedPct);
}
const rate = units.ji('ridePotion');
const edges = [0, ...[0.00001, 0.0001, 0.001, 0.01, 0.025, 0.075, 0.125, 1.025]
  .flatMap(value => [value - 1e-15, value, value + 1e-15].map(price => price / rate))];
const cases = [...tradeTotals, ...edges];
const actualDisplay = JSON.parse(execFileSync('python3', ['-B', '-c', `
import json
import sys
from amvgg_rules import ride_potion_value
rate, values = json.load(sys.stdin)
print(json.dumps([ride_potion_value(value, rate) for value in values]))
`], {cwd: join(__dirname, '..'), input: JSON.stringify([rate, cases])}));
assert.deepEqual(actualDisplay, cases.map(sum => Number(units.M$(sum))));
assert.equal(units.G, snapshot.currency.frost_in_baseless);
for (const [label, key] of Object.entries({Baseless:'baseless', 'Ride Potion':'ridePotion', Frost:'frostDragon'})) {
  assert.equal(snapshot.currency.units_per_baseless[label], units.ji(key));
}
console.log(`${raw.length} pets, ${count} forms, ${itemChecks} other items, ${trades.length} trade sums, ${edges.length} rounding cases, ${formulaCases.length * forms.length} formula cases.`);

console.log('ITEM_PARITY '+JSON.stringify({checks:count+itemChecks,mismatch:0,unknown:allPairs.filter(p=>p[0]===null).length,maxBaseAbs,maxBaseRel,maxDisplayAbs,maxDisplayRel,currency:snapshot.currency.units_per_baseless}));
// Seeded differential exercise: original item evaluator + original display module
// vs independent Python Decimal accumulation and exported JSON prices.
// This is not a claim about the unextracted React profit/percentage UI.
if (process.env.PARITY_STRESS === '1') {
  let seed = 0x4d59594c;
  function random(n) { seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5; return (seed >>> 0) % n; }
  const complete = allPairs.filter(p => p[0] != null && p[1] != null);
  assert.equal(complete.length, allPairs.length, 'Unknown forms need explicit handling; do not substitute zero');
  const N = 100000, batch = 1000;
  let wrongOld = 0, tested = 0, sumMismatch = 0, displayMismatch = 0;
  let example = null,maxOldAbs=0,maxOldRel=0,maxNewAbs=0,maxNewRel=0,orderMismatch=0,maxOrderAbs=0,oldWorst=null;
  const sorted=complete.map((p,i)=>i).sort((a,b)=>complete[a][0]-complete[b][0]);
  const min=sorted[0],max=sorted.at(-1);
  const pool = complete.map(p => p[0]);
  for (let offset = 0; offset < N; offset += batch) {
    const samples = [];
    const oracle = [];
    for (let j = offset; j < Math.min(N, offset + batch); j++) {
      const sides = [];
      const results = [];
      for (let side = 0; side < 2; side++) {
        const len = j % 7 === 0 ? 18 : j % 7 === 1 ? 1 : random(19);
        const same = random(complete.length);
        const indices = Array.from({length:len}, () => j % 7 === 0 ? same : random(complete.length));
        if(j%29===0&&indices.length>1){indices[0]=min;indices[1]=max;}
        let sequential = 0, precise = new Big(0), old = new Big(0);
        for (const idx of indices) {
          const p = complete[idx];
          sequential = new Big(sequential).plus(p[1]).toNumber();
          precise = precise.plus(p[1]);
          old = old.plus(p[2]);
        }
        const result = [sequential, precise.toNumber(), Number(units.M$(sequential)), old.toNumber()];
        if (result[2] !== result[3]) {
          wrongOld++;
          const abs=Math.abs(result[2]-result[3]),rel=result[2]===0?null:abs/Math.abs(result[2]);
          if(abs>maxOldAbs){maxOldAbs=abs;oldWorst={items:indices.map(i=>pairNames[i]),expected:result[2],actual:result[3]};}
          if(rel!==null)maxOldRel=Math.max(maxOldRel,rel);
        }
        let reversed=0;
        for(const idx of [...indices].reverse())reversed=new Big(reversed).plus(complete[idx][1]).toNumber();
        if(reversed!==sequential){orderMismatch++;maxOrderAbs=Math.max(maxOrderAbs,Math.abs(reversed-sequential));}
        sides.push(indices);results.push(result);
      }
      samples.push(sides);oracle.push(results);
    }
    const actual = JSON.parse(execFileSync('python3', ['-B', '-c', `
import json, sys
from decimal import Decimal
from amvgg_rules import ride_potion_value
pool, rate, trades = json.load(sys.stdin)
prices = [Decimal(str(p)) for p in pool]
print(json.dumps([[[float(total),ride_potion_value(float(total),rate)] for total in
    [sum((prices[i] for i in side),Decimal(0)) for side in trade]] for trade in trades]))
`], {cwd:join(__dirname,'..'),input:JSON.stringify([pool,rate,samples]),maxBuffer:32*1024*1024}));
    for(let i=0;i<actual.length;i++){
      for(let s=0;s<2;s++){
        const [total,display]=actual[i][s], [seq,exact,expectedDisplay]=oracle[i][s];
        assert.equal(total,exact,'Decimal exported total vs original Big total');
        if(total!==seq)sumMismatch++;
        const abs=Math.abs(display-expectedDisplay),rel=expectedDisplay===0?0:abs/Math.abs(expectedDisplay);
        maxNewAbs=Math.max(maxNewAbs,abs);maxNewRel=Math.max(maxNewRel,rel);
        if(display!==expectedDisplay){displayMismatch++;example??={items:samples[i][s].map(k=>pairNames[k]),total,seq,display,expectedDisplay};}
      }
      tested++;
    }
  }
  console.log('PARITY_STRESS '+JSON.stringify({trades:tested,sides:tested*2,itemPositions:complete.length,oldDisplaySumMismatch:wrongOld,sequentialBinary64TotalMismatch:sumMismatch,displayMismatch,example,maxOldAbs,maxOldRel,maxNewAbs,maxNewRel,orderMismatch,maxOrderAbs,oldWorst}));
  assert.equal(displayMismatch,0,'Sequential original Big->Number vs independent Decimal displayed Ride Pot');
}
