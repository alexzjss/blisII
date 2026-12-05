import { seed, TODAY, STORAGE_KEY, sourceText } from './data.js';

const $ = (s, parent=document) => parent.querySelector(s);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const uid = () => crypto.randomUUID();
let storageAvailable = true;
let db;
try { const saved = JSON.parse(localStorage.getItem(STORAGE_KEY)); db = saved?.version === 1 && Array.isArray(saved.contracts) ? saved : seed(); }
catch { db = seed(); storageAvailable = false; }
let ui = {role:'lawyer',company:'horizonte',search:'',filter:'all',stage:'',chatContract:'alfa',menu:false,selectedQuestion:null,calendarMonth:TODAY.slice(0,7),calendarDay:TODAY,theme:'light',q:{}};
try { ui.theme=localStorage.getItem('klaus-theme')==='dark'?'dark':'light'; } catch {}
// Accessibility preferences, applied to <html> and kept in this browser.
const a11yDefaults={text:'md',contrast:false,motion:false,links:false};
try { ui.a11y={...a11yDefaults,...JSON.parse(localStorage.getItem('klaus-a11y')||'{}')}; } catch { ui.a11y={...a11yDefaults}; }
function applyA11y() {
  const root=document.documentElement, a=ui.a11y;
  root.dataset.text=a.text;
  a.contrast?root.dataset.contrast='':delete root.dataset.contrast;
  a.motion?root.dataset.motion='reduce':delete root.dataset.motion;
  a.links?root.dataset.links='':delete root.dataset.links;
  try { localStorage.setItem('klaus-a11y',JSON.stringify(a)); } catch {}
}
applyA11y();
function announce(text) { const el=$('#sr-status'); if(!el) return; el.textContent=''; setTimeout(()=>{el.textContent=text;},60); }
const roleNames = {lawyer:'Advogado',client:'Empresa',admin:'Administração'};
const people = {lawyer:['Marina Costa','Advogada responsável','MC'],client:['Rafael Lima','Horizonte Tecnologia','RL'],admin:['Alex Almeida','Administrador do escritório','AA']};
// Icons are split into named parts (class="p-…") so each one can move in its own way on hover.
const iconPaths = {
  grid:'<rect class="p-a" x="3" y="3" width="7" height="7" rx="1.5"/><rect class="p-b" x="14" y="3" width="7" height="7" rx="1.5"/><rect class="p-d" x="3" y="14" width="7" height="7" rx="1.5"/><rect class="p-c" x="14" y="14" width="7" height="7" rx="1.5"/>',
  home:'<path class="p-roof" d="m3 11 9-8 9 8"/><path d="M5 10v11h14V10"/><path class="p-door" d="M9 21v-7h6v7"/>',
  moon:'<path class="p-moon" d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/><path class="p-star" d="M17 3v3M15.5 4.5h3"/>',
  link:'<g transform="translate(1 0) scale(.9)"><path class="p-left" d="M8 16l-2 2a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0"/><path class="p-mid" d="m10 13 4-4"/><path class="p-right" d="M16 8l2-2a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0"/></g>',
  shield:'<path class="p-shield" d="m12 3 8 3v6c0 5-4 8-8 10-4-2-8-5-8-10V6z"/><path class="p-check" d="M8 12l3 3 5-6"/>',
  building:'<path class="p-tower" d="M4 21V5l8-2v18M12 8h8v13M2 21h20"/><path class="p-w1" d="M7 7h2"/><path class="p-w2" d="M7 11h2"/><path class="p-w3" d="M7 15h2"/><path class="p-w4" d="M15 12h2"/><path class="p-w5" d="M15 16h2"/>',
  file:'<path class="p-page" d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path class="p-fold" d="M14 2v6h6"/><path class="p-l1" d="M8 12h8"/><path class="p-l2" d="M8 16h6"/>',
  check:'<path class="p-check" d="m5 12 4 4L19 6"/>',
  review:'<path d="M9 3H5a2 2 0 0 0-2 2v15h15v-4M9 3v4h6V3z"/><path class="p-pencil" d="M14 14l6-6 2 2-6 6-3 1z"/>',
  calendar:'<g class="p-cal"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 11h18"/></g><path class="p-rings" d="M16 3v4M8 3v4"/><path class="p-d1" d="M8 15h2"/><path class="p-d2" d="M14 15h2"/>',
  spark:'<path class="p-star" d="m12 3 2.7 6.3L21 12l-6.3 2.7L12 21l-2.7-6.3L3 12l6.3-2.7z"/><path class="p-glint" d="M20 2v4M18 4h4"/>',
  chat:'<path class="p-bubble" d="M21 11a8 8 0 0 1-8 8H7l-5 3 2-6a8 8 0 1 1 17-5z"/><path class="p-l1" d="M8 10h8"/><path class="p-l2" d="M8 14h5"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path class="p-hands" d="M12 7v5l3 2"/>',
  users:'<g class="p-front"><circle cx="9" cy="8" r="3"/><path d="M3 21v-3a6 6 0 0 1 12 0v3"/></g><g class="p-back"><path d="M16 5a3 3 0 0 1 0 6M18 15a5 5 0 0 1 3 5"/></g>',
  settings:'<path class="p-gear" d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle class="p-hub" cx="12" cy="12" r="3"/>',
  search:'<circle class="p-lens" cx="10.5" cy="10.5" r="6.5"/><path class="p-handle" d="m16 16 5 5"/>',
  arrow:'<path class="p-arrow" d="M4 12h16m-6-6 6 6-6 6"/>',
  chevron:'<path class="p-chev" d="m9 5 7 7-7 7"/>',
  down:'<path class="p-down" d="m6 9 6 6 6-6"/>',
  plus:'<path class="p-plus" d="M12 5v14M5 12h14"/>',
  bell:'<path class="p-bell" d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 10h18c0-3-3-3-3-10"/><path class="p-clapper" d="M9 21h6"/>',
  external:'<path d="M10 3H4v17h17v-6"/><path class="p-out" d="M14 3h7v7M21 3 11 13"/>',
  lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path class="p-shackle" d="M8 10V6a4 4 0 0 1 8 0v4"/><path class="p-key" d="M12 14v3"/>',
  alert:'<path class="p-tri" d="m12 3 10 18H2z"/><path class="p-mark" d="M12 9v5M12 17h.01"/>',
  upload:'<path class="p-up" d="M12 16V3m-5 5 5-5 5 5"/><path d="M4 15v6h16v-6"/>',
  close:'<path class="p-x" d="m6 6 12 12M18 6 6 18"/>',
  eye:'<g class="p-lid"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7S2 12 2 12z"/><circle class="p-pupil" cx="12" cy="12" r="3"/></g>',
  back:'<path class="p-back" d="M20 12H4m6-6-6 6 6 6"/>',
  send:'<path class="p-plane" d="m22 2-7 20-4-9-9-4zM22 2 11 13"/>',
  reset:'<path class="p-spin" d="M3 10a9 9 0 1 1 1 8M3 3v7h7"/>',
  book:'<path d="M12 5c-3-3-7-3-10-2v16c3-1 7-1 10 2"/><path class="p-leaf" d="M12 5c3-3 7-3 10-2v16c-3-1-7-1-10 2z"/>',
  menu:'<path class="p-m1" d="M3 6h18"/><path class="p-m2" d="M3 12h18"/><path class="p-m3" d="M3 18h18"/>',
  access:'<circle cx="12" cy="12" r="9.5"/><circle class="p-head" cx="12" cy="7.3" r="1.3"/><path class="p-arms" d="M7.6 10.1 12 10.9l4.4-.8"/><path class="p-legs" d="M12 10.9v3.3l-2.3 3.9M12 14.2l2.3 3.9"/>',
  logout:'<path d="M9 3H3v18h6"/><path class="p-exit" d="M9 12h12m-4-4 4 4-4 4"/>'
};
// pathLength="1" lets CSS redraw any icon stroke (ink-draw) without measuring paths.
const iconCache = {};
function icon(name, cls='') {
  const key = iconPaths[name] ? name : 'file';
  iconCache[key] ??= iconPaths[key].replace(/<(path|circle|rect) /g, '<$1 pathLength="1" ');
  return `<svg class="icon i-${key} ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${iconCache[key]}</svg>`;
}
function save() { try { localStorage.setItem(STORAGE_KEY, JSON.stringify(db)); } catch { storageAvailable=false; toast('Sem persistência no navegador. As alterações duram somente nesta sessão.'); } }
function toast(text) { $('#toast').textContent=text; $('#toast').classList.add('visible'); clearTimeout(toast.timer); toast.timer=setTimeout(()=>$('#toast').classList.remove('visible'),4200); }
function date(v) { return v ? new Intl.DateTimeFormat('pt-BR',{timeZone:'UTC'}).format(new Date(v+'T12:00:00Z')) : 'Não identificada'; }
function shortDate(v) { return new Intl.DateTimeFormat('pt-BR',{day:'2-digit',month:'short',timeZone:'UTC'}).format(new Date(v+'T12:00:00Z')).replace('.',''); }
function monthLabel(v) { return new Intl.DateTimeFormat('pt-BR',{month:'short',timeZone:'UTC'}).format(new Date(v+'T12:00:00Z')).replace('.',''); }
function company() { return db.companies.find(c=>c.id === ui.company) || db.companies[0]; }
function lawyer() { return ui.role==='lawyer'; }
function allowed(c) { return c && ui.role!=='admin' && c.company===ui.company && (ui.role!=='client' || c.shared); }
function contracts() { return db.contracts.filter(c=>c.company===ui.company && !c.archived && (ui.role!=='client'||c.shared)); }
function pending(c) { return ['pending','reviewed'].includes(c.amendment) || (!c.published&&!c.gap); }
function amendmentPending(c) { return ['pending','reviewed'].includes(c.amendment); }
function blocked(c) { return ui.role==='client' && (!c.published || pending(c)); }
function currentNotice(c) { return lawyer() && ['pending','reviewed'].includes(c.amendment) ? 60 : c.notice; }
function deadline(c) {
  if (!c.auto || c.gap || pending(c) || !c.published || c.notice==null || !c.end) return null;
  const d=new Date(c.end+'T12:00:00Z'); d.setUTCDate(d.getUTCDate()-c.notice); return d.toISOString().slice(0,10);
}
function remaining(d) { return Math.round((new Date(d+'T12:00:00Z')-new Date(TODAY+'T12:00:00Z'))/86400000); }
function status(c) {
  if(c.archived) return ['Arquivado','neutral'];
  if(c.error) return ['Erro de processamento','red'];
  if(pending(c)) return ['Em revisão','amber'];
  if(c.gap) return [ui.role==='client'&&!c.published?'Em revisão':'Lacuna documental','amber'];
  if(!c.published) return ['Não publicado','neutral'];
  return ['Publicado','green'];
}
function badge(text,tone='neutral') { return `<span class="badge ${tone}"><span class="badge-dot"></span>${esc(text)}</span>`; }
function avatar(c,sm=false) { return `<span class="supplier-icon ${sm?'sm':''}" style="background:${c.color||'#e3ebe5'}">${esc(c.initials || c.name?.slice(0,2).toUpperCase() || 'CT')}</span>`; }
function button(label,action,kind='secondary',ico='',id='',extra='') { return `<button class="btn ${kind}" data-action="${action}" ${id?`data-id="${esc(id)}"`:''} ${extra}>${ico?icon(ico):''}${label}</button>`; }
function event(title,description,c,shared=false) { db.events.unshift({id:uid(),company:c?.company||ui.company,contract:c?.id||null,title,description,author:people[ui.role][0],date:TODAY,shared}); }
function route() { const parts=(location.hash||'#/dashboard').replace('#/','').split('/'); return {page:parts[0],id:parts[1],tab:parts[2]||'summary'}; }
function navigate(page) { ui.menu=false; if(location.hash===`#/${page}`) render('page'); else location.hash=`#/${page}`; }
function pageHeader(eyebrow,title,desc,actions='') { return `<div class="page-heading"><div><div class="eyebrow">${eyebrow}</div><h1>${title}</h1><p>${desc}</p></div><div class="heading-actions">${actions}</div></div>`; }
function empty(title,desc,ico='file',action='') { return `<div class="empty-state">${icon(ico)}<h3>${title}</h3><p>${desc}</p>${action}</div>`; }
function sourceButton(c,type='renewal',label='Ver evidência') { return `<button class="text-btn" data-action="source" data-id="${esc(c.id)}" data-type="${type}">${icon('file')}${label}${icon('external')}</button>`; }
function noticeDisplay(c) {
  if(blocked(c)) return '<span class="muted">Aguardando revisão</span>';
  if(c.hasDocument===false || c.auto==null) return '<span class="muted">Não analisado</span>';
  if(c.gap) return '<span class="muted">Não determinado</span>';
  if(!c.auto) return '<span class="muted">Não se aplica</span>';
  return `<strong>${currentNotice(c)} dias</strong>${pending(c)?'<span class="cell-sub amber-text">Preliminar</span>':'<span class="cell-sub">antes do fim da vigência</span>'}`;
}
function filtered(list) {
  const query=ui.search.toLocaleLowerCase('pt-BR');
  return list.filter(c=>!ui.stage||c.stage===ui.stage).filter(c=>`${c.supplier} ${c.title} ${c.code}`.toLocaleLowerCase('pt-BR').includes(query))
    .filter(c=>ui.filter==='all'||(ui.filter==='pending'&&(pending(c)||c.gap||!c.published))||(ui.filter==='published'&&c.published&&!pending(c)&&!c.gap)||(ui.filter==='auto'&&c.auto&&!blocked(c)));
}
// Lists are shown as cards (max. 4 per row) with their own search field.
// lists[key]() re-renders only the grid while typing, so the field keeps focus.
const lists={};
function matches(key,text) { const q=(ui.q[key]||'').trim().toLocaleLowerCase('pt-BR'); return !q||text.toLocaleLowerCase('pt-BR').includes(q); }
function listSearch(key,placeholder) { return `<label class="search-box">${icon('search')}<input type="search" data-search="${key}" placeholder="${placeholder}" value="${esc(ui.q[key]||'')}" aria-label="${placeholder}" autocomplete="off"></label>`; }
function noResults() { return empty('Nada encontrado','Tente outro termo de busca.','search'); }
function listBar(title,count,key,placeholder,sub='',extra='') { return `<div class="list-bar"><div><h2>${title} <span class="count">${count}</span></h2>${sub?`<p>${sub}</p>`:''}</div><div class="heading-actions">${listSearch(key,placeholder)}${extra}</div></div>`; }
function fact(label,value) { return `<div><dt>${label}</dt><dd>${value}</dd></div>`; }
function recordGrid(items,card,emptyTitle,emptyDesc,ico='search') { return items.length?`<div class="record-grid">${items.map(card).join('')}</div>`:empty(emptyTitle,emptyDesc,ico); }
function renewalLabel(c) { return blocked(c)||c.gap||c.hasDocument===false||c.auto==null?'<span class="muted">Em análise</span>':c.auto?'<span class="auto-label">'+icon('reset')+'Automática</span>':'Expressa'; }
function contractCard(c) {
  return `<article class="record-card"><header class="record-head">${avatar(c)}<div class="record-title"><a class="supplier-link record-link" href="#/contract/${c.id}" aria-label="Abrir contrato ${esc(c.supplier)}"><strong>${esc(c.supplier)}</strong></a><span class="cell-sub">${esc(c.code)} · ${esc(c.category)}</span></div></header>
    <div class="record-status">${badge(...status(c))}</div>
    <dl class="record-facts">${fact('Renovação',renewalLabel(c))}${fact('Aviso prévio',noticeDisplay(c))}${fact('Fim da vigência',date(c.end))}</dl>
    <footer class="record-foot"><span>Abrir contrato</span>${icon('arrow')}</footer></article>`;
}
function contractTable(list) { return recordGrid(list,contractCard,'Nenhum contrato encontrado','Tente outro termo ou altere os filtros.'); }
function contextSelect() {
  if(ui.role==='client') return `<div class="context-lock">${icon('building')}<span>${esc(company().name)}</span>${icon('lock')}</div>`;
  if(ui.role==='admin') return `<div class="context-lock">${icon('building')}<span>Escritório · Administração</span></div>`;
  return `<label class="context-select">${icon('building')}<select id="company-select" aria-label="Empresa cliente">${db.companies.map(c=>`<option value="${c.id}" ${c.id===ui.company?'selected':''}>${esc(c.name)}</option>`).join('')}</select></label>`;
}
// render(kind, after): every UI update goes through a view transition when the browser supports it.
// kind: 'state' (only named pills move), 'page' (main settles in), 'tab' (tab content), 'theme', 'menu'.
// `after` runs once the new DOM exists, because the transition applies the update asynchronously.
let activeTransition=null, arriveTimer=0;
function render(kind='state', after) {
  const root=document.documentElement;
  const update=()=>{
    clearTimeout(arriveTimer);
    if(kind==='page'){ root.dataset.arrive=''; arriveTimer=setTimeout(()=>delete root.dataset.arrive,1400); }
    else if(kind!=='theme') delete root.dataset.arrive;
    // Keep keyboard focus on the equivalent control after the DOM is rebuilt.
    const active=document.activeElement, inApp=active&&$('#app')?.contains(active);
    const focusKey=!inApp?null:active.id?`#${CSS.escape(active.id)}`:active.dataset.action?`[data-action="${active.dataset.action}"]${active.dataset.id!=null?`[data-id="${CSS.escape(active.dataset.id)}"]`:''}`:null;
    paint();
    if(focusKey&&!$('#modal').open) $(focusKey)?.focus({preventScroll:true});
    after?.();
  };
  if(!document.startViewTransition||!('ready' in root.dataset)||ui.a11y.motion){ root.dataset.ready=''; update(); return; }
  root.dataset.vt=kind;
  const t=document.startViewTransition(update);
  activeTransition=t;
  t.finished.finally(()=>{ if(activeTransition===t){ delete root.dataset.vt; activeTransition=null; } });
}
function paint() {
  document.documentElement.dataset.theme=ui.theme;
  const r=route();
  const nav=ui.role==='admin' ? [['dashboard','home','Início'],['clients','building','Empresas clientes'],['users','users','Usuários e acessos'],['settings','settings','Configurações']] :
    [['dashboard','home','Início'],['contracts','file','Contratos'],...(lawyer()?[['reviews','shield','Revisões e publicação'],['portal','users','Portal do cliente'],['clients','building','Meus clientes']]:[]),['sources','link','Fontes e evidências'],['deadlines','calendar','Prazos e avisos'],['questions','chat','Dúvidas'],['history','clock','Histórico'],['agent','spark','Perguntar ao Klaus']];
  const permitted=nav.some(n=>n[0]===r.page) || (r.page==='contract'&&ui.role!=='admin');
  const reviewCount=contracts().filter(c=>pending(c)||c.gap||!c.published).length;
  const person=people[ui.role];
  const pageLabel=r.page==='contract'?(db.contracts.find(c=>c.id===r.id)?.supplier||'Contrato'):(nav.find(n=>n[0]===r.page)?.[2]||'Klaus');
  document.title=`${pageLabel} · Klaus`;
  $('#app').innerHTML=`
  <aside class="sidebar ${ui.menu?'open':''}">
    <a class="brand" href="#/dashboard" aria-label="Klaus · início"><img src="/klaus-symbol.svg" alt="" width="44" height="34"><span>Klaus</span></a>
    <div class="workspace-label">ESCRITÓRIO DEMONSTRATIVO</div><div class="workspace-name"><span class="workspace-dot"></span>Costa & Associados${icon('down')}</div>
    <div class="nav-label">${ui.role==='client'?'PORTAL DA EMPRESA':ui.role==='admin'?'ADMINISTRAÇÃO':'ÁREA DE TRABALHO'}</div>
    <nav aria-label="Navegação principal">${nav.map(([page,ico,label])=>`<a href="#/${page}" ${r.page===page?'aria-current="page"':''} class="nav-item ${page==='agent'?'nav-klaus':''} ${r.page===page||(r.page==='contract'&&page==='contracts')?'active':''}">${icon(ico)}<span>${label}</span>${page==='reviews'&&reviewCount?`<span class="nav-count">${reviewCount}<span class="sr-only"> ${reviewCount===1?'pendência':'pendências'}</span></span>`:''}</a>`).join('')}</nav>
    <div class="sidebar-bottom"><div class="sidebar-tools">${ui.role!=='admin'?`<a href="#/deadlines" class="icon-btn" aria-label="Ver notificações e prazos">${icon('bell')}</a>`:''}<button class="icon-btn" data-action="theme" aria-label="${ui.theme==='light'?'Ativar modo noturno':'Ativar modo claro'}">${icon('moon')}</button><button class="icon-btn" data-action="guide" aria-label="Guia do protótipo">${icon('book')}</button><span class="sidebar-person">${person[0].split(' ')[0]}</span><button class="profile-avatar" data-action="profiles" aria-label="Alternar perfil da demonstração">${person[2]}</button></div><div class="sidebar-caption">${person[1]}</div></div>
  </aside>
  <div class="workspace">
    <div class="prototype-bar"><span><span class="live-dot"></span>PROTÓTIPO INTERATIVO <span class="prototype-detail">· Dados sintéticos · IA simulada</span></span><div class="role-switch" role="group" aria-label="Escolher perfil da demonstração">${Object.entries(roleNames).map(([key,label])=>`<button data-action="role" data-id="${key}" class="${ui.role===key?'selected':''}" aria-pressed="${ui.role===key}">${label}</button>`).join('')}</div><button class="demo-help" data-action="guide">${icon('book')} Guia do protótipo</button></div>
    <header class="topbar"><div class="topbar-left"><button class="icon-btn mobile-toggle" data-action="menu" aria-label="Abrir navegação">${icon('menu')}</button>${contextSelect()}</div><div class="topbar-right"><button class="a11y-btn" data-action="a11y" aria-label="Acessibilidade: tamanho do texto, contraste e animações" aria-haspopup="dialog">${icon('access')}<span aria-hidden="true">Acessibilidade</span></button><span class="topbar-date">${icon('calendar')}05 dez 2026</span>${ui.role!=='admin'?`<a class="icon-btn notification" href="#/deadlines" aria-label="Ver prazos e avisos">${icon('bell')}<i></i></a>`:''}<span class="top-avatar">${person[2]}</span></div></header>
    <main id="main" tabindex="-1">${!permitted?empty('Área não disponível neste perfil','Escolha uma opção no menu para continuar.','lock'):renderPage(r)}</main>
    <footer class="app-footer"><span>Dados sintéticos · Klaus · BLIS II</span><span>${storageAvailable?'Alterações salvas neste navegador':'Sem persistência'} <button data-action="reset">Restaurar demonstração</button></span></footer>
  </div>`;
  const cv=$('#brain'); if(cv) brain.attach(cv);
}
function renderPage(r) {
  if(r.page==='contract') return detailPage(r);
  if(r.page==='dashboard') return ui.role==='admin'?adminDashboard():dashboard();
  if(r.page==='contracts') return contractsPage();
  if(r.page==='reviews') return reviewsPage();
  if(r.page==='clients') return clientsPage();
  if(r.page==='users') return usersPage();
  if(r.page==='settings') return settingsPage();
  if(r.page==='deadlines') return deadlinesPage();
  if(r.page==='questions') return questionsPage();
  if(r.page==='history') return historyPage();
  if(r.page==='agent') return agentPage();
  if(r.page==='sources') return sourcesPage();
  if(r.page==='portal') return portalPage();
  return '';
}
function dashboard() {
  const list=contracts();
  const pend=list.filter(c=>pending(c)||c.gap||!c.published).length;
  const published=list.filter(c=>c.published&&!pending(c)&&!c.gap&&c.hasDocument!==false).length;
  const linked=list.filter(c=>c.hasDocument!==false).length;
  const complete=list.filter(c=>c.hasDocument!==false&&!c.gap).length;
  const questions=db.questions.filter(q=>q.company===ui.company);
  const openQuestions=questions.filter(q=>q.status==='Aberta').length;
  const events=db.events.filter(e=>e.company===ui.company&&(lawyer()||e.shared)).slice(0,3);
  const total=list.length;
  const pct=total?Math.round(published/total*100):0;
  lists.dash=()=>contractTable(list.filter(c=>matches('dash',`${c.supplier} ${c.code} ${c.category}`)).slice(0,ui.q.dash?list.length:6));
  return `<section class="welcome-hero">
    <div class="welcome-copy"><p class="welcome-greeting">Boa tarde, <strong>${people[ui.role][0].split(' ')[0]}</strong> · ${lawyer()?'Jurídico':'Portal do cliente'} · sábado, 5 de dezembro</p>
    <h1>${lawyer()?pend?`${pend} ${pend===1?'contrato espera':'contratos esperam'}<br>a sua <em>revisão</em>`:'Sua carteira está<br>com as revisões <em>em dia</em>':`Seus contratos.<br>Seu contexto. <em>Clareza.</em>`}</h1>
    <div class="hero-actions">${lawyer()?`<a href="#/reviews" class="btn primary">Revisar agora</a>`:`<a href="#/contracts" class="btn primary">Consultar contratos</a>`}<a href="#/agent" class="btn hero-secondary">Perguntar ao Klaus</a></div></div>
    </section>
    <div class="metric-grid">
      ${metricCard('Conclusões publicadas',`${pct}%`,pct,`${published} de ${total} contratos`,'published','green')}
      ${metricCard('Contratos com fonte',String(linked),total?linked/total*100:0,`${linked} de ${total} vinculados`,'sources')}
      ${metricCard('Dúvidas da empresa',String(questions.length),questions.length?openQuestions/questions.length*100:0,`${openQuestions} ${openQuestions===1?'aguarda resposta':'aguardam resposta'}`,'questions','wine')}
    </div>
    <div class="overview-grid">
      ${portfolioPanel(list)}
      ${calendarPanel()}
      <section class="panel health-panel"><span class="eyebrow">SAÚDE DO CONTEXTO</span><div class="health-rings" role="img" aria-label="${linked} contratos com fonte, ${complete} sem lacuna documental e ${published} publicados, em ${total} contratos"><svg viewBox="0 0 112 112"><g fill="none" stroke-width="9" stroke-linecap="round" transform="rotate(-90 56 56)">${[[48,linked,'wine'],[35,complete,'ink'],[22,published,'gold']].map(([r,n,color])=>`<circle cx="56" cy="56" r="${r}" class="ring-track"/><circle cx="56" cy="56" r="${r}" class="ring-${color}" stroke-dasharray="${2*Math.PI*r*(total?n/total:0)} ${2*Math.PI*r}"/>`).join('')}</g></svg></div>
      <div class="health-facts"><div><span class="color-dot wine"></span><small>FONTES VINCULADAS</small><strong>${linked} <span>de ${total} contratos</span></strong></div><div><span class="color-dot ink"></span><small>SEM LACUNA DOCUMENTAL</small><strong>${complete} <span>de ${total} contratos</span></strong></div><div><span class="color-dot gold"></span><small>CONCLUSÕES PUBLICADAS</small><strong>${pct}% <span>da carteira</span></strong></div></div><a href="#/sources" class="text-link">Abrir evidências ${icon('arrow')}</a></section>
    </div>
    <section class="record-section"><div class="panel-heading"><div><h2>Contratos em acompanhamento <span class="count">${total}</span></h2><p>Regras aplicáveis, fontes e situação da análise.</p></div><div class="heading-actions">${listSearch('dash','Buscar fornecedor ou contrato')}${lawyer()?button('Novo contrato','new-contract','secondary','plus'):''}<a href="#/contracts" class="text-link">Ver todos ${icon('arrow')}</a></div></div><div class="record-area" id="list-dash">${lists.dash()}</div></section>
    <div class="bottom-grid"><section class="panel"><div class="panel-heading"><h2>Atividade recente</h2><a href="#/history" class="text-link">Ver histórico ${icon('arrow')}</a></div>${timeline(events)}</section><section class="panel trust-panel"><span class="trust-icon">${icon('shield')}</span><h3>${lawyer()?'Você mantém a palavra final.':'Seu escritório, no mesmo contexto.'}</h3><p>${lawyer()?'Contrato, aditivo e evidência. Revise a mudança antes de compartilhá-la com a empresa.':'Conclusões publicadas e documentos compartilhados. Quando falta uma evidência, o escritório entra em cena.'}</p>${list.some(c=>c.id==='alfa')?`<a class="hero-link" href="#/contract/alfa">Explorar o caso de renovação ${icon('arrow')}</a>`:''}<span class="mini-label">Dados da carteira demonstrativa · sem métricas fictícias de desempenho.</span></section></div>`;
}
function ring(value,percentage,classes='') {
  return `<svg class="metric-ring ${classes}" viewBox="0 0 78 78" role="img" aria-label="${esc(value)}"><circle cx="39" cy="39" r="30" class="ring-track" fill="none" stroke-width="8"/><circle cx="39" cy="39" r="30" class="ring-value" fill="none" stroke-width="8" stroke-linecap="round" stroke-dasharray="${Math.min(100,Math.max(0,percentage))/100*188.5} 188.5" transform="rotate(-90 39 39)"/><text x="39" y="44" text-anchor="middle">${esc(value)}</text></svg>`;
}
function metricCard(title,value,percentage,caption,target,tone='neutral') {
  return `<button class="panel metric-card lift" data-action="metric" data-id="${target}">${ring(value,percentage)}<span class="metric-copy"><strong>${title}</strong><span class="metric-caption ${tone}">${caption}</span></span>${icon('arrow','metric-arrow')}</button>`;
}
function portfolioPanel(list) {
  const stages=[['Cadastro','Cadastro'],['Negociação','Negociação'],['Aguardando formalização','Formalização'],['Vigente','Vigente'],['Encerrado','Encerrado']];
  const counts=stages.map(([value])=>list.filter(c=>c.stage===value).length);
  const peak=Math.max(1,...counts);
  const inMonth=list.filter(c=>c.end?.startsWith(ui.calendarMonth)).length;
  const soon=list.filter(c=>deadline(c)&&remaining(deadline(c))>=0&&remaining(deadline(c))<=30).length;
  const overdue=list.filter(c=>deadline(c)&&remaining(deadline(c))<0).length;
  return `<section class="panel portfolio-panel"><div class="panel-heading"><h2>Carteira de contratos</h2><a class="text-link" href="#/contracts">Ver todos</a></div><div class="portfolio-chart"><div class="portfolio-total">${ring(String(list.length),list.length?100:0)}<span>não arquivados</span></div><div class="stage-bars">${stages.map(([value,label],i)=>`<button data-action="stage" data-id="${value}" aria-label="${counts[i]} contratos em ${value}"><strong>${counts[i]}</strong><span class="stage-bar ${value==='Vigente'?'highlight':''}" style="--bar-height:${counts[i]?18+counts[i]/peak*65:3}px;--i:${i}"></span><small>${label}</small></button>`).join('')}</div></div><p class="portfolio-summary">${list.filter(c=>c.stage==='Vigente').length} contratos estão vigentes. Selecione uma etapa para consultar a carteira.</p><div class="portfolio-facts"><a href="#/deadlines"><strong>${inMonth}</strong><span>vigências terminam<br>no mês selecionado</span></a><a href="#/deadlines"><strong>${soon}</strong><span>avisos vencem<br>em até 30 dias</span></a><a href="#/deadlines"><strong class="wine-text">${overdue}</strong><span>avisos com<br>prazo vencido</span></a></div></section>`;
}
function calendarEntries() {
  return contracts().flatMap(c=>{
    const entries=[];
    if(deadline(c))entries.push({date:deadline(c),kind:'Aviso para não renovar',contract:c});
    if(c.end)entries.push({date:c.end,kind:'Fim de vigência',contract:c});
    return entries;
  });
}
function calendarPanel() {
  const [year,month]=ui.calendarMonth.split('-').map(Number);
  const name=new Intl.DateTimeFormat('pt-BR',{month:'long',timeZone:'UTC'}).format(new Date(Date.UTC(year,month-1,1)));
  const entries=calendarEntries().filter(e=>e.date.startsWith(ui.calendarMonth));
  const selected=entries.filter(e=>e.date===ui.calendarDay);
  const days=new Date(Date.UTC(year,month,0)).getUTCDate();
  const offset=(new Date(Date.UTC(year,month-1,1)).getUTCDay()+6)%7;
  return `<section class="panel calendar-panel"><div class="calendar-heading"><div><h2>${name}</h2><small>${year} · ${entries.length} ${entries.length===1?'evento':'eventos'}</small></div><div><button class="icon-btn" data-action="calendar-month" data-id="-1" aria-label="Mês anterior">${icon('back')}</button><button class="icon-btn" data-action="calendar-month" data-id="1" aria-label="Próximo mês">${icon('arrow')}</button></div></div><div class="calendar-grid">${['S','T','Q','Q','S','S','D'].map((d,i)=>`<span class="calendar-weekday" aria-hidden="true">${d}</span>`).join('')}${'<span></span>'.repeat(offset)}${Array.from({length:days},(_,i)=>{const day=`${ui.calendarMonth}-${String(i+1).padStart(2,'0')}`,event=entries.some(e=>e.date===day);return `<button data-action="calendar-day" data-id="${day}" class="calendar-day ${event?'has-event':''} ${day===TODAY?'today':''} ${ui.calendarDay===day?'selected':''}" aria-label="${date(day)}${event?', com evento contratual':''}" aria-pressed="${ui.calendarDay===day}">${i+1}</button>`;}).join('')}</div><div class="calendar-selection"><span>${date(ui.calendarDay)}</span>${selected.length?selected.map(e=>`<a href="#/contract/${e.contract.id}/deadlines">${e.kind} · ${esc(e.contract.supplier)} ${icon('arrow')}</a>`).join(''):'<p>Nenhum prazo neste dia.</p>'}</div><div class="calendar-legend"><span><i></i>evento</span><span><i class="today-dot"></i>hoje</span></div></section>`;
}
function stat(label,value,ico,sub,tone='') { return `<article class="stat-card"><div class="stat-label">${label}<span class="stat-icon ${tone}">${icon(ico)}</span></div><strong class="stat-value">${value}</strong><span class="stat-sub">${sub}</span></article>`; }
function contractsPage() {
  return pageHeader('CARTEIRA CONTRATUAL','Seus contratos, em contexto.','Consulte as condições aplicáveis, suas evidências e a situação de cada análise.',lawyer()?button('Novo contrato','new-contract','primary','plus'):'')+
    (ui.stage?`<div class="active-filter">Etapa: <strong>${esc(ui.stage)}</strong><button data-action="stage" data-id="" aria-label="Remover filtro de etapa">${icon('close')}</button></div>`:'')+
    `<section class="record-section"><div class="filter-bar"><div class="filter-tabs" role="group" aria-label="Filtrar contratos">${[['all','Todos'],['auto','Renovação automática'],['pending','Em revisão'],['published','Publicados']].map(([v,l])=>`<button data-action="filter" data-id="${v}" class="${ui.filter===v?'active':''}" aria-pressed="${ui.filter===v}">${l}</button>`).join('')}</div><label class="search-box">${icon('search')}<input id="contract-search" type="search" placeholder="Buscar fornecedor ou contrato" value="${esc(ui.search)}" aria-label="Buscar contrato"></label></div><div class="record-area" id="contracts-table">${contractTable(filtered(contracts()))}</div><div class="table-footer">Dados de demonstração · ${contracts().length} contratos nesta empresa <span>Regras de renovação e rescisão são distintas.</span></div></section>`;
}
function sourcesPage() {
  const list=contracts();
  const sources=list.flatMap(c=>{
    if(c.hasDocument===false) return [];
    const docs=[{c,type:'renewal',name:`Contrato · ${c.supplier}`,location:'Cláusula 8 · página 5',visibility:'Compartilhado',state:blocked(c)?'Em revisão':c.error?'Erro de processamento':c.gap?'Lacuna documental':'Fonte vinculada'}];
    if(c.amendment!=='none'&&(lawyer()||c.amendment==='published')) docs.push({c,type:'amendment',name:`Aditivo 01 · ${c.supplier}`,location:'Cláusula 2 · página 1',visibility:c.amendment==='published'?'Compartilhado':'Interno',state:c.amendment==='published'?'Publicado':'Em revisão'});
    return docs;
  });
  lists.sources=()=>recordGrid(sources.filter(s=>matches('sources',`${s.name} ${s.c.code} ${s.c.supplier} ${s.state}`)),s=>`<article class="record-card"><header class="record-head"><span class="record-icon">${icon('file')}</span><div class="record-title"><strong>${esc(s.name)}</strong><span class="cell-sub">${s.location}</span></div></header>
    <div class="record-status">${badge(s.state,s.state==='Em revisão'||s.c.gap?'amber':s.c.error?'red':'neutral')}</div>
    <dl class="record-facts">${fact('Vínculo',`<a class="text-link" href="#/contract/${s.c.id}/documents">${esc(s.c.code)}</a>`)}${fact('Visibilidade',badge(s.visibility,s.visibility==='Interno'?'neutral':'green'))}</dl>
    <footer class="record-foot">${sourceButton(s.c,s.type,'Abrir fonte')}</footer></article>`,'Nenhuma fonte encontrada','Tente outro termo de busca.');
  return pageHeader('ACERVO E RASTREABILIDADE','Fontes que sustentam cada resposta.','Consulte o documento, seu vínculo e sua situação antes de usar uma conclusão.')+
    `<div class="callout neutral">${icon('link')}<div><strong>Acervo documental por cliente</strong><p>Contratos e aditivos são as duas entradas deste MVP. Integrações com Drive, e-mail e outros sistemas não fazem parte desta versão.</p></div></div>
    <div class="stats-grid sources-stats">${stat('Fontes disponíveis',sources.length,'file','No contexto selecionado')}${stat('Contratos com documento',list.filter(c=>c.hasDocument!==false).length,'link',`${list.length} contratos na carteira`)}${stat(lawyer()?'Com lacuna documental':'Em revisão pelo escritório',list.filter(c=>lawyer()?c.gap:blocked(c)).length,'alert','Exigem conferência','amber')}</div>
    <section class="record-section"><div class="panel-heading"><h2>Documentos e evidências <span class="count">${sources.length}</span></h2>${listSearch('sources','Buscar documento ou contrato')}</div>${sources.length?`<div class="record-area" id="list-sources">${lists.sources()}</div>`:empty('Nenhuma fonte disponível','Os documentos incluídos nesta carteira aparecerão aqui.','file')}<div class="panel-footnote">${icon('book')}Conteúdo sintético. A lista representa vínculos documentais, não sincronizações com serviços externos.</div></section>`;
}
function portalPage() {
  const list=contracts();
  const published=list.filter(c=>c.published&&!pending(c));
  const sharedNotes=list.reduce((sum,c)=>sum+c.notes.filter(n=>n.shared).length,0);
  return pageHeader('RELACIONAMENTO COM A EMPRESA','O que chega ao seu cliente.','A mesma base jurídica, apresentada conforme a revisão e o compartilhamento.',
    ui.company==='horizonte'?button('Explorar portal da empresa','role','primary','external','client'):'')+
    `<section class="portal-preview panel"><div class="portal-preview-brand">${avatar(company())}<div><span class="eyebrow">PORTAL DO CLIENTE</span><h2>${esc(company().name)}</h2><p>Contexto compartilhado pelo escritório</p></div>${badge('Visão do advogado','neutral')}</div><div class="portal-features"><div>${icon('file')}<strong>${list.filter(c=>c.shared).length} contratos</strong><p>Registros compartilhados com a empresa.</p></div><div>${icon('shield')}<strong>${published.length} análises publicadas</strong><p>Informações revisadas, com suas evidências.</p></div><div>${icon('chat')}<strong>${sharedNotes} registros</strong><p>Histórico de negociação autorizado para consulta.</p></div></div></section>
    <div class="detail-grid trio"><section class="panel padded"><span class="eyebrow">O CLIENTE PODE</span><h2>Consultar, entender e perguntar.</h2><ul class="feature-list"><li>${icon('check')}Acessar contratos e fontes compartilhados.</li><li>${icon('check')}Consultar conclusões publicadas e prazos.</li><li>${icon('check')}Perguntar ao Klaus no contexto do contrato.</li><li>${icon('check')}Encaminhar dúvidas para o escritório.</li></ul></section><section class="panel padded"><span class="eyebrow">CONTROLE DO ESCRITÓRIO</span><h2>Revisão antes da publicação.</h2><p>Notas internas, achados preliminares e dados de outras empresas ficam fora da visão do cliente. Um novo aditivo sinaliza a atualização pendente, até a publicação.</p><a href="#/reviews" class="text-link">Abrir central de revisão ${icon('arrow')}</a></section>
    <div class="callout neutral">${icon('eye')}<p>O personagem de empresa disponível no seletor é Rafael, da Horizonte. ${ui.company==='horizonte'?'O botão acima abre essa experiência.':'Selecione Horizonte para explorar essa experiência.'} A separação neste protótipo é visual; autorização real no backend faz parte da implementação de produção.</p></div></div>`;
}
function detailPage(r) {
  const c=db.contracts.find(c=>c.id===r.id);
  if(!allowed(c)) return empty('Contrato não disponível','Este contrato não está disponível no contexto selecionado.','lock','<a class="btn secondary" href="#/contracts">Voltar à carteira</a>');
  const tabs=[['summary','Visão geral'],['documents','Documentos'],['findings','Achados e evidências'],['negotiation','Negociação'],['deadlines','Prazos'],['history','Histórico']];
  let content='';
  if(r.tab==='summary') content=contractSummary(c);
  else if(r.tab==='documents') content=documentsTab(c);
  else if(r.tab==='findings') content=findingsTab(c);
  else if(r.tab==='negotiation') content=negotiationTab(c);
  else if(r.tab==='deadlines') content=contractDeadlines(c);
  else if(r.tab==='history') { const events=db.events.filter(e=>e.contract===c.id&&(lawyer()||e.shared)); lists.chistory=()=>searchableTimeline('chistory',events); content=`<section class="panel"><div class="panel-heading"><h2>Histórico deste contrato <span class="count">${events.length}</span></h2>${listSearch('chistory','Buscar no histórico do contrato')}</div><div id="list-chistory">${lists.chistory()}</div></section>`; }
  return `<a href="#/contracts" class="back-link">${icon('back')} Voltar aos contratos</a><div class="contract-heading">${avatar(c)}<div><div class="eyebrow">${esc(c.code)} · ${esc(company().name)}</div><h1>${esc(c.supplier)}</h1><p>${esc(c.title)}</p></div><div class="heading-actions">${badge(...status(c))}${lawyer()?button('Adicionar documento','upload','secondary','upload',c.id):button('Registrar dúvida','new-question','secondary','chat',c.id)}</div></div>
  ${c.error?`<div class="callout danger">${icon('alert')}<div><strong>Processamento não concluído</strong><p>${esc(c.error)} Nenhuma nova conclusão foi gerada.</p></div>${lawyer()?button('Tentar novamente','retry','secondary','reset',c.id):''}</div>`:''}
  ${pending(c)?`<div class="callout warning">${icon('clock')}<div><strong>${amendmentPending(c)?'Uma atualização aguarda revisão.':'Contrato aguardando documentos e análise.'}</strong><p>${amendmentPending(c)?lawyer()?'O aditivo pode alterar o aviso para não renovar. Confira a evidência antes de publicar.':'O prazo anterior não deve ser utilizado como uma conclusão atual. A nova regra será exibida após publicação.':'Ainda não há uma conclusão jurídica disponível. O cadastro não substitui a análise documental.'}</p></div>${lawyer()&&amendmentPending(c)?button('Revisar alteração','review-open','secondary','review',c.id):''}</div>`:''}
  <div class="detail-tabs">${tabs.map(([id,label])=>`<a class="${r.tab===id?'active':''}" href="#/contract/${c.id}/${id}" ${r.tab===id?'aria-current="page"':''}>${label}</a>`).join('')}</div><div class="tab-panel">${content}</div>`;
}
function contractSummary(c) {
  if(c.hasDocument===false) return `<section class="panel">${empty('Aguardando documentos','Este contrato foi cadastrado. Suas condições serão apresentadas após inclusão documental, análise e revisão.','file',lawyer()?button('Editar cadastro','edit-contract','secondary','',c.id):'')}</section>`;
  return `<div class="detail-grid"><section class="panel"><div class="panel-heading"><h2>Ficha do contrato</h2>${lawyer()?button('Editar','edit-contract','ghost','',c.id):''}</div><dl class="definition-grid">
    <div><dt>Empresa cliente</dt><dd>${esc(company().name)}</dd></div><div><dt>Fornecedor</dt><dd>${esc(c.supplier)}</dd></div><div><dt>Etapa contratual</dt><dd>${badge(c.stage,'green')}</dd></div><div><dt>Responsável jurídico</dt><dd>${esc(c.owner)}</dd></div><div><dt>Início da vigência</dt><dd>${date(c.start)}</dd></div><div><dt>Fim da vigência</dt><dd>${date(c.end)}</dd></div><div><dt>Categoria</dt><dd>${esc(c.category)}</dd></div><div><dt>Identificação</dt><dd>${esc(c.code)}</dd></div>
    </dl><div class="panel-footnote">${icon('lock')} Registro demonstrativo · documentos e pessoas fictícios.</div></section>
    <section class="panel summary-rule"><span class="round-icon">${icon('reset')}</span><div class="eyebrow">RENOVAÇÃO E AVISO</div><h2>${blocked(c)||c.gap?'Revisão necessária':c.auto?'Renovação automática':'Renovação expressa'}</h2><div class="big-notice">${blocked(c)||c.gap?'—':c.auto?currentNotice(c):'—'}<span>${c.auto&&!blocked(c)&&!c.gap?'dias de antecedência':'sem prazo conclusivo'}</span></div><p>${blocked(c)?'Aguarde a conclusão atualizada do escritório.':c.gap?'O aditivo citado no contrato ainda não está disponível.':c.auto?'Aviso antes do término da vigência para impedir a renovação.':'A prorrogação exige manifestação e formalização entre as partes.'}</p>${!blocked(c)?sourceButton(c,c.amendment==='published'?'amendment':'renewal'):''}</section></div>
    ${c.id==='alfa'&&lawyer()?`<section class="scenario-card"><div><span class="eyebrow">CASO GUIADO · BLIS II</span><h3>Do contrato original ao aditivo.</h3><p>${c.amendment==='none'?'Simule a entrada do aditivo que muda o aviso de 30 para 60 dias. Os outros nove contratos permanecem iguais.':c.amendment==='published'?'Alteração publicada. A empresa e o assistente agora consultam o prazo de 60 dias.':'A alteração foi identificada. Revise a cláusula e publique para atualizar o portal da empresa.'}</p></div><div>${c.amendment==='none'?button('Incluir aditivo de exemplo','add-amendment','primary','plus',c.id):c.amendment==='published'?badge('Ciclo concluído','green'):button('Abrir revisão','review-open','primary','review',c.id)}</div></section>`:''}
    <section class="panel"><div class="panel-heading"><h2>Condições relevantes</h2><a class="text-link" href="#/contract/${c.id}/findings">Ver todos os achados ${icon('arrow')}</a></div><div class="conditions-grid"><div>${icon('file')}<h3>Rescisão</h3><p>${blocked(c)?'Conclusão atual em revisão.':esc(c.rescission)}</p></div><div>${icon('lock')}<h3>Limitação de responsabilidade</h3><p>${blocked(c)?'Aguarde a publicação dos achados revisados.':esc(c.liability)}</p></div></div></section>`;
}
function documentsTab(c) {
  const docs=[];
  if(c.hasDocument!==false) docs.push({type:'renewal',name:`Contrato de ${c.supplier}`,version:'v1 · Formalizado',location:'Cláusula 8 · página 5',shared:true});
  if(c.amendment!=='none'&&(lawyer()||c.amendment==='published')) docs.push({type:'amendment',name:'Aditivo 01 — prazo de aviso',version:'v2 · Formalizado',location:'Cláusula 2 · página 1',shared:c.amendment==='published'});
  return `<section class="panel"><div class="panel-heading"><div><h2>Documentos vinculados</h2><p>Versões preservadas e fontes de cada condição.</p></div>${lawyer()?button('Adicionar documento','upload','secondary','plus',c.id):''}</div>
    ${docs.map(d=>`<div class="document-row"><div class="document-symbol">${icon('file')}<span>PDF</span></div><div class="document-info"><h3>${esc(d.name)}</h3><p>${d.version} · ${d.location}</p><span class="mini-label">${icon(d.shared?'eye':'lock')}${d.shared?'Compartilhado com a empresa':'Interno · aguardando publicação'}</span></div>${button('Abrir documento','source','secondary','external',c.id,`data-type="${d.type}"`)}</div>`).join('')||empty('Nenhum documento vinculado','Adicione um documento de exemplo para explorar o fluxo.')}
    <div class="panel-footnote">${icon('book')} Os documentos deste protótipo são transcrições sintéticas, não PDFs reais analisados.</div></section>`;
}
function findingsTab(c) {
  if(c.hasDocument===false) return `<section class="panel">${empty('Ainda não há achados','Nenhum documento foi analisado para este contrato.','file')}</section>`;
  if(blocked(c)) return `<section class="panel">${empty('Conclusões em revisão','O escritório está verificando o contexto deste contrato. As conclusões atualizadas aparecerão após a publicação.','clock')}</section>`;
  const findings=[
    {title:'Renovação automática',value:c.gap?'Não conclusivo':c.auto?'Prevista no contrato':'Não prevista',type:'renewal',description:c.gap?'Falta o Aditivo 02 citado no instrumento.':'Condição identificada na cláusula 8 do contrato.'},
    {title:'Aviso para não renovar',value:c.gap?'Não determinado':c.auto?`${currentNotice(c)} dias corridos`:'Não se aplica',type:c.amendment==='published'||pending(c)?'amendment':'renewal',description:c.auto?'Marco: término da vigência. Verifique a versão e o alcance do aditivo.':'A prorrogação exige manifestação expressa.'},
    {title:'Condições de rescisão',value:'Aviso de 30 dias',type:'rescission',description:c.rescission},
    {title:'Limitação de responsabilidade',value:'Valores pagos em 12 meses',type:'liability',description:c.liability}
  ];
  return `<div class="findings-grid">${findings.map((f,i)=>`<article class="panel finding"><div class="finding-head"><span class="finding-number">0${i+1}</span>${badge(i<2&&(c.gap||pending(c))?'Revisão necessária':'Revisado',i<2&&(c.gap||pending(c))?'amber':'green')}</div><span class="eyebrow">${f.title}</span><h2>${f.value}</h2><p>${esc(f.description)}</p><blockquote>${esc(sourceText(c,f.type))}</blockquote><div class="finding-footer">${sourceButton(c,f.type)}${lawyer()?button('Registrar correção','correction','ghost','review',c.id,`data-category="${f.title}"`):''}</div></article>`).join('')}</div>`;
}
function negotiationTab(c) {
  const notes=c.notes.filter(n=>lawyer()||n.shared);
  lists.negotiation=()=>{ const found=notes.filter(n=>matches('negotiation',`${n.title} ${n.text} ${n.author}`)); return notes.length&&!found.length?noResults():`<div class="timeline">${found.map(n=>`<article class="timeline-entry"><span class="timeline-dot">${icon(n.shared?'chat':'lock')}</span><div><div class="timeline-meta">${date(n.date)} · ${esc(n.author)} ${badge(n.shared?'Compartilhado':'Interno',n.shared?'green':'neutral')}</div><h3>${esc(n.title)}</h3><p>${esc(n.text)}</p></div></article>`).join('')||'<p class="muted">Nenhum registro disponível.</p>'}</div>`; };
  return `<section class="panel"><div class="panel-heading"><div><h2>Memória da negociação</h2><p>Propostas e decisões registradas, com autoria e contexto.</p></div><div class="heading-actions">${listSearch('negotiation','Buscar na negociação')}${lawyer()?button('Novo registro','new-note','primary','plus',c.id):''}</div></div><div id="list-negotiation">${lists.negotiation()}</div><div class="panel-footnote">${icon('alert')} Uma condição negociada não é automaticamente uma obrigação vigente.</div></section>`;
}
function contractDeadlines(c) {
  const d=deadline(c);
  return `<div class="detail-grid"><section class="panel padded"><span class="eyebrow">AVISO PARA NÃO RENOVAR</span><h2>${d?date(d):'Data não conclusiva'}</h2><p>${d?'Data-limite calculada com base na condição publicada.':'A data depende de regra clara, documentos aplicáveis e revisão.'}</p>${d?`<div class="calculation"><span>${date(c.end)}<small>Fim da vigência</small></span><b>−</b><span>${c.notice} dias<small>Dias corridos</small></span><b>=</b><span>${date(d)}<small>Data-limite</small></span></div>${sourceButton(c,c.amendment==='published'?'amendment':'renewal')}`:''}</section><section class="panel padded"><span class="eyebrow">RESCISÃO</span><h2>Condição independente</h2><p>${blocked(c)?'Conclusão em revisão pelo escritório.':esc(c.rescission)}</p><div class="callout neutral">${icon('calendar')}<p>Uma data de rescisão depende do evento e da decisão humana. A vigência, sozinha, não encerra o contrato.</p></div>${!blocked(c)?sourceButton(c,'rescission'):''}</section></div>`;
}
function reviewsPage() {
  const list=contracts().filter(c=>pending(c)||c.gap||!c.published||c.error);
  lists.reviews=()=>{ if(!list.length) return `<section class="panel">${empty('Revisões em dia','Os achados desta carteira já foram revisados.','check')}</section>`; const found=list.filter(c=>matches('reviews',`${c.supplier} ${c.code}`)); return found.length?found.map(reviewCard).join(''):noResults(); };
  return pageHeader('GOVERNANÇA E REVISÃO','Sua análise. A palavra final.','Confira o contexto, valide a evidência e publique apenas o que pode ser sustentado.')+
    `<div class="review-intro"><span>${icon('file')} Fonte capturada</span>${icon('chevron')}<span>${icon('spark')} Achado identificado</span>${icon('chevron')}<span class="active">${icon('review')} Revisão jurídica</span>${icon('chevron')}<span>${icon('eye')} Publicação</span></div>
    ${list.length?listBar('Itens para revisar',list.length,'reviews','Buscar fornecedor ou contrato'):''}<div id="list-reviews">${lists.reviews()}</div>`;
}
function reviewCard(c) {
  return `<section class="panel review-card"><div class="review-title">${avatar(c)}<div><span class="eyebrow">${esc(c.code)}</span><h2>${esc(c.supplier)}</h2></div>${badge(c.error?'Falha técnica':c.gap?'Lacuna documental':c.amendment==='reviewed'?'Revisado · não publicado':'Revisão necessária','amber')}</div>
    <div class="review-body"><div><h3>${c.error?'O documento não pôde ser processado':c.gap?'Documento citado não disponível':amendmentPending(c)?'Alteração no prazo de aviso':'Primeira análise pendente'}</h3><p>${c.error?esc(c.error):c.gap?'O contrato remete ao Aditivo 02. A ausência impede uma conclusão sobre renovação e prazo.':amendmentPending(c)?'O Aditivo 01 altera somente a antecedência do aviso. As demais condições permanecem inalteradas.':'Inclua e confira documentos antes de publicar qualquer conclusão.'}</p></div>${amendmentPending(c)?'<div class="comparison"><span>30<small>dias · original</small></span>'+icon('arrow')+'<span class="new-value">60<small>dias · aditivo</small></span></div>':''}</div>
    <div class="review-footer"><a href="#/contract/${c.id}/findings" class="text-link">Abrir contexto completo ${icon('arrow')}</a><div>${c.error?button('Tentar novamente','retry','secondary','reset',c.id):c.gap?button('Revisar lacuna','review-gap','secondary','review',c.id):amendmentPending(c)?button(c.amendment==='reviewed'?'Publicar conclusão':'Revisar alteração','review-open','primary','review',c.id):button('Adicionar documento','upload','secondary','upload',c.id)}</div></div></section>`;
}
function deadlinesPage() {
  const list=contracts().filter(c=>deadline(c)).sort((a,b)=>deadline(a).localeCompare(deadline(b)));
  lists.deadlines=()=>recordGrid(list.filter(c=>matches('deadlines',`${c.supplier} ${c.code}`)),c=>{const d=deadline(c),n=remaining(d);return `<article class="record-card"><header class="record-head">${avatar(c)}<div class="record-title"><a href="#/contract/${c.id}/deadlines" class="supplier-link record-link"><strong>${esc(c.supplier)}</strong></a><span class="cell-sub">${esc(c.code)}</span></div></header>
    <div class="record-status">${badge(n<0?`${Math.abs(n)} dias após o prazo`:`Faltam ${n} dias`,n<0?'red':n<45?'amber':'green')}</div>
    <div class="record-highlight"><span>Data-limite</span><strong>${date(d)}</strong></div>
    <dl class="record-facts">${fact('Fim da vigência',date(c.end))}${fact('Antecedência',`${c.notice} dias`)}</dl>
    <footer class="record-foot">${sourceButton(c,c.amendment==='published'?'amendment':'renewal','Consultar fonte')}</footer></article>`;},'Nenhum prazo encontrado','Tente outro termo de busca.','calendar');
  return pageHeader('GESTÃO DE PRAZOS','Tempo para decidir com clareza.','Avisos para não renovar, calculados a partir das condições publicadas.')+
    `<div class="callout neutral">${icon('calendar')}<p>Data de referência da demonstração: <strong>05/12/2026</strong>. Alertas ficam dentro do sistema; nenhum aviso é enviado a fornecedores.</p></div><section class="record-section"><div class="panel-heading"><div><h2>Agenda de avisos <span class="count">${list.length}</span></h2><p>Dias corridos · fonte por cálculo</p></div>${listSearch('deadlines','Buscar fornecedor')}</div>${list.length?`<div class="record-area" id="list-deadlines">${lists.deadlines()}</div>`:empty('Nenhuma data calculada','Conclusões pendentes não geram datas definitivas.','calendar')}</section>`;
}
function timeline(events) {
  return events.length?`<div class="timeline">${events.map(e=>`<article class="timeline-entry"><span class="timeline-dot">${icon('check')}</span><div><div class="timeline-meta">${date(e.date)} · ${esc(e.author)}</div><h3>${esc(e.title)}</h3><p>${esc(e.description)}</p>${lawyer()&&!e.shared?'<span class="mini-label">Registro interno</span>':''}</div></article>`).join('')}</div>`:empty('Nenhuma atividade disponível','As próximas ações aparecerão aqui.','clock');
}
function searchableTimeline(key,events) { const found=events.filter(e=>matches(key,`${e.title} ${e.description} ${e.author} ${date(e.date)}`)); return events.length&&!found.length?noResults():timeline(found); }
function historyPage() {
  const events=db.events.filter(e=>e.company===ui.company&&(lawyer()||e.shared));
  lists.history=()=>searchableTimeline('history',events);
  return pageHeader('MEMÓRIA E RASTREABILIDADE','Cada mudança tem uma história.','Acompanhe documentos, revisões e publicações no contexto deste cliente.')+
    `<section class="panel"><div class="panel-heading"><h2>Registros <span class="count">${events.length}</span></h2>${listSearch('history','Buscar no histórico')}</div><div id="list-history">${lists.history()}</div></section>`;
}
function questionsPage() {
  const qs=db.questions.filter(q=>q.company===ui.company);
  lists.questions=()=>{ const found=qs.filter(q=>matches('questions',`${q.text} ${q.author} ${q.status} ${db.contracts.find(c=>c.id===q.contract)?.supplier||''}`)); return qs.length&&!found.length?noResults():`<div class="questions-grid">${found.map(questionCard).join('')||`<section class="panel">${empty('Nenhuma dúvida registrada','Registre uma pergunta sobre um contrato para iniciar.','chat')}</section>`}</div>`; };
  return pageHeader('CONVERSAS COM CONTEXTO',lawyer()?'Dúvidas que precisam de você.':'Uma conversa com seu escritório.','Perguntas vinculadas ao contrato, com autoria e histórico da resposta.',button('Registrar dúvida','new-question','primary','plus'))+
    listBar('Dúvidas',qs.length,'questions','Buscar pergunta, autor ou fornecedor')+`<div id="list-questions">${lists.questions()}</div>`;
}
function questionCard(q) {
  return `<article class="panel question-card"><div class="question-meta">${badge(q.status,q.status==='Aberta'?'amber':'green')}<span>${date(q.date)}</span></div><span class="eyebrow">${esc(db.contracts.find(c=>c.id===q.contract)?.supplier||'Contrato')}</span><h2>${esc(q.text)}</h2><p class="muted">Por ${esc(q.author)}</p>${q.answer?`<div class="answer-box"><strong>${esc(q.answeredBy||'Marina Costa')}</strong><p>${esc(q.answer)}</p></div>`:'<p class="waiting-copy">Aguardando retorno do escritório.</p>'}<div class="question-actions"><a class="text-link" href="#/contract/${q.contract}">Ver contrato ${icon('arrow')}</a>${lawyer()&&q.status==='Aberta'?button('Responder','answer','secondary','chat',q.id):''}</div></article>`;
}
function clientsPage() {
  lists.clients=clientsGrid;
  return pageHeader('RELACIONAMENTOS',ui.role==='admin'?'Empresas do escritório.':'Cada cliente, seu contexto.','Carteiras organizadas, responsáveis definidos e informações separadas.',ui.role==='admin'?button('Nova empresa','new-company','primary','plus'):'')+
    listBar('Empresas',db.companies.length,'clients','Buscar empresa, setor ou responsável')+`<div id="list-clients">${lists.clients()}</div>`;
}
function clientsGrid() {
  const found=db.companies.filter(c=>matches('clients',`${c.name} ${c.sector} ${c.owner}`));
  if(!found.length) return noResults();
  return `<div class="client-grid">${found.map(c=>{const cs=db.contracts.filter(t=>t.company===c.id&&!t.archived);return `<article class="panel client-card"><div class="client-card-top">${avatar(c)}${badge('Ativa','green')}</div><h2>${esc(c.name)}</h2><p>${esc(c.sector)}</p><div class="client-numbers"><div><strong>${cs.length}</strong><span>contratos</span></div><div><strong>${cs.filter(t=>pending(t)||t.gap||!t.published).length}</strong><span>em revisão</span></div></div><div class="client-owner">${icon('users')} ${esc(c.owner)}</div>${ui.role==='admin'?button('Gerenciar responsável','assign','secondary','users',c.id):button('Abrir carteira','select-company','primary','arrow',c.id)}</article>`;}).join('')}</div>`;
}
function adminDashboard() {
  return pageHeader('OPERAÇÃO DO ESCRITÓRIO','A base para trabalhar conectado.','Organize empresas, usuários e responsabilidades. O conteúdo jurídico segue suas próprias permissões.',button('Nova empresa','new-company','primary','plus'))+
    `<div class="stats-grid">${stat('Empresas clientes',db.companies.length,'building','Contextos separados')}${stat('Usuários cadastrados',db.users.length,'users','Perfis de acesso definidos')}${stat('Contratos registrados',db.contracts.length,'file','Visão administrativa de volume')}${stat('Ambiente planejado','AWS','settings','Produção · infraestrutura pendente')}</div>
    <div class="detail-grid"><section class="panel"><div class="panel-heading"><h2>Empresas e responsáveis</h2><a href="#/clients" class="text-link">Gerenciar ${icon('arrow')}</a></div>${db.companies.map(c=>`<div class="document-row">${avatar(c)}<div class="document-info"><h3>${esc(c.name)}</h3><p>${esc(c.owner)}</p></div>${button('Atribuir','assign','secondary','users',c.id)}</div>`).join('')}</section><section class="panel padded"><span class="round-icon">${icon('lock')}</span><h2>Administração não é acesso irrestrito.</h2><p>Este perfil gerencia cadastros e responsabilidades. A revisão de documentos acontece na área do advogado atribuído ao cliente.</p><button class="text-btn" data-action="role" data-id="lawyer">Explorar perfil do advogado ${icon('arrow')}</button></section></div><section class="scenario-card"><div><span class="eyebrow">PRÓXIMA ETAPA · AWS</span><h3>Créditos e acesso à IA: validação com Alex.</h3><p>Saldo, validade, cobertura do Bedrock e limite de gasto ainda precisam ser confirmados. Este protótipo não está conectado à AWS.</p></div><a class="btn secondary" href="#/settings">Ver definições ${icon('arrow')}</a></section>`;
}
function usersPage() {
  lists.users=()=>recordGrid(db.users.filter(u=>matches('users',`${u.name} ${u.email} ${u.role} ${u.company}`)),u=>`<article class="record-card"><header class="record-head"><span class="supplier-icon">${esc(u.name.split(' ').map(w=>w[0]).slice(0,2).join('').toUpperCase())}</span><div class="record-title"><strong>${esc(u.name)}</strong><span class="cell-sub">${esc(u.email)}</span></div></header>
    <div class="record-status">${badge(u.active?'Ativo':'Inativo',u.active?'green':'neutral')}</div>
    <dl class="record-facts">${fact('Perfil',esc(u.role))}${fact('Vínculo',esc(u.company))}</dl>
    <footer class="record-foot">${button(u.active?'Desativar':'Ativar','toggle-user','ghost','',u.id)}</footer></article>`,'Nenhum cadastro encontrado','Tente outro termo de busca.','users');
  return pageHeader('ACESSO E RESPONSABILIDADE','As pessoas certas, no contexto certo.','Perfis demonstrativos. Nenhuma credencial real é criada neste protótipo.',button('Novo usuário','new-user','primary','plus'))+
    `<section class="record-section"><div class="panel-heading"><h2>Cadastros <span class="count">${db.users.length}</span></h2>${listSearch('users','Buscar nome, e-mail ou vínculo')}</div><div class="record-area" id="list-users">${lists.users()}</div></section><div class="callout neutral">${icon('lock')}<p>Os perfis do seletor superior são personagens fixos para apresentação. Os cadastros desta tela simulam administração, sem autenticação real.</p></div>`;
}
function settingsPage() {
  return pageHeader('DEFINIÇÕES DO PRODUTO','Uma operação bem fundamentada.','Decisões aprovadas no PRD e pontos que ainda serão definidos.')+
    `<div class="callout warning">${icon('alert')}<div><strong>Pendência de Alex</strong><p>Confirmar saldo, validade e elegibilidade dos créditos AWS para os modelos selecionados, acesso ao Bedrock e limite de consumo antes de habilitar uso pago.</p></div></div><div class="detail-grid trio"><section class="panel padded"><h2>Infraestrutura planejada</h2><dl class="stacked-dl"><div><dt>Repositório</dt><dd><a href="https://github.com/alexzjss/blisII/" target="_blank" rel="noopener">alexzjss/blisII ${icon('external')}</a></dd></div><div><dt>Hospedagem</dt><dd>AWS · produção</dd></div><div><dt>Responsável</dt><dd>Alex</dd></div><div><dt>Domínio</dt><dd>A definir após escolha do nome</dd></div><div><dt>IA proposta</dt><dd>Amazon Bedrock · acesso a validar</dd></div></dl></section>
    <section class="panel padded"><h2>Preferências demonstrativas</h2><form id="settings-form"><label>Antecedência dos avisos<input name="alerts" value="${esc(db.settings.alerts)}" required maxlength="80"></label><label>Fuso de referência<select name="timezone"><option value="America/Sao_Paulo">America/Sao_Paulo</option></select></label><p class="form-note">Preferências salvas localmente. A demonstração usa a data fixa de 05/12/2026 e não envia notificações.</p><button class="btn primary" type="submit">Salvar preferências</button></form></section>
    <section class="panel padded"><h2>O que este protótipo representa</h2><p>As três áreas usam dados fictícios e estado compartilhado neste navegador. Análise, documentos, respostas de IA e acesso são simulados para validar usabilidade.</p><p>A identidade Klaus segue o mockup fornecido. O PRD de produção exige autenticação, autorização no backend, armazenamento privado, IA real e infraestrutura AWS. A definição comercial do nome e do domínio permanece com o grupo.</p>${button('Ver jornadas disponíveis','guide','secondary','book')}</section></div>`;
}
// ---- Klaus brain: the neural network from the Klaus landing page, drawn on a canvas. ----
// Ten hubs (the legal concepts of this product) and ~440 seeded neurons shaped like a brain.
// Hover lifts the neurons near the pointer, a click fires a burst, and a question lights the
// hubs the answer passes through, one step at a time.
const BRAIN_HUBS=[['c','Contrato',300,195,'#F7F3EC','#D9B8A6',11],['e','Aditivo',140,185,'#E58FA0','#F2C4CC',8],['s','Negociação',205,95,'#D9B8A6','#F7F3EC',8],['d','Cláusulas',335,70,'#B9AE9E','#0D0D0C',8],['p','Renovação',455,120,'#C2475F','#E58FA0',8],['a','Rescisão',500,225,'#F7F3EC','#E58FA0',8],['v','Revisão',395,275,'#E58FA0','#C2475F',8],['k','Empresa',205,270,'#D9B8A6','#0D0D0C',8],['w','Responsabilidade',300,288,'#C2475F','#F2C4CC',8],['z','Prazos',408,385,'#F7F3EC','#D9B8A6',7]];
const brain={
  net:null, canvas:null, raf:0, last:0, lit:[], step:-1, phase:'idle', timer:0,
  build() {
    let seed=20261205;
    const r=()=>{seed|=0;seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};
    const inside=(x,y)=>{let a=(x-300)/250,b=(y-195)/165;if(a*a+b*b<1&&y<318)return true;a=(x-(398+(y-318)*.15))/24;b=(y-368)/62;return a*a+b*b<1;};
    const N=[],idx={};
    BRAIN_HUBS.forEach((h,i)=>{idx[h[0]]=i;N.push({x:h[2],y:h[3],r:h[6],hub:i,pai:-1,filhos:[],cor:h[4],f:r()*6.28,flash:0,lift:0,nome:h[1],dh:0});});
    let tries=0;
    while(N.length<450&&tries<9000){
      tries++;const x=45+r()*520,y=25+r()*410;if(!inside(x,y))continue;
      let ok=true,bh=0,bd=1e9;
      for(let i=0;i<N.length;i++){const dx=N[i].x-x,dy=N[i].y-y,d=dx*dx+dy*dy;if(d<(i<10?484:150)){ok=false;break;}if(i<10&&d<bd){bd=d;bh=i;}}
      if(!ok)continue;
      N.push({x,y,r:0,hub:bh,pai:bh,filhos:[],cor:r()<.6?BRAIN_HUBS[bh][4]:BRAIN_HUBS[bh][5],f:r()*6.28,flash:0,lift:0,dh:Math.sqrt(bd),k:r()});
    }
    for(let n=10;n<N.length;n++){const a=N[n];let best=a.hub,bd=1e9;for(let m=10;m<N.length;m++){const b=N[m];if(m===n||b.hub!==a.hub||b.dh>a.dh-3)continue;const ex=b.x-a.x,ey=b.y-a.y,e=ex*ex+ey*ey;if(e<bd){bd=e;best=m;}}if(bd>2500)best=a.hub;a.pai=best;}
    for(let n=10;n<N.length;n++)N[N[n].pai].filhos.push(n);
    const folhas=[];
    for(let n=10;n<N.length;n++){const q=N[n];if(q.filhos.length)q.r=1.5+q.k*1.3;else{q.r=2.2+q.k*3;folhas.push(n);}}
    const viz=BRAIN_HUBS.map(()=>[]);
    const elos=['ce','cs','cd','cv','ck','cp','es','sd','dp','pa','av','vw','wz','ek','vz','ca'].map(e=>{const p=idx[e[0]],q=idx[e[1]];viz[p].push(q);viz[q].push(p);return[p,q];});
    this.net={N,folhas,elos,viz,idx,sinais:[],aneis:[],alfa:BRAIN_HUBS.map(()=>1),mx:null,my:null,tSpawn:0,tAnel:0,key:''};
  },
  reduced() { return matchMedia('(prefers-reduced-motion: reduce)').matches||ui.a11y.motion; },
  up(n) { const N=this.net.N,rota=[n];while(N[n].pai>=0){n=N[n].pai;rota.push(n);}return rota; },
  down(h) { const N=this.net.N,rota=[h];let n=h;while(N[n].filhos.length){n=N[n].filhos[Math.floor(Math.random()*N[n].filhos.length)];rota.push(n);}return rota; },
  signal(rota,forte) { if(rota.length>1&&this.net.sinais.length<90)this.net.sinais.push({rota,i:0,t:0,forte:!!forte}); },
  burst(h,qtd) { for(let i=0;i<qtd;i++)this.signal(this.down(h),true);this.net.aneis.push({h,t:0}); },
  nearest(x,y) { const N=this.net.N;let b=0,bd=1e9;for(let i=0;i<N.length;i++){const dx=N[i].x-x,dy=N[i].y-y,d=dx*dx+dy*dy;if(d<bd){bd=d;b=i;}}return b; },
  // Canvas → network coordinates (the 640×460 drawing is centred and scaled to fit).
  toNet(e) { const q=this.canvas.getBoundingClientRect(),k=Math.min(q.width/640,q.height/460);return[(e.clientX-q.left-(q.width-640*k)/2)/k,(e.clientY-q.top-(q.height-460*k)/2)/k]; },
  attach(cv) {
    if(!this.net)this.build();
    this.canvas=cv;
    cv.addEventListener('pointermove',e=>{[this.net.mx,this.net.my]=this.toNet(e);});
    cv.addEventListener('pointerleave',()=>{this.net.mx=null;});
    cv.addEventListener('pointerdown',e=>{const[x,y]=this.toNet(e);this.net.mx=x;this.net.my=y;if(!this.reduced())this.burst(this.net.N[this.nearest(x,y)].hub,14);if(e.pointerType!=='mouse'){clearTimeout(this.touch);this.touch=setTimeout(()=>{this.net.mx=null;},1600);}});
    if(!this.raf)this.raf=requestAnimationFrame(t=>this.frame(t));
  },
  // A question: light hubs one by one, then call done().
  think(keys,onStep,done) {
    clearInterval(this.timer);
    this.lit=keys.map(k=>this.net.idx[k]);this.step=0;this.phase='thinking';onStep(0);
    if(this.reduced()){this.step=keys.length-1;this.phase='done';for(let i=1;i<keys.length;i++)onStep(i);done();return;}
    this.timer=setInterval(()=>{
      if(this.step>=keys.length-1){clearInterval(this.timer);this.phase='done';done();return;}
      this.step++;onStep(this.step);
    },720);
  },
  reset() { clearInterval(this.timer);this.lit=[];this.step=-1;this.phase='idle'; },
  frame(now) {
    const cv=this.canvas;
    if(!cv||!cv.isConnected){this.raf=0;this.canvas=null;return;}
    this.raf=requestAnimationFrame(t=>this.frame(t));
    if(document.hidden)return;
    const R=this.net,N=R.N,dt=Math.min(50,now-(this.last||now));this.last=now;
    const w=cv.clientWidth,h=cv.clientHeight;if(!w||!h)return;
    const dpr=Math.min(2,devicePixelRatio||1);
    if(cv.width!==Math.round(w*dpr)||cv.height!==Math.round(h*dpr)){cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr);}
    const k=Math.min(w/640,h/460),ox=(w-640*k)/2,oy=(h-460*k)/2,ctx=cv.getContext('2d'),px=1/k,mov=!this.reduced();
    ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);ctx.setTransform(k*dpr,0,0,k*dpr,ox*dpr,oy*dpr);
    const on=this.step>=0,lit={};
    this.lit.slice(0,this.step+1).forEach(i=>{lit[i]=1;});
    const atual=on?this.lit[this.step]:-1,ant=this.step>0?this.lit[this.step-1]:-1,thinking=this.phase==='thinking';
    const key=this.step+':'+this.lit.join(',');
    if(key!==R.key){R.key=key;if(thinking&&mov){if(ant>=0)this.signal([ant,atual],true);this.burst(atual,16);}}
    for(let i=0;i<10;i++)R.alfa[i]+=((on&&!lit[i]?.18:1)-R.alfa[i])*.12;
    if(mov){
      R.tSpawn-=dt;
      if(R.tSpawn<=0){
        R.tSpawn=thinking?110:170;
        if(thinking)this.signal(this.down(atual),true);
        const f=R.folhas[Math.floor(Math.random()*R.folhas.length)];let rota=this.up(f);const hub=rota[rota.length-1];
        if(!on||lit[hub]){if(Math.random()<.55){const o=R.viz[hub][Math.floor(Math.random()*R.viz[hub].length)];if(!on||lit[o])rota=rota.concat(this.down(o));}this.signal(rota);}
        if(R.mx!==null&&Math.random()<.6)this.signal(this.up(this.nearest(R.mx,R.my)),true);
      }
      R.tAnel-=dt;if(R.tAnel<=0){R.tAnel=900;R.aneis.push({h:on?(atual>=0&&Math.random()<.6?atual:Math.floor(Math.random()*10)):Math.floor(Math.random()*10),t:0});}
    }
    for(let i=0;i<N.length;i++){
      const n=N[i];let alvo=0;
      if(R.mx!==null){const dx=n.x-R.mx,dy=n.y-R.my,d=Math.sqrt(dx*dx+dy*dy);if(d<85){alvo=1-d/85;alvo=alvo*alvo*(3-2*alvo);}}
      n.lift+=(alvo-n.lift)*.16;if(n.flash>0)n.flash=Math.max(0,n.flash-dt/420);
      n.py=n.y-n.lift*15;
      n.pr=(i<10?n.r*(lit[i]?1.35:1):n.r)*(1+n.lift*1.2+n.flash*.9+(mov?Math.sin(now/700+n.f)*(i<10?.1:.14):0));
    }
    ctx.lineCap='round';
    for(const[ai,bi]of R.elos){const a=N[ai],b=N[bi],l=on&&lit[a.hub]&&lit[b.hub];ctx.globalAlpha=l?1:Math.min(R.alfa[a.hub],R.alfa[b.hub])*.9;ctx.strokeStyle=l?'#FFFFFF':'#B98A93';ctx.lineWidth=l?2:1.1;ctx.beginPath();ctx.moveTo(a.x,a.py);ctx.lineTo(b.x,b.py);ctx.stroke();}
    ctx.lineWidth=.9;
    for(let hh=0;hh<10;hh++){ctx.globalAlpha=.5*R.alfa[hh];ctx.strokeStyle=N[hh].cor;ctx.beginPath();for(let i=10;i<N.length;i++){const n=N[i];if(n.hub!==hh)continue;const b=N[n.pai];ctx.moveTo(n.x,n.py);ctx.lineTo(b.x,b.py);}ctx.stroke();}
    ctx.fillStyle='#1F060C';
    for(const n of N){if(n.lift<.04)continue;ctx.globalAlpha=.4*n.lift;ctx.beginPath();ctx.ellipse(n.x,n.y+2,n.pr*1.05,n.pr*.55,0,0,6.2832);ctx.fill();}
    for(let i=N.length-1;i>=0;i--){const n=N[i];ctx.globalAlpha=R.alfa[n.hub];ctx.fillStyle=n.cor;ctx.beginPath();ctx.arc(n.x,n.py,n.pr,0,6.2832);ctx.fill();}
    for(let i=R.aneis.length-1;i>=0;i--){const an=R.aneis[i];an.t+=dt/1400;if(an.t>=1){R.aneis.splice(i,1);continue;}const n=N[an.h];ctx.globalAlpha=(1-an.t)*.5*R.alfa[an.h];ctx.strokeStyle=n.cor;ctx.lineWidth=1.4;ctx.beginPath();ctx.arc(n.x,n.py,n.r+4+an.t*34,0,6.2832);ctx.stroke();}
    for(let i=R.sinais.length-1;i>=0;i--){
      const sg=R.sinais[i],a=N[sg.rota[sg.i]],b=N[sg.rota[sg.i+1]];
      const sx=b.x-a.x,sy=b.py-a.py,len=Math.sqrt(sx*sx+sy*sy)||1;
      sg.t+=dt*(sg.forte?.26:.17)/len;
      if(sg.t>=1){b.flash=1;sg.i++;sg.t=0;if(sg.i>=sg.rota.length-1)R.sinais.splice(i,1);continue;}
      const x=a.x+sx*sg.t,y=a.py+sy*sg.t,tr=Math.min(sg.t,12/len);
      ctx.globalAlpha=Math.min(R.alfa[a.hub],R.alfa[b.hub])<.5?.25:1;ctx.strokeStyle=sg.forte?'#FFFFFF':'#F7F3EC';ctx.lineWidth=sg.forte?2.2:1.6;
      ctx.beginPath();ctx.moveTo(x-sx*tr,y-sy*tr);ctx.lineTo(x,y);ctx.stroke();
      ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.arc(x,y,sg.forte?2.8:2.1,0,6.2832);ctx.fill();
    }
    const sc=Math.max(10,Math.min(12,12*(k+.15)))/12,fs=12*sc*px,pd=sc*px;ctx.font=`600 ${fs}px Sora,system-ui,sans-serif`;ctx.textAlign='center';ctx.textBaseline='middle';
    const order=[...Array(10).keys()].sort((a,b)=>((on&&lit[a])+N[a].lift)-((on&&lit[b])+N[b].lift));
    for(const i of order){const n=N[i],tw=ctx.measureText(n.nome).width+12*pd,th=fs+7*pd,ty=BRAIN_HUBS[i][0]==='w'?n.py-n.pr-5*pd-th/2:n.py+n.pr+5*pd+th/2;ctx.globalAlpha=Math.max(.35,R.alfa[i])*.94;ctx.fillStyle=on&&lit[i]?'#F7F3EC':'#46111E';ctx.fillRect(n.x-tw/2,ty-th/2,tw,th);ctx.globalAlpha=Math.max(.35,R.alfa[i]);ctx.fillStyle=on&&lit[i]?'#5E1A2A':'#F7F3EC';ctx.fillText(n.nome,n.x,ty);}
    ctx.globalAlpha=1;
  }
};
const hubName=key=>BRAIN_HUBS.find(h=>h[0]===key)?.[1]||'';
const KLAUS_MARK=stroke=>`<svg class="klaus-mark" viewBox="24 26 312 236" aria-hidden="true"><g fill="#D9D0BA"><circle cx="85" cy="87" r="56"/><path d="M141.7 144.3 230 30.7H332Q297 132.5 141.7 144.3Z"/><path d="M141.7 144.3A113 113 0 0 0 28.3 257.3H141.7Z"/><path d="M144.3 145.7 230 257.3H332Q267.8 158.5 144.3 145.7Z"/></g><g transform="translate(85 87)" fill="none" stroke="${stroke}" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"><path d="M-5-36a13 13 0 0 0-22 6a13 13 0 0 0-12 20a13 13 0 0 0 0 22a13 13 0 0 0 14 20a12 12 0 0 0 20 2Z"/><path d="M-5-14a8 8 0 0 0-11-5M-5 12a8 8 0 0 1-11 7M-38 1a9 9 0 0 1 13 2"/><g transform="scale(-1 1)"><path d="M-5-36a13 13 0 0 0-22 6a13 13 0 0 0-12 20a13 13 0 0 0 0 22a13 13 0 0 0 14 20a12 12 0 0 0 20 2Z"/><path d="M-5-14a8 8 0 0 0-11-5M-5 12a8 8 0 0 1-11 7M-38 1a9 9 0 0 1 13 2"/></g></g></svg>`;

function agentPage() {
  const list=contracts();
  if(!list.some(c=>c.id===ui.chatContract)) ui.chatContract=list[0]?.id||'';
  const c=list.find(x=>x.id===ui.chatContract);
  const messages=db.chats.filter(m=>m.role===ui.role&&m.company===ui.company&&m.contract===ui.chatContract);
  const busy=!!ui.thinking;
  const suggestions=['Qual é o prazo para não renovar?','O que mudou com o aditivo?','Qual o limite de responsabilidade?','Posso rescindir sem multa?'];
  return `<div class="brain-page">
    <section class="brain-stage" aria-labelledby="brain-title">
      <header class="brain-head"><div class="brain-brand">${KLAUS_MARK('#5E1A2A')}<div><h1 id="brain-title">O cérebro dos<br><em>seus contratos.</em></h1></div></div>
        <p class="brain-lede">Pergunte e veja por onde a resposta passa antes de chegar.<span>Simulação · não conectado a um modelo</span></p></header>
      <div class="brain-canvas"><canvas id="brain" role="img" aria-label="Rede neural em forma de cérebro ligando contrato, aditivo, cláusulas, prazos e revisão. Passe o mouse ou toque para interagir."></canvas></div>
      <form id="chat-form" class="brain-ask"><label class="sr-only" for="chat-input">Pergunte ao Klaus</label><input id="chat-input" name="question" placeholder="Pergunte ao Klaus sobre ${esc(c?.supplier||'este contrato')}…" required maxlength="1000" autocomplete="off" ${!c||busy?'disabled':''}><button type="submit" class="brain-send" aria-label="Enviar pergunta" ${!c||busy?'disabled':''}>Perguntar${icon('send')}</button></form>
      <div class="brain-chips" role="group" aria-label="Perguntas sugeridas">${suggestions.map(q=>`<button type="button" data-action="suggestion" data-question="${esc(q)}" ${busy||!c?'disabled':''}>${esc(q)}</button>`).join('')}</div>
      <p class="brain-foot">Respostas roteirizadas com dados sintéticos · passe o mouse ou toque nos pontos</p>
    </section>
    <aside class="brain-answer panel" aria-label="Respostas e contexto">
      <div class="brain-context"><label>Contrato da consulta<select id="chat-contract">${list.map(t=>`<option value="${t.id}" ${c?.id===t.id?'selected':''}>${esc(t.supplier)}</option>`).join('')}</select></label>
        <div class="brain-facts"><span>${esc(company().name)}</span>${c?badge(...status(c)):badge('Sem contratos')}</div>
        ${c?`<div class="brain-sources">${sourceButton(c,'renewal','Contrato original')}${c.amendment!=='none'&&(lawyer()||c.amendment==='published')?sourceButton(c,'amendment','Aditivo 01'):''}</div>`:''}</div>
      <div class="brain-log" id="messages" aria-live="polite">${messages.length||busy?messages.map(messageHtml).join('')+(busy?thinkingHtml():''):`<div class="brain-empty">${icon('spark')}<strong>O que você precisa entender?</strong><p>Escolha uma sugestão ou escreva sua pergunta. Cada resposta mostra o caminho e o documento que a sustenta.</p></div>`}</div>
      <p class="brain-boundary">${icon('eye')} ${ui.role==='client'?'Somente informações compartilhadas e conclusões publicadas.':'Análises preliminares são identificadas e exigem sua revisão.'}</p>
    </aside></div>`;
}
function stepsHtml(steps,upto=steps.length-1) { return `<ol class="brain-steps">${steps.slice(0,upto+1).map(([k,txt],i)=>`<li><span class="n">0${i+1}</span><span><strong>${hubName(k)}</strong> · ${esc(txt)}</span></li>`).join('')}</ol>`; }
function thinkingHtml() { const t=ui.thinking; return `<div class="brain-thinking"><p class="brain-q">${esc(t.question)}</p><div id="brain-live">${stepsHtml(t.steps,t.step)}</div><span class="brain-dots" aria-label="Klaus está analisando"><i></i><i></i><i></i></span></div>`; }
function messageHtml(m) {
  if(m.from==='user') return `<div class="message user"><div class="message-content"><span class="message-author">Você</span><p>${esc(m.text)}</p></div></div>`;
  const cite=m.source?`<button class="citation" data-action="source" data-id="${m.contract}" data-type="${m.source}">${icon('file')} ${m.source==='amendment'?'Aditivo 01 · cláusula 2':m.source==='liability'?'Contrato · cláusula 12':m.source==='rescission'?'Contrato · cláusula 9':'Contrato · cláusula 8'} ${icon('external')}</button>`:'';
  return `<div class="message assistant"><div class="message-content"><span class="message-author">${KLAUS_MARK('#F7F3EC')} Klaus · simulação</span>${m.steps?stepsHtml(m.steps):''}<div class="brain-reply"><p>${esc(m.text).replace(/\n/g,'<br>')}</p>${cite}${m.escalate?button('Encaminhar ao escritório','new-question','secondary','chat',m.contract,`data-question="${esc(m.question)}"`):''}</div></div></div>`;
}
function ask(question) {
  const c=contracts().find(x=>x.id===ui.chatContract);
  if(!c||ui.thinking) return;
  const base={company:ui.company,contract:c.id,role:ui.role};
  db.chats.push({...base,id:uid(),from:'user',text:question});
  let text,source=null,escalate=false,steps;
  const q=question.toLocaleLowerCase('pt-BR');
  if(/aurora|órbita|orbita|outra empresa/.test(q)&&ui.role==='client') {text='Este portal só apresenta o contexto autorizado da Horizonte Tecnologia. Não posso consultar documentos de outra empresa.';steps=[['k','Acesso restrito à Horizonte Tecnologia'],['v','Outra empresa fica fora do contexto']];}
  else if(blocked(c)) {text=`Há uma atualização de ${c.supplier} em revisão pelo escritório. Não há uma conclusão atual publicada que eu possa confirmar. O prazo anterior não deve ser tratado como vigente até a nova publicação.`;escalate=true;steps=[['k',company().name],['c',`Contrato ${c.supplier} encontrado`],['v','Atualização em revisão pelo escritório']];}
  else if(c.hasDocument===false) {text='Ainda não há documentos analisados para este contrato. Não posso concluir se existe renovação automática nem informar um prazo. Inclua as fontes e solicite a revisão jurídica.';escalate=true;steps=[['c','Contrato sem documentos analisados'],['v','Revisão jurídica necessária']];}
  else if(c.gap) {text='O contrato faz referência a um aditivo que não está disponível. Sem esse documento, não é possível confirmar a regra de renovação nem o prazo de aviso. É necessária revisão do escritório.';source='renewal';escalate=true;steps=[['c',`Contrato ${c.supplier} encontrado`],['e','Aditivo citado não está no acervo'],['v','Lacuna documental exige revisão']];}
  else if(/sem multa|posso|devo|recomenda|vale a pena|melhor/.test(q)) {text='Essa pergunta exige uma avaliação jurídica específica. Posso apontar as condições registradas no contrato, mas a recomendação deve ser revisada pelo advogado. Encaminhe a dúvida ao escritório com o contexto deste contrato.';source='rescission';escalate=true;steps=[['c',`Contrato ${c.supplier} encontrado`],['a','Cláusula 9 · condições de rescisão'],['v','Recomendação exige o advogado']];}
  else if(/responsabilidade|limite/.test(q)) {text=c.liability;source='liability';steps=[['c',`Contrato ${c.supplier} encontrado`],['d','Cláusula 12 localizada'],['w','Limite aplicável identificado']];}
  else if(/rescis|rescind/.test(q)) {text=c.rescission+' O prazo de rescisão é distinto do aviso para não renovar.';source='rescission';steps=[['c',`Contrato ${c.supplier} encontrado`],['a','Cláusula 9 · rescisão'],['z','Prazo distinto do aviso de renovação']];}
  else if(/renov|prazo|aviso|aditivo|mud/.test(q)) {
    source=c.amendment==='published'||pending(c)?'amendment':'renewal';
    text=c.auto?`O prazo de aviso de ${c.supplier} é de ${currentNotice(c)} dias corridos antes do término da vigência (${date(c.end)}). `:'Este contrato não tem renovação automática. A prorrogação depende de manifestação expressa e formalização entre as partes.';
    if(c.amendment==='published') text+='O Aditivo 01 alterou a antecedência de 30 para 60 dias. Essa conclusão foi revisada e publicada pelo escritório.';
    else if(pending(c)) text+='Conclusão PRELIMINAR: o aditivo propõe a regra identificada de 60 dias e aguarda publicação. O cliente ainda não recebe esse resultado.';
    else if(c.auto) text+='A condição está na cláusula 8 do contrato original.';
    if(deadline(c)) text+=` A data-limite calculada é ${date(deadline(c))}.`;
    steps=[['k',company().name],['c',`Contrato ${c.supplier} encontrado`]];
    if(c.amendment!=='none') steps.push(['e',c.amendment==='published'?'Aditivo 01 mudou o aviso para 60 dias':'Aditivo 01 em revisão · 60 dias preliminar']);
    steps.push(['p',c.auto?'Cláusula 8 · renovação automática':'Renovação depende das partes']);
    if(deadline(c)) steps.push(['z',`Data-limite ${date(deadline(c))}`]);
  } else {text='Esta demonstração responde sobre renovação, aviso, rescisão e responsabilidade no contrato selecionado. Para outra questão, registre uma dúvida para avaliação do escritório.';escalate=true;steps=[['c','Contrato selecionado'],['s','Tema fora dos casos roteirizados']];}
  const reply={...base,id:uid(),from:'assistant',text,source,escalate,question,steps};
  save();
  ui.thinking={question,steps,step:0};
  const toBottom=()=>{const log=$('#messages');log?.scrollTo({top:log.scrollHeight,behavior:brain.reduced()?'auto':'smooth'});};
  render('state',toBottom);
  brain.think(steps.map(s=>s[0]),i=>{ if(!ui.thinking) return; ui.thinking.step=i; const live=$('#brain-live'); if(live){live.innerHTML=stepsHtml(steps,i);toBottom();} },()=>{
    ui.thinking=null; db.chats.push(reply); save();
    render('state',()=>{toBottom(); if(document.activeElement===document.body) $('#chat-input')?.focus({preventScroll:true});});
  });
}

// Dialogs and form handling. All records remain synthetic and local to this browser.
function openModal(title,subtitle,body,wide=false) {
  const dialog=$('#modal');
  dialog.className=wide?'wide':'';
  dialog.setAttribute('aria-labelledby','modal-title'); dialog.setAttribute('aria-describedby','modal-subtitle');
  dialog.innerHTML=`<div class="modal-header"><div><h2 id="modal-title">${title}</h2><p id="modal-subtitle">${subtitle}</p></div><button class="icon-btn" data-action="close-modal" aria-label="Fechar janela">${icon('close')}</button></div><div class="modal-body">${body}</div>`;
  if(!dialog.open) dialog.showModal();
}
function closeModal() { $('#modal').close(); }
function showSource(c,type) {
  if(!allowed(c)||c.hasDocument===false||(type==='amendment'&&ui.role==='client'&&c.amendment!=='published')) return toast('Esta fonte não está disponível no contexto atual.');
  const amended=type==='amendment';
  openModal('Evidência documental','Transcrição sintética para demonstração · não é um PDF real',
    `<div class="source-toolbar">${badge(amended?'Aditivo formalizado':'Contrato formalizado','green')}<span>${esc(c.code)} · ${amended?'v2':'v1'}</span></div><article class="document-paper"><div class="paper-brand">HORIZONTE LEGAL / ACERVO DEMONSTRATIVO</div><h2>${amended?'Primeiro aditivo contratual':'Instrumento de prestação de serviços'}</h2><p class="paper-parties"><strong>Contratante:</strong> ${esc(company().name)}<br><strong>Contratada:</strong> ${esc(c.supplier)}</p><p>As partes identificadas neste instrumento registram as seguintes condições, para fins exclusivos de demonstração do produto.</p><div class="source-highlight">${esc(sourceText(c,type))}</div><p>As demais disposições permanecem sujeitas ao conjunto documental aplicável. Este conteúdo foi criado para explorar a navegação e a rastreabilidade do protótipo.</p><div class="paper-signature">Documento fictício · sem validade contratual</div><div class="paper-footer">${amended?'Cláusula 2 · página 1':type==='liability'?'Cláusula 12 · página 8':type==='rescission'?'Cláusula 9 · página 6':'Cláusula 8 · página 5'}<span>Fonte: acervo sintético</span></div></article>`,true);
}
function a11yPanel() {
  const a=ui.a11y;
  const sizes=[['md','Padrão','Aa'],['lg','Grande','Aa'],['xl','Muito grande','Aa']];
  const toggle=(key,label,desc)=>`<label class="a11y-toggle"><span><strong>${label}</strong><small>${desc}</small></span><input type="checkbox" role="switch" data-a11y="${key}" ${a[key]?'checked':''}><span class="switch" aria-hidden="true"></span></label>`;
  openModal('Acessibilidade','Ajuste a leitura deste protótipo. As preferências ficam salvas neste navegador.',
    `<div class="a11y-dialog"><fieldset class="a11y-sizes"><legend>Tamanho do texto</legend><div>${sizes.map(([v,l,s],i)=>`<label class="a11y-size size-${v}"><input type="radio" name="a11y-text" value="${v}" data-a11y="text" ${a.text===v?'checked':''}><span class="sample" aria-hidden="true">${s}</span><span>${l}</span></label>`).join('')}</div></fieldset>
    <div class="a11y-list">${toggle('contrast','Alto contraste','Textos secundários e bordas mais escuros.')}${toggle('motion','Reduzir animações','Remove movimentos e transições de página.')}${toggle('links','Destacar links','Sublinha todos os links do conteúdo.')}</div></div>
    <p class="a11y-keys">${icon('book')}<span><strong>Teclado:</strong> Tab avança · Shift+Tab volta · Enter ativa · Esc fecha.</span></p>
    <div class="modal-actions">${button('Restaurar padrão','a11y-reset','secondary','reset')}${button('Concluir','close-modal','primary','check')}</div>`,true);
}
function guide() {
  openModal('Explore a plataforma','Três perspectivas sobre o mesmo contexto jurídico.',
    `<div class="guide-grid"><div>${icon('review')}<h3>Advogado</h3><p>Carteira, documentos, negociação, revisão, prazos e atendimento de dúvidas.</p>${button('Entrar como advogado','role','secondary','arrow','lawyer')}</div><div>${icon('building')}<h3>Empresa</h3><p>Conteúdo compartilhado, conclusões publicadas, assistente e dúvidas para o escritório.</p>${button('Entrar como empresa','role','secondary','arrow','client')}</div><div>${icon('users')}<h3>Administração</h3><p>Empresas, usuários, responsáveis e definições de operação.</p>${button('Entrar como administrador','role','secondary','arrow','admin')}</div></div>
    <div class="guide-scenario"><h3>Experimente a mudança de 30 para 60 dias</h3><ol><li>Como advogado, abra o contrato Alfa Cloud.</li><li>Inclua o aditivo de exemplo e confira a alteração.</li><li>Troque para Empresa: o prazo estará em revisão.</li><li>Volte ao advogado, revise e publique a conclusão.</li><li>No portal, consulte a nova regra e pergunte ao assistente.</li></ol>${button('Começar pelo contrato Alfa','start-case','primary','arrow')}</div><div class="callout neutral">${icon('book')}<p>Visual Klaus baseado no mockup fornecido. Calendário, gráficos, fontes e atalhos usam os registros da demonstração. Dados sintéticos e IA roteirizada; sem autenticação real, análise de PDF ou conexão com AWS.</p></div>`,true);
}
function showReview(c) {
  if(!lawyer()) return;
  if(!amendmentPending(c)) return toast('Não há alteração de aditivo pendente neste contrato.');
  openModal('Revisar alteração contratual',`${c.supplier} · ${c.code}`,
    `<div class="review-compare"><div><span class="eyebrow">CONTRATO ORIGINAL</span><h3>30 dias</h3><p>Cláusula 8 · aviso para não renovar.</p></div>${icon('arrow')}<div><span class="eyebrow">ADITIVO 01</span><h3>60 dias</h3><p>Cláusula 2 · efeitos a partir de 05/12/2026.</p></div></div>
    <blockquote class="review-quote">${esc(sourceText(c,'amendment'))}</blockquote>
    <p class="form-note">Alcance: somente aviso para impedir renovação. Rescisão e responsabilidade não foram alteradas pelo aditivo.</p>
    ${c.amendment==='pending'?`<form id="review-form" data-id="${c.id}"><label class="check-label"><input type="checkbox" name="verified" required> Conferi o vínculo, a vigência e o trecho que sustenta a alteração.</label><label>Observação da revisão<textarea name="comment" rows="2" maxlength="1000" placeholder="Registro opcional da conferência"></textarea></label><div class="modal-actions"><button class="btn secondary" type="button" data-action="close-modal">Voltar</button><button class="btn primary" type="submit">${icon('check')}Confirmar revisão</button></div></form>`:
    `<form id="publish-form" data-id="${c.id}"><div class="callout success">${icon('check')}<p>Achado revisado por Marina Costa. A publicação atualizará a tabela e o contexto do assistente.</p></div><label class="check-label"><input type="checkbox" name="share" required> Compartilhar o aditivo e sua evidência com a empresa.</label><div class="modal-actions"><button class="btn secondary" type="button" data-action="close-modal">Depois</button><button class="btn primary" type="submit">${icon('eye')}Publicar conclusão</button></div></form>`}`,true);
}
function openUpload(c) {
  openModal('Adicionar documento','Explore a inclusão de documentos com exemplos sintéticos.',
    `<div class="upload-zone">${icon('upload')}<h3>Documento vinculado a ${esc(c.supplier)}</h3><p>Neste protótipo, escolha um cenário de exemplo.<br>Arquivos reais não serão enviados nem analisados.</p></div><form id="upload-form" data-id="${c.id}"><label>Cenário<select name="scenario">${c.id==='alfa'&&c.amendment==='none'?'<option value="amendment">Aditivo 01 · aviso de 30 para 60 dias</option>':''}<option value="unreadable">PDF digitalizado · sem texto selecionável</option><option value="error">Falha temporária no processamento</option></select></label><div class="modal-actions"><button type="button" class="btn secondary" data-action="close-modal">Cancelar</button><button type="submit" class="btn primary">${icon('upload')}Simular inclusão</button></div></form>`);
}
function addAmendment(c) {
  if(!lawyer()||c.id!=='alfa'||c.amendment!=='none') return;
  c.amendment='pending';c.reviewed=false;c.published=false;
  event('Aditivo 01 incluído', 'Aviso de Alfa: 30 → 60 dias. Aguardando revisão; os demais contratos permanecem inalterados.',c,false);
  event('Atualização em revisão','Há uma alteração documental em avaliação pelo escritório. Aguarde a conclusão publicada.',c,true);
  db.chats=db.chats.filter(m=>m.contract!==c.id);save();closeModal();navigate(`contract/${c.id}`);toast('Aditivo incluído. A conclusão anterior está marcada como histórica.');
}
function newQuestion(id,question='') {
  const list=contracts();
  openModal('Registrar dúvida','A pergunta ficará vinculada ao contrato e disponível ao escritório.',
    `<form id="question-form"><label>Contrato<select name="contract">${list.map(c=>`<option value="${c.id}" ${c.id===id?'selected':''}>${esc(c.supplier)}</option>`).join('')}</select></label><label>Sua pergunta<textarea name="question" required rows="4" maxlength="2000" placeholder="Descreva o que você precisa entender…">${esc(question)}</textarea></label><div class="modal-actions"><button class="btn secondary" type="button" data-action="close-modal">Cancelar</button><button class="btn primary" type="submit">Registrar dúvida</button></div></form>`);
}
function openContractForm(c) {
  openModal(c?'Editar contrato':'Novo contrato',`${company().name} · registro demonstrativo`,
    `<form id="contract-form" ${c?`data-id="${c.id}"`:''}><div class="form-grid"><label>Fornecedor<input name="supplier" required maxlength="100" value="${esc(c?.supplier)}" placeholder="Nome do fornecedor"></label><label>Título do contrato<input name="title" required maxlength="120" value="${esc(c?.title)}" placeholder="Serviço ou objeto contratado"></label><label>Identificador interno<input name="code" required maxlength="40" value="${esc(c?.code||`CTR-2026-${String(contracts().length+1).padStart(3,'0')}`)}"></label><label>Categoria<select name="category">${['Tecnologia','Serviços','Logística','Consultoria','Pessoas','Comunicação'].map(v=>`<option ${c?.category===v?'selected':''}>${v}</option>`).join('')}</select></label><label>Etapa<select name="stage">${['Cadastro','Negociação','Aguardando formalização','Vigente','Encerrado'].map(v=>`<option ${c?.stage===v?'selected':''}>${v}</option>`).join('')}</select></label><label>Fim da vigência<input type="date" name="end" value="${esc(c?.end)}"></label></div><p class="form-note">O cadastro não gera conclusões jurídicas. Novos contratos aguardam documentos e revisão.</p><div class="modal-actions">${c?button(c.archived?'Desarquivar':'Arquivar contrato','archive','danger-btn','',c.id):''}<button type="button" class="btn secondary" data-action="close-modal">Cancelar</button><button type="submit" class="btn primary">Salvar contrato</button></div></form>`,true);
}

document.addEventListener('click',e=>{
  const el=e.target.closest('[data-action]'); if(!el) return;
  const action=el.dataset.action,id=el.dataset.id,c=db.contracts.find(x=>x.id===id);
  if(action==='theme'){ui.theme=ui.theme==='light'?'dark':'light';try{localStorage.setItem('klaus-theme',ui.theme);}catch{}render('theme');return;}
  if(action==='metric'){
    ui.stage='';ui.search='';
    if(id==='published'){ui.filter='published';navigate('contracts');}
    else navigate(id);
    return;
  }
  if(action==='stage'){ui.stage=id||'';ui.search='';ui.filter='all';navigate('contracts');return;}
  if(action==='calendar-day'){ui.calendarDay=id;render();return;}
  if(action==='calendar-month'){
    const [year,month]=ui.calendarMonth.split('-').map(Number);
    const next=new Date(Date.UTC(year,month-1+Number(id),1));
    ui.calendarMonth=next.toISOString().slice(0,7);ui.calendarDay=ui.calendarMonth+'-01';render();return;
  }
  if(['source','review-open','upload','add-amendment','edit-contract','review-gap','retry','new-note','correction','archive'].includes(action)&&!allowed(c)) return toast('Ação indisponível no contexto selecionado.');
  if(['review-open','upload','add-amendment','edit-contract','review-gap','retry','new-note','correction','archive','new-contract','answer'].includes(action)&&!lawyer()) return;
  if(['new-company','new-user','toggle-user','assign'].includes(action)&&ui.role!=='admin') return;
  if(action==='role') {
    closeModal();ui.role=id;ui.company='horizonte';ui.search='';ui.filter='all';ui.stage='';ui.chatContract='alfa';navigate('dashboard');return;
  }
  if(action==='menu'){ui.menu=!ui.menu;render('menu');return;}
  if(action==='guide'||action==='profiles') return guide();
  if(action==='close-modal') return closeModal();
  if(action==='a11y') return a11yPanel();
  if(action==='a11y-reset'){ui.a11y={...a11yDefaults};applyA11y();a11yPanel();announce('Preferências de acessibilidade restauradas.');return;}
  if(action==='filter'){ui.filter=id;render();return;}
  if(action==='source') return showSource(c,el.dataset.type||'renewal');
  if(action==='go-agent') return navigate('agent');
  if(action==='review-open') return showReview(c);
  if(action==='upload') return openUpload(c);
  if(action==='add-amendment') return addAmendment(c);
  if(action==='new-question') return newQuestion(id,el.dataset.question);
  if(action==='new-contract') return openContractForm();
  if(action==='edit-contract') return openContractForm(c);
  if(action==='start-case'){closeModal();ui.role='lawyer';ui.company='horizonte';navigate('contract/alfa');return;}
  if(action==='suggestion') return ask(el.dataset.question);
  if(action==='select-company'){ui.company=id;ui.search='';ui.filter='all';ui.stage='';navigate('dashboard');return;}
  if(action==='retry'){delete c.error;event('Nova tentativa concluída','Falha simulada removida. Nenhuma conclusão jurídica adicional foi criada.',c);save();render();toast('Tentativa simulada concluída.');return;}
  if(action==='archive'){c.archived=!c.archived;event(c.archived?'Contrato arquivado':'Contrato desarquivado','Registro e evidências preservados no histórico.',c,true);save();closeModal();navigate('contracts');return;}
  if(action==='toggle-user'){const u=db.users.find(x=>x.id===id);u.active=!u.active;save();render();toast('Situação do cadastro demonstrativo atualizada.');return;}
  if(action==='reset') return openModal('Restaurar demonstração?','Esta ação remove somente as alterações deste protótipo neste navegador.',`<p>Os contratos, dúvidas, conversas e cadastros voltarão ao conjunto sintético inicial. Nenhum serviço externo será alterado.</p><div class="modal-actions">${button('Cancelar','close-modal','secondary')}${button('Restaurar dados de exemplo','confirm-reset','primary','reset')}</div>`);
  if(action==='confirm-reset'){db=seed();save();ui.search='';ui.filter='all';ui.stage='';ui.company='horizonte';ui.calendarMonth=TODAY.slice(0,7);ui.calendarDay=TODAY;closeModal();navigate('dashboard');toast('Demonstração restaurada.');return;}
  if(action==='review-gap') return openModal('Revisar lacuna documental',`${c.supplier} · ausência de documento aplicável`,
    `<blockquote>${esc(sourceText(c))}</blockquote><p>A revisão pode confirmar que não há evidência suficiente. A publicação informará a lacuna ao cliente sem apresentar um prazo conclusivo.</p><form id="gap-form" data-id="${c.id}"><label class="check-label"><input type="checkbox" required> Conferi a ausência do aditivo e autorizo publicar a necessidade de revisão.</label><div class="modal-actions"><button type="submit" class="btn primary">Publicar lacuna identificada</button></div></form>`);
  if(action==='new-note') return openModal('Novo registro de negociação','Uma proposta registrada não substitui uma regra formalizada.',
    `<form id="note-form" data-id="${c.id}"><label>Título<input name="title" required maxlength="120"></label><label>Registro<textarea name="text" required rows="4" maxlength="3000"></textarea></label><label>Visibilidade<select name="visibility"><option value="internal">Interna · somente escritório</option><option value="shared">Compartilhada com a empresa</option></select></label><div class="modal-actions"><button type="submit" class="btn primary">Salvar registro</button></div></form>`);
  if(action==='correction') return openModal('Registrar correção para revisão',`${c.supplier} · ${el.dataset.category}`,
    `<form id="correction-form" data-id="${c.id}" data-category="${esc(el.dataset.category)}"><label>Correção proposta<textarea name="value" required rows="3" maxlength="1500"></textarea></label><label>Justificativa e fonte<textarea name="reason" required rows="2" maxlength="1500" placeholder="Indique o documento e a cláusula."></textarea></label><p class="form-note">Neste protótipo, a proposta fica registrada no histórico interno para conferência. Não altera automaticamente a conclusão publicada.</p><div class="modal-actions"><button type="submit" class="btn primary">Registrar proposta</button></div></form>`);
  if(action==='answer'){const q=db.questions.find(x=>x.id===id);if(q?.company!==ui.company)return;return openModal('Responder à empresa',q.text,`<form id="answer-form" data-id="${q.id}"><label>Resposta do escritório<textarea name="answer" required rows="5" maxlength="3000"></textarea></label><div class="modal-actions"><button class="btn primary" type="submit">Publicar resposta</button></div></form>`);}
  if(action==='new-company') return openModal('Nova empresa cliente','Cadastro local para explorar a organização da carteira.',`<form id="company-form"><label>Razão social / nome<input name="name" required maxlength="100"></label><label>Setor<input name="sector" required maxlength="100"></label><label>Advogado responsável<input name="owner" value="Marina Costa" required maxlength="100"></label><div class="modal-actions"><button class="btn primary" type="submit">Cadastrar empresa</button></div></form>`);
  if(action==='assign'){const co=db.companies.find(x=>x.id===id);return openModal('Definir responsável',co.name,`<form id="assign-form" data-id="${id}"><label>Advogado responsável<input name="owner" value="${esc(co.owner)}" required maxlength="100"></label><p class="form-note">Atribuição demonstrativa. Permissões reais serão aplicadas no backend de produção.</p><div class="modal-actions"><button class="btn primary" type="submit">Salvar responsável</button></div></form>`);}
  if(action==='new-user') return openModal('Novo usuário','Exemplo de cadastro. Nenhum convite ou e-mail será enviado.',`<form id="user-form"><label>Nome<input name="name" required maxlength="100"></label><label>E-mail demonstrativo<input name="email" type="email" required placeholder="nome@example.test"></label><label>Perfil<select name="role"><option>Advogado</option><option>Empresa</option><option>Administrador</option></select></label><label>Vínculo<select name="company"><option>Escritório</option>${db.companies.map(co=>`<option>${esc(co.name)}</option>`).join('')}</select></label><div class="modal-actions"><button class="btn primary" type="submit">Cadastrar usuário</button></div></form>`);
});
document.addEventListener('submit',e=>{
  const form=e.target;
  if(!form.matches('form')) return;
  e.preventDefault();
  if(!form.reportValidity()) return;
  const values=Object.fromEntries(new FormData(form));
  const c=db.contracts.find(x=>x.id===form.dataset.id);
  if(['review-form','publish-form','gap-form','note-form','correction-form','contract-form','upload-form','answer-form'].includes(form.id)&&!lawyer()) return;
  if(['company-form','user-form','assign-form','settings-form'].includes(form.id)&&ui.role!=='admin') return;
  if(c&&!allowed(c)) return;
  if(form.id==='chat-form') {if(values.question.trim())ask(values.question.trim());return;}
  if(form.id==='review-form'){c.amendment='reviewed';c.reviewed=true;event('Alteração revisada','Prazo de 60 dias confirmado. '+(values.comment||'Aguardando publicação e liberação da evidência.'),c);save();render();showReview(c);return;}
  if(form.id==='publish-form'){
    if(c.amendment!=='reviewed'||!values.share)return;
    c.amendment='published';c.notice=60;c.published=true;c.reviewed=true;
    event('Nova regra publicada: aviso de 60 dias','Aditivo 01, cláusula 2. Prazo anterior de 30 dias preservado como histórico; demais contratos inalterados.',c,true);
    db.chats=db.chats.filter(m=>m.contract!==c.id);save();closeModal();render();toast('Conclusão e evidência publicadas. O portal já apresenta 60 dias.');return;
  }
  if(form.id==='upload-form'){
    if(values.scenario==='amendment')return addAmendment(c);
    c.error=values.scenario==='unreadable'?'O PDF de exemplo não contém texto selecionável. OCR não faz parte deste MVP.':'O serviço de análise está temporariamente indisponível neste cenário.';
    event('Falha de processamento simulada',c.error,c);save();closeModal();render();return;
  }
  if(form.id==='gap-form'){c.published=true;c.reviewed=true;event('Lacuna documental publicada','O escritório confirmou a ausência do aditivo. Não há prazo conclusivo.',c,true);}
  if(form.id==='note-form'){
    c.notes.unshift({id:uid(),title:values.title.trim(),text:values.text.trim(),shared:values.visibility==='shared',date:TODAY,author:people[ui.role][0]});
    event('Registro de negociação adicionado',values.title,c,values.visibility==='shared');
  }
  if(form.id==='correction-form') event(`Correção proposta: ${form.dataset.category}`,`${values.value} Justificativa e fonte: ${values.reason}`,c,false);
  if(form.id==='question-form'){
    const target=db.contracts.find(x=>x.id===values.contract);if(!allowed(target)||!values.question.trim())return;
    db.questions.unshift({id:uid(),contract:target.id,company:ui.company,author:people[ui.role][0],date:TODAY,text:values.question.trim(),status:'Aberta',answer:''});
    event('Dúvida registrada',values.question.trim(),target,true);
  }
  if(form.id==='answer-form'){const q=db.questions.find(x=>x.id===form.dataset.id);if(q.company!==ui.company)return;q.answer=values.answer.trim();q.status='Respondida';q.answeredBy=people[ui.role][0];q.answeredAt=TODAY;}
  if(form.id==='company-form'){
    const name=values.name.trim();if(!name)return;
    db.companies.push({id:uid(),name,sector:values.sector.trim(),owner:values.owner.trim(),initials:name.slice(0,2).toUpperCase(),color:'#e6ede8'});
  }
  if(form.id==='assign-form'){const co=db.companies.find(x=>x.id===form.dataset.id);co.owner=values.owner.trim();db.contracts.filter(x=>x.company===co.id).forEach(x=>x.owner=co.owner);}
  if(form.id==='user-form'){
    if(db.users.some(u=>u.email.toLowerCase()===values.email.trim().toLowerCase()))return toast('Já existe um cadastro com este e-mail.');
    db.users.push({id:uid(),name:values.name.trim(),email:values.email.trim(),role:values.role,company:values.company,active:true});
  }
  if(form.id==='settings-form'){db.settings={alerts:values.alerts.trim(),timezone:values.timezone};save();toast('Preferências demonstrativas salvas.');return;}
  if(form.id==='contract-form'){
    if(db.contracts.some(x=>x.id!==c?.id&&x.company===ui.company&&x.code===values.code.trim()))return toast('Esse identificador já existe nesta empresa.');
    const fields={supplier:values.supplier.trim(),title:values.title.trim(),code:values.code.trim(),category:values.category,stage:values.stage,end:values.end||null};
    if(!fields.supplier||!fields.title||!fields.code)return toast('Preencha os campos obrigatórios.');
    if(c) {Object.assign(c,fields);event('Cadastro do contrato atualizado','Informações de identificação e acompanhamento atualizadas.',c,true);}
    else {const fresh={...fields,id:uid(),company:ui.company,notice:null,auto:null,initials:fields.supplier.slice(0,2).toUpperCase(),color:'#e3ebe5',owner:company().owner,start:null,published:false,reviewed:false,gap:false,archived:false,amendment:'none',shared:true,hasDocument:false,rescission:'Não analisada.',liability:'Não analisada.',notes:[]};db.contracts.push(fresh);event('Contrato cadastrado','Aguardando documentos e revisão.',fresh,true);}
  }
  save();closeModal();render();toast('Registro salvo na demonstração.');
});
document.addEventListener('change',e=>{
  const pref=e.target.dataset?.a11y;
  if(pref){ ui.a11y[pref]=pref==='text'?e.target.value:e.target.checked; applyA11y(); announce(pref==='text'?'Tamanho do texto alterado.':`${e.target.closest('label').querySelector('strong').textContent} ${e.target.checked?'ativado':'desativado'}.`); return; }
  if(e.target.id==='company-select'){ui.company=e.target.value;ui.search='';ui.filter='all';ui.stage='';ui.chatContract=contracts()[0]?.id||'';navigate('dashboard');}
  if(e.target.id==='chat-contract'){ui.chatContract=e.target.value;brain.reset();render();}
});
document.addEventListener('input',e=>{
  if(e.target.id==='contract-search'){ui.search=e.target.value;$('#contracts-table').innerHTML=contractTable(filtered(contracts()));clearTimeout(announce.timer);announce.timer=setTimeout(()=>{const n=$('#contracts-table').querySelectorAll('.record-card').length;announce(n?`${n} ${n===1?'contrato encontrado':'contratos encontrados'}.`:'Nenhum contrato encontrado.');},500);}
  const key=e.target.dataset?.search;
  if(key&&lists[key]){ui.q[key]=e.target.value;const area=$(`#list-${key}`);if(!area)return;area.innerHTML=lists[key]();
    clearTimeout(announce.timer); announce.timer=setTimeout(()=>{const n=area.querySelectorAll('.record-card,.timeline-entry,.question-card,.client-card,.review-card').length;announce(n?`${n} ${n===1?'resultado':'resultados'}.`:'Nenhum resultado.');},500);}
});
$('#modal').addEventListener('click',e=>{if(e.target===$('#modal'))closeModal();});
// Same contract, different tab: animate only the tab content. Anything else is a page change.
let lastRoute=route();
window.addEventListener('hashchange',()=>{
  const r=route(), sameContract=r.page==='contract'&&lastRoute.page==='contract'&&r.id===lastRoute.id;
  lastRoute=r; ui.menu=false;
  render(sameContract?'tab':'page',()=>{
    if(sameContract){ $('.detail-tabs a.active')?.focus({preventScroll:true}); return; }
    window.scrollTo(0,0);
    // Move focus to the new page title so screen readers announce it and Tab continues from the content.
    const h=$('#main h1'); if(h){ h.tabIndex=-1; h.focus({preventScroll:true}); }
  });
});
render('page');
