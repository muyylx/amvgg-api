import {readFileSync,writeFileSync} from 'node:fs';
import {projectRidePotion,validateRidePotion} from './rp_schema.mjs';
const [input='.verification/source-values.json',output='values.json']=process.argv.slice(2);
const data=projectRidePotion(JSON.parse(readFileSync(input,'utf8')));
if(!validateRidePotion(data))throw Error('RP projection validation failed');
writeFileSync(output,JSON.stringify(data)+'\n');
console.log('RP-only schema 3.0:',data.counts.total,'records');
