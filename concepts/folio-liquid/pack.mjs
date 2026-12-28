import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const read = name => fs.readFileSync(path.join(here,name),'utf8').trim();
const testing=process.argv[2]==='--check';
const out = testing ? path.join(here,'Folio-check.html') : process.argv[2] || path.join(here,'Blood-Folio-Liquid.html');
let doc = read('design.html').replace(/\{\{([\w.-]+)\}\}/g, (_,file) => read(file));
if(testing) doc=doc.replace('</script>',()=>read('check-preview.js')+'\n</script>');
if (/\{\{|<script\s+src=|<img\b/.test(doc)) throw Error('Unresolved resource');
fs.writeFileSync(out,doc);
console.log(path.basename(out),fs.statSync(out).size,'bytes');
