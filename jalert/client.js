/* Pure data operations are also exercised by node tests without a browser. */
(function(root) {
  'use strict';
  function key(a) {
    var doi = String(a.doi || '').trim().replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, '').toLowerCase();
    if (doi) return 'doi:' + doi;
    if (a.url) return 'url:' + String(a.url).split('#')[0];
    return 'title:' + String(a.journal || '').trim().toLowerCase() + ':' + String(a.title || '').trim().toLowerCase();
  }
  function safeURL(value) {
    try { var u = new URL(value); return /^https?:$/.test(u.protocol) ? u.href : ''; } catch (_) { return ''; }
  }
  function topics(a) { return Array.isArray(a.topics) && a.topics.length ? a.topics : [a.topic || '其他']; }
  function month(a) { var d = String(a.reportDate || ''); return /^\d{4}-\d{2}-\d{2}$/.test(d) ? d.slice(0,7) : ''; }
  function select(articles, state, favorites) {
    var list = articles.filter(function(a) {
      if (state.topic !== 'all' && topics(a).indexOf(state.topic) < 0) return false;
      if (state.journals !== null && state.journals.indexOf(a.journal) < 0) return false;
      if (state.month !== 'all' && month(a) !== state.month) return false;
      if (state.view === 'favorites' && !favorites[key(a)]) return false;
      var hay = [a.title, a.abstract, (a.authors || []).join(' '), a.journal, a.doi].join(' ').toLowerCase();
      return !state.q || hay.indexOf(state.q.toLowerCase()) >= 0;
    });
    return list.sort(function(a,b) {
      if (state.sort === 'journal') { var j = a.journal.localeCompare(b.journal); if (j) return j; }
      return String(b.reportDate || '').localeCompare(String(a.reportDate || '')) || String(b.pubdate || '').localeCompare(String(a.pubdate || '')) || a.title.localeCompare(b.title);
    });
  }
  function snapshot(a, savedAt) {
    if (!a || typeof a.title !== 'string' || !a.title.trim()) throw new Error('收藏条目缺少标题');
    function str(v) { return typeof v === 'string' ? v : ''; }
    var result = {title:a.title, doi:str(a.doi), url:safeURL(a.url), journal:str(a.journal),
      jabbr:str(a.jabbr) || str(a.journal), pubdate:str(a.pubdate), reportDate:str(a.reportDate),
      abstract:str(a.abstract), authors:Array.isArray(a.authors) ? a.authors.filter(function(s){return typeof s==='string';}) : [],
      topics:topics(a).filter(function(s){return typeof s==='string';}), authorMore:!!a.authorMore,
      matchWhere:str(a.matchWhere), savedAt:savedAt || str(a.savedAt) || new Date().toISOString()};
    result.topic = result.topics[0] || '其他';
    return result;
  }
  function decode(text) {
    var data = JSON.parse(text);
    if (!data || data.version !== 1 || !Array.isArray(data.articles)) throw new Error('这不是支持的收藏备份文件');
    var result = Object.create(null);
    data.articles.forEach(function(a) { var s = snapshot(a); result[key(s)] = s; });
    return result;
  }
  function encode(favorites) { return JSON.stringify({version:1,articles:Object.keys(favorites).map(function(k){return snapshot(favorites[k]);})},null,2); }
  function merge(current, favorites) {
    var result = new Map();
    Object.keys(favorites).forEach(function(k){result.set(k, favorites[k]);});
    current.forEach(function(a){result.set(key(a), a);});
    return Array.from(result.values());
  }
  var model = {key:key,safeURL:safeURL,topics:topics,month:month,select:select,snapshot:snapshot,decode:decode,encode:encode,merge:merge};
  if (typeof module !== 'undefined' && module.exports) module.exports = model;
  root.SciPhil = model;
})(typeof window !== 'undefined' ? window : globalThis);

if (typeof document !== 'undefined') (function() {
  'use strict';
  var M = window.SciPhil, D = JSON.parse(document.getElementById('DATA').textContent);
  var favorites = Object.create(null), storageOK = true, corrupt = false;
  var storageKey = 'sciphil:favorites:v1:' + location.pathname.replace(/[^/]*$/, '');
  var state = {view:'library',topic:'all',journals:null,month:'all',q:'',sort:'topic'};
  var activeKey = '', lookup = new Map();
  function el(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];}); }
  function toast(s) { el('notice').textContent=s; el('notice').hidden=false; }
  try { var raw=localStorage.getItem(storageKey); if(raw) favorites=M.decode(raw); }
  catch(e) { storageOK=false; corrupt=true; toast('收藏无法读取，原存储未被覆盖。可导入备份；新收藏暂存于本次页面。'); }
  function save() {
    if(corrupt) return;
    try { localStorage.setItem(storageKey,M.encode(favorites)); storageOK=true; }
    catch(e) { storageOK=false; toast('浏览器无法持久保存收藏，目前只保存在本次页面。请立即导出备份。'); }
  }
  function universe() { return state.view==='favorites' ? M.merge(D.articles,favorites) : D.articles; }
  function topicColor(a) { return D.topicTheme[a.topic] || 'other'; }
  function star(a, extra) {
    var on=!!favorites[M.key(a)];
    return '<button type="button" class="favorite '+(on?'saved ':'')+(extra||'')+'" data-star="'+esc(encodeURIComponent(M.key(a)))+'" aria-pressed="'+on+'" aria-label="'+(on?'取消收藏':'收藏')+' '+esc(a.title)+'">'+(on?'★ 已收藏':'☆ 收藏')+'</button>';
  }
  function toggle(k) {
    var a=lookup.get(k); if(!a) return;
    if(favorites[k]) delete favorites[k]; else favorites[k]=M.snapshot(a,new Date().toISOString());
    save(); render();
    if(activeKey) { if(lookup.has(activeKey)) openModal(activeKey); else closeModal(); }
  }
  function controls() {
    var all=M.merge(D.articles,favorites), journals=(D.journals||[]).slice();
    all.forEach(function(a){if(a.journal && journals.indexOf(a.journal)<0)journals.push(a.journal);});
    el('journals').innerHTML=journals.map(function(j){
      var checked=state.journals===null || state.journals.indexOf(j)>=0;
      return '<label class="journal-choice"><input type="checkbox" value="'+esc(j)+'" '+(checked?'checked':'')+'>'+esc(j)+'</label>';
    }).join('');
    var months=Array.from(new Set(all.map(M.month).filter(Boolean))).sort().reverse();
    el('month').innerHTML='<option value="all">全部更新月份</option>'+months.map(function(m){return '<option value="'+m+'">'+m.replace('-','年')+'月</option>';}).join('');
    el('month').value=state.month;
    if(el('month').value!==state.month) {state.month='all';el('month').value='all';}
    el('journal-summary').textContent=state.journals===null?'全部期刊（可多选）':'已选 '+state.journals.length+' 本期刊';
    var topics=D.topics.slice();
    all.forEach(function(a){M.topics(a).forEach(function(t){if(topics.indexOf(t)<0)topics.push(t);});});
    var base=universe();
    el('tabs').innerHTML=['all'].concat(topics).map(function(t){
      var count=base.filter(function(a){return (state.view!=='favorites'||favorites[M.key(a)])&&(t==='all'||M.topics(a).indexOf(t)>=0);}).length;
      return '<button type="button" class="tab '+(state.topic===t?'on':'')+'" data-topic="'+esc(t)+'">'+esc(t==='all'?'全部主题':t)+' <span class="n">'+count+'</span></button>';
    }).join('');
  }
  function card(a) {
    var key=encodeURIComponent(M.key(a)), color=topicColor(a);
    var tags=M.topics(a).map(function(t){return '<span class="tag">'+esc(t)+'</span>';}).join('');
    var abstract=a.abstract ? esc(a.abstract.slice(0,200))+(a.abstract.length>200?'…':'') : '数据源未提供摘要，可打开原文查看。';
    return '<article class="card t-'+color+'" tabindex="0" data-key="'+esc(key)+'">'
      +'<div class="cover"><span class="tp">'+esc(a.topic)+'</span>'+star(a,'cover-star')+'<div class="jr">'+esc(a.jabbr||a.journal)+'</div></div>'
      +'<div class="body"><h3 class="title">'+esc(a.title)+'</h3><p class="excerpt">'+abstract+'</p><div class="tagrow">'+tags+'</div></div>'
      +'<div class="foot"><span class="au">'+esc((a.authors||[]).join('、')||'作者信息未提供')+'</span><span class="dt">收录 '+esc(a.reportDate||'未知')+'</span></div></article>';
  }
  function render() {
    var all=M.merge(D.articles,favorites);lookup=new Map(all.map(function(a){return [M.key(a),a];}));
    controls();
    var list=M.select(universe(),state,favorites), favoriteCount=Object.keys(favorites).length;
    el('fav-count').textContent=favoriteCount;
    el('page-title').textContent=state.view==='favorites'?'我的收藏':state.topic==='AI4MATH'?'AI4MATH 专区':'科哲文献雷达';
    el('favorites-help').hidden=state.view!=='favorites';
    el('nav-all').classList.toggle('on',state.view==='library'&&state.topic!=='AI4MATH');
    el('nav-ai').classList.toggle('on',state.view==='library'&&state.topic==='AI4MATH');
    el('nav-favorites').classList.toggle('on',state.view==='favorites');
    el('count').textContent='当前 '+list.length+' 篇 · '+(state.view==='favorites'?'收藏总数 '+favoriteCount:'文献总数 '+D.articles.length);
    el('color-legend').innerHTML=D.topics.map(function(t){var k=D.topicTheme[t]||'other';return '<span style="display:inline-flex;align-items:center;margin:4px 16px 4px 0"><i style="width:14px;height:14px;margin-right:6px;border-radius:4px;background:var(--'+k+'-b)"></i>'+esc(t)+'</span>';}).join('');
    if(!list.length) {
      var text=state.view==='favorites' && !favoriteCount ? '还没有收藏。点击论文卡片右上角的“☆ 收藏”，即可加入这里。' : D.articles.length||favoriteCount ? '没有符合当前期刊、月份和主题条件的论文。可点击“清除筛选”。' : '尚未载入论文。运行 update.command 后会显示真实文章。';
      el('wall-wrap').innerHTML='<p class="empty">'+text+'</p>';return;
    }
    if(state.sort==='topic'&&state.topic==='all') {
      var topics=D.topics.slice();
      list.forEach(function(a){if(topics.indexOf(a.topic)<0)topics.push(a.topic);});
      el('wall-wrap').innerHTML=topics.map(function(t){var group=list.filter(function(a){return a.topic===t;});
        return group.length?'<section><div class="grouphead"><h2>'+esc(t)+(t==='AI4MATH'?' · 重点关注':'')+'</h2><span>'+group.length+' 篇</span></div><div class="wall">'+group.map(card).join('')+'</div></section>':'';
      }).join('');
    } else el('wall-wrap').innerHTML='<div class="wall">'+list.map(card).join('')+'</div>';
  }
  function openModal(k) {
    var a=lookup.get(k);if(!a)return;activeKey=k;
    var color=topicColor(a), url=M.safeURL(a.url), doiURL=a.doi?M.safeURL('https://doi.org/'+a.doi):'';
    el('modal').innerHTML='<div class="mhead" style="background:linear-gradient(135deg,var(--'+color+'-a),var(--'+color+'-b))"><button type="button" id="mclose" class="mclose" aria-label="关闭详情">×</button>'
      +'<div class="mj">'+esc(a.journal)+'</div><h3 id="modal-title">'+esc(a.title)+'</h3></div><div class="mbody">'
      +'<div class="tagrow">'+M.topics(a).map(function(t){return '<span class="tag">'+esc(t)+'</span>';}).join('')+'</div>'
      +'<p class="kv">出版日期：'+esc(a.pubdate||'未知')+' · 本站收录：'+esc(a.reportDate||'未知')+'</p>'
      +'<h4>摘要</h4><p class="abs">'+esc(a.abstract||'数据源未提供摘要。')+'</p><h4>作者</h4><p class="authors">'+esc((a.authors||[]).join('、')||'作者信息未提供')+'</p>'
      +(a.matchWhere?'<p class="kv">分类依据：'+esc(a.matchWhere)+'</p>':'')
      +(a.doi?'<p class="kv">DOI：'+esc(a.doi)+'</p>':'')+'<div class="linkrow">'
      +(url?'<a class="btn pri" href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">打开原文</a>':'')
      +(doiURL?'<a class="btn" href="'+esc(doiURL)+'" target="_blank" rel="noopener noreferrer">DOI 链接</a>':'')
      +star(a)+'<button type="button" class="btn" id="copy-link">复制链接</button></div></div>';
    el('mask').classList.add('on');document.body.style.overflow='hidden';el('mclose').onclick=closeModal;
    el('mclose').focus();
    el('copy-link').onclick=function(){var text=doiURL||url;if(navigator.clipboard&&text)navigator.clipboard.writeText(text).then(function(){toast('链接已复制');},function(){toast('复制失败，请手动复制原文链接');});else toast(text||'无可复制链接');};
  }
  function closeModal(){el('mask').classList.remove('on');document.body.style.overflow='';activeKey='';}
  function reset(){state.topic='all';state.journals=null;state.month='all';state.q='';el('q').value='';}
  function route(){reset();state.view=location.hash==='#favorites'?'favorites':'library';if(location.hash==='#ai4math')state.topic='AI4MATH';render();}
  el('tabs').onclick=function(e){var b=e.target.closest('[data-topic]');if(b){state.topic=b.dataset.topic;render();}};
  el('journals').onchange=function(){state.journals=Array.from(el('journals').querySelectorAll('input:checked')).map(function(i){return i.value;});render();};
  el('all-journals').onclick=function(){state.journals=null;render();};
  el('no-journals').onclick=function(){state.journals=[];render();};
  el('month').onchange=function(e){state.month=e.target.value;render();};
  el('q').oninput=function(e){state.q=e.target.value.trim();render();};
  el('sort').onchange=function(e){state.sort=e.target.value;render();};
  el('reset').onclick=function(){reset();render();};
  el('mask').onclick=function(e){if(e.target===el('mask'))closeModal();};
  document.addEventListener('click',function(e){var b=e.target.closest('[data-star]');if(b){e.preventDefault();e.stopPropagation();toggle(decodeURIComponent(b.dataset.star));}});
  el('wall-wrap').onclick=function(e){if(e.target.closest('[data-star]'))return;var c=e.target.closest('[data-key]');if(c)openModal(decodeURIComponent(c.dataset.key));};
  el('wall-wrap').onkeydown=function(e){if(e.key==='Enter'&&e.target.matches('article[data-key]')){e.preventDefault();openModal(decodeURIComponent(e.target.dataset.key));}};
  document.addEventListener('keydown',function(e){if(e.key==='Escape')closeModal();
    if(e.key==='Tab'&&activeKey){var nodes=el('modal').querySelectorAll('a[href],button'),first=nodes[0],last=nodes[nodes.length-1];
      if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}}
  });
  el('export').onclick=function(){var blob=new Blob([M.encode(favorites)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='sciphil-favorites-'+new Date().toISOString().slice(0,10)+'.json';a.click();setTimeout(function(){URL.revokeObjectURL(url);},1000);};
  el('import').onchange=function(e){var file=e.target.files[0];if(!file)return;file.text().then(function(text){
    var incoming=M.decode(text);Object.keys(incoming).forEach(function(k){if(!favorites[k])favorites[k]=incoming[k];});save();render();toast('已合并导入 '+Object.keys(incoming).length+' 条收藏。'+(!storageOK?'请导出备份，当前浏览器未持久保存。':''));
  }).catch(function(err){toast('导入失败：'+err.message);});e.target.value='';};
  window.addEventListener('hashchange',route);
  ['nav-all','nav-ai','nav-favorites'].forEach(function(id){el(id).onclick=function(){if(location.hash===this.getAttribute('href'))route();};});
  window.addEventListener('storage',function(e){if(e.key===storageKey){try{favorites=e.newValue?M.decode(e.newValue):Object.create(null);render();}catch(_){toast('其他标签页的收藏数据无法读取');}}});
  route();
})();
