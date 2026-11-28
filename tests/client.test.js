const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const M=require('../jalert/client.js');
const articles=[
 {title:'Math fixture',doi:'10.0000/a',url:'https://example.test/a',journal:'Synthese',jabbr:'Synthese',topics:['AI4MATH','人工智能哲学'],topic:'AI4MATH',reportDate:'2026-10-01',pubdate:'2026-09-01',abstract:'Formal proof',authors:['A']},
 {title:'Ethics fixture',doi:'10.0000/b',url:'https://example.test/b',journal:'Philosophy & Technology',topics:['科技伦理'],topic:'科技伦理',reportDate:'2026-11-01',abstract:'Privacy',authors:['B']},
 {title:'Chinese fixture',url:'https://example.test/c',journal:'自然辩证法通讯',topics:['AI4MATH'],topic:'AI4MATH',reportDate:'2026-11-02',abstract:'AI辅助科研',authors:['甲']}
];
const defaults={topic:'all',journals:null,month:'all',q:'',sort:'date',view:'library'};
test('journal OR selection intersects month/topic/search; none differs from all',()=>{
 assert.equal(M.select(articles,defaults,{}).length,3);
 assert.equal(M.select(articles,{...defaults,journals:['Synthese']},{}).length,1);
 assert.equal(M.select(articles,{...defaults,journals:['Synthese','自然辩证法通讯']},{}).length,2);
 assert.equal(M.select(articles,{...defaults,journals:[]},{}).length,0);
 const found=M.select(articles,{...defaults,journals:['Synthese','自然辩证法通讯'],month:'2026-11',topic:'AI4MATH',q:'辅助科研'},{});
 assert.deepEqual(found.map(a=>a.title),['Chinese fixture']);
 assert.equal(M.month(articles[0]),'2026-10'); // publication month is September
});
test('favorite key, backup roundtrip, unsafe URL removal, old snapshots retained',()=>{
 assert.equal(M.key(articles[0]),M.key({...articles[0],doi:'https://doi.org/10.0000/A',title:'changed title'}));
 const saved={};saved[M.key(articles[0])]=M.snapshot(articles[0],'2026-11-03T00:00:00Z');
 const restored=M.decode(M.encode(saved));
 assert.equal(restored[M.key(articles[0])].abstract,'Formal proof');
 assert.equal(M.select(M.merge([],restored),{...defaults,view:'favorites'},restored).length,1);
 assert.equal(M.safeURL('javascript:alert(1)'), '');
 assert.equal(M.snapshot({...articles[0],url:'javascript:alert(1)'}).url,'');
 assert.throws(()=>M.decode('{"version":1,"articles":[{}]}'));
});

// Minimal DOM harness exercises real event wiring, not visual browser layout.
function boot(storage=new Map(),hash='') {
 const nodes=new Map(),events={},winEvents={};
 function node(id) {if(!nodes.has(id))nodes.set(id,{id,innerHTML:'',textContent:'',value:'',hidden:false,style:{},dataset:{},
   classList:{toggle(){},add(){},remove(){}},focus(){},getAttribute(name){return this[name];},
   querySelectorAll(){return this.checkedNodes||[];}});return nodes.get(id);}
 node('DATA').textContent=JSON.stringify({articles,journals:['Synthese','Philosophy & Technology','自然辩证法通讯'],topics:['AI4MATH','人工智能哲学','科技伦理'],topicTheme:{AI4MATH:'ai4math','科技伦理':'ethics'}});
 const location={pathname:'/site/index.html',hash};
 const window={addEventListener(name,fn){winEvents[name]=fn;}};
 const context={window,location,document:{getElementById:node,body:{style:{}},addEventListener(name,fn){events[name]=fn;},createElement(){return {click(){}};}},
   localStorage:{getItem(k){return storage.get(k)||null;},setItem(k,v){storage.set(k,v);}},URL,Blob,Map,Set,console,setTimeout,navigator:{}};
 vm.runInNewContext(fs.readFileSync(require.resolve('../jalert/client.js'),'utf8'),context);
 return {node,events,winEvents,storage,location};
}
test('real UI events select journals and months and toggle favorites without opening modal',()=>{
 const b=boot();
 b.node('journals').checkedNodes=[{value:'Synthese'},{value:'自然辩证法通讯'}];b.node('journals').onchange();
 assert.match(b.node('wall-wrap').innerHTML,/Math fixture/);assert.doesNotMatch(b.node('wall-wrap').innerHTML,/Ethics fixture/);
 b.node('month').onchange({target:{value:'2026-11'}});
 assert.doesNotMatch(b.node('wall-wrap').innerHTML,/Math fixture/);assert.match(b.node('wall-wrap').innerHTML,/Chinese fixture/);
 b.node('reset').onclick();
 const starEvent={target:{closest(){return {dataset:{star:encodeURIComponent(M.key(articles[0]))}};}},preventDefault(){},stopPropagation(){}};
 b.events.click(starEvent);assert.equal(b.node('fav-count').textContent,1);
 assert.equal(b.node('mask').style.overflow,undefined);
 const again=boot(b.storage,'#favorites');assert.match(again.node('wall-wrap').innerHTML,/Math fixture/);assert.doesNotMatch(again.node('wall-wrap').innerHTML,/Ethics fixture/);
 again.events.click(starEvent);assert.equal(again.node('fav-count').textContent,0);assert.match(again.node('wall-wrap').innerHTML,/还没有收藏/);
});
test('AI4MATH route and corrupted storage warning',()=>{
 const b=boot(new Map(),'#ai4math');assert.match(b.node('wall-wrap').innerHTML,/Math fixture/);assert.doesNotMatch(b.node('wall-wrap').innerHTML,/Ethics fixture/);
 const broken=new Map([['sciphil:favorites:v1:/site/','not JSON']]);
 const c=boot(broken,'#favorites');assert.match(c.node('notice').textContent,/无法读取/);assert.equal(broken.values().next().value,'not JSON');
});
