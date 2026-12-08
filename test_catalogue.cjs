
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const bs=[
  {name:'New geometry', area:'convex-geometry', posted:'500', significance:'2', search:'body'},
  {name:'Erdős–Rényi', area:'number-theory', posted:'400', significance:'3', search:'prime'},
  {name:'Old geometry', area:'convex-geometry', posted:'300', significance:'3', search:'polytope'},
  {name:'Newer unrated',area:'number-theory',posted:'600',significance:'0',search:''},
  {name:'Rudin',area:'number-theory',posted:'200',significance:'4',search:'square'},
  {name:'Equal chronology',area:'convex-geometry',posted:'300',significance:'3',search:'also polytope'}
];
const cards=bs.map(({name,...dataset})=>({textContent:name,dataset,hidden:false}));
let shown=[...cards];let route='https://example.org/?sort=significance&area=number-theory&utm=x';
function control(extra={}){return {events:{},hidden:true,addEventListener(ev,cb){this.events[ev]=cb;},...extra};}
const selectors={};
const document={querySelector(s){return selectors[s];}};
const field=selectors['#filter']=control({value:''});
const order=selectors['#catalogue-order']=control({value:''});
const count=selectors['#count']={};
const empty=selectors['#no-notes']={};
const filters=['','number-theory','convex-geometry'].map(area=>({dataset:{filterArea:area},setAttribute(name,v){this[name]=v;},focus(){this.focused=true;}}));
const tools=selectors['#catalogue-controls']=control({querySelectorAll(){return filters;},contains(b){return filters.includes(b);}});
const catalogue=selectors['#catalogue']=control({querySelectorAll(){return cards;},append(card){shown=shown.filter(c=>c!==card);shown.push(card);},contains(){return true;}});
const location={get href(){return route;}};
const history={state:null,replaceState(_,__,next){route=next.href;}};
vm.runInNewContext(fs.readFileSync('catalogue.js','utf8'),{URL,document,location,history});
const visible=()=>shown.filter(c=>!c.hidden).map(c=>c.textContent);
assert.deepEqual(visible(),['Rudin','Erdős–Rényi','Newer unrated']);
assert.equal(filters[1]['aria-pressed'],'true');
assert.equal(tools.hidden,false);
field.value='erdos';
field.events.input();
assert.deepEqual(visible(),['Erdős–Rényi']);
assert.ok(route.includes('utm=x')&&route.includes('q=erdos'));
field.value='does not exist';field.events.input();
assert.equal(empty.hidden,false); assert.equal(count.textContent,'0 of 6 entries');
field.value='';field.events.input();
tools.events.click({target:{closest(){return filters[0];}}});
assert.deepEqual(visible(),['Rudin','Erdős–Rényi','Old geometry','Equal chronology','New geometry','Newer unrated']);
order.value='newest';order.events.change();
assert.deepEqual(visible(),['Newer unrated','New geometry','Erdős–Rényi','Old geometry','Equal chronology','Rudin']);
catalogue.events.click({target:{closest(){return {dataset:{cardArea:'convex-geometry'}};}}});
assert.deepEqual(visible(),['New geometry','Old geometry','Equal chronology']);
assert.equal(filters[2].focused,true);
assert.equal(empty.hidden,true);
console.log('PASS: order, tie stability, unrated, dates, accent-insensitive search, combined filter, card tags, URL and empty state.');

