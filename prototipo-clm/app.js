import { seed, TODAY, STORAGE_KEY, sourceText } from './data.js';

const $ = (s, parent=document) => parent.querySelector(s);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const uid = () => crypto.randomUUID();
let storageAvailable = true;
let db;
try { const saved = JSON.parse(localStorage.getItem(STORAGE_KEY)); db = saved?.version === 1 && Array.isArray(saved.contracts) ? saved : seed(); }
catch { db = seed(); storageAvailable = false; }
let ui = {role:'lawyer',company:'horizonte',search:'',filter:'all',stage:'',chatContract:'alfa',menu:false,selectedQuestion:null,calendarMonth:TODAY.slice(0,7),calendarDay:TODAY,theme:'light'};
try { ui.theme=localStorage.getItem('klaus-theme')==='dark'?'dark':'light'; } catch {}
const roleNames = {lawyer:'Advogado',client:'Empresa',admin:'Administração'};
const people = {lawyer:['Marina Costa','Advogada responsável','MC'],client:['Rafael Lima','Horizonte Tecnologia','RL'],admin:['Alex Almeida','Administrador do escritório','AA']};
const iconPaths = {
  grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  home:'<path d="m3 11 9-8 9 8M5 10v11h14V10M9 21v-7h6v7"/>',
  moon:'<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
  link:'<path d="m10 13 4-4M8 16l-2 2a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0M16 8l2-2a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0" transform="translate(1 0) scale(.9)"/>',
  shield:'<path d="m12 3 8 3v6c0 5-4 8-8 10-4-2-8-5-8-10V6zM8 12l3 3 5-6"/>',
  building:'<path d="M4 21V5l8-2v18M12 8h8v13M2 21h20M7 7h2M7 11h2M7 15h2M15 12h2M15 16h2"/>',
  file:'<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 12h8M8 16h6"/>',
  check:'<path d="m5 12 4 4L19 6"/>',
  review:'<path d="M9 3H5a2 2 0 0 0-2 2v15h15v-4M9 3v4h6V3zM14 14l6-6 2 2-6 6-3 1z"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18M8 15h2M14 15h2"/>',
  spark:'<path d="m12 3 2.7 6.3L21 12l-6.3 2.7L12 21l-2.7-6.3L3 12l6.3-2.7zM20 2v4M18 4h4"/>',
  chat:'<path d="M21 11a8 8 0 0 1-8 8H7l-5 3 2-6a8 8 0 1 1 17-5zM8 10h8M8 14h5"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  users:'<circle cx="9" cy="8" r="3"/><path d="M3 21v-3a6 6 0 0 1 12 0v3M16 5a3 3 0 0 1 0 6M18 15a5 5 0 0 1 3 5"/>',
  settings:'<path d="m9 3-1 3-3 1v4l-2 1 2 2v4l3 1 1 2h6l1-2 3-1v-4l2-2-2-1V7l-3-1-1-3z"/><circle cx="12" cy="12" r="3"/>',
  search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  arrow:'<path d="M4 12h16m-6-6 6 6-6 6"/>',
  chevron:'<path d="m9 5 7 7-7 7"/>',
  down:'<path d="m6 9 6 6 6-6"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  bell:'<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 10h18c0-3-3-3-3-10M9 21h6"/>',
  external:'<path d="M14 3h7v7M21 3 11 13M10 3H4v17h17v-6"/>',
  lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V6a4 4 0 0 1 8 0v4M12 14v3"/>',
  alert:'<path d="m12 3 10 18H2zM12 9v5M12 17h.01"/>',
  upload:'<path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/>',
  close:'<path d="m6 6 12 12M18 6 6 18"/>',
  eye:'<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  back:'<path d="M20 12H4m6-6-6 6 6 6"/>',
  send:'<path d="m22 2-7 20-4-9-9-4zM22 2 11 13"/>',
  reset:'<path d="M3 10a9 9 0 1 1 1 8M3 3v7h7"/>',
  book:'<path d="M12 5c-3-3-7-3-10-2v16c3-1 7-1 10 2 3-3 7-3 10-2V3c-3-1-7-1-10 2zM12 5v16"/>',
  menu:'<path d="M3 6h18M3 12h18M3 18h18"/>',
  logout:'<path d="M9 3H3v18h6M9 12h12m-4-4 4 4-4 4"/>'
};
function icon(name, cls='') { return `<svg class="icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${iconPaths[name] || iconPaths.file}</svg>`; }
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
function navigate(page) { if(location.hash===`#/${page}`) render(); else location.hash=`#/${page}`; ui.menu=false; }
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
function contractTable(list,{compact=false}={}) {
  if(!list.length) return empty('Nenhum contrato encontrado','Tente outro termo ou altere os filtros.','search');
  return `<div class="table-scroll"><table class="data-table"><thead><tr><th>Fornecedor / contrato</th><th>Renovação</th><th>Aviso prévio</th>${compact?'':'<th>Fim da vigência</th>'}<th>Situação da análise</th><th><span class="sr-only">Acessar contrato</span></th></tr></thead><tbody>${list.map(c=>`<tr>
    <td><a class="supplier-link" href="#/contract/${c.id}">${avatar(c)}<span><strong>${esc(c.supplier)}</strong><span class="cell-sub">${esc(c.code)} · ${esc(c.category)}</span></span></a></td>
    <td>${blocked(c)||c.gap||c.hasDocument===false||c.auto==null?'<span class="muted">Em análise</span>':c.auto?'<span class="auto-label">'+icon('reset')+'Automática</span>':'Expressa'}</td>
    <td>${noticeDisplay(c)}</td>${compact?'':`<td>${date(c.end)}</td>`}<td>${badge(...status(c))}</td>
    <td><a class="icon-btn" href="#/contract/${c.id}" aria-label="Abrir contrato ${esc(c.supplier)}">${icon('chevron')}</a></td></tr>`).join('')}</tbody></table></div>`;
}
function contextSelect() {
  if(ui.role==='client') return `<div class="context-lock">${icon('building')}<span>${esc(company().name)}</span>${icon('lock')}</div>`;
  if(ui.role==='admin') return `<div class="context-lock">${icon('building')}<span>Escritório · Administração</span></div>`;
  return `<label class="context-select">${icon('building')}<select id="company-select" aria-label="Empresa cliente">${db.companies.map(c=>`<option value="${c.id}" ${c.id===ui.company?'selected':''}>${esc(c.name)}</option>`).join('')}</select></label>`;
}
function render() {
  document.documentElement.dataset.theme=ui.theme;
  const r=route();
  const nav=ui.role==='admin' ? [['dashboard','home','Início'],['clients','building','Empresas clientes'],['users','users','Usuários e acessos'],['settings','settings','Configurações']] :
    [['dashboard','home','Início'],['contracts','file','Contratos'],...(lawyer()?[['reviews','shield','Revisões e publicação'],['portal','users','Portal do cliente'],['clients','building','Meus clientes']]:[]),['sources','link','Fontes e evidências'],['deadlines','calendar','Prazos e avisos'],['questions','chat','Dúvidas'],['history','clock','Histórico'],['agent','spark','Perguntar ao Klaus']];
  const permitted=nav.some(n=>n[0]===r.page) || (r.page==='contract'&&ui.role!=='admin');
  const reviewCount=contracts().filter(c=>pending(c)||c.gap||!c.published).length;
  const person=people[ui.role];
  $('#app').innerHTML=`
  <aside class="sidebar ${ui.menu?'open':''}">
    <a class="brand" href="#/dashboard" aria-label="Klaus · início"><img src="/klaus-symbol.svg" alt="" width="44" height="34"><span>Klaus</span></a>
    <div class="workspace-label">ESCRITÓRIO DEMONSTRATIVO</div><div class="workspace-name"><span class="workspace-dot"></span>Costa & Associados${icon('down')}</div>
    <div class="nav-label">${ui.role==='client'?'PORTAL DA EMPRESA':ui.role==='admin'?'ADMINISTRAÇÃO':'ÁREA DE TRABALHO'}</div>
    <nav aria-label="Navegação principal">${nav.map(([page,ico,label])=>`<a href="#/${page}" ${r.page===page?'aria-current="page"':''} class="nav-item ${page==='agent'?'nav-klaus':''} ${r.page===page||(r.page==='contract'&&page==='contracts')?'active':''}">${icon(ico)}<span>${label}</span>${page==='reviews'&&reviewCount?`<span class="nav-count">${reviewCount}</span>`:''}</a>`).join('')}</nav>
    <div class="sidebar-bottom"><div class="sidebar-tools">${ui.role!=='admin'?`<a href="#/deadlines" class="icon-btn" aria-label="Ver notificações e prazos">${icon('bell')}</a>`:''}<button class="icon-btn" data-action="theme" aria-label="${ui.theme==='light'?'Ativar modo noturno':'Ativar modo claro'}">${icon('moon')}</button><button class="icon-btn" data-action="guide" aria-label="Guia do protótipo">${icon('book')}</button><span class="sidebar-person">${person[0].split(' ')[0]}</span><button class="profile-avatar" data-action="profiles" aria-label="Alternar perfil da demonstração">${person[2]}</button></div><div class="sidebar-caption">${person[1]}</div></div>
  </aside>
  <div class="workspace">
    <div class="prototype-bar"><span><span class="live-dot"></span>PROTÓTIPO INTERATIVO <span class="prototype-detail">· Dados sintéticos · IA simulada</span></span><div class="role-switch" aria-label="Escolher perfil da demonstração">${Object.entries(roleNames).map(([key,label])=>`<button data-action="role" data-id="${key}" class="${ui.role===key?'selected':''}" aria-pressed="${ui.role===key}">${label}</button>`).join('')}</div><button class="demo-help" data-action="guide">${icon('book')} Guia do protótipo</button></div>
    <header class="topbar"><div class="topbar-left"><button class="icon-btn mobile-toggle" data-action="menu" aria-label="Abrir navegação">${icon('menu')}</button>${contextSelect()}</div><div class="topbar-right"><span class="topbar-date">${icon('calendar')}05 dez 2026</span>${ui.role!=='admin'?`<a class="icon-btn notification" href="#/deadlines" aria-label="Ver prazos e avisos">${icon('bell')}<i></i></a>`:''}<span class="top-avatar">${person[2]}</span></div></header>
    <main id="main" tabindex="-1">${!permitted?empty('Área não disponível neste perfil','Escolha uma opção no menu para continuar.','lock'):renderPage(r)}</main>
    <footer class="app-footer"><span>Dados sintéticos · Klaus · BLIS II</span><span>${storageAvailable?'Alterações salvas neste navegador':'Sem persistência'} <button data-action="reset">Restaurar demonstração</button></span></footer>
  </div>`;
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
  const visibleHistory=db.events.filter(e=>e.company===ui.company&&(lawyer()||e.shared));
  const weekDates=Array.from({length:7},(_,i)=>{const d=new Date('2026-11-30T12:00:00Z');d.setUTCDate(d.getUTCDate()+i);return d.toISOString().slice(0,10);});
  const reviewedByDay=weekDates.map(day=>visibleHistory.filter(e=>e.date===day&&/revisad|publicad/i.test(e.title)).length);
  return `<section class="welcome-hero">
    <svg class="hero-orbits" aria-hidden="true" viewBox="0 0 400 300"><circle cx="330" cy="250" r="170" fill="#5E1A2A"/><g fill="none" stroke="#8C2F45" stroke-width="1.5">${[190,210,230,250,270].map(r=>`<circle cx="330" cy="250" r="${r}"/>`).join('')}</g></svg>
    <div class="welcome-copy"><p class="welcome-greeting">Boa tarde, <strong>${people[ui.role][0].split(' ')[0]}</strong> · ${lawyer()?'Jurídico':'Portal do cliente'} · sábado, 5 de dezembro</p>
    <h1>${lawyer()?pend?`${pend} ${pend===1?'contrato espera':'contratos esperam'}<br>a sua <em>revisão</em>`:'Sua carteira está<br>com as revisões <em>em dia</em>':`Seus contratos.<br>Seu contexto. <em>Clareza.</em>`}</h1>
    <div class="hero-actions">${lawyer()?`<a href="#/reviews" class="btn primary">Revisar agora</a>`:`<a href="#/contracts" class="btn primary">Consultar contratos</a>`}<a href="#/agent" class="btn hero-secondary">Perguntar ao Klaus</a></div></div>
    <div class="week-card"><div class="week-total"><strong>${reviewedByDay.reduce((a,b)=>a+b,0)}</strong><span>registros de revisão<br>e publicação na semana</span></div><div class="week-days">${weekDates.map((d,i)=>`<span><b class="${reviewedByDay[i]?'filled':''} ${d===TODAY?'today':''}">${reviewedByDay[i]||''}</b><small>${['S','T','Q','Q','S','S','D'][i]}</small></span>`).join('')}</div><a href="#/history" class="week-caption">Conferir histórico ${icon('arrow')}</a></div>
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
    <section class="panel"><div class="panel-heading"><div><h2>Contratos em acompanhamento <span class="count">${total}</span></h2><p>Regras aplicáveis, fontes e situação da análise.</p></div><div class="heading-actions">${lawyer()?button('Novo contrato','new-contract','secondary','plus'):''}<a href="#/contracts" class="text-link">Ver todos ${icon('arrow')}</a></div></div>${contractTable(list.slice(0,5),{compact:true})}</section>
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
  return `<section class="panel portfolio-panel"><div class="panel-heading"><h2>Carteira de contratos</h2><a class="text-link" href="#/contracts">Ver todos</a></div><div class="portfolio-chart"><div class="portfolio-total">${ring(String(list.length),list.length?100:0)}<span>não arquivados</span></div><div class="stage-bars">${stages.map(([value,label],i)=>`<button data-action="stage" data-id="${value}" aria-label="${counts[i]} contratos em ${value}"><strong>${counts[i]}</strong><span class="stage-bar ${value==='Vigente'?'highlight':''}" style="--bar-height:${counts[i]?18+counts[i]/peak*65:3}px"></span><small>${label}</small></button>`).join('')}</div></div><p class="portfolio-summary">${list.filter(c=>c.stage==='Vigente').length} contratos estão vigentes. Selecione uma etapa para consultar a carteira.</p><div class="portfolio-facts"><a href="#/deadlines"><strong>${inMonth}</strong><span>vigências terminam<br>no mês selecionado</span></a><a href="#/deadlines"><strong>${soon}</strong><span>avisos vencem<br>em até 30 dias</span></a><a href="#/deadlines"><strong class="wine-text">${overdue}</strong><span>avisos com<br>prazo vencido</span></a></div></section>`;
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
  return `<section class="panel calendar-panel"><div class="calendar-heading"><div><h2>${name}</h2><small>${year} · ${entries.length} ${entries.length===1?'evento':'eventos'}</small></div><div><button class="icon-btn" data-action="calendar-month" data-id="-1" aria-label="Mês anterior">${icon('back')}</button><button class="icon-btn" data-action="calendar-month" data-id="1" aria-label="Próximo mês">${icon('arrow')}</button></div></div><div class="calendar-grid">${['S','T','Q','Q','S','S','D'].map((d,i)=>`<span class="calendar-weekday" aria-label="${['Segunda','Terça','Quarta','Quinta','Sexta','Sábado','Domingo'][i]}">${d}</span>`).join('')}${'<span></span>'.repeat(offset)}${Array.from({length:days},(_,i)=>{const day=`${ui.calendarMonth}-${String(i+1).padStart(2,'0')}`,event=entries.some(e=>e.date===day);return `<button data-action="calendar-day" data-id="${day}" class="calendar-day ${event?'has-event':''} ${day===TODAY?'today':''} ${ui.calendarDay===day?'selected':''}" aria-label="${date(day)}${event?', com evento contratual':''}" aria-pressed="${ui.calendarDay===day}">${i+1}</button>`;}).join('')}</div><div class="calendar-selection"><span>${date(ui.calendarDay)}</span>${selected.length?selected.map(e=>`<a href="#/contract/${e.contract.id}/deadlines">${e.kind} · ${esc(e.contract.supplier)} ${icon('arrow')}</a>`).join(''):'<p>Nenhum prazo neste dia.</p>'}</div><div class="calendar-legend"><span><i></i>evento</span><span><i class="today-dot"></i>hoje</span></div></section>`;
}
function stat(label,value,ico,sub,tone='') { return `<article class="stat-card"><div class="stat-label">${label}<span class="stat-icon ${tone}">${icon(ico)}</span></div><strong class="stat-value">${value}</strong><span class="stat-sub">${sub}</span></article>`; }
function contractsPage() {
  return pageHeader('CARTEIRA CONTRATUAL','Seus contratos, em contexto.','Consulte as condições aplicáveis, suas evidências e a situação de cada análise.',lawyer()?button('Novo contrato','new-contract','primary','plus'):'')+
    (ui.stage?`<div class="active-filter">Etapa: <strong>${esc(ui.stage)}</strong><button data-action="stage" data-id="" aria-label="Remover filtro de etapa">${icon('close')}</button></div>`:'')+
    `<section class="panel"><div class="filter-bar"><div class="filter-tabs">${[['all','Todos'],['auto','Renovação automática'],['pending','Em revisão'],['published','Publicados']].map(([v,l])=>`<button data-action="filter" data-id="${v}" class="${ui.filter===v?'active':''}">${l}</button>`).join('')}</div><label class="search-box">${icon('search')}<input id="contract-search" type="search" placeholder="Buscar fornecedor ou contrato" value="${esc(ui.search)}" aria-label="Buscar contrato"></label></div><div id="contracts-table">${contractTable(filtered(contracts()))}</div><div class="table-footer">Dados de demonstração · ${contracts().length} contratos nesta empresa <span>Regras de renovação e rescisão são distintas.</span></div></section>`;
}
function sourcesPage() {
  const list=contracts();
  const sources=list.flatMap(c=>{
    if(c.hasDocument===false) return [];
    const docs=[{c,type:'renewal',name:`Contrato · ${c.supplier}`,location:'Cláusula 8 · página 5',visibility:'Compartilhado',state:blocked(c)?'Em revisão':c.error?'Erro de processamento':c.gap?'Lacuna documental':'Fonte vinculada'}];
    if(c.amendment!=='none'&&(lawyer()||c.amendment==='published')) docs.push({c,type:'amendment',name:`Aditivo 01 · ${c.supplier}`,location:'Cláusula 2 · página 1',visibility:c.amendment==='published'?'Compartilhado':'Interno',state:c.amendment==='published'?'Publicado':'Em revisão'});
    return docs;
  });
  return pageHeader('ACERVO E RASTREABILIDADE','Fontes que sustentam cada resposta.','Consulte o documento, seu vínculo e sua situação antes de usar uma conclusão.')+
    `<div class="callout neutral">${icon('link')}<div><strong>Acervo documental por cliente</strong><p>Contratos e aditivos são as duas entradas deste MVP. Integrações com Drive, e-mail e outros sistemas não fazem parte desta versão.</p></div></div>
    <div class="stats-grid sources-stats">${stat('Fontes disponíveis',sources.length,'file','No contexto selecionado')}${stat('Contratos com documento',list.filter(c=>c.hasDocument!==false).length,'link',`${list.length} contratos na carteira`)}${stat(lawyer()?'Com lacuna documental':'Em revisão pelo escritório',list.filter(c=>lawyer()?c.gap:blocked(c)).length,'alert','Exigem conferência','amber')}</div>
    <section class="panel"><div class="panel-heading"><h2>Documentos e evidências</h2><span class="count">${sources.length}</span></div>${sources.length?`<div class="table-scroll"><table class="data-table"><thead><tr><th>Documento</th><th>Vínculo</th><th>Visibilidade</th><th>Situação</th><th>Fonte</th></tr></thead><tbody>${sources.map(s=>`<tr><td><div class="source-name">${icon('file')}<span><strong>${esc(s.name)}</strong><small>${s.location}</small></span></div></td><td><a class="text-link" href="#/contract/${s.c.id}/documents">${esc(s.c.code)}</a></td><td>${badge(s.visibility,s.visibility==='Interno'?'neutral':'green')}</td><td>${badge(s.state,s.state==='Em revisão'||s.c.gap?'amber':s.c.error?'red':'neutral')}</td><td>${sourceButton(s.c,s.type,'Abrir fonte')}</td></tr>`).join('')}</tbody></table></div>`:empty('Nenhuma fonte disponível','Os documentos incluídos nesta carteira aparecerão aqui.','file')}<div class="panel-footnote">${icon('book')}Conteúdo sintético. A lista representa vínculos documentais, não sincronizações com serviços externos.</div></section>`;
}
function portalPage() {
  const list=contracts();
  const published=list.filter(c=>c.published&&!pending(c));
  const sharedNotes=list.reduce((sum,c)=>sum+c.notes.filter(n=>n.shared).length,0);
  return pageHeader('RELACIONAMENTO COM A EMPRESA','O que chega ao seu cliente.','A mesma base jurídica, apresentada conforme a revisão e o compartilhamento.',
    ui.company==='horizonte'?button('Explorar portal da empresa','role','primary','external','client'):'')+
    `<section class="portal-preview panel"><div class="portal-preview-brand">${avatar(company())}<div><span class="eyebrow">PORTAL DO CLIENTE</span><h2>${esc(company().name)}</h2><p>Contexto compartilhado pelo escritório</p></div>${badge('Visão do advogado','neutral')}</div><div class="portal-features"><div>${icon('file')}<strong>${list.filter(c=>c.shared).length} contratos</strong><p>Registros compartilhados com a empresa.</p></div><div>${icon('shield')}<strong>${published.length} análises publicadas</strong><p>Informações revisadas, com suas evidências.</p></div><div>${icon('chat')}<strong>${sharedNotes} registros</strong><p>Histórico de negociação autorizado para consulta.</p></div></div></section>
    <div class="detail-grid"><section class="panel padded"><span class="eyebrow">O CLIENTE PODE</span><h2>Consultar, entender e perguntar.</h2><ul class="feature-list"><li>${icon('check')}Acessar contratos e fontes compartilhados.</li><li>${icon('check')}Consultar conclusões publicadas e prazos.</li><li>${icon('check')}Perguntar ao Klaus no contexto do contrato.</li><li>${icon('check')}Encaminhar dúvidas para o escritório.</li></ul></section><section class="panel padded"><span class="eyebrow">CONTROLE DO ESCRITÓRIO</span><h2>Revisão antes da publicação.</h2><p>Notas internas, achados preliminares e dados de outras empresas ficam fora da visão do cliente. Um novo aditivo sinaliza a atualização pendente, até a publicação.</p><a href="#/reviews" class="text-link">Abrir central de revisão ${icon('arrow')}</a></section></div>
    <div class="callout neutral">${icon('eye')}<p>O personagem de empresa disponível no seletor é Rafael, da Horizonte. ${ui.company==='horizonte'?'O botão acima abre essa experiência.':'Selecione Horizonte para explorar essa experiência.'} A separação neste protótipo é visual; autorização real no backend faz parte da implementação de produção.</p></div>`;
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
  else if(r.tab==='history') content=`<section class="panel"><div class="panel-heading"><h2>Histórico deste contrato</h2></div>${timeline(db.events.filter(e=>e.contract===c.id&&(lawyer()||e.shared)))}</section>`;
  return `<a href="#/contracts" class="back-link">${icon('back')} Voltar aos contratos</a><div class="contract-heading">${avatar(c)}<div><div class="eyebrow">${esc(c.code)} · ${esc(company().name)}</div><h1>${esc(c.supplier)}</h1><p>${esc(c.title)}</p></div><div class="heading-actions">${badge(...status(c))}${lawyer()?button('Adicionar documento','upload','secondary','upload',c.id):button('Registrar dúvida','new-question','secondary','chat',c.id)}</div></div>
  ${c.error?`<div class="callout danger">${icon('alert')}<div><strong>Processamento não concluído</strong><p>${esc(c.error)} Nenhuma nova conclusão foi gerada.</p></div>${lawyer()?button('Tentar novamente','retry','secondary','reset',c.id):''}</div>`:''}
  ${pending(c)?`<div class="callout warning">${icon('clock')}<div><strong>${amendmentPending(c)?'Uma atualização aguarda revisão.':'Contrato aguardando documentos e análise.'}</strong><p>${amendmentPending(c)?lawyer()?'O aditivo pode alterar o aviso para não renovar. Confira a evidência antes de publicar.':'O prazo anterior não deve ser utilizado como uma conclusão atual. A nova regra será exibida após publicação.':'Ainda não há uma conclusão jurídica disponível. O cadastro não substitui a análise documental.'}</p></div>${lawyer()&&amendmentPending(c)?button('Revisar alteração','review-open','secondary','review',c.id):''}</div>`:''}
  <div class="detail-tabs">${tabs.map(([id,label])=>`<a class="${r.tab===id?'active':''}" href="#/contract/${c.id}/${id}">${label}</a>`).join('')}</div>${content}`;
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
  return `<section class="panel"><div class="panel-heading"><div><h2>Memória da negociação</h2><p>Propostas e decisões registradas, com autoria e contexto.</p></div>${lawyer()?button('Novo registro','new-note','primary','plus',c.id):''}</div><div class="timeline">${notes.map(n=>`<article class="timeline-entry"><span class="timeline-dot">${icon(n.shared?'chat':'lock')}</span><div><div class="timeline-meta">${date(n.date)} · ${esc(n.author)} ${badge(n.shared?'Compartilhado':'Interno',n.shared?'green':'neutral')}</div><h3>${esc(n.title)}</h3><p>${esc(n.text)}</p></div></article>`).join('')||'<p class="muted">Nenhum registro disponível.</p>'}</div><div class="panel-footnote">${icon('alert')} Uma condição negociada não é automaticamente uma obrigação vigente.</div></section>`;
}
function contractDeadlines(c) {
  const d=deadline(c);
  return `<div class="detail-grid"><section class="panel padded"><span class="eyebrow">AVISO PARA NÃO RENOVAR</span><h2>${d?date(d):'Data não conclusiva'}</h2><p>${d?'Data-limite calculada com base na condição publicada.':'A data depende de regra clara, documentos aplicáveis e revisão.'}</p>${d?`<div class="calculation"><span>${date(c.end)}<small>Fim da vigência</small></span><b>−</b><span>${c.notice} dias<small>Dias corridos</small></span><b>=</b><span>${date(d)}<small>Data-limite</small></span></div>${sourceButton(c,c.amendment==='published'?'amendment':'renewal')}`:''}</section><section class="panel padded"><span class="eyebrow">RESCISÃO</span><h2>Condição independente</h2><p>${blocked(c)?'Conclusão em revisão pelo escritório.':esc(c.rescission)}</p><div class="callout neutral">${icon('calendar')}<p>Uma data de rescisão depende do evento e da decisão humana. A vigência, sozinha, não encerra o contrato.</p></div>${!blocked(c)?sourceButton(c,'rescission'):''}</section></div>`;
}
function reviewsPage() {
  const list=contracts().filter(c=>pending(c)||c.gap||!c.published||c.error);
  return pageHeader('GOVERNANÇA E REVISÃO','Sua análise. A palavra final.','Confira o contexto, valide a evidência e publique apenas o que pode ser sustentado.')+
    `<div class="review-intro"><span>${icon('file')} Fonte capturada</span>${icon('chevron')}<span>${icon('spark')} Achado identificado</span>${icon('chevron')}<span class="active">${icon('review')} Revisão jurídica</span>${icon('chevron')}<span>${icon('eye')} Publicação</span></div>
    ${list.map(c=>`<section class="panel review-card"><div class="review-title">${avatar(c)}<div><span class="eyebrow">${esc(c.code)}</span><h2>${esc(c.supplier)}</h2></div>${badge(c.error?'Falha técnica':c.gap?'Lacuna documental':c.amendment==='reviewed'?'Revisado · não publicado':'Revisão necessária','amber')}</div>
    <div class="review-body"><div><h3>${c.error?'O documento não pôde ser processado':c.gap?'Documento citado não disponível':amendmentPending(c)?'Alteração no prazo de aviso':'Primeira análise pendente'}</h3><p>${c.error?esc(c.error):c.gap?'O contrato remete ao Aditivo 02. A ausência impede uma conclusão sobre renovação e prazo.':amendmentPending(c)?'O Aditivo 01 altera somente a antecedência do aviso. As demais condições permanecem inalteradas.':'Inclua e confira documentos antes de publicar qualquer conclusão.'}</p></div>${amendmentPending(c)?'<div class="comparison"><span>30<small>dias · original</small></span>'+icon('arrow')+'<span class="new-value">60<small>dias · aditivo</small></span></div>':''}</div>
    <div class="review-footer"><a href="#/contract/${c.id}/findings" class="text-link">Abrir contexto completo ${icon('arrow')}</a><div>${c.error?button('Tentar novamente','retry','secondary','reset',c.id):c.gap?button('Revisar lacuna','review-gap','secondary','review',c.id):amendmentPending(c)?button(c.amendment==='reviewed'?'Publicar conclusão':'Revisar alteração','review-open','primary','review',c.id):button('Adicionar documento','upload','secondary','upload',c.id)}</div></div></section>`).join('')||`<section class="panel">${empty('Revisões em dia','Os achados desta carteira já foram revisados.','check')}</section>`}`;
}
function deadlinesPage() {
  const list=contracts().filter(c=>deadline(c)).sort((a,b)=>deadline(a).localeCompare(deadline(b)));
  return pageHeader('GESTÃO DE PRAZOS','Tempo para decidir com clareza.','Avisos para não renovar, calculados a partir das condições publicadas.')+
    `<div class="callout neutral">${icon('calendar')}<p>Data de referência da demonstração: <strong>05/12/2026</strong>. Alertas ficam dentro do sistema; nenhum aviso é enviado a fornecedores.</p></div><section class="panel"><div class="panel-heading"><h2>Agenda de avisos <span class="count">${list.length}</span></h2><span class="muted">Dias corridos · fonte por cálculo</span></div><div class="table-scroll"><table class="data-table"><thead><tr><th>Contrato</th><th>Fim da vigência</th><th>Antecedência</th><th>Data-limite</th><th>Situação</th><th>Fonte</th></tr></thead><tbody>${list.map(c=>{const d=deadline(c),n=remaining(d);return `<tr><td><a href="#/contract/${c.id}/deadlines" class="supplier-link">${avatar(c,true)}<strong>${esc(c.supplier)}</strong></a></td><td>${date(c.end)}</td><td>${c.notice} dias</td><td><strong>${date(d)}</strong></td><td>${badge(n<0?`${Math.abs(n)} dias após o prazo`:`Faltam ${n} dias`,n<0?'red':n<45?'amber':'green')}</td><td>${sourceButton(c,c.amendment==='published'?'amendment':'renewal','Consultar')}</td></tr>`;}).join('')}</tbody></table></div>${!list.length?empty('Nenhuma data calculada','Conclusões pendentes não geram datas definitivas.','calendar'):''}</section>`;
}
function timeline(events) {
  return events.length?`<div class="timeline">${events.map(e=>`<article class="timeline-entry"><span class="timeline-dot">${icon('check')}</span><div><div class="timeline-meta">${date(e.date)} · ${esc(e.author)}</div><h3>${esc(e.title)}</h3><p>${esc(e.description)}</p>${lawyer()&&!e.shared?'<span class="mini-label">Registro interno</span>':''}</div></article>`).join('')}</div>`:empty('Nenhuma atividade disponível','As próximas ações aparecerão aqui.','clock');
}
function historyPage() {
  return pageHeader('MEMÓRIA E RASTREABILIDADE','Cada mudança tem uma história.','Acompanhe documentos, revisões e publicações no contexto deste cliente.')+
    `<section class="panel">${timeline(db.events.filter(e=>e.company===ui.company&&(lawyer()||e.shared)))}</section>`;
}
function questionsPage() {
  const qs=db.questions.filter(q=>q.company===ui.company);
  return pageHeader('CONVERSAS COM CONTEXTO',lawyer()?'Dúvidas que precisam de você.':'Uma conversa com seu escritório.','Perguntas vinculadas ao contrato, com autoria e histórico da resposta.',button('Registrar dúvida','new-question','primary','plus'))+
    `<div class="questions-grid">${qs.map(q=>`<article class="panel question-card"><div class="question-meta">${badge(q.status,q.status==='Aberta'?'amber':'green')}<span>${date(q.date)}</span></div><span class="eyebrow">${esc(db.contracts.find(c=>c.id===q.contract)?.supplier||'Contrato')}</span><h2>${esc(q.text)}</h2><p class="muted">Por ${esc(q.author)}</p>${q.answer?`<div class="answer-box"><strong>${esc(q.answeredBy||'Marina Costa')}</strong><p>${esc(q.answer)}</p></div>`:'<p class="waiting-copy">Aguardando retorno do escritório.</p>'}<div class="question-actions"><a class="text-link" href="#/contract/${q.contract}">Ver contrato ${icon('arrow')}</a>${lawyer()&&q.status==='Aberta'?button('Responder','answer','secondary','chat',q.id):''}</div></article>`).join('')||`<section class="panel">${empty('Nenhuma dúvida registrada','Registre uma pergunta sobre um contrato para iniciar.','chat')}</section>`}</div>`;
}
function clientsPage() {
  return pageHeader('RELACIONAMENTOS',ui.role==='admin'?'Empresas do escritório.':'Cada cliente, seu contexto.','Carteiras organizadas, responsáveis definidos e informações separadas.',ui.role==='admin'?button('Nova empresa','new-company','primary','plus'):'')+
    `<div class="client-grid">${db.companies.map(c=>{const cs=db.contracts.filter(t=>t.company===c.id&&!t.archived);return `<article class="panel client-card"><div class="client-card-top">${avatar(c)}${badge('Ativa','green')}</div><h2>${esc(c.name)}</h2><p>${esc(c.sector)}</p><div class="client-numbers"><div><strong>${cs.length}</strong><span>contratos</span></div><div><strong>${cs.filter(t=>pending(t)||t.gap||!t.published).length}</strong><span>em revisão</span></div></div><div class="client-owner">${icon('users')} ${esc(c.owner)}</div>${ui.role==='admin'?button('Gerenciar responsável','assign','secondary','users',c.id):button('Abrir carteira','select-company','primary','arrow',c.id)}</article>`;}).join('')}</div>`;
}
function adminDashboard() {
  return pageHeader('OPERAÇÃO DO ESCRITÓRIO','A base para trabalhar conectado.','Organize empresas, usuários e responsabilidades. O conteúdo jurídico segue suas próprias permissões.',button('Nova empresa','new-company','primary','plus'))+
    `<div class="stats-grid">${stat('Empresas clientes',db.companies.length,'building','Contextos separados')}${stat('Usuários cadastrados',db.users.length,'users','Perfis de acesso definidos')}${stat('Contratos registrados',db.contracts.length,'file','Visão administrativa de volume')}${stat('Ambiente planejado','AWS','settings','Produção · infraestrutura pendente')}</div>
    <div class="detail-grid"><section class="panel"><div class="panel-heading"><h2>Empresas e responsáveis</h2><a href="#/clients" class="text-link">Gerenciar ${icon('arrow')}</a></div>${db.companies.map(c=>`<div class="document-row">${avatar(c)}<div class="document-info"><h3>${esc(c.name)}</h3><p>${esc(c.owner)}</p></div>${button('Atribuir','assign','secondary','users',c.id)}</div>`).join('')}</section><section class="panel padded"><span class="round-icon">${icon('lock')}</span><h2>Administração não é acesso irrestrito.</h2><p>Este perfil gerencia cadastros e responsabilidades. A revisão de documentos acontece na área do advogado atribuído ao cliente.</p><button class="text-btn" data-action="role" data-id="lawyer">Explorar perfil do advogado ${icon('arrow')}</button></section></div><section class="scenario-card"><div><span class="eyebrow">PRÓXIMA ETAPA · AWS</span><h3>Créditos e acesso à IA: validação com Alex.</h3><p>Saldo, validade, cobertura do Bedrock e limite de gasto ainda precisam ser confirmados. Este protótipo não está conectado à AWS.</p></div><a class="btn secondary" href="#/settings">Ver definições ${icon('arrow')}</a></section>`;
}
function usersPage() {
  return pageHeader('ACESSO E RESPONSABILIDADE','As pessoas certas, no contexto certo.','Perfis demonstrativos. Nenhuma credencial real é criada neste protótipo.',button('Novo usuário','new-user','primary','plus'))+
    `<section class="panel"><div class="table-scroll"><table class="data-table"><thead><tr><th>Nome</th><th>E-mail demonstrativo</th><th>Perfil</th><th>Vínculo</th><th>Situação</th><th>Ação</th></tr></thead><tbody>${db.users.map(u=>`<tr><td><strong>${esc(u.name)}</strong></td><td>${esc(u.email)}</td><td>${esc(u.role)}</td><td>${esc(u.company)}</td><td>${badge(u.active?'Ativo':'Inativo',u.active?'green':'neutral')}</td><td>${button(u.active?'Desativar':'Ativar','toggle-user','ghost','',u.id)}</td></tr>`).join('')}</tbody></table></div></section><div class="callout neutral">${icon('lock')}<p>Os perfis do seletor superior são personagens fixos para apresentação. Os cadastros desta tela simulam administração, sem autenticação real.</p></div>`;
}
function settingsPage() {
  return pageHeader('DEFINIÇÕES DO PRODUTO','Uma operação bem fundamentada.','Decisões aprovadas no PRD e pontos que ainda serão definidos.')+
    `<div class="detail-grid"><section class="panel padded"><h2>Infraestrutura planejada</h2><dl class="stacked-dl"><div><dt>Repositório</dt><dd><a href="https://github.com/alexzjss/blisII/" target="_blank" rel="noopener">alexzjss/blisII ${icon('external')}</a></dd></div><div><dt>Hospedagem</dt><dd>AWS · produção</dd></div><div><dt>Responsável</dt><dd>Alex</dd></div><div><dt>Domínio</dt><dd>A definir após escolha do nome</dd></div><div><dt>IA proposta</dt><dd>Amazon Bedrock · acesso a validar</dd></div></dl></section>
    <section class="panel padded"><h2>Preferências demonstrativas</h2><form id="settings-form"><label>Antecedência dos avisos<input name="alerts" value="${esc(db.settings.alerts)}" required maxlength="80"></label><label>Fuso de referência<select name="timezone"><option value="America/Sao_Paulo">America/Sao_Paulo</option></select></label><p class="form-note">Preferências salvas localmente. A demonstração usa a data fixa de 05/12/2026 e não envia notificações.</p><button class="btn primary" type="submit">Salvar preferências</button></form></section></div>
    <div class="callout warning">${icon('alert')}<div><strong>Pendência de Alex</strong><p>Confirmar saldo, validade e elegibilidade dos créditos AWS para os modelos selecionados, acesso ao Bedrock e limite de consumo antes de habilitar uso pago.</p></div></div>
    <section class="panel padded"><h2>O que este protótipo representa</h2><p>As três áreas usam dados fictícios e estado compartilhado neste navegador. Análise, documentos, respostas de IA e acesso são simulados para validar usabilidade.</p><p>A identidade Klaus segue o mockup fornecido. O PRD de produção exige autenticação, autorização no backend, armazenamento privado, IA real e infraestrutura AWS. A definição comercial do nome e do domínio permanece com o grupo.</p>${button('Ver jornadas disponíveis','guide','secondary','book')}</section>`;
}
function agentPage() {
  const list=contracts();
  if(!list.some(c=>c.id===ui.chatContract)) ui.chatContract=list[0]?.id||'';
  const c=list.find(x=>x.id===ui.chatContract);
  const messages=db.chats.filter(m=>m.role===ui.role&&m.company===ui.company&&m.contract===ui.chatContract);
  return pageHeader('CONHECIMENTO APLICADO','Uma pergunta. O contexto certo.','Respostas com evidências, sempre dentro do acesso e da situação do contrato.')+
    `<div class="agent-layout"><section class="panel chat-panel"><div class="chat-top"><span class="ai-avatar"><img src="/klaus-symbol.svg" alt="" width="28" height="24"></span><div><strong>Klaus · assistente jurídico</strong><small>Simulação de interação · não conectado a um modelo</small></div>${badge('Demonstrativo','neutral')}</div>
    <div class="chat-messages" id="messages">${messages.length?messages.map(messageHtml).join(''):`<div class="chat-welcome"><span class="welcome-symbol">${icon('spark')}</span><h2>O que você precisa entender?</h2><p>Explore as condições de ${esc(c?.supplier||'um contrato')}. Cada resposta aponta para o documento que a sustenta.</p><div class="suggestions">${['Qual é o prazo para não renovar?','O que mudou com o aditivo?','Qual o limite de responsabilidade?','Posso rescindir sem multa?'].map(q=>`<button data-action="suggestion" data-question="${esc(q)}">${esc(q)}${icon('arrow')}</button>`).join('')}</div></div>`}</div>
    <form id="chat-form" class="chat-composer"><label class="sr-only" for="chat-input">Sua pergunta</label><input id="chat-input" name="question" placeholder="Pergunte sobre este contrato…" required maxlength="1000" autocomplete="off" ${!c?'disabled':''}><button type="submit" class="send-btn" aria-label="Enviar pergunta" ${!c?'disabled':''}>${icon('send')}</button></form><div class="chat-disclaimer">Respostas roteirizadas para validar o fluxo. Decisões jurídicas exigem revisão humana.</div></section>
    <aside class="agent-context panel"><div class="panel-heading"><h2>Contexto da consulta</h2>${icon('lock')}</div><div class="padded"><label>Contrato selecionado<select id="chat-contract">${list.map(t=>`<option value="${t.id}" ${c?.id===t.id?'selected':''}>${esc(t.supplier)}</option>`).join('')}</select></label><div class="context-fact"><small>EMPRESA</small><strong>${esc(company().name)}</strong></div><div class="context-fact"><small>SITUAÇÃO</small>${c?badge(...status(c)):badge('Sem contratos')}</div><div class="context-fact"><small>FONTES DISPONÍVEIS</small>${c?`<button class="context-source" data-action="source" data-id="${c.id}" data-type="renewal">${icon('file')} Contrato original ${icon('external')}</button>${c.amendment!=='none'&&(lawyer()||c.amendment==='published')?`<button class="context-source" data-action="source" data-id="${c.id}" data-type="amendment">${icon('file')} Aditivo 01 ${icon('external')}</button>`:''}`:'—'}</div><div class="context-boundary">${icon('eye')} ${ui.role==='client'?'Somente informações compartilhadas e conclusões publicadas.':'Análises preliminares são identificadas e exigem sua revisão.'}</div></div></aside></div>`;
}
function messageHtml(m) {
  return `<div class="message ${m.from==='user'?'user':'assistant'}">${m.from==='assistant'?`<span class="message-icon">${icon('spark')}</span>`:''}<div class="message-content"><span class="message-author">${m.from==='user'?'Você':'Assistente · simulação'}</span><p>${esc(m.text).replace(/\n/g,'<br>')}</p>${m.from==='assistant'&&m.source?`<button class="citation" data-action="source" data-id="${m.contract}" data-type="${m.source}">${icon('file')} ${m.source==='amendment'?'Aditivo 01 · cláusula 2':m.source==='liability'?'Contrato · cláusula 12':m.source==='rescission'?'Contrato · cláusula 9':'Contrato · cláusula 8'} ${icon('external')}</button>`:''}${m.from==='assistant'&&m.escalate?button('Encaminhar ao escritório','new-question','secondary','chat',m.contract,`data-question="${esc(m.question)}"`):''}</div></div>`;
}
function ask(question) {
  const c=contracts().find(x=>x.id===ui.chatContract);
  if(!c) return;
  const base={company:ui.company,contract:c.id,role:ui.role};
  db.chats.push({...base,id:uid(),from:'user',text:question});
  let text,source=null,escalate=false;
  const q=question.toLocaleLowerCase('pt-BR');
  if(/aurora|órbita|orbita|outra empresa/.test(q)&&ui.role==='client') text='Este portal só apresenta o contexto autorizado da Horizonte Tecnologia. Não posso consultar documentos de outra empresa.';
  else if(blocked(c)) {text=`Há uma atualização de ${c.supplier} em revisão pelo escritório. Não há uma conclusão atual publicada que eu possa confirmar. O prazo anterior não deve ser tratado como vigente até a nova publicação.`;escalate=true;}
  else if(c.hasDocument===false) {text='Ainda não há documentos analisados para este contrato. Não posso concluir se existe renovação automática nem informar um prazo. Inclua as fontes e solicite a revisão jurídica.';escalate=true;}
  else if(c.gap) {text='O contrato faz referência a um aditivo que não está disponível. Sem esse documento, não é possível confirmar a regra de renovação nem o prazo de aviso. É necessária revisão do escritório.';source='renewal';escalate=true;}
  else if(/sem multa|posso|devo|recomenda|vale a pena|melhor/.test(q)) {text='Essa pergunta exige uma avaliação jurídica específica. Posso apontar as condições registradas no contrato, mas a recomendação deve ser revisada pelo advogado. Encaminhe a dúvida ao escritório com o contexto deste contrato.';source='rescission';escalate=true;}
  else if(/responsabilidade|limite/.test(q)) {text=c.liability;source='liability';}
  else if(/rescis|rescind/.test(q)) {text=c.rescission+' O prazo de rescisão é distinto do aviso para não renovar.';source='rescission';}
  else if(/renov|prazo|aviso|aditivo|mud/.test(q)) {
    source=c.amendment==='published'||pending(c)?'amendment':'renewal';
    text=c.auto?`O prazo de aviso de ${c.supplier} é de ${currentNotice(c)} dias corridos antes do término da vigência (${date(c.end)}). `:'Este contrato não tem renovação automática. A prorrogação depende de manifestação expressa e formalização entre as partes.';
    if(c.amendment==='published') text+='O Aditivo 01 alterou a antecedência de 30 para 60 dias. Essa conclusão foi revisada e publicada pelo escritório.';
    else if(pending(c)) text+='Conclusão PRELIMINAR: o aditivo propõe a regra identificada de 60 dias e aguarda publicação. O cliente ainda não recebe esse resultado.';
    else if(c.auto) text+='A condição está na cláusula 8 do contrato original.';
    if(deadline(c)) text+=` A data-limite calculada é ${date(deadline(c))}.`;
  } else {text='Esta demonstração responde sobre renovação, aviso, rescisão e responsabilidade no contrato selecionado. Para outra questão, registre uma dúvida para avaliação do escritório.';escalate=true;}
  db.chats.push({...base,id:uid(),from:'assistant',text,source,escalate,question});
  save();render();$('#messages')?.scrollTo(0,$('#messages').scrollHeight);$('#chat-input')?.focus();
}

// Dialogs and form handling. All records remain synthetic and local to this browser.
function openModal(title,subtitle,body,wide=false) {
  const dialog=$('#modal');
  dialog.className=wide?'wide':'';
  dialog.innerHTML=`<div class="modal-header"><div><h2>${title}</h2><p>${subtitle}</p></div><button class="icon-btn" data-action="close-modal" aria-label="Fechar janela">${icon('close')}</button></div><div class="modal-body">${body}</div>`;
  if(!dialog.open) dialog.showModal();
}
function closeModal() { $('#modal').close(); }
function showSource(c,type) {
  if(!allowed(c)||c.hasDocument===false||(type==='amendment'&&ui.role==='client'&&c.amendment!=='published')) return toast('Esta fonte não está disponível no contexto atual.');
  const amended=type==='amendment';
  openModal('Evidência documental','Transcrição sintética para demonstração · não é um PDF real',
    `<div class="source-toolbar">${badge(amended?'Aditivo formalizado':'Contrato formalizado','green')}<span>${esc(c.code)} · ${amended?'v2':'v1'}</span></div><article class="document-paper"><div class="paper-brand">HORIZONTE LEGAL / ACERVO DEMONSTRATIVO</div><h2>${amended?'Primeiro aditivo contratual':'Instrumento de prestação de serviços'}</h2><p class="paper-parties"><strong>Contratante:</strong> ${esc(company().name)}<br><strong>Contratada:</strong> ${esc(c.supplier)}</p><p>As partes identificadas neste instrumento registram as seguintes condições, para fins exclusivos de demonstração do produto.</p><div class="source-highlight">${esc(sourceText(c,type))}</div><p>As demais disposições permanecem sujeitas ao conjunto documental aplicável. Este conteúdo foi criado para explorar a navegação e a rastreabilidade do protótipo.</p><div class="paper-signature">Documento fictício · sem validade contratual</div><div class="paper-footer">${amended?'Cláusula 2 · página 1':type==='liability'?'Cláusula 12 · página 8':type==='rescission'?'Cláusula 9 · página 6':'Cláusula 8 · página 5'}<span>Fonte: acervo sintético</span></div></article>`,true);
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
  db.chats=db.chats.filter(m=>m.contract!==c.id);save();closeModal();navigate(`contract/${c.id}`);render();toast('Aditivo incluído. A conclusão anterior está marcada como histórica.');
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
  if(action==='theme'){ui.theme=ui.theme==='light'?'dark':'light';try{localStorage.setItem('klaus-theme',ui.theme);}catch{}render();return;}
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
    closeModal();ui.role=id;ui.company='horizonte';ui.search='';ui.filter='all';ui.stage='';ui.chatContract='alfa';navigate('dashboard');render();return;
  }
  if(action==='menu'){ui.menu=!ui.menu;render();return;}
  if(action==='guide'||action==='profiles') return guide();
  if(action==='close-modal') return closeModal();
  if(action==='filter'){ui.filter=id;render();return;}
  if(action==='source') return showSource(c,el.dataset.type||'renewal');
  if(action==='go-agent') return navigate('agent');
  if(action==='review-open') return showReview(c);
  if(action==='upload') return openUpload(c);
  if(action==='add-amendment') return addAmendment(c);
  if(action==='new-question') return newQuestion(id,el.dataset.question);
  if(action==='new-contract') return openContractForm();
  if(action==='edit-contract') return openContractForm(c);
  if(action==='start-case'){closeModal();ui.role='lawyer';ui.company='horizonte';navigate('contract/alfa');render();return;}
  if(action==='suggestion') return ask(el.dataset.question);
  if(action==='select-company'){ui.company=id;ui.search='';ui.filter='all';ui.stage='';navigate('dashboard');render();return;}
  if(action==='retry'){delete c.error;event('Nova tentativa concluída','Falha simulada removida. Nenhuma conclusão jurídica adicional foi criada.',c);save();render();toast('Tentativa simulada concluída.');return;}
  if(action==='archive'){c.archived=!c.archived;event(c.archived?'Contrato arquivado':'Contrato desarquivado','Registro e evidências preservados no histórico.',c,true);save();closeModal();navigate('contracts');return;}
  if(action==='toggle-user'){const u=db.users.find(x=>x.id===id);u.active=!u.active;save();render();toast('Situação do cadastro demonstrativo atualizada.');return;}
  if(action==='reset') return openModal('Restaurar demonstração?','Esta ação remove somente as alterações deste protótipo neste navegador.',`<p>Os contratos, dúvidas, conversas e cadastros voltarão ao conjunto sintético inicial. Nenhum serviço externo será alterado.</p><div class="modal-actions">${button('Cancelar','close-modal','secondary')}${button('Restaurar dados de exemplo','confirm-reset','primary','reset')}</div>`);
  if(action==='confirm-reset'){db=seed();save();ui.search='';ui.filter='all';ui.stage='';ui.company='horizonte';ui.calendarMonth=TODAY.slice(0,7);ui.calendarDay=TODAY;closeModal();navigate('dashboard');render();toast('Demonstração restaurada.');return;}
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
  if(e.target.id==='company-select'){ui.company=e.target.value;ui.search='';ui.filter='all';ui.stage='';ui.chatContract=contracts()[0]?.id||'';navigate('dashboard');render();}
  if(e.target.id==='chat-contract'){ui.chatContract=e.target.value;render();}
});
document.addEventListener('input',e=>{
  if(e.target.id==='contract-search'){ui.search=e.target.value;$('#contracts-table').innerHTML=contractTable(filtered(contracts()));}
});
$('#modal').addEventListener('click',e=>{if(e.target===$('#modal'))closeModal();});
window.addEventListener('hashchange',()=>{ui.menu=false;render();window.scrollTo(0,0);});
render();
