/* OrigamiTasks SPA — no CDN, no bundler, no unsafe eval. */
'use strict';
const state = {user:null,page:'dashboard',jobs:[],runs:[],summary:{},credentials:[],datacenters:[],proxmoxCAs:[],proxmoxDiscovery:null,proxmoxFleet:null,auditCategory:'all',auditSearch:'',agents:[],agentSettings:null,sshInventory:{servers:[],groups:[]},agentDeployBatches:[],agentUpdates:{items:[],available_versions:{}},folders:[],folderFilter:'',directoryGroups:[],pickerField:null,pickerCredentialId:null,folderSelected:'Général',groupRole:'view',catalog:{available:[]},selectedRun:null,dashboardTab:'tasks',editor:null,selectedStep:0,filter:'all',query:''};
const $=(selector,base=document)=>base.querySelector(selector);
const $$=(selector,base=document)=>Array.from(base.querySelectorAll(selector));
const e=(value)=>String(value??'').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const dt=v=>v?new Date(v).toLocaleString('fr-FR',{dateStyle:'short',timeStyle:'short'}):'—';
const statusName={success:'Réussi',failed:'Échec',running:'En cours',queued:'En attente',interrupted:'Interrompu',cancelling:'Arrêt demandé',cancelled:'Annulé',skipped:'Ignoré',online:'En ligne',offline:'Hors ligne',pending:'En attente',revoked:'Révoqué',uninstalled:'Désinstallé',completed_with_errors:'Terminé avec erreurs',awaiting_heartbeat:'Vérification version',BLOCKED:'Bloqué',planned:'Préparation',paused:'En pause',not_configured:'Non configurée',unknown:'Inconnu'};
const labelStatus=s=>`<span class="status ${e(s)}">${e(statusName[s]||s)}</span>`;
const toast=(msg,ok=true)=>{const n=document.createElement('div');n.className=ok?'ok':'fail';n.textContent=msg;$('#toast').appendChild(n);setTimeout(()=>n.remove(),4000)};
const cookie=n=>document.cookie.split('; ').find(x=>x.startsWith(n+'='))?.split('=').slice(1).join('=')||'';
async function api(url,method='GET',data){const options={method,credentials:'same-origin',headers:{},cache:'no-store'};if(method!=='GET'){options.headers['X-CSRF-Token']=decodeURIComponent(cookie('origami_csrf'));if(data!==undefined){options.headers['Content-Type']='application/json';options.body=JSON.stringify(data)}}const r=await fetch('/api'+url,options);let body;try{body=await r.json()}catch{body={detail:'Réponse serveur invalide'}}if(!r.ok){if(r.status===401){state.user=null;$('#application').hidden=true;$('#auth').hidden=false}throw Error(typeof body.detail==='string'?body.detail:`Erreur HTTP ${r.status}`)}return body}
async function load(){try{state.managerVersion=(await api('/health')).version}catch{}const [jobs,runs,summary]=await Promise.all([api('/jobs'),api('/runs'),api('/summary')]);state.jobs=jobs.items;state.runs=runs.items;state.summary=summary;state.catalog=await api('/catalog');try{state.folders=(await api('/folders')).items}catch{state.folders=[]}$('#navCount').textContent=jobs.items.length;if(state.user.role==='admin')try{state.credentials=(await api('/credentials')).items;state.datacenters=(await api('/datacenters')).items;state.proxmoxCAs=(await api('/proxmox/cas')).items;state.agents=(await api('/agents')).items;state.agentSettings=await api('/admin/agent-settings');state.sshInventory=await api('/ssh/inventory');state.agentDeployBatches=(await api('/agents/deploy/batches')).items;state.agentUpdates=await api('/agents/updates')}catch{}}
const roleAdmin=()=>state.user?.role==='admin';
const title=(name,subtitle,action='')=>`<div class="page-heading"><div><div class="eyebrow">ORIGAMITASKS / AUTOMATION</div><h1>${name}</h1><p>${subtitle}</p></div>${action}</div>`;
const initials=()=>state.user?.display_name?.split(' ').map(x=>x[0]).join('').slice(0,2).toUpperCase()||'OT';
const badgeTags=tags=>tags.map(t=>`<span class="chip tag">#${e(t)}</span>`).join('');
function showPage(page){state.page=page;if(page==='runs'){const n=Number(localStorage.getItem(runPreferencesKey()));if([15,50,100,200].includes(n))runFilters.page_size=n;loadRunPage();}state.selectedRun=null;$('#breadcrumb').textContent=({dashboard:"Vue d'ensemble",jobs:'Workflows',portal:'Portail d’exploitation','portal-admin':'Formulaires',runs:'Exécutions',planning:'Planification',vault:'Coffre-fort',users:'Utilisateurs & droits',ldap:'LDAP / Active Directory',sso:'Authentification SSO',updates:'Mises à jour',backups:'Sauvegardes',zabbix:'Zabbix',datacenters:'DC Proxmox',agents:'Agents Linux / Windows','ssh-inventory':'Serveurs & groupes SSH',catalog:'Catalogue des tâches',audit:"Journal d'audit"})[page]||page;$$('.nav-item').forEach(b=>{const active=b.dataset.page===page;b.classList.toggle('active',active);if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});$('.sidebar').classList.remove('visible');render()}
function render(){const pages={dashboard, jobs, portal:portalPage,'portal-admin':portalAdminPage, runs, planning:planningPage, vault,users,updates,backups:backupPage,zabbix:zabbixPage,audit,datacenters,agents:agentsPage,catalog,ldap:ldapPage,sso:ssoPage,'ssh-inventory':sshInventoryPage};$('#content').innerHTML=(pages[state.page]||dashboard)();decorateActions($('#content'));bindLocal()}
function dashboard(){
 const tab=roleAdmin()?(state.dashboardTab||'tasks'):'tasks';
 const all=[['tasks','Tâches & exécutions'],['agents','Agents actifs'],['proxmox','DC Proxmox']];
 const tabs='<div class="overview-tabs" role="tablist" aria-label="Vue d’ensemble">'
    +(roleAdmin()?all:[all[0]]).map(([key,label])=>
      '<button type="button" role="tab" aria-selected="'+(tab===key?'true':'false')+'" class="'+(tab===key?'active':'')+'" data-action="overview-tab" data-value="'+key+'">'+label+'</button>').join('')
    +'</div>';
 let page=tab==='agents'?dashboardAgents():tab==='proxmox'?dashboardProxmox():dashboardTasks();
 return title('Vue d’ensemble','Workflows, agents et état des clusters dans un centre de supervision unique.','<button class="btn tiny" data-action="refresh">↻ Actualiser</button>')
  +tabs+'<div role="tabpanel" class="overview-panel">'+page+'</div>';
}
function runStat(label,value,sub,icon,status){
 return '<button type="button" class="stat-card stat-link" data-action="run-stat" data-value="'+status+'"><span class="label">'+e(label)+'</span><span class="stat-icon">'+icon+'</span><span class="value">'+value+'</span><span class="sub">'+e(sub)+' · Voir ↗</span></button>';
}
function dashboardTasks(){
 const s=state.summary;
 return '<div class="stats-grid">'
  +'<div class="stat-card featured"><span class="label">Workflows disponibles</span><span class="stat-icon">'+uiIcon('jobs',25)+'</span><div class="value">'+(s.jobs||0)+'</div><div class="sub">'+(s.enabled||0)+' actifs</div></div>'
  +runStat('Exécutions réussies',s.success||0,'Historique courant',uiIcon('success',25),'success')
  +runStat('Exécutions échouées',s.failed||0,'Échecs et interruptions',uiIcon('failed',25),'errors')
  +runStat('En cours / en attente',s.running||0,'Exécutions actives',uiIcon('runs',25),'active')+'</div>'
  +'<div class="section-grid"><section><div class="panel"><div class="panel-title"><h2>Dernières exécutions</h2>'
  +'<button class="text-btn" data-action="page" data-page="runs">Voir tout ↗</button></div>'
  +runsTable(state.runs.slice(0,7))+'</div>'
  +'<div class="panel"><div class="panel-title"><h2>Workflows récents</h2>'
  +'<button class="text-btn" data-action="page" data-page="jobs">Explorer ↗</button></div>'
  +jobsTable(state.jobs.slice(0,5))+'</div></section><section>'
  +'<div class="panel"><div class="panel-title"><h2>Répartition des exécutions</h2>'
  +'<span class="hint">Historique non archivé</span></div>'+activityBars()+'</div>'
  +'<div class="panel"><div class="panel-title"><h2>Actions rapides</h2></div><div class="quick-grid">'
  +'<button class="quick-card" data-action="create"><span>'+uiIcon('jobs',23)+'</span><b>Créer un workflow</b><small>Visuel et conditionnel</small></button>'
  +'<button class="quick-card" data-action="page" data-page="runs"><span>'+uiIcon('runs',23)+'</span><b>Consulter les logs</b><small>Dernières exécutions</small></button>'
  +'<button class="quick-card" data-action="page" data-page="vault"><span>'+uiIcon('vault',23)+'</span><b>Coffre sécurisé</b><small>Secrets chiffrés</small></button>'
  +'<button class="quick-card" data-action="page" data-page="updates"><span>'+uiIcon('updates',23)+'</span><b>Version & Git</b><small>Maintenance</small></button>'
  +'</div></div></section></div>';
}
function dashboardAgents(){
 const items=state.agents||[],online=items.filter(x=>x.status==='online'),offline=items.filter(x=>x.status==='offline'),
       pending=items.filter(x=>x.status==='pending'),removed=items.filter(x=>['revoked','uninstalled'].includes(x.status));
 const mini=(label,value,sub)=>'<div class="stat-card"><span class="label">'+e(label)+'</span><div class="value">'+value+'</div><div class="sub">'+e(sub)+'</div></div>';
 const summary='<div class="stats-grid">'+mini('Agents en ligne',online.length,'Heartbeat reçu sous 90 secondes')
  +mini('Agents hors ligne',offline.length,'Aucun contact récent')
  +mini('Agents en attente',pending.length,'Enrôlement non terminé')
  +mini('Révoqués / désinstallés',removed.length,'Jetons invalidés')+'</div>';
 const rows=items.slice(0,25).map(agent=>
  '<tr><td><b>'+e(agent.name)+'</b><div class="muted tinytext">'+e(agent.hostname||'Non enrôlé')+'</div></td>'
  +'<td>'+labelStatus(agent.status)+'</td><td>'+e(agent.platform)+' · '+e(agent.version||'—')+'</td>'
  +'<td>'+(Number.isFinite(agent.cpu_percent)?e(agent.cpu_percent.toFixed(1))+' %':'Non remonté')+'</td>'
  +'<td>'+(Number.isFinite(agent.memory_mb)?e(agent.memory_mb.toFixed(1))+' Mio':'Non remontée')+'</td>'
  +'<td>'+dt(agent.last_seen)+'</td></tr>').join('');
 return summary+'<div class="panel"><div class="panel-title"><div><h2>État des agents</h2>'
  +'<p class="hint">CPU et RAM du processus agent uniquement, sans les scripts lancés ni les VM hébergées.</p></div>'
  +'<button class="btn primary" data-action="page" data-page="agents">Gérer les agents ↗</button></div>'
  +'<div class="table-wrap"><table><thead><tr><th>Agent</th><th>État</th><th>Plateforme / version</th><th>CPU</th><th>RAM</th><th>Dernier contact</th></tr></thead>'
  +'<tbody>'+(rows||'<tr><td colspan="6">Aucun agent enregistré.</td></tr>')+'</tbody></table></div>'
  +'<p class="hint">Les agents de tâches classiques communiquent avec la console OrigamiTasks.</p></div>';
}
function dashboardProxmox(){
  const dcs=state.datacenters||[];
  const items=dcs.slice(0,80).map(dc=>'<article class="job-card overview-dc-card">'
    +'<div class="job-card-head"><div class="job-icon">'+uiIcon('datacenters',22)+'</div><span class="chip tag">'
    +e(dc.kind==='node'?'Nœud seul':'Cluster')+'</span></div>'
    +'<h3>'+e(dc.name)+'</h3><p>'+e(dc.url)+'</p>'
    +'<button class="btn tiny" data-action="page" data-page="datacenters">Ouvrir Proxmox ↗</button></article>').join('');
  return '<div class="stats-grid"><div class="stat-card featured"><span class="label">Clusters / serveurs Proxmox</span>'
    +'<div class="value">'+dcs.length+'</div><div class="sub">Connexions administrées</div></div></div>'
    +'<div class="panel"><div class="panel-title"><h2>Proxmox pour les tâches</h2>'
    +'<button class="btn primary" data-action="page" data-page="datacenters">Gérer les connexions Proxmox</button></div>'
    +'<div class="workflow-grid overview-dc-grid">'+(items||'<p class="hint">Aucune connexion Proxmox enregistrée.</p>')+'</div></div>';
}
function activityBars(){
 const s=state.summary,total=s.total||1,success=s.success||0,fail=s.failed||0;
 return [['Exécutions réussies',success,'success'],['Erreurs',fail,'errors'],['Autres',(s.total||0)-success-fail,'']].map(([name,n,status])=>{
  const percent=Math.round(n/total*100);
  const line='<span>'+name+'</span><b>'+percent+'%</b>';
  return (status?'<button type="button" class="activity-line activity-link" data-action="run-stat" data-value="'+status+'">'+line+'</button>':'<div class="activity-line">'+line+'</div>')+'<div class="bar-track"><span style="width:'+percent+'%"></span></div>';
 }).join('')+'<p class="hint" style="margin-top:18px">Les exécutions archivées restent consultables dans le journal.</p>';
}
function canCancelRun(r){return ['queued','running'].includes(r.status)&&(roleAdmin()||r.portal_owned||state.jobs.some(j=>j.id===r.job_id&&(j.permissions.cancel??j.permissions.run)));}
function cancelRunButton(r,compact=true){return canCancelRun(r)?'<button type="button" class="btn danger'+(compact?' tiny':'')+'" data-action="run-cancel" data-id="'+r.id+'">■ Arrêter</button>':'';}
function runsTable(items){if(!items.length)return empty('Aucune exécution pour le moment','Un workflow lancé apparaîtra ici.');return `<div class="table-wrap"><table><thead><tr><th>Workflow</th><th>État</th><th>Déclencheur</th><th>Date</th><th></th></tr></thead><tbody>${items.map(r=>`<tr><td><div class="name-cell">${e(r.job_name)}</div><span class="muted tinytext">#${r.id}${r.archived_at?' · Archivée':''}</span></td><td>${labelStatus(r.status)}</td><td class="muted">${e(r.trigger)}</td><td class="muted">${dt(r.queued_at)}</td><td><button class="text-btn" data-action="run-detail" data-id="${r.id}">Détails ↗</button> ${cancelRunButton(r)}</td></tr>`).join('')}</tbody></table></div>`}
function jobsTable(items){if(!items.length)return empty('Pas encore de workflow','Créez votre première automatisation.');return `<div class="table-wrap"><table><thead><tr><th>Nom</th><th>Dossier</th><th>Étapes</th><th>Planification</th><th></th></tr></thead><tbody>${items.map(j=>`<tr><td class="name-cell">${e(j.name)}</td><td class="muted">${e(j.folder)}</td><td>${j.steps_json.length} étapes</td><td class="muted">${e(j.schedule_json.mode==='dependency'?'Dépendance : #'+j.schedule_json.source_job_id+' ('+(j.schedule_json.on_status==='failed'?'échec':'réussite')+')':(j.schedule_json.cron||'Manuel'))}</td><td><button class="text-btn" data-action="edit" data-id="${j.id}">Ouvrir ↗</button></td></tr>`).join('')}</tbody></table></div>`}
const empty=(name,text)=>`<div class="empty-state"><div class="empty-icon">⌁</div><h3>${name}</h3><p>${text}</p></div>`;
function jobs(){
 let items=state.jobs.filter(j=>!state.query||[j.name,j.description,j.folder,(j.tags_json||[]).join(' ')].join(' ').toLowerCase().includes(state.query.toLowerCase()));
 if(state.filter==='active')items=items.filter(j=>j.enabled);
 if(state.filter==='scheduled')items=items.filter(j=>j.schedule_json?.cron||['once','interval','dependency'].includes(j.schedule_json?.mode));
 if(state.folderFilter)items=items.filter(j=>j.folder===state.folderFilter||j.folder.startsWith(state.folderFilter+'/'));
 const cards=items.map(j=>{
  const schedule=j.schedule_json||{};
  const sourceJob=state.jobs.find(x=>x.id===schedule.source_job_id);
   const scheduleLabel=schedule.mode==='dependency'?'Après '+(sourceJob?.name||'workflow #'+schedule.source_job_id)+' ('+(schedule.on_status==='failed'?'échec':'réussite')+')':schedule.mode==='once'?'Une fois : '+(schedule.at||''):(schedule.mode==='interval'?'Toutes les '+schedule.every+' '+schedule.unit:(schedule.cron||'Déclenchement manuel'));
  return '<article class="job-card"><div class="job-card-head"><div class="job-icon">'+uiIcon('jobs',22)+'</div>'+(j.enabled?'<span class="status success">Actif</span>':'<span class="status">Désactivé</span>')+'</div>'
  +'<h3>'+e(j.name)+'</h3><p>'+e(j.description||'Aucune description définie.')+'</p>'
  +'<div><span class="chip folder">▱ '+e(j.folder)+'</span>'+badgeTags(j.tags_json||[])+'</div>'
  +'<div class="muted tinytext">'+j.steps_json.length+' étapes · '+e(scheduleLabel)+'</div>'
  +'<div class="actions"><button class="btn primary tiny" data-action="run-job" data-id="'+j.id+'" '+(j.permissions.run?'':'disabled')+'>▶ Exécuter</button>'
  +'<button class="btn tiny" data-action="edit" data-id="'+j.id+'" '+(j.permissions.edit?'':'disabled')+'>Modifier</button>'
  +(roleAdmin()?'<button class="btn tiny" data-action="clone" data-id="'+j.id+'" title="Cloner">⧉</button><button class="btn tiny" data-action="job-versions" data-id="'+j.id+'">Historique</button><button class="btn tiny" data-action="webhook" data-id="'+j.id+'" title="Webhook">↗</button>':'')+'</div></article>';
 }).join('');
 return title('Mes workflows','Organisez et pilotez vos automatisations dans une arborescence.',roleAdmin()?'<button class="btn primary" data-action="create">＋ Créer un workflow</button>':'')
  +'<div class="jobs-layout">'+folderPanel()+'<section class="jobs-main"><div class="filter-tabs">'
  +[['all','Tous'],['active','Actifs'],['scheduled','Planifiés']].map(([v,n])=>'<button data-action="filter" data-value="'+v+'" class="'+(state.filter===v?'active':'')+'">'+n+'</button>').join('')
  +'</div><div class="tool-row"><span class="hint">'+items.length+' workflow(s)</span></div><div class="workflow-grid">'
  +(cards||empty('Aucun workflow','Sélectionnez un autre dossier ou créez votre première automatisation.'))+'</div></section></div>';
}
const runFilters={q:'',status:'',trigger:'',sort:'date_desc',archive:'current',page:1,page_size:15};
let runPage={items:[],total:0,page:1,pages:1}, runRequest=0;
function runPreferencesKey(){return 'origami-run-size-'+(state.user?.username||state.user?.id||'default')}
async function loadRunPage(){
 const seq=++runRequest;
 try{
  const result=await api('/runs?'+new URLSearchParams(runFilters));
  if(seq!==runRequest||state.page!=='runs')return;
  runPage=result;runFilters.page=result.page;render();
 }catch(ex){if(seq===runRequest&&state.page==='runs')toast(ex.message,false)}
}
async function openExecutionPolicy(){
 const r=await api('/admin/execution-policy');
 state.executionPolicies=r.jobs;
 openLayer('executionPolicyLayer','Gestion de la file d’attente','<div class="editor-meta"><label class="field"><span>Exécutions simultanées (1 à 8)</span><input id="queueMax" type="number" min="1" max="8" value="'+r.settings.max_parallel+'"></label><label class="field checkbox"><input id="queueOverlap" type="checkbox" '+(r.settings.prevent_overlap?'checked':'')+'> Empêcher les exécutions simultanées du même workflow</label></div><button class="btn primary" data-action="execution-policy-save">Enregistrer les limites</button><div class="divider"></div><h3>Priorités et ressources partagées</h3><label class="field"><span>Rechercher</span><input id="queueSearch" placeholder="Nom ou dossier"></label><button class="btn" data-action="execution-policy-filter">Filtrer</button><div id="queuePolicies"></div><p class="hint">Priorité de -10 à 10. Les plus hautes passent d’abord ; à priorité égale, ordre d’arrivée. Une ressource identique interdit les exécutions simultanées. Les changements s’appliquent aux futures prises en charge.</p>');
 drawExecutionPolicies();
}
function drawExecutionPolicies(){
 const q=$('#queueSearch').value.toLowerCase();
 $('#queuePolicies').innerHTML='<div class="table-wrap"><table><thead><tr><th>Workflow</th><th>Priorité</th><th>Ressource</th><th></th></tr></thead><tbody>'+state.executionPolicies.filter(j=>(j.name+' '+j.folder).toLowerCase().includes(q)).map(j=>'<tr><td>'+e(j.name)+'<br><small>'+e(j.folder)+'</small></td><td><input id="queuePriority'+j.id+'" type="number" min="-10" max="10" value="'+j.priority+'"></td><td><input id="queueResource'+j.id+'" maxlength="80" value="'+e(j.resource)+'"></td><td><button class="btn tiny" data-action="execution-job-save" data-id="'+j.id+'">Enregistrer</button></td></tr>').join('')+'</tbody></table></div>';
}
function runs(){
 const f=runFilters,p=runPage;
 const statuses=[['','Tous'],['success','Réussi'],['errors','Erreurs (échecs et interruptions)'],['active','Toutes les exécutions actives'],['failed','Échec'],['running','En cours'],['queued','En attente'],['interrupted','Interrompu'],['cancelling','Arrêt demandé'],['cancelled','Annulé']];
 const triggers=[['','Tous'],...Array.from(new Set(state.runs.map(r=>r.trigger).concat(f.trigger||[]))).filter(Boolean).map(t=>[t,t])];
 return title('Journal d’exécution','Chaque événement, chaque branche et chaque sortie de script.',roleAdmin()?'<button class="btn primary" data-action="execution-policy">Gestion de la file</button>':'')
 +'<div class="panel"><div class="panel-title"><h2>Historique ('+p.total+')</h2><button class="btn tiny" data-action="refresh">↻ Actualiser</button></div>'
 +'<div class="form-grid">'+field('Rechercher (workflow, utilisateur, #ID)','run_q',f.q)
 +selectField('État','run_status',statuses,f.status)+selectField('Déclencheur','run_trigger',triggers,f.trigger)
 +selectField('Historique','run_archive',[['current','Non archivées'],['archived','Archivées'],['all','Toutes']],f.archive)
 +selectField('Trier par','run_sort',[['date_desc','Plus récentes'],['date_asc','Plus anciennes'],['name_asc','Workflow A–Z'],['name_desc','Workflow Z–A'],['status','État']],f.sort)
 +selectField('Exécutions par page','run_page_size',[15,50,100,200].map(n=>[String(n),String(n)]),String(f.page_size))+'</div>'
 +'<div class="tool-row"><button class="btn primary tiny" data-action="run-filter">Appliquer les filtres</button><button class="btn tiny" data-action="run-reset">Réinitialiser</button>'+(roleAdmin()?'<button class="btn tiny" data-action="run-archive">Nettoyer / archiver</button><button class="btn tiny" data-action="run-restore">Restaurer les archives</button>':'')+'</div>'
 +runsTable(p.items)+'<div class="tool-row"><button class="btn tiny" data-action="run-prev" '+(p.page<=1?'disabled':'')+'>← Précédent</button><span class="hint">Page '+p.page+' / '+p.pages+' · '+p.total+' résultat(s)</span><button class="btn tiny" data-action="run-next" '+(p.page>=p.pages?'disabled':'')+'>Suivant →</button></div></div>';
}

function portalPage(){return title('Portail d’exploitation','Lancez les opérations qui vous sont autorisées.')+'<div id="portalContent" class="panel"><p class="hint">Chargement…</p></div>'}
function portalAdminPage(){return title('Formulaires','Publier des opérations encadrées à partir des workflows existants.','<button class="btn primary" data-action="portal-create">＋ Nouveau formulaire</button>')+'<div id="portalContent" class="panel"><p class="hint">Chargement…</p></div>'}
function portalSearchText(value){return String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim()}
function portalFormStatus(f){return f.stale?'À revalider':f.enabled?'Publié':'Désactivé'}
function filterPortalForms(items,query,admin=false,status='',jobs=[]){
 const words=portalSearchText(query).split(/\s+/).filter(Boolean);
 return items.filter(f=>{
  const hay=portalSearchText([f.name,f.description,admin?jobs.find(j=>j.id===f.job_id)?.name:'',admin?portalFormStatus(f):''].join(' '));
  return (!admin||!status||portalFormStatus(f)===status)&&words.every(w=>hay.includes(w));
 }).sort((a,b)=>a.name.localeCompare(b.name,'fr',{sensitivity:'base'})||a.id-b.id);
}
function drawPortalResults(){
 const admin=state.page==='portal-admin',target=$('#portalFormResults'),count=$('#portalFormCount');
 if(!target||!count)return;
 const items=state.portalForms||[],filtered=filterPortalForms(items,$('#portalFormSearch')?.value,admin,$('#portalFormStatus')?.value,state.jobs);
 count.textContent=filtered.length+' / '+items.length+' formulaire(s)';
 if(admin){
  target.innerHTML=filtered.map(f=>'<div class="portal-form-row"><div><b>'+e(f.name)+'</b><p class="hint">'+e(state.jobs.find(j=>j.id===f.job_id)?.name||'Workflow')+' · '+e(portalFormStatus(f))+'</p></div><button class="btn tiny" data-action="portal-edit" data-id="'+f.id+'">Modifier</button><button class="btn tiny danger" data-action="portal-delete" data-id="'+f.id+'">Retirer</button></div>').join('')||'<p class="hint">'+(items.length?'Aucun formulaire correspondant.':'Aucun formulaire. Créez votre première opération.')+'</p>';
 }else{
  target.innerHTML=filtered.map(f=>'<article class="job-card portal-card"><h3>'+e(f.name)+'</h3><p class="muted">'+e(f.description)+'</p><button class="btn primary" data-action="portal-open" data-id="'+f.id+'">Ouvrir le formulaire</button></article>').join('')||'<p class="hint">'+(items.length?'Aucun formulaire correspondant.':'Aucune opération autorisée.')+'</p>';
 }
}
async function hydratePortal(page){
 try{
  const result=await api(page==='portal'?'/portal/forms':'/admin/portal/forms');
  const history=page==='portal'?(await api('/portal/requests')).items:[];
  if(state.page!==page||!$('#portalContent'))return;
  state.portalForms=result.items;
  const admin=page==='portal-admin';
  const query=state.portalQueries?.[page]||'',status=state.portalStatus||'';
  $('#portalContent').innerHTML='<div class="tool-row portal-search"><input type="search" id="portalFormSearch" aria-label="Rechercher un formulaire" placeholder="Rechercher un formulaire…" value="'+e(query)+'">'+(admin?'<select id="portalFormStatus" aria-label="Filtrer par statut">'+option([['','Tous les statuts'],['Publié','Publié'],['Désactivé','Désactivé'],['À revalider','À revalider']],status)+'</select>':'')+'<span class="hint" id="portalFormCount" aria-live="polite"></span></div><div id="portalFormResults"'+(admin?'':' class="portal-grid"')+'></div>'+(!admin?'<div class="panel-title"><h2>Mes demandes</h2><button class="btn tiny" data-action="refresh">Actualiser</button></div>'+history.map(r=>'<div class="portal-form-row"><div><b>#'+r.run_id+' · '+e(r.name)+'</b><p class="hint">'+dt(r.queued_at)+' · '+e(Object.values(r.inputs).join(' / '))+'</p></div>'+labelStatus(r.status)+(r.show_logs?'<button class="btn tiny" data-action="run-detail" data-id="'+r.run_id+'">Logs</button>':'')+(['queued','running'].includes(r.status)?'<button class="btn tiny danger" data-action="portal-stop" data-id="'+r.run_id+'">Arrêter</button>':'')+'</div>').join(''):'');
  drawPortalResults();
 }catch(ex){if(state.page===page&&$('#portalContent'))$('#portalContent').textContent=ex.message}
}
const portalBindings=[['ansible_limit','Ansible : limite des hôtes'],['ansible_mode','Ansible : mode d’exécution'],['ssh_host','SSH : serveur (mode manuel)'],['ssh_service','SSH : redémarrage de service']];
function portalPrincipalValues(values){
 return [...new Set((values||[]).map(v=>String(v).trim().toLowerCase()).filter(Boolean))];
}
function portalPrincipalChips(values){
 return portalPrincipalValues(values).map(v=>'<span class="chip tag">'+e(v)+'</span>').join('')||'<span class="hint">Aucune sélection</span>';
}
function portalPrincipalField(kind,label,values){
 return '<div class="field"><span>'+e(label)+'</span><div class="inline-picker"><input type="hidden" name="'+kind+'" value="'+e(portalPrincipalValues(values).join('\n'))+'"><div class="selected-items" data-portal-principals="'+kind+'">'+portalPrincipalChips(values)+'</div><button type="button" class="btn" data-action="portal-principal-open" data-kind="'+kind+'">Rechercher / sélectionner</button></div></div>';
}
function portalPrincipalRows(kind,items,query){
 const q=String(query||'').trim().toLowerCase();
 return items.map(x=>kind==='users'?{key:x.username,label:x.display_name||x.username,detail:x.username+' · '+x.source}:{key:x.name,label:x.name,detail:x.source})
 .filter(x=>typeof x.key==='string'&&(!q||[x.key,x.label,x.detail].some(v=>String(v||'').toLowerCase().includes(q))))
 .sort((a,b)=>a.label.localeCompare(b.label,'fr',{sensitivity:'base'}));
}
function drawPortalPrincipalResults(){
 const p=state.portalPrincipalPicker,layer=$('#portalPrincipalLayer');
 if(!p||!layer)return;
 const rows=portalPrincipalRows(p.kind,p.items,p.query);
 $('[data-portal-principal-selected]',layer).innerHTML=p.selected.map(v=>'<button type="button" class="chip tag" data-action="portal-principal-toggle" data-value="'+e(v)+'">'+e(v)+' ×</button>').join('')||'<span class="hint">Aucune sélection</span>';
 $('[data-portal-principal-results]',layer).innerHTML=rows.map(x=>{const active=p.selected.includes(x.key.toLowerCase());return '<button type="button" class="group-choice" data-action="portal-principal-toggle" data-value="'+e(x.key)+'" aria-pressed="'+active+'"><b>'+e(x.label)+'</b><small>'+e(x.detail)+'</small><span>'+(active?'✓':'＋')+'</span></button>';}).join('')||'<p class="hint">'+(p.loading?'Recherche en cours…':'Aucun résultat')+'</p>';
 $('[data-portal-principal-warning]',layer).textContent=p.warning||'';
}
async function searchPortalPrincipals(p){
 if(state.portalPrincipalPicker!==p||!$('#portalPrincipalLayer'))return;
 const seq=++p.seq;
 p.loading=true;p.warning='';drawPortalPrincipalResults();
 try{
  const result=await api(p.kind==='users'?'/users':'/directory/groups?q='+encodeURIComponent(p.query));
  if(state.portalPrincipalPicker!==p||seq!==p.seq||!$('#portalPrincipalLayer'))return;
  p.items=result.items||[];p.warning=result.warning||'';
 }catch(ex){
  if(state.portalPrincipalPicker!==p||seq!==p.seq||!$('#portalPrincipalLayer'))return;
  p.items=[];p.warning=ex.message;
 }finally{
  if(state.portalPrincipalPicker===p&&seq===p.seq&&$('#portalPrincipalLayer')){p.loading=false;drawPortalPrincipalResults();}
 }
}
function openPortalPrincipals(kind){
 if(!['users','groups'].includes(kind))return;
 const field=$('#portalEditor')?.querySelector('[name="'+kind+'"]');
 if(!field)return;
 const p={kind,field,selected:portalPrincipalValues(field.value.split('\n')),items:[],query:'',seq:0,loading:true,warning:''};
 state.portalPrincipalPicker=p;
 const users=kind==='users';
 openLayer('portalPrincipalLayer',users?'Sélection des utilisateurs':'Sélection des groupes',
 '<div class="field"><span>Sélection actuelle (cliquer pour retirer)</span><div class="selected-items" data-portal-principal-selected></div></div><div class="field"><span>Rechercher</span><input id="portalPrincipalSearch" autocomplete="off" placeholder="'+(users?'Nom, prénom ou identifiant…':'Nom ou identifiant…')+'"></div><p class="hint">'+(users?'Comptes connus d’OrigamiTasks (locaux et LDAP déjà connectés).':'Groupes connus et groupes de l’annuaire LDAP configuré. Affinez la recherche pour les grands annuaires.')+'</p><p class="hint" data-portal-principal-warning role="status"></p><div class="group-results" data-portal-principal-results></div><div class="tool-row portal-picker-actions"><button type="button" class="btn" data-action="layer-close" data-layer="portalPrincipalLayer">Annuler</button><button type="button" class="btn primary" data-action="portal-principal-done">Valider la sélection</button></div>');
 drawPortalPrincipalResults();$('#portalPrincipalSearch')?.focus();searchPortalPrincipals(p);
}

function portalEditor(id){
 const found=(state.portalForms||[]).find(f=>f.id===id);
 if(id&&!found)return;
 state.portalDraft=found?JSON.parse(JSON.stringify(found)):{name:'',description:'',job_id:state.jobs[0]?.id||0,enabled:false,show_logs:false,require_reason:false,users:[],groups:[],fields:[]};
 drawPortalEditor();
}
function portalCapture(){
 const root=$('#portalEditor');if(!root)return;
 const draft=state.portalDraft;
 const v=n=>root.querySelector('[name="'+n+'"]')?.value||'';
 for(const key of ['name','description'])draft[key]=v(key);
 draft.job_id=Number(v('job_id'));
 for(const key of ['enabled','show_logs','require_reason'])draft[key]=!!root.querySelector('[name="'+key+'"]')?.checked;
 for(const key of ['users','groups'])draft[key]=v(key).split('\n').map(s=>s.trim()).filter(Boolean);
 draft.fields=$$('[data-portal-field]',root).map(el=>{
  const val=k=>el.querySelector('[name="'+k+'"]')?.value||'';
  return {key:val('key'),label:val('label'),step_id:val('step_id'),binding:val('binding'),source:val('binding')==='ansible_limit'?(val('source')||'fixed'):'fixed',choices:val('choices').split('\n').map(s=>s.trim()).filter(Boolean),default:val('default')};
 });
}
function drawPortalEditor(){
 const d=state.portalDraft,job=state.jobs.find(j=>j.id===d.job_id);
 const input=(key,label,value)=>'<label class="field"><span>'+label+'</span><input name="'+key+'" value="'+e(value||'')+'"></label>';
 const area=(key,label,value)=>'<label class="field full"><span>'+label+'</span><textarea name="'+key+'" rows="3">'+e(value||'')+'</textarea></label>';
 const check=(key,label)=>'<label class="field checkbox"><input type="checkbox" name="'+key+'" '+(d[key]?'checked':'')+'><span>'+label+'</span></label>';
 const fieldRows=d.fields.map((f,i)=>'<div class="panel" data-portal-field><div class="panel-title"><b>Champ '+(i+1)+'</b><button type="button" class="btn tiny danger" data-action="portal-remove-field" data-index="'+i+'">Supprimer</button></div><div class="form-grid">'+input('key','Nom technique',f.key)+input('label','Libellé visible',f.label)+selectField('Étape cible','step_id',[['','Sélectionner'],...(job?.steps_json||[]).filter(s=>['ansible','ssh'].includes(s.type)).map(s=>[s.id,s.name])],f.step_id)+selectField('Liaison','binding',portalBindings,f.binding)+(f.binding==='ansible_limit'?selectField('Type de saisie','source',[['manual','Saisie manuelle du serveur'],['fixed','Liste fixe de serveurs']],f.source||'fixed'):'')+(f.binding==='ansible_limit'&&f.source==='manual'?'<p class="hint full">L’utilisateur saisit le nom exact d’un seul hôte Ansible. Aucun import nécessaire. Le playbook et l’inventaire du workflow sont conservés ; la cible est vérifiée avant le déploiement.</p>':area('choices','Valeurs autorisées (une par ligne)',f.choices.join('\n'))+(f.binding==='ansible_limit'?'<div class="field full"><button type="button" class="btn" data-action="portal-import-hosts">Importer les hôtes depuis Ansible</button></div>':''))+input('default','Valeur par défaut (facultative)',f.default)+'</div><p class="hint">Modes : execute, check, syntax_check, list_hosts. Pour un service SSH, utiliser la commande exacte systemctl restart {{ var.nom }} (ou sudo -n), avec le même nom technique.</p></div>').join('');
 modal(d.id?'Modifier le formulaire':'Nouveau formulaire','<div id="portalEditor" class="form-grid">'+input('name','Nom du formulaire',d.name)+selectField('Workflow associé','job_id',state.jobs.map(j=>[j.id,j.name]),d.job_id)+area('description','Description',d.description)+check('enabled','Publier le formulaire')+check('show_logs','Autoriser les demandeurs à lire leurs logs complets')+check('require_reason','Exiger un motif')+portalPrincipalField('users','Utilisateurs autorisés',d.users)+portalPrincipalField('groups','Groupes autorisés',d.groups)+'<div class="field full"><p class="hint">Les droits du portail sont indépendants des droits de modification du workflow. Toute modification des étapes nécessite une nouvelle validation du formulaire. Vérifiez les cibles Ansible et le contenu du workflow avant publication.</p>'+fieldRows+'<button class="btn" data-action="portal-add-field">＋ Ajouter un champ</button></div></div>','<button class="btn" data-action="modal-close">Annuler</button><button class="btn primary" data-action="portal-save">Enregistrer et valider</button>',true);
}
function openPortalForm(id){
 const f=(state.portalForms||[]).find(x=>x.id===id);if(!f)return;
 state.portalLaunch=f;
 const labels={execute:'Exécution réelle',check:'Simulation',syntax_check:'Vérification de syntaxe',list_hosts:'Liste des hôtes'};
 modal(e(f.name),'<div id="portalLaunch"><p>'+e(f.description)+'</p>'+f.fields.map(field=>field.source==='manual'?'<label class="field"><span>'+e(field.label)+' *</span><input name="portal_'+e(field.key)+'" value="'+e(field.default||'')+'" placeholder="Nom exact du serveur dans l’inventaire Ansible" maxlength="150" autocomplete="off" required><small class="hint">Un seul hôte, sans -l ni expression de groupe.</small></label>':selectField(e(field.label),'portal_'+field.key,[['','— Sélectionner —'],...field.choices.map(v=>[v,field.binding==='ansible_mode'?labels[v]||v:v])],field.default)).join('')+'<label class="field"><span>Motif '+(f.require_reason?'(obligatoire)':'(facultatif)')+'</span><textarea name="portal_reason" maxlength="500" rows="3"></textarea></label><p class="hint">Le workflow sera exécuté avec les valeurs choisies. Les modifications réelles ne sont pas annulables.</p></div>','<button class="btn" data-action="modal-close">Annuler</button><button class="btn primary" data-action="portal-submit">Lancer</button>',true);
}
async function portalAction(a,b,id){
 if(a==='portal-import-hosts'){
  const row=b.closest('[data-portal-field]'),root=$('#portalEditor');
  if(!row||!root)return;
  const jobId=Number(root.querySelector('[name="job_id"]').value),sid=row.querySelector('[name="step_id"]').value;
  const binding=row.querySelector('[name="binding"]'),choices=row.querySelector('[name="choices"]');
  if(binding.value!=='ansible_limit'||!sid)return toast('Choisir une étape Ansible et la liaison limite des hôtes',false);
  const old=choices.value;
  b.disabled=true;const label=b.textContent;b.textContent='Lecture de l’inventaire…';
  try{
   const result=await api('/admin/portal/ansible-hosts','POST',{job_id:jobId,step_id:sid});
   if(!row.isConnected||Number(root.querySelector('[name="job_id"]').value)!==jobId||row.querySelector('[name="step_id"]').value!==sid||binding.value!=='ansible_limit'||choices.value!==old)return;
   if(!confirm(result.items.length+' hôte(s) trouvé(s). Remplacer la liste des valeurs autorisées ? Vous pourrez retirer des hôtes avant publication.'))return;
   choices.value=result.items.join('\n');
   toast(result.items.length+' hôte(s) importé(s) — vérifiez avant de publier');
  }finally{b.disabled=false;b.textContent=label;}
  return;
 }
 if(a==='portal-principal-open'){openPortalPrincipals(b.dataset.kind);return;}
 if(a==='portal-principal-toggle'){
  const p=state.portalPrincipalPicker;if(!p||!$('#portalPrincipalLayer'))return;
  const key=String(b.dataset.value||'').toLowerCase();if(!key)return;
  if(p.selected.includes(key))p.selected=p.selected.filter(v=>v!==key);
  else {if(p.selected.length>=100)return toast('100 sélections maximum',false);p.selected.push(key);}
  drawPortalPrincipalResults();return;
 }
 if(a==='portal-principal-done'){
  const p=state.portalPrincipalPicker;if(!p||!p.field.isConnected)return;
  p.field.value=p.selected.join('\n');
  const target=$('#portalEditor')?.querySelector('[data-portal-principals="'+p.kind+'"]');
  if(target)target.innerHTML=portalPrincipalChips(p.selected);
  clearTimeout(p.timer);state.portalPrincipalPicker=null;closeLayer('portalPrincipalLayer');return;
 }
 if(a==='portal-create'||a==='portal-edit'){portalEditor(a==='portal-edit'?id:null);return;}
 if(a==='portal-open'){openPortalForm(id);return;}
 if(a==='portal-add-field'||a==='portal-remove-field'){portalCapture();if(a==='portal-add-field')state.portalDraft.fields.push({key:'',label:'',step_id:'',binding:'ansible_limit',source:'manual',choices:[],default:''});else state.portalDraft.fields.splice(Number(b.dataset.index),1);drawPortalEditor();return;}
 if(a==='portal-save'){portalCapture();const {id,stale,...data}=state.portalDraft;b.disabled=true;try{await api('/admin/portal/forms'+(id?'/'+id:''),id?'PUT':'POST',data);closeModal();await hydratePortal('portal-admin');toast('Formulaire enregistré');}finally{b.disabled=false;}return;}
 if(a==='portal-delete'){if(!confirm('Retirer ce formulaire ?'))return;await api('/admin/portal/forms/'+id,'DELETE');await hydratePortal('portal-admin');return;}
 if(a==='portal-stop'){if(!confirm('Demander l’arrêt de cette exécution ?'))return;await api('/runs/'+id+'/cancel','POST');await hydratePortal('portal');return;}
 if(a==='portal-submit'){
  const f=state.portalLaunch,root=$('#portalLaunch');if(!f||!root)return;
  const inputs=Object.fromEntries(f.fields.map(field=>[field.key,root.querySelector('[name="portal_'+field.key+'"]').value.trim()]));
  if(Object.values(inputs).some(v=>!v))return toast('Renseignez tous les champs',false);
  if(!confirm('Lancer cette opération avec les paramètres sélectionnés ?'))return;
  b.disabled=true;
  try{const r=await api('/portal/forms/'+f.id+'/run','POST',{inputs,reason:root.querySelector('[name="portal_reason"]').value});closeModal();await hydratePortal('portal');toast('Demande #'+r.run_id+' lancée');if(r.show_logs)await openRun(r.run_id);}finally{b.disabled=false;}
 }
}

function vault(){if(!roleAdmin())return title('Coffre-fort','Réservé aux administrateurs.')+`<div class="notice">Le coffre de secrets est accessible aux seuls administrateurs.</div>`;return title('Coffre-fort','Credentials chiffrés au repos. Les valeurs ne sont jamais renvoyées par l’API.','<button class="btn primary" data-action="new-credential">＋ Nouveau secret</button>')+`<div class="panel"><div class="panel-title"><h2>Identités et connexions</h2><span class="hint">${state.credentials.length} identifiants</span></div><div class="table-wrap"><table><thead><tr><th>Nom</th><th>Type</th><th>Créé le</th><th></th></tr></thead><tbody>${state.credentials.map(c=>`<tr><td class="name-cell">◇ ${e(c.name)}</td><td>${e(c.kind)}</td><td class="muted">${dt(c.created_at)}</td><td><button class="btn tiny" data-action="credential-test" data-id="${c.id}" title="Tester cette connexion sans action métier">Tester</button> <button class="btn tiny" data-action="credential-edit" data-id="${c.id}">Modifier</button> <button class="btn tiny" data-action="credential-clone" data-id="${c.id}">Cloner</button> <button class="btn tiny danger" data-action="delete-credential" data-id="${c.id}">Supprimer</button></td></tr>`).join('')}</tbody></table></div>${!state.credentials.length?empty('Coffre vide','Ajoutez un identifiant SSH, SFTP, SMTP ou API.'):''}</div><div class="notice">Les secrets sont chiffrés avec Fernet et la clé VAULT_KEY externe au dépôt. Pour les scripts, les valeurs de l'identifiant sélectionné sont fournies via ORIGAMI_USERNAME / ORIGAMI_PASSWORD / ORIGAMI_TOKEN. Un administrateur qui peut créer des scripts doit être considéré comme privilégié.</div>`}

function ssoPage(){
 return title('Authentification SSO','Connexion OpenID Connect (Keycloak) et accès standard de secours.')+'<div class="panel" id="ssoAdminPanel"><p class="hint">Chargement…</p></div>';
}
function ssoGroupValues(value){
 return Array.isArray(value)?value.filter(v=>typeof v==='string'&&v.trim()):typeof value==='string'&&value.trim()?[value]:[];
}
function ssoGroupChips(values){
 return values.map(v=>'<button type="button" class="chip tag" data-action="sso-group-remove" data-value="'+e(v)+'" aria-label="Retirer '+e(v)+'">'+e(v)+' ×</button>').join('')||'<span class="hint">Aucun groupe</span>';
}
function ssoGroupField(label,name,value){
 const values=ssoGroupValues(value);
 return '<div class="field" data-sso-group="'+e(name)+'"><span>'+e(label)+'</span><input type="hidden" name="'+e(name)+'" value="'+e(JSON.stringify(values))+'"><div class="selected-items" data-sso-chips>'+ssoGroupChips(values)+'</div><div style="display:flex;gap:8px"><input type="text" data-sso-entry aria-label="'+e(label)+' — nouveau groupe" placeholder="/nom-du-groupe" maxlength="120" autocomplete="off"><button type="button" class="btn" data-action="sso-group-add">Ajouter</button></div><small class="hint">Chemin exact du groupe Keycloak. Cliquez sur × pour le retirer.</small></div>';
}
function ssoGroupChange(field,remove){
 const hidden=$('input[type="hidden"]',field),entry=$('[data-sso-entry]',field);
 let values=JSON.parse(hidden.value);
 if(remove!==undefined){values=values.filter(v=>v!==remove);}
 else{
  const v=entry.value.trim().toLowerCase();
  if(!v)return true;
  if(v.length>120||v.startsWith('local:')||/[\x00-\x1f\x7f]/.test(v)){toast('Groupe SSO invalide',false);return false;}
  if(!values.some(x=>x.toLowerCase()===v))values.push(v);
  entry.value='';
 }
 hidden.value=JSON.stringify(values);
 $('[data-sso-chips]',field).innerHTML=ssoGroupChips(values);
 return true;
}
async function hydrateSSO(){
 const host=$('#ssoAdminPanel');if(!roleAdmin()||!host)return;
 try{
  const c=await api('/admin/sso');if(!host.isConnected)return;
  host.innerHTML='<div class="panel-title"><h2>Fournisseur OpenID Connect</h2></div><div id="ssoSettings" class="form-grid">'
   +ldapCheck('Activer la connexion SSO','enabled',c.enabled)
   +ldapInput('Issuer (URL du realm)','issuer',c.issuer,'text','https://identity.example.org/realms/example')
   +ldapInput('URL HTTPS publique OrigamiTasks','base_url',c.base_url,'text','https://tasks.example.org')
   +ldapInput('Client ID','client_id',c.client_id)
   +ldapInput('Client secret','client_secret','','password',c.has_client_secret?'Secret enregistré — laisser vide pour conserver':'Secret du client confidentiel')
   +ldapInput('Claim des groupes','groups_claim',c.groups_claim)
   +ssoGroupField('Groupes administrateurs','admin_group',c.admin_group)
   +ssoGroupField('Groupes opérateurs','operator_group',c.operator_group)
   +ssoGroupField('Groupes lecteurs','viewer_group',c.viewer_group)
   +ldapCheck('Autoriser l’association aux comptes LDAP existants (même login)','link_ldap',c.link_ldap)
   +'<div class="field full"><span>URI de redirection à déclarer dans Keycloak</span><code>'+e(c.redirect_uri||'Enregistrer d’abord l’URL publique')+'</code></div></div><p class="hint">Au moins un groupe SSO autorisé est obligatoire. Priorité : administrateur > opérateur > lecteur. L’association LDAP suppose un annuaire fédéré de confiance et des identifiants immuables. Les comptes locaux ne sont jamais associés. L’enregistrement révoque les sessions SSO existantes, pas les sessions standard.</p><div class="tool-row"><button class="btn primary" data-action="sso-save">Enregistrer</button><button class="btn" data-action="sso-test">Tester la découverte OIDC</button></div><p class="hint">Le test vérifie les métadonnées et les endpoints, pas les identifiants ni la connexion utilisateur. Déconnexion locale uniquement.</p>';
  $$('[data-sso-entry]',host).forEach(input=>input.addEventListener('keydown',ev=>{
   if(ev.key==='Enter'){ev.preventDefault();ssoGroupChange(input.closest('[data-sso-group]'));}
  }));
 }catch(ex){if(host.isConnected)host.textContent=ex.message;}
}
function ldapPage(){
 if(!roleAdmin())return title('Configuration LDAP','Réservée aux administrateurs');
 return title('LDAP / Active Directory','Configurer l’annuaire utilisé pour la connexion et rechercher les groupes.')
 +'<div id="ldapAdminPanel" class="panel"><p class="hint">Chargement des paramètres LDAP…</p></div>';
}
function ldapInput(label,name,value='',type='text',helper=''){
 return '<div class="field"><span>'+e(label)+'</span><input name="'+e(name)+'" type="'+type+'" value="'+e(value??'')+'" autocomplete="off" '+(type==='password'?'autocomplete="new-password"':'')+'>'
 +(helper?'<small class="hint">'+e(helper)+'</small>':'')+'</div>';
}
function ldapCheck(label,name,on){
 return '<label class="field checkbox"><input type="checkbox" name="'+e(name)+'" '+(on?'checked':'')+'><span>'+e(label)+'</span></label>';
}
function ldapSettingsForm(cfg){
 const body='<div class="panel-title"><h2>Connexion de l’annuaire</h2><span class="chip">'+e(cfg.source==='administration'?'Configuration enregistrée':'Paramètres hérités du .env')+'</span></div>'
 +'<p class="hint">Les paramètres enregistrés ici prennent priorité sur le .env. Le mot de passe de liaison est chiffré avec VAULT_KEY et n’est jamais réaffiché. Le compte admin local reste disponible.</p>'
 +'<form id="ldapAdminForm"><div class="form-grid">'
 +ldapCheck('Activer la connexion LDAP', 'enabled', cfg.enabled)
 +ldapCheck('Activer STARTTLS (ldap://, généralement port 389)', 'starttls', cfg.starttls)
 +'<div class="field full"><label class="field checkbox ldap-insecure-toggle"><input type="checkbox" name="skip_cert_verification" '+(cfg.skip_cert_verification?'checked':'')+' '+(!cfg.insecure_tls_allowed?'disabled':'')+'><span>Exception avancée : ignorer la vérification du certificat LDAP</span></label><small class="hint">DANGEREUX : le chiffrement demeure actif mais l’identité du serveur n’est plus vérifiée. Cela expose les identifiants à une interception. La case est grisée tant que ALLOW_INSECURE_LDAP_TLS=true n’est pas défini dans le .env de l’hôte et le conteneur recréé. Préférer l’import de la CA pour conserver la validation TLS.</small></div>'
 +(cfg.skip_cert_verification?'<div class="notice error">Attention : la vérification des certificats LDAPS/STARTTLS est désactivée pour cet annuaire. Remettre une CA valide dès que possible.</div>':'')
 +ldapInput('Adresse de l’annuaire','uri',cfg.uri,'text','Ex. ldaps://serveur:636 ou ldap://serveur:389 avec STARTTLS')
 +ldapInput('DN du compte de liaison','bind_dn',cfg.bind_dn,'text','Compte de service en lecture seule')
 +ldapInput('Mot de passe du compte de liaison','bind_password','','password',cfg.has_bind_password?'Déjà configuré — laisser vide pour conserver':'Mot de passe requis si LDAP est activé')
 +ldapInput('Base DN des utilisateurs','base_dn',cfg.base_dn,'text','Ex. dc=example,dc=org')
 +ldapInput('Base DN des groupes','group_base_dn',cfg.group_base_dn)
 +'<div class="field"><span>Attribut du login utilisateur</span><select name="user_attribute">'+option([['uid','uid — OpenLDAP/Linux'],['sAMAccountName','sAMAccountName — Active Directory'],['cn','cn'],['mail','mail'],['userPrincipalName','userPrincipalName']],cfg.user_attribute)+'</select></div>'
 +ldapInput('Groupe des administrateurs','admin_group',cfg.admin_group)
 +ldapInput('Groupe des opérateurs','operator_group',cfg.operator_group)
 +ldapInput('Groupe des lecteurs','viewer_group',cfg.viewer_group)
 +ldapInput('Chemin CA TLS (dans le conteneur)','ca_cert',cfg.ca_cert,'text','Optionnel : certificat CA de confiance, sous /etc/ssl ou /app/data')
 +'<div class="field full"><span>Importer un certificat CA public (.pem, .crt, .cer ou .der)</span><div class="inline-picker"><input id="ldapCAImportFile" type="file" accept=".pem,.crt,.cer,.der,application/x-pem-file,application/pkix-cert,text/plain,application/octet-stream"><button class="btn" type="button" data-action="ldap-ca-import">Importer la CA</button></div><small class="hint">Certificats publics CA au format PEM ou DER, même si le fichier porte l’extension .crt. Une clé privée ou un certificat serveur non-CA sera refusé. Le certificat est converti en PEM, puis utilisé pour vérifier TLS. Enregistrer la configuration et tester LDAP.</small></div>'
 +ldapCheck('Utiliser la recherche des groupes AD imbriqués','nested_groups',cfg.nested_groups)
 +'</div><div class="divider"></div>'
 +'<div class="form-grid">'+ldapInput('Utilisateur à rechercher (test facultatif)','test_user','','text','Test en lecture seule du login, sans tenter de l’authentifier')+'</div>'
 +'<div class="tool-row"><button type="button" class="btn" data-action="ldap-test">Tester la connexion LDAP</button><button type="submit" class="btn primary">Enregistrer la configuration</button></div>'
 +'<div id="ldapTestResult" class="hint">Le test vérifie TLS, le bind, la base DN et une recherche des groupes. Aucune modification de l’annuaire.</div></form>';
 return body;
}
async function hydrateLDAP(){
 const host=document.getElementById('ldapAdminPanel');
 if(!host)return;
 try{const cfg=await api('/admin/ldap');if(document.getElementById('ldapAdminPanel')!==host)return;
 state.ldapSettings=cfg;host.innerHTML=ldapSettingsForm(cfg)}
 catch(ex){host.innerHTML='<div class="notice error">'+e(ex.message)+'</div>'}
}
function readLDAPForm(){
 const form=document.getElementById('ldapAdminForm');
 if(!form)throw Error('Le formulaire LDAP est fermé');
 const f=new FormData(form),data={};
 for(const key of ['enabled','starttls','nested_groups','skip_cert_verification'])data[key]=f.has(key);
 for(const key of ['uri','bind_dn','bind_password','base_dn','group_base_dn','user_attribute','admin_group','operator_group','viewer_group','ca_cert']){
  if(key==='bind_password'&&!f.get(key))continue;
  data[key]=String(f.get(key)||'').trim();
 }
 return {settings:data,test_user:String(f.get('test_user')||'').trim()};
}


function sshServerOptions(selected='',query='',group=''){
 const list=state.sshInventory.servers||[];
 return [['','— Choisir un serveur SSH —'],...list
  .filter(s=>(!group||s.group_ids.includes(Number(group)))&&
      (!query||(s.fqdn+' '+s.label).toLowerCase().includes(query.toLowerCase())))
  .map(s=>[s.id,s.fqdn+' : '+s.port+(s.label?' · '+s.label:'')])];
}
function sshTargetPicker(prefix,selected='',required=false){
 const groups=state.sshInventory.groups||[];
 const count=(state.sshInventory.servers||[]).length;
 return '<div class="ssh-target-picker" data-ssh-picker="'+e(prefix)+'">'
  +'<div class="form-grid"><div class="field"><span>Filtrer par groupe</span><select data-ssh-filter-group>'
  +option([['','Tous les groupes'],...groups.map(g=>[g.id,g.name+' ('+g.server_count+')'])],'')+'</select></div>'
  +'<div class="field"><span>Rechercher un FQDN</span><input data-ssh-filter-search placeholder="server.example.org" autocomplete="off"></div></div>'
  +'<div class="field"><span>Serveur cible'+(required?' *':'')+'</span><select name="'+e(prefix)+'" data-ssh-target-select '+(required?'required':'')+'>'
  +option(sshServerOptions(selected),selected)+'</select></div>'
  +'<p class="hint">'+count+' serveur(s) enregistré(s) · Gérer les FQDN dans <b>Administration → Serveurs & groupes SSH</b>.</p></div>';
}
function sshRefreshPicker(container){
 if(!container)return;
 const selected=container.querySelector('[data-ssh-target-select]');
 if(!selected)return;
 const value=selected.value,query=container.querySelector('[data-ssh-filter-search]')?.value||'';
 const group=container.querySelector('[data-ssh-filter-group]')?.value||'';
 selected.innerHTML=option(sshServerOptions(value,query,group),value);
 if(value&&!Array.from(selected.options).some(x=>x.value===value))selected.value='';
}
function sshInventoryPage(){
 if(!roleAdmin())return title('Serveurs SSH','Administration uniquement');
 const groups=state.sshInventory.groups||[],servers=state.sshInventory.servers||[];
 const selected=state.sshInventoryGroupFilter||'',term=(state.sshInventorySearch||'').toLowerCase();
 const filtered=servers.filter(x=>(!selected||x.group_ids.includes(Number(selected)))&&
      (!term||(x.fqdn+' '+x.label).toLowerCase().includes(term)));
 const groupCards=groups.map(g=>'<div class="ssh-group-card"><div><b>'+e(g.name)+'</b><p class="hint">'+e(g.description||'')+' · '+g.server_count+' serveur(s)</p></div>'
  +'<div class="credential-actions"><button class="btn tiny" data-action="ssh-group-edit" data-id="'+g.id+'">Modifier</button>'
  +'<button class="btn tiny danger" data-action="ssh-group-remove" data-id="'+g.id+'">Supprimer</button></div></div>').join('');
 const rows=filtered.map(x=>'<div class="ssh-server-row" data-ssh-search="'+e((x.fqdn+' '+x.label).toLowerCase())+'"><div><strong>'+e(x.fqdn)+'</strong><small>Port '+e(x.port)+(x.label?' · '+e(x.label):'')+'</small>'
  +'<div class="ssh-server-tags">'+x.group_ids.map(gid=>{const group=groups.find(g=>g.id===gid);return group?'<span class="chip">'+e(group.name)+'</span>':''}).join('')+'</div></div>'
  +'<div class="credential-actions"><button class="btn tiny" data-action="ssh-server-edit" data-id="'+x.id+'">Modifier</button>'
  +'<button class="btn tiny danger" data-action="ssh-server-remove" data-id="'+x.id+'">Supprimer</button></div></div>').join('');
 return title('Serveurs & groupes SSH','Inventaire des cibles indépendant des identités chiffrées du coffre-fort.',
   '<button class="btn primary" data-action="ssh-group-new">＋ Groupe</button><button class="btn" data-action="ssh-server-new">＋ Serveur</button>')
  +'<div class="notice">Créer une identité <b>SSH</b> dans le Coffre-fort, puis sélectionner un serveur de cet inventaire lors du test ou dans une tâche. Un même serveur peut appartenir à plusieurs groupes. Supprimer un groupe ne supprime pas les serveurs.</div>'
  +'<div class="section-grid ssh-inventory-layout"><section class="panel"><div class="panel-title"><h2>Groupes de serveurs</h2><span class="hint">'+groups.length+' groupe(s)</span></div>'
  +(groupCards||'<p class="hint">Aucun groupe. Crée un groupe et ajoute tes FQDN, un par ligne.</p>')+'</section>'
  +'<section class="panel"><div class="panel-title"><h2>Serveurs enregistrés</h2><span class="hint">'+filtered.length+' / '+servers.length+'</span></div>'
  +'<div class="form-grid"><div class="field"><span>Groupe</span><select id="sshInventoryGroupFilter">'+option([['','Tous les groupes'],...groups.map(g=>[g.id,g.name])],selected)+'</select></div>'
  +'<div class="field"><span>Rechercher</span><input id="sshInventorySearch" placeholder="FQDN ou libellé…" value="'+e(state.sshInventorySearch||'')+'"></div></div>'
  +'<div class="ssh-server-list">'+(rows||'<p class="hint">Aucun serveur correspondant.</p>')+'</div></section></div>';
}
function sshGroupForm(groupId=null){
 const group=(state.sshInventory.groups||[]).find(g=>g.id===groupId);
 const servers=group?(state.sshInventory.servers||[]).filter(s=>group.server_ids.includes(s.id)):[];
 const lines=servers.map(x=>x.fqdn+(x.port!==22?':'+x.port:'')).join('\n');
 const body='<form id="sshGroupForm" data-id="'+(group?.id||'')+'" data-managed="'+(group?.managed_proxmox?'1':'0')+'">'
  +'<div class="form-grid">'+field('Nom du groupe','name',group?.name||'')
  +field('Description','description',group?.description||'')+'</div>'
  +(group?.managed_proxmox
   ?'<div class="notice">Groupe géré par découverte Proxmox : nom et description modifiables. Les membres sont synchronisés depuis le cluster, sans être modifiés ici.</div>'
   :'<div class="field"><span>Liste des FQDN (un par ligne)</span><textarea name="servers" rows="9" placeholder="serveur-a.example.org&#10;serveur-b.example.org&#10;server-custom.example.org:2222">'+e(lines)+'</textarea>')
  +(group?.managed_proxmox?'':'<small class="hint">Ajouter ou retirer des lignes modifie l’appartenance au groupe. Les serveurs retirés restent dans l’inventaire. Port 22 par défaut, préciser :2222 si nécessaire. Max. 250 serveurs.</small></div>')
  +'<div class="tool-row"><button class="btn primary" type="submit">'+(group?'Enregistrer le groupe':'Créer le groupe')+'</button>'
  +'<button class="btn" data-action="layer-close" data-layer="sshInventoryLayer" type="button">Annuler</button></div></form>';
 openLayer('sshInventoryLayer',group?'Modifier le groupe SSH':'Créer un groupe SSH',body);
}
function sshServerForm(serverId=null){
 const server=(state.sshInventory.servers||[]).find(x=>x.id===serverId);
 const groups=state.sshInventory.groups||[];
 const boxes=groups.map(g=>'<label class="ssh-group-option"><input type="checkbox" name="group_id" value="'+g.id+'" '+(server?.group_ids.includes(g.id)?'checked':'')+'><span>'+e(g.name)+'</span></label>').join('');
 const body='<form id="sshServerForm" data-id="'+(server?.id||'')+'"><div class="form-grid">'
  +'<div class="field"><span>FQDN *</span><input name="fqdn" value="'+e(server?.fqdn||'')+'" '+(server?'readonly':'required')+' placeholder="server01.example.org"></div>'
  +'<div class="field"><span>Port SSH</span><input type="number" min="1" max="65535" name="port" value="'+(server?.port||22)+'" required></div></div>'
  +field('Libellé / environnement','label',server?.label||'')
  +'<div class="field"><span>Groupes du serveur</span><div class="ssh-group-checkboxes">'+(boxes||'<span class="hint">Aucun groupe créé</span>')+'</div></div>'
  +'<p class="hint">Le FQDN est immuable sur une fiche existante : cela évite de rediriger silencieusement des workflows vers une autre machine.</p>'
  +'<div class="tool-row"><button class="btn primary" type="submit">'+(server?'Enregistrer le serveur':'Ajouter le serveur')+'</button>'
  +'<button class="btn" type="button" data-action="layer-close" data-layer="sshInventoryLayer">Annuler</button></div></form>';
 openLayer('sshInventoryLayer',server?'Modifier le serveur SSH':'Ajouter un serveur SSH',body);
}

async function openPermissionHistory(page=1){
 const r=await api('/admin/permission-history?page='+page);
 const labels={view:'Consultation',run:'Exécution',edit:'Modification',logs:'Journaux',cancel:'Arrêt'};
 openLayer('permissionHistoryLayer','Historique des modifications de droits','<p class="hint">Modifications directes enregistrées depuis cette version. Les commandes et secrets ne figurent pas dans cet historique.</p><div class="table-wrap"><table><thead><tr><th>Date / Auteur</th><th>Cible</th><th>Changements</th></tr></thead><tbody>'+r.items.map(x=>'<tr><td>'+e(dt(x.created_at))+'<br>'+e(x.actor)+'</td><td>'+e(x.scope==='folder'?'Dossier '+x.target:'Workflow #'+x.target)+'</td><td>'+Object.entries(x.changes_json).map(([k,v])=>'<p><b>'+e((k.startsWith('user_')?'Utilisateur · ':'Groupe · ')+(labels[k.replace(/^user_/,'')]||k))+'</b><br>'+v.added.map(g=>'<span class="status success">+ '+e(g)+'</span>').join(' ')+v.removed.map(g=>'<span class="status failed">− '+e(g)+'</span>').join(' ')+'</p>').join('')+'</td></tr>').join('')+'</tbody></table></div><div class="tool-row"><button class="btn tiny" data-action="permission-history-page" data-value="'+(page-1)+'" '+(page<=1?'disabled':'')+'>Précédent</button><span>Page '+page+'/'+r.pages+'</span><button class="btn tiny" data-action="permission-history-page" data-value="'+(page+1)+'" '+(page>=r.pages?'disabled':'')+'>Suivant</button></div>');
}
async function openPermissionSimulator(){
 const users=(await api('/users')).items;
 openLayer('permissionSimulator','Simulateur des droits effectifs','<div class="editor-meta"><label class="field"><span>Utilisateur</span><select id="permUser">'+option(users.map(u=>[String(u.id),u.username+' — '+u.role+(u.enabled?'':' (désactivé)')]),users[0]?.id)+'</select></label><label class="field"><span>Rechercher un workflow ou dossier</span><input id="permQuery" maxlength="150"></label></div><button class="btn primary" data-action="permission-simulate">Analyser</button><div id="permResults"></div>');
 if(users.length)await simulatePermissions(1);
}
async function simulatePermissions(page=1){
 const id=$('#permUser')?.value;if(!id)return;
 const q=$('#permQuery').value.trim();
 const r=await api('/admin/effective-permissions?'+new URLSearchParams({user_id:id,q,page,page_size:50}));
 const target=$('#permResults');if(!target||$('#permUser').value!==id)return;
 const labels={view:'Consultation',run:'Exécution',edit:'Modification',logs:'Journaux',cancel:'Arrêt'};
 const keys=Object.keys(labels);
 target.innerHTML='<p><b>'+e(r.user.username)+'</b> · '+e(r.user.role)+' · '+(r.user.enabled?'Actif':'Désactivé')+'</p><p class="hint">Groupes enregistrés : '+e(r.user.groups.join(', ')||'Aucun')+'</p><p class="hint">LDAP/SSO : dernier état connu, pas une interrogation en direct de l’annuaire.</p><div class="editor-meta">'+keys.map(k=>'<div class="notice">'+e(labels[k])+': <b>'+r.counts[k]+'/'+r.total_jobs+'</b></div>').join('')+'</div><div class="table-wrap"><table><thead><tr><th>Workflow / Dossier</th>'+keys.map(k=>'<th>'+e(labels[k])+'</th>').join('')+'</tr></thead><tbody>'+r.items.map(j=>'<tr><td><b>'+e(j.name)+'</b><br><small>'+e(j.folder)+'</small></td>'+keys.map(k=>{const right=j.rights[k];return '<td><details><summary class="status '+(right.allowed?'success':'failed')+'">'+(right.allowed?'Autorisé':'Refusé')+'</summary><small>'+e(right.reason||right.sources.map(s=>s.type==='role'?s.name:(s.type==='folder'?'Dossier ':'Workflow ')+s.name+' · '+(s.principal_type==='group'?'Groupe ':'Utilisateur #')+s.principal+' · '+(labels[s.grant]||s.grant)).join(' ; '))+'</small></details></td>'}).join('')+'</tr>').join('')+'</tbody></table></div><div class="tool-row"><button class="btn tiny" data-action="permission-page" data-value="'+(r.page-1)+'" '+(r.page<=1?'disabled':'')+'>Précédent</button><span>Page '+r.page+'/'+r.pages+'</span><button class="btn tiny" data-action="permission-page" data-value="'+(r.page+1)+'" '+(r.page>=r.pages?'disabled':'')+'>Suivant</button></div>';
}
function users(){
 const tab=state.identityTab||'accounts';
 return title('Utilisateurs & droits','Comptes locaux de secours, identités LDAP et groupes d’autorisation.','<button class="btn primary" data-action="permission-simulator">Simulateur des droits</button> <button class="btn" data-action="permission-history">Historique des droits</button>')
 +'<div class="filter-tabs"><button data-action="identity-tab" data-value="accounts" class="'+(tab==='accounts'?'active':'')+'">Utilisateurs</button><button data-action="identity-tab" data-value="groups" class="'+(tab==='groups'?'active':'')+'">Groupes locaux</button></div>'
 +'<div class="panel"><div class="panel-title"><h2>'+(tab==='groups'?'Groupes locaux':'Comptes utilisateurs')+'</h2><button class="btn primary" data-action="'+(tab==='groups'?'identity-group-new':'identity-user-new')+'">＋ '+(tab==='groups'?'Créer un groupe':'Créer un compte local')+'</button></div><div class="tool-row"><input id="identitySearch" type="search" placeholder="Rechercher…" value="'+e(state.identityQuery||'')+'"></div><div id="userTable">Chargement…</div></div>'
 +'<div class="notice">Les comptes locaux fonctionnent sans LDAP. Les groupes locaux portent le préfixe <b>local:</b> et sont utilisables dans les workflows et formulaires. Le rôle global reste indépendant des groupes. Les comptes LDAP restent gérés dans l’annuaire.</div>';
}
async function hydrateIdentities(){
 const [users,groups]=await Promise.all([api('/users'),api('/local-groups')]);
 if(state.page!=='users')return;
 state.identityUsers=users.items;state.identityGroups=groups.items;drawIdentities();
}
function drawIdentities(){
 const target=$('#userTable');if(!target)return;
 const q=(state.identityQuery||'').toLowerCase();
 if(state.identityTab==='groups'){
  const items=(state.identityGroups||[]).filter(g=>[g.name,g.description].join(' ').toLowerCase().includes(q));
  target.innerHTML='<div class="table-wrap"><table><thead><tr><th>Groupe</th><th>Membres</th><th>État</th><th></th></tr></thead><tbody>'+items.map(g=>'<tr><td><b>'+e(g.name)+'</b><div class="tinytext muted">'+e('local:'+g.name)+' · '+e(g.description)+'</div></td><td>'+g.members.length+'</td><td>'+labelStatus(g.enabled?'success':'interrupted')+'</td><td><button class="btn tiny" data-action="identity-group-edit" data-id="'+g.id+'">Modifier / membres</button></td></tr>').join('')+'</tbody></table></div>'+(items.length?'':'<p class="hint">Aucun groupe local correspondant.</p>');return;
 }
 const items=(state.identityUsers||[]).filter(u=>[u.username,u.display_name,u.source,u.role,...(u.groups_json||[])].join(' ').toLowerCase().includes(q));
 target.innerHTML='<div class="table-wrap"><table><thead><tr><th>Utilisateur</th><th>Source</th><th>Rôle</th><th>Groupes</th><th>Dernière connexion</th><th>État</th><th></th></tr></thead><tbody>'+items.map(u=>'<tr><td><b>'+e(u.display_name)+'</b><div class="tinytext muted">'+e(u.username)+'</div></td><td>'+e(u.source)+'</td><td>'+e(u.role)+'</td><td>'+(u.groups_json||[]).map(g=>'<span class="chip">'+e(g)+'</span>').join('')+'</td><td class="identity-last-login">'+(u.last_login_at?e(dt(u.last_login_at)):'<span class="hint">Aucune connexion enregistrée</span>')+'</td><td>'+ (u.enabled?'Actif':'Désactivé')+'</td><td>'+(u.source==='local'?'<button class="btn tiny" data-action="identity-user-edit" data-id="'+u.id+'">Modifier</button>':'<span class="hint">'+(u.source==='sso'?'Fournisseur SSO':'Annuaire')+'</span>')+'</td></tr>').join('')+'</tbody></table></div>'+(items.length?'':'<p class="hint">Aucun utilisateur correspondant.</p>');
}
function identityUserEditor(id){
 const u=(state.identityUsers||[]).find(x=>x.id===id);
 if(id&&(!u||u.source!=='local'))return;
 const roles=[['viewer','Lecteur — portail et consultation autorisée'],['operator','Opérateur — exécution autorisée'],['admin','Administrateur — tous les droits']];
 modal(u?'Modifier le compte local':'Créer un compte local','<div id="identityUserForm" class="form-grid"><label class="field"><span>Identifiant</span><input name="username" autocomplete="off" '+(u?'readonly':'')+' value="'+e(u?.username||'')+'"></label><label class="field"><span>Nom affiché</span><input name="display_name" value="'+e(u?.display_name||'')+'"></label>'+selectField('Rôle global','role',roles,u?.role||'viewer')+'<label class="field"><span>Mot de passe '+(u?'(laisser vide pour conserver)':'(12 caractères minimum)')+'</span><input name="password" type="password" autocomplete="new-password" maxlength="256"></label><label class="field"><span>Confirmer le mot de passe</span><input name="confirm_password" type="password" autocomplete="new-password" maxlength="256"></label><label class="field checkbox"><input name="enabled" type="checkbox" '+(!u||u.enabled?'checked':'')+'><span>Compte actif</span></label></div><p class="hint">Les mots de passe ne sont jamais affichés. Modifier le mot de passe, le rôle ou désactiver le compte ferme ses sessions. Pour affecter des groupes, utiliser l’onglet Groupes locaux.</p>','<button class="btn" data-action="modal-close">Annuler</button><button class="btn primary" data-action="identity-user-save" data-id="'+(id||0)+'">Enregistrer</button>');
}
function identityGroupMembers(){
 const d=state.identityGroupDraft,root=$('#identityMembers');if(!d||!root)return;
 const q=($('#identityMemberSearch')?.value||'').toLowerCase();
 root.innerHTML=(state.identityUsers||[]).filter(u=>[u.username,u.display_name,u.source].join(' ').toLowerCase().includes(q)).map(u=>'<label class="identity-member"><input type="checkbox" data-identity-member="'+u.id+'" '+(d.members.includes(u.id)?'checked':'')+'><span><b>'+e(u.display_name)+'</b><small>'+e(u.username+' · '+u.source+(u.enabled?'':' · Désactivé'))+'</small></span></label>').join('')||'<p class="hint">Aucun utilisateur correspondant.</p>';
 $('#identityMemberCount').textContent=d.members.length+' membre(s) sélectionné(s)';
}
function identityGroupEditor(id){
 const g=(state.identityGroups||[]).find(x=>x.id===id);
 if(id&&!g)return;
 state.identityGroupDraft={members:[...(g?.members||[])]};
 modal(g?'Modifier le groupe local':'Créer un groupe local','<div id="identityGroupForm" class="form-grid"><label class="field"><span>Nom technique (préfixé local: automatiquement)</span><input name="name" '+(g?'readonly':'')+' value="'+e(g?.name||'')+'" placeholder="operations"></label><label class="field"><span>Description</span><input name="description" value="'+e(g?.description||'')+'"></label><label class="field checkbox"><input name="enabled" type="checkbox" '+(!g||g.enabled?'checked':'')+'><span>Groupe actif</span></label><div class="field full"><span>Membres — locaux ou LDAP connus</span><input id="identityMemberSearch" type="search" placeholder="Rechercher un nom ou un login…"><span class="hint" id="identityMemberCount"></span><div id="identityMembers" class="identity-members"></div></div></div><p class="hint">Désactiver le groupe retire ses autorisations sans effacer les références. Les groupes locaux ne changent pas le rôle global et ne modifient pas le LDAP.</p>','<button class="btn" data-action="modal-close">Annuler</button><button class="btn primary" data-action="identity-group-save" data-id="'+(id||0)+'">Enregistrer</button>',true);
 identityGroupMembers();
}
async function identityAction(a,b,id){
 if(!roleAdmin())return;
 if(a==='identity-tab'){state.identityTab=b.dataset.value;state.identityQuery='';render();return;}
 if(a==='identity-user-new'||a==='identity-user-edit'){identityUserEditor(id);return;}
 if(a==='identity-group-new'||a==='identity-group-edit'){identityGroupEditor(id);return;}
 const user=a==='identity-user-save',group=a==='identity-group-save';
 if(!user&&!group)return;
 const root=$(user?'#identityUserForm':'#identityGroupForm');if(!root)return;
 const v=k=>root.querySelector('[name="'+k+'"]').value;
 const data=user?{username:v('username'),display_name:v('display_name'),role:v('role'),password:v('password')}:{name:v('name'),description:v('description'),members:state.identityGroupDraft.members};
 data.enabled=root.querySelector('[name="enabled"]').checked;
 if(user&&data.password!==v('confirm_password'))return toast('Les mots de passe ne correspondent pas',false);
 if(user&&!id&&!data.password)return toast('Mot de passe obligatoire',false);
 if(!data.enabled&&!confirm('Désactiver '+(user?'ce compte':'ce groupe')+' et retirer ses accès ?'))return;
 b.disabled=true;
 try{
  await api((user?'/users':'/local-groups')+(id?'/'+id:''),id?'PUT':'POST',data);
  closeModal();toast('Enregistré');await hydrateIdentities();
 }finally{b.disabled=false;}
}
/* Partial coverage; distinguish working features from missing ones. */
const plannedCatalog=[
 ['Déclencheurs','Manuel, webhook HTTP authentifié, CRON, date unique, intervalle et déclenchement après un workflow.','Fichier créé/modifié, e-mail entrant, trap SNMP, seuil Zabbix et événements Windows ; dépendances AND/OR multi-sources.'],
 ['Logique','Conditions, branches réussite/échec, reprises, variables, transitions entre étapes.','Sous-workflows, approbation humaine, parallèle, rollback, verrous de concurrence.'],
 ['Données','Sélection et formatage JSON, conversion CSV ↔ JSON, variables de workflow.','PostgreSQL, MySQL, SQL Server, Oracle, JSONPath avancé, XML/XSLT, Excel et PDF.'],
 ['Fichiers & Cloud','Fichiers locaux confinés, SFTP, FTPS, pièces jointes SMTP.','SCP, rsync, SMB, WebDAV, S3, SharePoint, Azure Blob, compression et PGP.'],
 ['Communication','SMTP texte/HTML avec pièces jointes, Matrix non chiffré, HTTP/REST.','IMAP/POP3, Teams, Slack, Telegram et Matrix E2EE.'],
 ['Infrastructure','Agents Linux/Windows, SSH, Ansible, LDAP/AD et connexion Proxmox.','Intégrations spécifiques Zabbix, NetBox, GLPI, Redmine, Pure Storage, PBS, Docker et Kubernetes.'],
 ['Proxmox','Découverte des clusters/nœuds/VM, inventaire et start/shutdown/reboot explicitement autorisés.','Étendre les tâches d’administration Proxmox (snapshots, sauvegardes, autres opérations API). Aucun PRA.'],
 ['Enterprise','Coffre chiffré, permissions et groupes LDAP/AD, audit et contrôle des accès.','SSO Keycloak/OIDC, RBAC par ressource, haute disponibilité, SDK de plugins et mises à jour signées.']
];
function catalog(){
 const entries=state.catalog.available||[],groups=[...new Set(entries.map(x=>x.category))];
 return title('Catalogue des tâches','Adaptateurs disponibles et fonctionnalités supplémentaires restant à développer.')
  +'<div class="tool-row"><input id="catalogSearch" placeholder="Rechercher une tâche ou une fonctionnalité…" style="flex:1;min-width:200px"/>'
  +'<span class="chip tag">'+entries.length+' blocs disponibles</span></div>'
  +groups.map(group=>'<div class="panel" style="margin-top:18px"><div class="panel-title"><h2>'+e(group)+'</h2>'
    +'<span class="status success">Disponible</span></div><div class="workflow-grid">'
    +entries.filter(x=>x.category===group).map(item=>'<div class="job-card catalog-search-item" data-search="'
      +e((item.name+' '+item.category+' '+item.type).toLowerCase())+'"><h3>'+e(item.name)+'</h3>'
      +'<div class="muted tinytext">'+e(item.type)+'</div><div class="actions">'
      +'<button class="btn tiny" data-action="create">＋ Créer un workflow</button></div></div>').join('')
    +'</div></div>').join('')
  +'<div class="panel" style="margin-top:18px"><div class="panel-title"><h2>Couverture fonctionnelle et évolutions</h2>'
  +'<span class="chip folder">Roadmap</span></div><div class="workflow-grid">'
  +plannedCatalog.map(([name,available,remaining])=>'<div class="job-card catalog-search-item" data-search="'
    +e((name+' '+available+' '+remaining).toLowerCase())+'"><h3>'+e(name)+'</h3>'
    +'<p><strong>Déjà disponible :</strong> '+e(available)+'</p>'
    +'<p><strong>Reste à développer :</strong> '+e(remaining)+'</p>'
    +'<small class="hint">Couverture partielle · tous les connecteurs ne sont pas intégrés</small></div>').join('')
  +'</div><p class="hint">Seuls les blocs de la section « Disponible » sont exécutables. '
  +'Référence : docs/FEATURE-CATALOG.md sur GitHub.</p></div>';
}

function agentConnectionSettingsPanel(){
 const settings=state.agentSettings||{};
 const url=settings.controller_url||'';
 const configured=!!settings.configured;
 return '<section class="panel agent-settings-panel"><div class="panel-title"><div><h2>Paramètres de connexion des agents</h2>'
  +'<p class="hint">URL HTTPS de la console accessible depuis les machines Linux et Windows, via le proxy inverse Nginx.</p></div>'
  +'<span class="chip '+(configured?'tag':'')+'">'+(configured?'Configurée · '+e(settings.source):'URL manquante')+'</span></div>'
  +'<form id="agentConnectionSettingsForm">'
  +'<label class="field"><span>Adresse HTTPS utilisée par les agents</span>'
  +'<input name="controller_url" type="url" autocomplete="off" spellcheck="false" placeholder="https://controller.example.org" value="'+e(url)+'" required></label>'
  +'<p class="hint">Chaque installation OrigamiTasks configure son propre FQDN HTTPS accessible par ses agents. Saisir uniquement l’origine HTTPS, sans /api, identifiants, ni adresse localhost / 127.0.0.1. '
  +'L’URL interne d’écoute du conteneur ne doit jamais être écrite dans les agents distants. '
  +'Les certificats TLS doivent être reconnus par chaque hôte agent (installer la CA interne si nécessaire).</p>'
  +'<div class="tool-row"><button class="btn primary" type="submit">Enregistrer l’URL des agents</button>'
  +'<span class="hint">Appliquée immédiatement aux nouveaux déploiements ; les agents déjà installés conservent leur URL précédente.</span></div>'
  +'</form></section>';
}

function agentVersionOutdated(current,latest){
 const parse=x=>{const m=/^(\d+)\.(\d+)\.(\d+)$/.exec(String(x||''));return m?m.slice(1).map(Number):null;};
 const a=parse(current),b=parse(latest);
 if(!a||!b)return false;
 for(let i=0;i<3;i++){if(a[i]<b[i])return true;if(a[i]>b[i])return false;}
 return false;
}
function openAgentUpdateForm(ids){
 const targets=(state.agents||[]).filter(a=>ids.includes(a.id));
 const options=state.credentials.filter(c=>c.kind==='ssh').map(c=>[c.id,c.name]);
 if(!options.length)return toast('Créer une identité SSH dans le coffre-fort.',false);
 if(!targets.length)return toast('Aucun agent éligible.',false);
 const body='<form id="agentUpdateForm"><input type="hidden" name="agent_ids" value="'+e(targets.map(a=>a.id).join(','))+'">'
 +'<div class="notice">Mise à jour sur place par SSH : identifiant, jeton, config.json et modules conservés. Les services seront redémarrés un par un. Les agents doivent être dans l’inventaire SSH et présenter une clé d’hôte approuvée.</div>'
 +'<p>'+e(targets.length)+' agent(s) : '+e(targets.map(a=>a.name).join(', '))+'</p>'
 +selectField('Identité SSH (coffre)','credential_id',[['','— Choisir une identité SSH —'],...options],'')
 +'<label class="field checkbox"><input type="checkbox" name="approved" required><span>Je confirme la mise à jour et le redémarrage de ces agents.</span></label>'
 +'<div class="tool-row"><button class="btn primary" type="submit">Lancer les mises à jour</button><button class="btn" data-action="modal-close" type="button">Annuler</button></div></form>';
 modal('Mettre à jour les agents',body,'',true);
}
function agentsPage(){
 if(!roleAdmin())return title('Agents','Administration uniquement.');
 const targetVersions=state.agentUpdates?.available_versions||{};
 const oldAgents=(state.agents||[]).filter(a=>a.status==='online'&&agentVersionOutdated(a.version,targetVersions[a.platform]));
 const cards=(state.agents||[]).map(agent=>{
  const action=agent.uninstalled_at?''
   :'<button class="btn tiny primary" data-action="agent-modules" data-id="'+agent.id+'">Configurer modules</button>'
    +'<button class="btn tiny danger" data-action="agent-uninstall" data-id="'+agent.id+'">Désinstaller via SSH</button>'
     +(agent.revoked?'':'<button class="btn tiny" data-action="agent-revoke" data-id="'+agent.id+'">Révoquer le jeton</button>');
  const currentVersion=targetVersions[agent.platform];
  const isOld=agentVersionOutdated(agent.version,currentVersion);
  const inProgress=(state.agentUpdates?.items||[]).some(j=>j.agent_id===agent.id&&['queued','running','awaiting_heartbeat'].includes(j.status));
  const updateButton=isOld&&!agent.revoked&&!agent.uninstalled_at
   ?'<button class="btn tiny primary" data-action="agent-update" data-id="'+agent.id+'" '+(inProgress?'disabled':'')+'>'+(inProgress?'Mise à jour en cours':'↑ Mettre à jour')+'</button>':'';
  const refreshButton='<button class="btn tiny" data-action="agent-status-refresh" data-id="'+agent.id+'">↻ État reçu</button>';
  return '<tr><td class="name-cell">'+e(agent.name)+'<div class="muted tinytext">'+e(agent.hostname||'Non enrôlé')+'</div></td>'
    +'<td>'+e(agent.platform)+' · '+e(agent.version||'Version inconnue')
    +(isOld?'<div class="muted tinytext">Dernière : '+e(currentVersion)+' · à mettre à jour</div>':'')+'</td>'
    +'<td>'+e(agent.group_name)+'</td><td>'+labelStatus(agent.status)+'</td>'
    +'<td><span class="hint">Base intégrée</span>'
    +(agent.platform==='linux'&&agent.modules?.proxmox?'<span class="chip tag">Proxmox</span>':'')
    +'<div class="muted tinytext">'+(agent.modules_in_sync?'Appliqué · révision '+e(agent.modules_revision):'En attente / agent ancien ou hors ligne')+'</div>'
    +'</td>'
    +'<td>'+(Number.isFinite(agent.cpu_percent)?e(agent.cpu_percent.toFixed(1))+' %':'—')+'</td>'
    +'<td>'+(Number.isFinite(agent.memory_mb)?e(agent.memory_mb.toFixed(1))+' Mio':'—')+'</td>'
    +'<td>'+dt(agent.last_seen)+'</td>'
    +'<td class="agent-action-buttons">'+refreshButton+updateButton+(action||'<span class="hint">Désinstallé</span>')+'</td></tr>';
 }).join('');
 return title('Agents Linux et Windows','Agent Linux modulaire ; agent Windows dédié aux actions des workflows.',
  '<div class="tool-row"><button class="btn" data-action="agent-enroll-form">＋ Enrôlement manuel</button>'
  +'<button class="btn primary" data-action="agent-deploy-form">⇣ Déployer sur un serveur</button>'
  +'<button class="btn" data-action="agent-deploy-bulk-form">⇣ Plusieurs serveurs</button>'
  +'<button class="btn primary" data-action="agent-update-all" '+(!oldAgents.length?'disabled':'')+'>↑ Mettre à jour les '+oldAgents.length+' agent(s) obsolètes en ligne</button></div>')
  +agentConnectionSettingsPanel()
  +'<div class="panel"><div class="panel-title"><h2>Parc d’agents</h2>'
  +'<button class="btn tiny" data-action="agents-status-refresh">↻ Actualiser les états reçus</button>'
  +'<span class="hint">'+state.agents.length+' agent(s)</span></div>'
  +'<div class="table-wrap"><table><thead><tr><th>Nom / hôte</th><th>OS / version</th><th>Groupe</th>'
  +'<th>État</th><th>Modules & synchronisation</th><th>CPU agent</th><th>RAM agent</th><th>Dernier contact</th><th>Actions</th></tr></thead>'
  +'<tbody>'+(cards||'<tr><td colspan="9">Aucun agent installé.</td></tr>')+'</tbody></table></div></div>'
  +'<div class="panel"><div class="panel-title"><h2>Mises à jour des agents</h2><span class="hint">Manager '+e(state.managerVersion||'—')+' · Agents intégrés Linux '+e(targetVersions.linux||'—')+' / Windows '+e(targetVersions.windows||'—')+' (versions réellement installées détaillées ci-dessus)</span></div>'
  +'<div class="table-wrap"><table><thead><tr><th>Agent</th><th>Version</th><th>État</th><th>Demande</th></tr></thead><tbody>'
  +((state.agentUpdates?.items||[]).slice(0,15).map(j=>'<tr><td>'+e(j.host)+'</td><td>'+e(j.from_version)+' → '+e(j.target_version)+'</td><td>'+labelStatus(j.status)+'</td><td>'+dt(j.created_at)+(j.error?'<div class="hint">'+e(j.error)+'</div>':'')+'</td></tr>').join('')||'<tr><td colspan="4">Aucune mise à jour demandée.</td></tr>')
  +'</tbody></table></div></div>'
  +'<div class="panel"><div class="panel-title"><h2>Déploiements groupés</h2>'
  +'<button class="btn tiny" data-action="agent-batch-refresh">↻ Actualiser</button><button class="btn tiny danger" data-action="agent-batch-clean">Nettoyer les lots terminés</button></div>'
  +'<div id="agentBatchList">'+agentBatchPanel()+'</div></div>'
  +'<div class="notice"><b>Révoquer ≠ Désinstaller.</b> La révocation invalide le token sans retirer le programme sur le serveur.'
  +' La désinstallation vérifie la cible et le fichier d’identité de l’agent, supprime uniquement les éléments OrigamiTasks puis révoque son token.'
  +' L’installation Linux applique des limites systemd (192 Mio / 20 % d’un CPU) aux nouveaux déploiements ;'
  +' les métriques affichées concernent uniquement le processus agent. Les agents existants ne sont pas modifiés automatiquement.'
  +' Les agents Windows actuels fonctionnent sous SYSTEM : leur durcissement doit être renforcé avant une généralisation sur les serveurs critiques.</div>';
}
function openAgentModulesForm(agentId){
  const a=(state.agents||[]).find(x=>x.id===Number(agentId));
  if(!a)return toast('Agent introuvable',false);
  if(a.revoked||a.uninstalled_at)return toast('Agent révoqué ou désinstallé',false);
  const m=a.modules||{standard:true,proxmox:false};
  const form='<form id="agentModulesForm" data-id="'+a.id+'">'
    +'<p><b>Agent :</b> '+e(a.name)+' · '+e(a.platform)+' · '+e(a.hostname||'—')+'</p>'
    +'<div class="notice">L’agent Standard exécute les tâches et workflows. '
    +'L’intégration Proxmox est conservée pour l’inventaire et les actions demandées explicitement.</div>'
    +'<div class="agent-module-choices">'
    +'<label class="agent-module-choice"><input type="checkbox" checked disabled><span><strong>Standard</strong><small>Obligatoire</small></span></label>'
    +(a.platform==='linux'?'<label class="agent-module-choice"><input type="checkbox" name="proxmox" '
      +(m.proxmox?'checked':'')+'><span><strong>Proxmox</strong><small>Inventaire et intégrations de tâches</small></span></label>'
      :'<div class="notice">Agent Windows : tâches et scripts PowerShell uniquement.</div>')
    +'</div><p class="hint">Révision souhaitée : '+e(a.modules_revision)+' · appliquée : '
    +e(a.modules_applied_revision)+'</p>'
    +'<div class="tool-row"><button class="btn primary" type="submit">Enregistrer</button>'
    +'<button class="btn" type="button" data-action="modal-close">Annuler</button></div></form>';
  modal('Modules de '+e(a.name),form,'',true);
}
function openAgentUninstallForm(id){
 const a=(state.agents||[]).find(item=>item.id===Number(id));
 if(!a)return toast('Agent introuvable',false);
 const known=(state.sshInventory.servers||[]).filter(h=>
  (h.fqdn||'').toLowerCase().split('.')[0]===(a.hostname||'').toLowerCase()||
  (h.fqdn||'').toLowerCase()===(a.hostname||'').toLowerCase());
 const ssh=state.credentials.filter(c=>c.kind==='ssh');
 const contents='<form id="agentUninstallForm" data-id="'+a.id+'">'
  +'<div class="notice error"><b>Retrait sur le serveur réel.</b> Le service Linux ou la tâche planifiée Windows sera supprimé sur la machine SSH vérifiée.'
  +' Aucun autre service ne sera supprimé. En cas d’échec distant, le jeton reste utilisable : tu pourras réessayer ou le révoquer séparément.</div>'
  +'<p><b>Agent :</b> '+e(a.name)+' · '+e(a.platform)+' · '+e(a.hostname||'hôte inconnu')+'</p>'
  +'<div class="form-grid">'
  +field('FQDN complet du serveur','uninstall_host',known[0]?.fqdn||(a.hostname?.includes('.')?a.hostname:''))
  +field('Port SSH','uninstall_port',known[0]?.port||22,'number')
  +selectField('Identité SSH du coffre','uninstall_credential',
    [['','— Sélectionner une identité SSH —'],...ssh.map(v=>[v.id,v.name])],'')
  +field('Confirmer en saisissant le nom exact de l’agent','uninstall_confirmation','','text')
  +field('URL HTTPS configurée lors de son installation','installed_controller_url',
    a.installed_controller_url||state.agentSettings?.controller_url||'','url')
  +'</div><label class="field checkbox"><input type="checkbox" name="uninstall_approved" required>'
  +'<span>Je confirme que cet agent doit être désinstallé de cette machine.</span></label>'
  +'<p class="hint">La clé d’hôte SSH doit déjà être connue et approuvée. '
  +'Le serveur distant doit présenter le même agent_id et la même URL de contrôle. '
  +'Pour un ancien agent sans URL enregistrée dans la base, indiquer son ancienne URL HTTPS exacte. '
  +'Une clé inconnue ou modifiée bloque la suppression.</p>'
  +'<div class="tool-row"><button class="btn danger" type="submit">Désinstaller cet agent</button>'
  +'<button class="btn" type="button" data-action="modal-close">Annuler</button></div></form>';
 modal('Désinstaller l’agent '+e(a.name),contents,'',true);
}
function agentDeployForm(){modal('Déployer un agent via SSH','<form id="agentDeployForm"><div class="form-grid">'+
 field('Nom de l’agent','name')+selectField('Système','platform',[['linux','Linux (Python 3 + systemd)'],['windows','Windows (PowerShell 5.1+)']],'linux')+
 field('Hôte / FQDN autorisé','host')+field('Port SSH','port',22,'number')+field('Groupe','group','default')+
 selectField('Compte SSH (coffre)','credential_id',[['','— Sélectionner une identité SSH —'],...state.credentials.filter(c=>c.kind==='ssh').map(c=>[c.id,c.name])],'')+
 '</div><div class="field checkbox"><input type="checkbox" name="approved" required><span>Je confirme l’installation d’un service ou d’une tâche planifiée sur cet hôte.</span></div><p class="hint">Le serveur doit joindre l’hôte par SSH et l’agent joindre OrigamiTasks par HTTPS.</p><button class="btn primary" type="submit">Déployer l’agent</button></form>', '', true)}

let agentBatchPollTimer=null;
function scheduleAgentBatchPoll(){
 if(agentBatchPollTimer||state.page!=='agents'||!roleAdmin())return;
 if(!(state.agentDeployBatches||[]).some(x=>x.status==='queued'||x.status==='running') &&
     !(state.agentUpdates?.items||[]).some(x=>['queued','running','awaiting_heartbeat'].includes(x.status)))return;
 agentBatchPollTimer=setTimeout(async()=>{
  agentBatchPollTimer=null;
  if(state.page!=='agents'||!roleAdmin())return;
  try{
   state.agentDeployBatches=(await api('/agents/deploy/batches')).items;
   state.agentUpdates=await api('/agents/updates');
   state.agents=(await api('/agents')).items;
   if(state.page==='agents'){render();return;}
   const panel=document.getElementById('agentBatchList');
   if(panel)panel.innerHTML=agentBatchPanel();
  }catch(ex){console.warn('Statut des déploiements agents non disponible',ex?.message)}
  scheduleAgentBatchPoll();
 },3500);
}
function agentBatchPanel(){
 const batches=state.agentDeployBatches||[];
 if(!batches.length)return '<p class="hint">Aucun déploiement groupé pour le moment.</p>';
 return batches.slice(0,8).map(batch=>{
  const stateLabel=batch.status==='success'?'Terminé':batch.status==='completed_with_errors'?'Terminé avec erreurs':batch.status==='interrupted'?'Interrompu':'En cours';
  const rows=batch.targets.map(t=>'<div class="agent-batch-host"><strong>'+e(t.host)+':'+e(t.port)+'</strong><span class="status '+e(t.status)+'">'+e(statusName[t.status]||t.status)+'</span>'
   +(t.error?'<small class="hint">'+e(t.error)+'</small>':'')+'</div>').join('');
  const scope=batch.datacenter_name
   ?'<small class="hint">'+'Cluster Proxmox : '+e(batch.datacenter_name)+'</small>'
   :'<small class="hint">Déploiement générique</small>';
  return '<details class="agent-batch"><summary><strong>Lot #'+e(batch.id)+'</strong>'+scope+'<span class="batch-summary">'+labelStatus(batch.status)+' · '+e(batch.done)+'/'+e(batch.total)+' · '+e(batch.success)+' réussis</span></summary>'
   +'<div class="agent-batch-hosts">'+rows+'</div></details>';
 }).join('');
}
function agentBulkDeployForm(){
 const groups=(state.sshInventory.groups||[]),serverCount=(state.sshInventory.servers||[]).length;
 const sshAccounts=state.credentials.filter(c=>c.kind==='ssh');
 const body='<form id="agentBulkDeployForm"><div class="notice">Installer des agents sur une liste de serveurs est une action privilégiée. Les installations sont mises en file et suivies individuellement ; aucune relance automatique après interruption.</div>'
  +'<div class="form-grid">'+selectField('Système cible','platform',[['linux','Linux (Python 3 / systemd)'],['windows','Windows (PowerShell / tâche SYSTEM)']],'linux')
  +selectField('Identité SSH (coffre)','credential_id',[['','— Choisir une identité SSH —'],...sshAccounts.map(c=>[c.id,c.name])],'')
  +field('Groupe attribué aux agents','agent_group','default')
  +'<div class="field"><span>Choisir un groupe de serveurs</span><div class="inline-picker"><select name="inventory_group" id="agentBulkInventoryGroup">'
  +option([['','— Ajouter par FQDN —'],...groups.map(g=>[g.id,g.name+' ('+g.server_count+')'])],'')
  +'</select><button type="button" class="btn tiny" data-action="agent-bulk-add-group">Ajouter</button></div></div></div>'
  +'<div class="field"><span>FQDN des cibles (un par ligne, port optionnel)</span><textarea name="targets" rows="10" placeholder="host-a.example.org&#10;host-b.example.org&#10;host-c.example.org:2222" required></textarea>'
  +'<small class="hint">'+serverCount+' serveur(s) dans l’inventaire, 100 cibles maximum par lot. Le FQDN doit être explicitement autorisé dans AGENT_DEPLOY_ALLOWED_HOSTS. Les cibles Windows nécessitent SSH/SFTP actif.</small></div>'
  +'<label class="test-wizard-option"><input type="checkbox" name="approved" required><span><strong>Je confirme l’installation de l’agent sur chacun des serveurs indiqués.</strong><small>Service systemd non privilégié sur Linux ou tâche planifiée SYSTEM sur Windows. L’agent contacte OrigamiTasks par HTTPS.</small></span></label>'
  +'<div class="tool-row"><button class="btn primary" type="submit">Mettre les déploiements en file</button><button class="btn" type="button" data-action="modal-close">Annuler</button></div></form>';
 modal('Déployer des agents sur plusieurs serveurs',body,'',true);
}

function agentEnrollForm(){modal('Enrôlement manuel','<form id="agentEnrollForm"><div class="form-grid">'+
 field('Nom','name')+selectField('Plateforme','platform',[['linux','Linux'],['windows','Windows']],'linux')+
 field('Groupe','group','default')+'</div><p class="hint">Jeton unique valable 15 minutes. Installer agents/linux/agent.py ou agents/windows/agent.ps1 avec config.json sur la machine.</p><button class="btn primary" type="submit">Créer un jeton</button></form>')}


const PVE_TYPES={node:'Nœuds',qemu:'VM',lxc:'LXC',storage:'Stockages'};
function openProxmoxDiscovery(dcId,response){
 const items=Array.isArray(response.resources)?response.resources.filter(x=>x&&PVE_TYPES[x.type]):[];
 state.proxmoxDiscovery={dcId,name:String(response.datacenter||''),items,type:'all',query:'',sort:'name',descending:false,page:0,pageSize:100};
 const options=[['all','Tous les types'],['node','Nœuds'],['qemu','VM'],['lxc','LXC'],['storage','Stockages']];
 const ordering=[['name','Nom / VMID'],['type','Type'],['vmid','VMID'],['node','Nœud'],['status','État']];
 const content='<p class="hint">Données obtenues en lecture seule via l’API Proxmox. Le filtre et le tri s’appliquent à toutes les ressources récupérées.</p>'
   +'<div class="proxmox-discovery-tools">'
   +'<label class="field"><span>Rechercher nom, VMID, nœud ou état</span><input id="proxmoxResourceSearch" type="search" placeholder="Ex. 106, postgres, pve-node01…"></label>'
   +'<label class="field"><span>Type de ressource</span><select id="proxmoxResourceType">'+option(options,'all')+'</select></label>'
   +'<label class="field"><span>Trier par</span><select id="proxmoxResourceSort">'+option(ordering,'name')+'</select></label>'
   +'<label class="field"><span>Ordre</span><select id="proxmoxResourceDirection">'+option([['asc','Croissant'],['desc','Décroissant']],'asc')+'</select></label></div>'
   +'<div id="proxmoxDiscoveryCounts" class="proxmox-discovery-counts" aria-live="polite"></div>'
   +'<div id="proxmoxDiscoveryTable" class="table-wrap"></div>'
   +'<div id="proxmoxDiscoveryPager" class="proxmox-discovery-pager"></div>';
 modal('Ressources Proxmox · '+e(state.proxmoxDiscovery.name),content,
  '<button class="btn" data-action="proxmox-discovery-refresh">Actualiser depuis Proxmox</button><button class="btn primary" data-action="modal-close">Fermer</button>',true);
 renderProxmoxDiscoveryResults();
}
function renderProxmoxDiscoveryResults(){
 const d=state.proxmoxDiscovery;
 if(!d||!document.getElementById('proxmoxDiscoveryTable'))return;
 const counts={node:0,qemu:0,lxc:0,storage:0};
 d.items.forEach(item=>{if(Object.prototype.hasOwnProperty.call(counts,item.type))counts[item.type]++});
 const query=d.query.trim().toLocaleLowerCase('fr');
 const filtered=d.items.filter(item=>(d.type==='all'||item.type===d.type)&&
  (!query||[item.name,item.vmid,item.id,item.node,item.status,item.storage]
    .some(value=>String(value??'').toLocaleLowerCase('fr').includes(query))));
 const str=value=>String(value??'');
 const valueFor=item=>d.sort==='name'?(item.name||item.vmid||item.id||''):item[d.sort];
 filtered.sort((a,b)=>{
  const x=valueFor(a),y=valueFor(b);
  let result=(d.sort==='vmid')?(Number(x||0)-Number(y||0))
      :str(x).localeCompare(str(y),'fr',{numeric:true,sensitivity:'base'});
  if(result===0)result=str(a.id||a.vmid||a.name).localeCompare(str(b.id||b.vmid||b.name),'fr',{numeric:true});
  return d.descending?-result:result;
 });
 const pages=Math.max(1,Math.ceil(filtered.length/d.pageSize));
 d.page=Math.max(0,Math.min(d.page,pages-1));
 const slice=filtered.slice(d.page*d.pageSize,(d.page+1)*d.pageSize);
 $('#proxmoxDiscoveryCounts').innerHTML='<span class="chip">Total : '+d.items.length+'</span>'
  +Object.entries(counts).map(([key,count])=>'<span class="chip">'+PVE_TYPES[key]+' : '+count+'</span>').join('')
  +'<span class="chip tag">Résultats : '+filtered.length+'</span>';
 const rows=slice.map(item=>{
  const label=PVE_TYPES[item.type]||item.type;
  const vmid=item.vmid??'—';
  return '<tr><td>'+e(label)+'</td><td><strong>'+e(item.name||item.vmid||item.id||'—')+'</strong></td>'
    +'<td>'+e(vmid)+'</td><td>'+e(item.node||'—')+'</td><td>'+e(item.status||'—')+'</td>'
    +'<td>—</td></tr>';
    +'</td></tr>';
 }).join('');
 $('#proxmoxDiscoveryTable').innerHTML='<table class="proxmox-discovery-table"><thead><tr>'
  +'<th>Type</th><th>Nom</th><th>VMID</th><th>Nœud</th><th>État</th><th>Actions</th></tr></thead><tbody>'
  +(rows||'<tr><td colspan="6">Aucune ressource ne correspond aux filtres.</td></tr>')+'</tbody></table>';
 $('#proxmoxDiscoveryPager').innerHTML='<span class="hint">'+(filtered.length?(d.page*d.pageSize+1)+'–'+Math.min((d.page+1)*d.pageSize,filtered.length):'0')
  +' sur '+filtered.length+' · page '+(d.page+1)+'/'+pages+'</span>'
  +'<div class="tool-row"><button class="btn tiny" data-action="proxmox-discovery-prev" '+(d.page===0?'disabled':'')+'>Précédent</button>'
  +'<button class="btn tiny" data-action="proxmox-discovery-next" '+(d.page>=pages-1?'disabled':'')+'>Suivant</button></div>';
}

function datacenters(){
 if(!roleAdmin())return title('Proxmox','Administration uniquement.');
 const list=state.datacenters||[];
 const cards=list.map(d=>'<div class="job-card proxmox-card" data-dc-search="'+e((d.name+' '+d.url).toLowerCase())+'">'
   +'<div class="job-card-head"><div class="job-icon">◈</div><span class="chip tag">'+(d.kind==='node'?'Serveur individuel':'Cluster Proxmox')+'</span></div>'
   +'<h3>'+e(d.name)+'</h3><p>'+e(d.url)+'</p>'
   +'<div class="muted tinytext">Connexion coffre #'+e(d.credential_id)+(d.skip_tls_verification?' · ⚠ Certificat TLS non vérifié':d.ca_cert?' · CA TLS importée':' · CAs système')+'</div>'
   +'<div class="actions"><button class="btn tiny" data-action="test-datacenter" data-id="'+d.id+'">Tester l’API</button>'
   +'<button class="btn primary tiny" data-action="discover-datacenter" data-id="'+d.id+'">Découvrir les nœuds/VM</button>'
   +'<button class="btn tiny" data-action="fleet-open" data-id="'+d.id+'">Agents du cluster</button>'
   +'<button class="btn tiny" data-action="edit-datacenter" data-id="'+d.id+'">Modifier</button>'
   +'<button class="btn tiny danger" data-action="delete-datacenter" data-id="'+d.id+'">Supprimer</button></div></div>').join('');
 return title('Serveurs & clusters Proxmox','Déclare chaque cluster ou serveur autonome dans OrigamiTasks, avec son token et sa CA, sans modifier le .env.')
   +'<div class="proxmox-toolbar"><button class="btn primary" data-action="new-datacenter">＋ Ajouter un serveur / cluster</button></div>'
   +'<div class="form-grid"><label class="field"><span>Rechercher parmi '+list.length+' serveurs et clusters</span>'
   +'<input id="proxmoxDcSearch" placeholder="Nom, FQDN, URL…"></label></div>'
   +'<div class="workflow-grid proxmox-grid">'+(cards||empty('Aucun Proxmox enregistré','Ajoute un cluster ou un serveur depuis cette page.'))+'</div>'
   +'<div class="notice">Chaque cluster dévoile ses nœuds et VM via la découverte. Les tokens restent chiffrés dans le coffre. '
   +'La vérification TLS est activée par défaut ; une exception est possible sur chaque fiche Proxmox pour les certificats autosignés. Les actions sensibles restent soumises à des permissions et validations distinctes.</div>';
}


async function openClusterAgentWizard(dcId, overrideSuffix=''){
 const dc=(state.datacenters||[]).find(x=>x.id===Number(dcId));
 if(!dc)return toast('Cluster Proxmox introuvable',false);
 let data;
 try{
  data=await api('/datacenters/'+dc.id+'/agent-nodes?domain_suffix='+encodeURIComponent(overrideSuffix));
 }catch(ex){
  if(!overrideSuffix){
   const userSuffix=prompt('Domaine SSH des nœuds du cluster '+dc.name+' (ex. infra.example.org). Le certificat Proxmox ou l’URL peut utiliser une IP.','');
   if(userSuffix){return openClusterAgentWizard(dcId,userSuffix.trim())}
  }
  return toast(ex.message,false);
 }
 state.proxmoxFleet=data;

 const available=(data.nodes||[]).filter(n=>n.server_id&&!n.already_registered);
 const credentials=(state.credentials||[]).filter(c=>c.kind==='ssh');
 const nodeRows=(data.nodes||[]).map(node=>
   '<label class="fleet-node-row"><input type="checkbox" name="fleet_node" value="'+e(node.node)+'" checked>'
   +'<span class="fleet-node-main"><strong>'+e(node.node)+'</strong><small>'+e(node.fqdn)+':22</small></span>'
   +'<span class="chip '+(node.already_registered?'tag':'')+'">'+(node.already_registered?'Agent #'+e(node.agent_id):'Sans agent')+'</span>'
   +'<button class="btn tiny" data-action="fleet-ssh-key" data-host="'+e(node.fqdn)+'" data-port="22" type="button">Voir l’empreinte SSH (facultatif)</button></label>'
 ).join('');
 const deployRows=available.map(node=>
  '<label class="fleet-deploy-row"><input type="checkbox" name="fleet_server" value="'+node.server_id+'" checked>'
  +'<span>'+e(node.node)+' <small>'+e(node.fqdn)+'</small></span></label>'
 ).join('');
 const group='<form id="proxmoxFleetGroupForm" data-id="'+dc.id+'">'
  +'<div class="form-grid"><label class="field"><span>Domaine DNS SSH des nœuds</span><input name="domain_suffix" value="'+e(data.domain_suffix)+'" required></label>'
  +'</div>'
  +'<p class="hint">Nœuds identifiés depuis l’API du cluster. Vérifier les FQDN et, si besoin, changer le suffixe puis cliquer « Actualiser » avant de créer le groupe.</p>'
  +'<div class="tool-row"><button class="btn tiny" type="button" data-action="fleet-preview-refresh" data-id="'+dc.id+'">↻ Actualiser le domaine et les nœuds</button>'
  +'<span class="chip">'+data.nodes.length+' nœud(s) détecté(s)</span></div>'
  +'<div class="fleet-node-list">'+nodeRows+'</div>'
  +'<div class="tool-row"><button class="btn primary" type="submit">'+(data.group_id?'Synchroniser le groupe SSH':'Créer le groupe SSH lié au cluster')+'</button>'
  +'<small class="hint">L’inventaire SSH sera mis à jour, aucune installation à cette étape.</small></div></form>';
 const agentURL=state.agentSettings?.controller_url||'';
 const urlConfigured=!!state.agentSettings?.configured;
 const deploy='<form id="proxmoxFleetDeployForm" data-id="'+dc.id+'">'
  +'<h3>Déployer l’agent unique Linux sur le groupe</h3>'
  +'<p class="hint">Connexion SSH simplifiée : le premier contact enregistre automatiquement la clé publique du nœud (TOFU). '
  +'Aucune empreinte à confirmer pour le déploiement. Les changements ultérieurs sont refusés. '
  +'La première connexion TOFU ne protège pas contre une interception initiale : contrôle facultatif de l’empreinte recommandé en environnement sensible.</p>'
  +(urlConfigured
     ?'<div class="notice">URL HTTPS de la console pour les agents : <strong>'+e(agentURL)+'</strong></div>'
     :'<div class="notice error"><b>URL HTTPS des agents manquante.</b> '
       +'Configurer le FQDN public de la console (derrière Nginx) avant le déploiement. '
       +'<button type="button" class="btn tiny" data-action="agent-settings-open">Configurer l’URL des agents</button></div>')
  +(data.group_id?'<p class="hint">Groupe géré #'+e(data.group_id)+' · '+available.length+' nœud(s) sans agent déjà enregistré.</p>':
    '<p class="notice">Créer ou synchroniser le groupe SSH avant de lancer le déploiement.</p>')
  +'<div class="fleet-node-list">'+(deployRows||'<p class="hint">Aucun nœud éligible : les agents sont déjà enregistrés ou le groupe est vide.</p>')+'</div>'
  +'<div class="form-grid">'
  +selectField('Identité SSH avec clé privée (coffre)','credential_id',
     [['','— Choisir une identité SSH —'],...credentials.map(c=>[c.id,c.name])],'')
  +'<label class="field"><span>Plateforme installée</span><input value="Linux · agent Standard / Proxmox" readonly></label></div>'
  +'<div class="fleet-modules"><strong>Modules à activer automatiquement après enrôlement</strong>'
  +'<label class="test-wizard-option"><input type="checkbox" name="enable_proxmox" checked>'
  +'<span><strong>Proxmox</strong><small>Associe les agents aux nœuds Proxmox du cluster. Les tokens PVE restent dans la console.</small></span></label>'
  +'</div>'
  +'<label class="test-wizard-option"><input type="checkbox" name="approved" required><span>'
  +'<strong>Confirmer l’installation de l’agent sur tous les hôtes cochés</strong>'
  +'<small>Première clé d’hôte SSH mémorisée automatiquement (TOFU) ; une clé d’hôte déjà connue mais modifiée bloque le nœud. '
  +'La clé privée du coffre sert à authentifier le déploiement.</small></span></label>'
  +'<div class="tool-row"><button class="btn primary" type="submit" '+(!data.group_id||!available.length||!urlConfigured?'disabled':'')+'>Déployer les agents sélectionnés</button>'
  +'<button class="btn" data-action="modal-close" type="button">Fermer</button></div></form>';
 modal('Nœuds & agents · '+e(dc.name),
    '<div class="notice">Assistant cluster Proxmox → groupe SSH → déploiement via le coffre. '
    +'Les agents restent disponibles pour exécuter des workflows et gérer les nœuds Proxmox.</div>'
    +group+'<hr class="fleet-divider">'+deploy,'',true);
}
async function inspectClusterSSHKey(button){
 const hostname=button.dataset.host,port=Number(button.dataset.port||22);
 try{
  const info=await api('/ssh/host-key/inspect','POST',{host:hostname,port});
  if(info.trusted){toast('Empreinte SSH déjà approuvée : '+hostname);return}
  if(info.status==='changed')throw Error('Empreinte SSH modifiée : vérifier hors bande avant toute installation.');
  const typed=prompt('Empreinte publique présentée par '+hostname+':\n'+info.fingerprint+
    '\n\nComparer cette empreinte à celle obtenue directement sur la console physique/SSH déjà fiable du serveur. '
    +'Saisir ci-dessous l’empreinte vérifiée (SHA256:...) pour l’approuver. Annuler pour ne pas faire confiance.','');
  if(!typed)return;
  if(typed.trim()!==info.fingerprint)throw Error('Empreinte différente : confiance refusée.');
  await api('/ssh/host-key/approve','POST',
    {host:hostname,port,fingerprint:typed.trim(),verified_out_of_band:true});
  toast('Empreinte SSH approuvée pour '+hostname);
 }catch(ex){toast(ex.message,false)}
}

function proxmoxCAChoices(selected=''){
 const choices=[['','Autorités du système (CA publique)'],
    ...(state.proxmoxCAs||[]).map(item=>[item.id,item.subject+' · '+item.id.slice(0,12)])];
 if(selected&&!choices.some(x=>x[0]===selected))choices.push([selected,'CA précédemment importée : '+selected.slice(0,12)]);
 return choices;
}
function openDatacenterForm(id=null){
 const d=(state.datacenters||[]).find(x=>x.id===Number(id)),existing=!!d;
 const credentialChoices=[['','— Choisir une connexion Proxmox existante —'],
     ...state.credentials.filter(x=>x.kind==='proxmox'||x.kind==='api').map(x=>[x.id,x.name+' · '+(x.public?.url||x.public?.base_url||'')])];
 const content='<form id="datacenterForm" data-id="'+(d?.id||'')+'"><div class="form-grid">'
   +field('Nom du serveur / cluster','dc_name',d?.name||'')
   +selectField('Type de cible','dc_kind',[['cluster','Cluster Proxmox VE'],['node','Serveur Proxmox autonome']],d?.kind||'cluster')
   +field('URL HTTPS Proxmox (ex. https://pve.example.org:8006)','dc_url',d?.url||'')
   +selectField('Authentification','dc_auth_mode',[['new','Créer un nouveau token dans le coffre'],['existing','Choisir un token déjà enregistré']],existing?'existing':'new')
   +'</div><div class="form-grid" data-proxmox-auth="new">'
   +field('ID du token (user@pve!nom)','dc_token_username','','text')
   +'<label class="field"><span>Secret du token API</span><input name="dc_token_secret" type="password" autocomplete="new-password" placeholder="Secret créé dans Proxmox"></label></div>'
   +'<div data-proxmox-auth="existing">'+selectField('Connexion du coffre','dc_credential',credentialChoices,d?.credential_id||'')+'</div>'
   +'<div class="field"><span>Autorité de certification TLS du serveur</span>'
   +'<select name="dc_ca_cert">'+option(proxmoxCAChoices(d?.ca_cert||''),d?.ca_cert||'')+'</select>'
   +'<small class="hint">Choisir une CA déjà importée ou fournir un certificat CA PEM/CRT/DER ci-dessous. Les certificats sont conservés dans les données persistantes.</small></div>'
   +'<label class="field"><span>Importer une nouvelle CA publique (facultatif)</span><input type="file" name="dc_ca_file" accept=".crt,.cer,.pem,.der"></label>'
   +'<div class="proxmox-tls-option"><label class="field checkbox"><input type="checkbox" name="dc_skip_tls" '+(d?.skip_tls_verification?'checked':'')+'> Ignorer la vérification du certificat TLS (certificat autosigné)</label>'
   +'<p class="hint">Exception pour ce serveur / cluster uniquement. La connexion reste chiffrée en HTTPS, mais l’identité du serveur n’est plus vérifiée : risque d’interception. Privilégier l’import de la CA.</p></div>'
   +'<p class="hint">Une même entrée peut représenter un cluster (découverte de tous ses nœuds) ou un serveur isolé. '
   +'La CA sélectionnée est utilisée immédiatement, sans redémarrage.</p>'
   +'<div class="tool-row"><button class="btn primary" type="submit">'+(existing?'Enregistrer les modifications':'Ajouter et enregistrer le token')+'</button>'
   +'<button class="btn" type="button" data-action="modal-close">Annuler</button></div></form>';
 modal(existing?'Modifier Proxmox · '+d.name:'Ajouter un serveur ou cluster Proxmox',content);
 updateProxmoxAuthFields();
}
function updateProxmoxAuthFields(){
 const form=document.getElementById('datacenterForm');
 if(!form)return;
 const mode=form.elements.namedItem('dc_auth_mode')?.value||'new';
 form.querySelectorAll('[data-proxmox-auth]').forEach(el=>el.hidden=el.dataset.proxmoxAuth!==mode);
}
async function registerProxmoxCA(file){
 if(!file||file.size===0)return null;
 if(file.size>131072)throw Error('CA trop volumineuse : 128 Kio maximum');
 const text=await file.text();
 let payload;
 if(text.includes('-----BEGIN CERTIFICATE-----')){
  payload={pem_text:text};
 }else{
  const bytes=new Uint8Array(await file.arrayBuffer());
  let binary='';
  for(let i=0;i<bytes.length;i+=8192)
   binary+=String.fromCharCode.apply(null,bytes.subarray(i,i+8192));
  payload={der_base64:btoa(binary)};
 }
 const result=await api('/proxmox/cas','POST',payload);
 state.proxmoxCAs=(await api('/proxmox/cas')).items;
 return result;
}
function updates(){
 return title('Versions & mises à jour',
   'Comparaison de la version installée avec la branche Git autorisée. Aucun déploiement automatique.')
  +'<div class="panel"><div class="panel-title"><h2>État des versions</h2><span class="hint">Source : service de maintenance hôte</span></div>'
  +'<div id="updateVersionSummary"><div class="hint">Vérification des versions…</div></div>'
  +'<div class="tool-row"><button class="btn" data-action="update-request" data-value="check">⌕ Vérifier maintenant</button>'
  +'<button class="btn" data-action="update-request" data-value="preflight">◫ Tester la mise à jour (simulation)</button>'
  +'<button class="btn primary" data-action="update-request" data-value="apply">⇣ Installer la version Git disponible</button>'
  +'<button class="btn" data-action="refresh-updates">↻ Rafraîchir</button></div>'
  +'<div class="notice">Les vérifications sont effectuées par <code>ops/update-worker.py</code> sur l’hôte, avec une origine Git épinglée sur l’hôte et le canal choisi dans cette console. La date affichée est la date du dernier commit de la branche suivie, pas nécessairement une date de release. Le bouton « Tester la mise à jour » vérifie Git, Docker Compose et la sauvegarde sans modifier la version. Les releases GitHub sont créées automatiquement par la CI lors de l’envoi d’un tag `vX.Y.Z` ou `vX.Y.Z-rcN`. Un correctif en recette sur une autre branche ne doit pas être annoncé comme « à jour sur main ». Installation toujours sur validation manuelle.</div></div>'
  +'<div class="panel"><div class="panel-title"><h2>Historique des opérations Git</h2></div><div id="updateStatus">Chargement…</div></div>';
}
function updateAvailable(data){
 const w=data.worker||{},age=Date.now()-Date.parse(w.checked_at||'');
 return w.available===true&&!w.blocked&&!w.error&&!!w.latest&&!!w.current
  &&Number.isFinite(age)&&age>=-300000&&age<26*3600000
  &&w.branch===data.git_branch&&(!w.current_version||w.current_version===data.version);
}
function showUpdateIndicator(data){
 const badge=$('#updateNavBadge');
 if(badge){badge.hidden=!roleAdmin()||!updateAvailable(data);badge.title=badge.hidden?'':'Nouvelle mise à jour disponible : '+(data.worker.latest_version||'nouveau commit');}
}
async function refreshUpdateIndicator(){
 if(!roleAdmin())return;
 try{const data=await api('/updates');if(roleAdmin())showUpdateIndicator(data);}catch{const badge=$('#updateNavBadge');if(badge)badge.hidden=true;}
}
function renderUpdateVersion(data){
 const w=data.worker||{},installed=data.version||'inconnue';
 const serviceOnline=data.worker_online===true;
 const checkedTime=Date.parse(w.checked_at||'');
 const fresh=Number.isFinite(checkedTime)&&Date.now()-checkedTime<26*3600*1000
             &&Date.now()-checkedTime>=-5*60*1000;
 const matchingBranch=w.branch===data.git_branch;
 const matchingInstall=!w.current_version||w.current_version===installed;
 const known=typeof w.available==='boolean'&&!!w.latest&&!!w.current&&fresh
             &&matchingBranch&&matchingInstall;
 const branch=data.git_branch||'main';
 const busy=(data.requests||[]).some(r=>['queued','running'].includes(r.status));
 let status,css;
 if(w.blocked&&matchingBranch){status='Installation bloquée : canal en retard ou divergent';css='warning'}
 else if(!known){status='Vérification indisponible';css='warning'}
 else if(w.available){status='Nouvelle version disponible';css='warning'}
 else{status='À jour sur la branche suivie';css='success'}
 const checked=w.checked_at?dt(w.checked_at):'jamais vérifié';
 const available=updateAvailable(data);
 const banner=available?'<div class="update-available-banner" role="status"><div class="update-banner-icon" aria-hidden="true">↑</div><div class="update-banner-copy"><strong>Nouvelle mise à jour disponible</strong><span>Version '+e(installed)+' → '+e(w.latest_version||'nouveau commit')+' · '+e(branch)+' · '+e(w.commits_behind||'?')+' commit(s)</span><small>'+(serviceOnline?'Installation manuelle après validation.':'Service de maintenance hors ligne : installation indisponible.')+'</small></div><button class="btn primary" data-action="update-request" data-value="apply" '+(busy||!serviceOnline?'disabled':'')+'>Installer la mise à jour</button></div>':'';
 return banner+'<div class="tool-row"><label class="field"><span>Canal de mise à jour</span><select id="updateChannel" '+(busy?'disabled':'')+'><option value="main" '+(branch==='main'?'selected':'')+'>Production (main)</option><option value="dev" '+(branch==='dev'?'selected':'')+'>Développement (dev)</option></select></label><button class="btn" data-action="update-channel" '+(busy?'disabled':'')+'>Enregistrer le canal</button></div><p class="hint">Le changement de canal ne déploie rien. Les retours arrière sont bloqués.</p><div class="version-comparison"><div class="version-entry"><span>Version installée</span>'
  +'<strong>'+e(installed)+'</strong><small>Depuis le conteneur en cours</small></div>'
  +'<div class="version-entry'+(available?' version-entry-update':'')+'"><span>Version distante</span>'
  +'<strong>'+e(matchingBranch?(w.latest_version||'non vérifiée'):'non vérifiée')+'</strong>'
  +'<small>'+e(matchingBranch&&w.latest_date&&Number.isFinite(Date.parse(w.latest_date))
     ?new Date(w.latest_date).toLocaleString('fr-FR',{dateStyle:'medium',timeStyle:'short'}):'Date inconnue')+'</small></div></div>'
  +'<div class="tool-row"><span class="status '+e(css)+'">'+e(status)+'</span>'
  +(known&&w.available?'<span class="hint">'+e(w.commits_behind||'?')+' commit(s) disponibles</span>':'')+'</div>'
  +'<p class="hint">Branche suivie : <code>'+e(branch)+'</code> · Dernière vérification : '+e(checked)+'</p>'
  +'<p class="hint">'+e(w.message||'Le service de maintenance hôte n’a pas encore effectué de vérification')+'</p>'
 +'<p class="hint">Service de maintenance : <strong>'+e(serviceOnline?'En ligne (sur l’hôte)':'Hors ligne ou non configuré')+'</strong></p>'
 +(w.preflight_ok===true?'<div class="notice">Simulation réussie'+(w.preflight_at?' le '+e(dt(w.preflight_at)):'')+' ; aucune installation effectuée. Cette vérification est indépendante des futurs tests fonctionnels.</div>':'')
  +(!matchingBranch&&w.branch?'<div class="notice error">Le canal a changé : une nouvelle vérification est nécessaire.</div>':'')
  +(!matchingInstall?'<div class="notice error">Le commit local ne correspond pas à la version exécutée dans le conteneur. Reconstruire et vérifier le déploiement.</div>':'')
  +(!fresh&&w.checked_at?'<div class="notice error">Dernière vérification trop ancienne : relancer un contrôle Git.</div>':'')
  +(w.error?'<div class="notice error">'+e(w.error)+'</div>':'');
}
function audit(){return title('Journal d’audit','Traçabilité des connexions, modifications, exécutions et opérations Git.')
  +'<div class="panel"><div class="tool-row"><label class="field"><span>Catégorie</span><select id="auditCategory">'
  +option([['all','Tous'],['pra','Historique ancien / Proxmox'],['agents','Agents / installations'],['jobs','Jobs / exécutions'],['security','Connexions / sécurité'],['system','Mises à jour / système']],state.auditCategory||'all')
  +'</select></label><label class="field"><span>Rechercher</span><input id="auditSearch" value="'+e(state.auditSearch||'')+'" placeholder="Action, auteur, VMID, détails..."></label>'
  +'<button class="btn" data-action="audit-refresh">Rechercher / Actualiser</button></div><div id="auditTable">Chargement...</div></div>'}
function modal(title,body,footer='',wide=false){$('#modalRoot').innerHTML=`<div class="modal-overlay"><div class="modal ${wide?'xl':''}" role="dialog" aria-modal="true"><div class="modal-head"><h2>${title}</h2><button class="close" data-action="modal-close" aria-label="Fermer">×</button></div><div class="modal-body">${body}</div>${footer?`<div class="modal-footer">${footer}</div>`:''}</div></div>`}
function closeModal(){state.runPollToken=(state.runPollToken||0)+1;$('#modalRoot').innerHTML='';state.editor=null;clearDeepLink()}
async function webhookManager(id){const job=state.jobs.find(j=>j.id===id);try{const r=await api('/jobs/'+id+'/webhook');modal('Webhook · '+e(job?.name||id),`<p class="muted">Déclenchez ce workflow via un événement externe, avec un jeton secret distinct.</p><div class="field"><span>Endpoint (requête POST)</span><input readonly value="${e(location.origin+'/api/hooks/'+id)}"></div><p>${r.enabled?'<span class="status success">Webhook actif</span>':'<span class="status">Webhook désactivé</span>'}</p><div class="notice">Envoyez le jeton dans l’en-tête <span class="code-inline">X-Origami-Webhook-Token</span>. Un corps JSON optionnel fournit des variables accessibles comme <span class="code-inline">{{ var.ticket_id }}</span>. Le jeton n’est affiché qu’à la création/rotation.</div>`,`<button class="btn" data-action="modal-close">Fermer</button>${r.enabled?`<button class="btn danger" data-action="disable-webhook" data-id="${id}">Désactiver</button>`:''}<button class="btn primary" data-action="rotate-webhook" data-id="${id}">${r.enabled?'↻ Régénérer le jeton':'＋ Activer'}</button>`)}catch(ex){toast(ex.message,false)}}
async function rotateWebhook(id){if(!confirm('Le jeton précédent cessera de fonctionner. Continuer ?'))return;try{const r=await api('/jobs/'+id+'/webhook','POST');modal('Jeton webhook — copier maintenant',`<div class="notice">Ce jeton ne sera <b>plus jamais affiché</b>. Enregistrez-le dans votre coffre-fort.</div><div class="field"><span>URL</span><input readonly value="${e(location.origin+r.path)}"></div><div class="field"><span>Jeton</span><textarea readonly>${e(r.token)}</textarea></div><div class="hint">Exemple : curl -X POST -H 'X-Origami-Webhook-Token: &lt;token&gt;' -H 'Content-Type: application/json' -d '{"ticket_id":"123"}' …</div>`,`<button class="btn primary" data-action="modal-close">J’ai sauvegardé le jeton</button>`)}catch(ex){toast(ex.message,false)}}
async function disableWebhook(id){if(!confirm('Révoquer immédiatement ce webhook ?'))return;try{await api('/jobs/'+id+'/webhook','DELETE');toast('Webhook désactivé');closeModal()}catch(ex){toast(ex.message,false)}}
function newCredential(){modal('Créer un identifiant sécurisé',`<form id="credentialForm"><div class="form-grid"><div class="field"><span>Nom interne</span><input name="name" required placeholder="SMTP • Production"></div><div class="field"><span>Type</span><select name="kind"><option value="ssh">SSH / SFTP</option><option value="smtp">SMTP</option><option value="ftp">FTP / FTPS</option><option value="api">API / Token</option><option value="generic">Générique</option></select></div><div class="field"><span>Utilisateur</span><input name="username" autocomplete="off"></div><div class="field"><span>Mot de passe</span><input name="password" type="password" autocomplete="new-password"></div><div class="field full"><span>Token d'API</span><input name="token" type="password" autocomplete="new-password"></div><div class="field full"><span>Clé privée SSH (facultative)</span><textarea name="private_key" rows="3" placeholder="Coller la clé privée SSH ici"></textarea></div><div class="field full"><span>Passphrase clé SSH</span><input name="passphrase" type="password"></div></div><div class="notice">Les champs non vides sont chiffrés avec la clé locale. Ils ne seront plus affichables après sauvegarde.</div><button type="submit" class="btn primary wide" style="margin-top:15px">Chiffrer et enregistrer ↗</button></form>`)}
const kinds=['agent','directory','shell','powershell','ssh','ansible','matrix','proxmox','data','sftp','ftp','file','http','email','delay','set_variable'];
const kindLabel={agent:'Agent Linux / Windows',directory:'LDAP / Active Directory',shell:'Shell Linux',powershell:'PowerShell local',ssh:'SSH / PowerShell distant',ansible:'Ansible Playbook',matrix:'Message Matrix',proxmox:'Proxmox VE',data:'JSON / CSV',sftp:'Transfert SFTP',ftp:'Transfert FTP/FTPS',file:'Fichiers / Dossiers',http:'Requête HTTP',email:'Envoyer un email',delay:'Pause / attente',set_variable:'Définir une variable'};
const FIELDS={
 agent:[['agent_id','Agent enregistré','agent'],['action','Action','select:inventory|script|processes|disk|service_status|service_start|service_stop|service_restart'],['script','Bash (Linux) ou PowerShell (Windows)','textarea'],['service','Nom du service','text'],['timeout','Timeout en secondes','number'],['approved','Confirmer action sur service','checkbox']],
 directory:[['action','Opération LDAP/AD','select:search|get_user|create_user|modify_user|group_add|group_remove|enable_user|disable_user|unlock_user|reset_password'],['uri','Serveur LDAP (facultatif si configuré en administration)','text'],['starttls','Utiliser STARTTLS','checkbox'],['base_dn','Base DN autorisée','text'],['target_dn','DN de compte ciblé','text'],['group_dn','DN de groupe ciblé','text'],['lookup_attribute','Rechercher par','select:sAMAccountName|uid|cn|mail|userPrincipalName'],['lookup_value','Valeur exacte recherchée','text'],['read_attributes','Attributs affichés (virgules)','text'],['attributes','Attributs JSON (création/modification)','textarea'],['member_attribute','Attribut de groupe','select:member|uniqueMember'],['credential_id','Compte LDAP du coffre (facultatif avec Administration / LDAP)','credential'],['password_credential_id','Secret nouveau mot de passe (reset)','credential'],['approved','Confirmer écriture annuaire','checkbox']],

 matrix:[['homeserver','Homeserver HTTPS','text'],['room_id','Room ID Matrix (!...:serveur)','text'],['console_url','URL HTTPS de la console (pour les liens)','matrix-console'],['message_format','Format du message','matrix-format'],['message','Message (variables possibles)','matrix-message'],['credential_id','Token bot Matrix','credential']],
 ansible:[['ssh_server_id','Serveur SSH du runner (inventaire)','ssh-target'],['host','Runner Ansible SSH (ancienne configuration)','text'],['port','Port SSH','number'],['workdir','Répertoire de travail absolu (facultatif)','text'],['ansible_binary','Exécutable ansible-playbook (facultatif, chemin absolu)','text'],['playbook','Playbook (relatif au répertoire de travail ou absolu)','text'],['inventory','Inventaire (relatif au répertoire de travail ou absolu)','text'],['limit','Limite de groupes / hôtes','text'],['extra_vars','Variables JSON','textarea'],['check','Mode simulation --check','checkbox'],['syntax_check','Vérifier uniquement la syntaxe','checkbox'],['list_hosts','Lister uniquement les hôtes ciblés','checkbox'],['load_profile','Charger le profil utilisateur ~/.profile','checkbox'],['timeout','Timeout (secondes, maximum selon serveur)','number'],['credential_id','Identifiant SSH du runner','credential']],
 proxmox:[['datacenter_id','Datacenter déclaré','datacenter'],['action','Opération','select:inventory|start|shutdown|reboot'],['node','Nœud cible (actions uniquement)','text'],['vmid','VMID (actions uniquement)','number'],['approved','Autoriser explicitement cette action','checkbox']],
  data:[['action','Opération Data','select:json_select|json_pretty|csv_to_json|json_to_csv'],['input','Texte JSON/CSV ou {{ steps.ID.output }}','textarea'],['path','Chemin JSON simple (ex. items.0.name)','text'],['delimiter','Séparateur CSV','select:comma|semicolon|tab']],

 shell:[['script','Script bash','textarea'],['timeout','Timeout (s)','number'],['credential_id','Identifiant','credential']],
 powershell:[['script','Script PowerShell','textarea'],['timeout','Timeout (s)','number'],['credential_id','Identifiant','credential']],
 ssh:[['ssh_server_id','Serveur cible (inventaire SSH)','ssh-target'],['host','Hôte manuel (ancienne configuration)','text'],['port','Port SSH','number'],['platform','Système distant','select:linux|windows'],['script','Script distant','textarea'],['timeout','Timeout (s)','number'],['credential_id','Identifiant SSH','credential']],
 sftp:[['ssh_server_id','Serveur cible (inventaire SSH)','ssh-target'],['host','Hôte manuel (ancienne configuration)','text'],['port','Port SSH','number'],['remote_path','Fichier distant','text'],['local_path','Fichier local (transfers/)','text'],['direction','Sens','select:get|put'],['credential_id','Identifiant','credential']],
 ftp:[['host','Hôte FTP','text'],['port','Port FTP','number'],['remote_path','Fichier distant','text'],['local_path','Fichier local (transfers/)','text'],['direction','Sens','select:get|put'],['allow_plaintext','Autoriser FTP non chiffré (déconseillé)','checkbox'],['credential_id','Identifiant','credential']],
 http:[['url','URL complète (manuel)','text'],['path','Chemin relatif (coffre)','text'],['method','Méthode','select:GET|POST|PUT|PATCH|DELETE'],['body','Corps','textarea'],['timeout','Timeout (s)','number'],['credential_id','Token Bearer','credential']],
 file:[['action','Opération','select:list|read|write|copy|move|mkdir|delete'],['path','Chemin cible sous transfers/','text'],['source','Source copy/move sous transfers/','text'],['content','Contenu (write)','textarea'],['approved','Confirmer la suppression (delete)','checkbox']],
 email:[['host','Serveur SMTP (manuel)','text'],['port','Port SMTP (manuel)','number'],['ssl','SSL direct (compatibilité ancienne tâche)','checkbox'],['tls_mode','Sécurité SMTP','select:starttls|ssl|none'],['from','Expéditeur (facultatif si défini dans le coffre)','text'],['to','Destinataires','text'],['subject','Objet','text'],['body','Corps texte','textarea'],['html_body','Corps HTML (optionnel)','textarea'],['attachments','Pièces jointes (transfers/ séparées par virgules)','text'],['credential_id','Connexion SMTP configurée dans le coffre','credential']],
 delay:[['seconds','Secondes (maximum 300)','number']],
 set_variable:[['name','Nom de la variable','text'],['value','Valeur','textarea']]
};
function freshJob(){return {name:'',description:'',folder:'Général',tags_json:[],acl_json:{view:[],run:[],edit:[],logs:[],cancel:[],user_view:[],user_run:[],user_edit:[],user_logs:[],user_cancel:[]},steps_json:[],schedule_json:{cron:'',timezone:'Europe/Paris'},notification_json:{},enabled:1}}
function addStep(){return {id:'step_'+Math.random().toString(36).slice(2,11),name:'Nouvelle étape',type:'delay',config:{seconds:1},retries:0,retry_delay:2,on_success:'',on_failure:'',condition:{enabled:false,source:'last_status',operator:'equals',value:'success'}}}
function openEditor(id=null,clone=false){const found=id?state.jobs.find(j=>j.id===Number(id)):null;if(found&&!clone&&!found.permissions.edit){toast('Modification non autorisée',false);return}if(!roleAdmin()&&!found){toast('Création réservée aux administrateurs',false);return}state.editor=found?JSON.parse(JSON.stringify(found)):freshJob();if(clone){delete state.editor.id;state.editor.name+=' (copie)'}if(!state.editor.steps_json.length)state.editor.steps_json.push(addStep());state.selectedStep=0;state.graphZoom=1;state.graphViewport=null;renderEditor()}
const field=(label,name,value='',type='text',full=false)=>`<div class="field ${full?'full':''}"><span>${label}</span><input name="${name}" ${type==='checkbox'?'type="checkbox"'+(value?' checked':''):'type="'+type+'" value="'+e(value)+'"'}></div>`;
function option(values,selected){return values.map(([value,label])=>`<option value="${e(value)}" ${String(value)===String(selected)?'selected':''}>${e(label)}</option>`).join('')}
function selectField(label,name,entries,value){return `<div class="field"><span>${label}</span><select name="${name}">${option(entries,value)}</select></div>`}

/* Visual workspace helpers: all labels and paths are escaped before entering HTML. */
const sidebarIcons={
 planning:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-14 4h3m-3 3h3m4-3h3m-3 3h3"/>',
 portal:'<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M3 9h18M10 9v12m4-8h4m-4 4h4"/>',
 'portal-admin':'<rect x="5" y="4" width="14" height="17" rx="2"/><rect x="9" y="2" width="6" height="5" rx="1"/><path d="m8 12 1 1 2-2m2 2h3m-8 4 1 1 2-2m2 2h3"/>',
 sso:'<path d="m12 2 8 3v6c0 5-3 8-8 11-5-3-8-6-8-11V5z"/><path d="m8 12 3 3 5-6"/>',
 zabbix:'<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M5 12h4l2-5 3 10 2-5h3"/>',
 backups:'<ellipse cx="10" cy="5" rx="7" ry="3"/><path d="M3 5v12c0 2 3 3 7 3M17 5v5M3 11c0 2 3 3 7 3m5 1h6v6m0-6-6 6"/>',
 folder:'<path d="M3 5h7l2 3h9v12H3z"/>',
 play:'<path d="m8 5 12 7-12 7z"/>',
 edit:'<path d="m14 5 5 5M4 20l5-1L21 7l-4-4L5 15z"/>',
 history:'<path d="M3 12a9 9 0 1 1 3 6M3 5v7h7m2-5v5l4 2"/>',
 copy:'<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V3H3v13h5"/>',
 webhook:'<circle cx="6" cy="17" r="3"/><circle cx="18" cy="17" r="3"/><circle cx="12" cy="5" r="3"/><path d="m10 8-3 6m8-6 3 6M9 17h6"/>',
 success:'<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
 failed:'<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m0-6-6 6"/>',
 refresh:'<path d="M20 7a9 9 0 1 0 1 9M20 2v5h-5"/>',
 search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
 menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
 logout:'<path d="M10 4H4v16h6m4-12 4 4-4 4m-6-4h13"/>',
 dark:'<path d="M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11z"/>',
 light:'<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/>',
 cyber:'<path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z"/>',
 dashboard:'<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
 jobs:'<rect x="2" y="4" width="7" height="6" rx="1.5"/><rect x="15" y="14" width="7" height="6" rx="1.5"/><path d="M9 7h5a4 4 0 0 1 4 4v3M18 14l-3-3m3 3 3-3"/>',
 catalog:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
 runs:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 vault:'<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/><circle cx="12" cy="15" r="1"/>',
 agents:'<rect x="4" y="5" width="16" height="14" rx="2"/><path d="M8 2v3m8-3v3M8 19v3m8-3v3M1 9h3m-3 6h3m16-6h3m-3 6h3"/><circle cx="12" cy="12" r="3"/>',
 'ssh-inventory':'<rect x="2" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="8" height="7" rx="1"/><path d="M5 15h14v6H5zM9 6h5m-4 0v9M9 18h6"/>',
 datacenters:'<rect x="3" y="3" width="18" height="7" rx="1.5"/><rect x="3" y="14" width="18" height="7" rx="1.5"/><circle cx="7" cy="6.5" r=".7"/><circle cx="7" cy="17.5" r=".7"/><path d="M11 6.5h7m-7 11h7"/>',
 users:'<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6m1 4a5 5 0 0 1 4 5"/>',
 updates:'<path d="M12 3v12m-5-5 5 5 5-5M4 18v3h16v-3"/>',
 ldap:'<circle cx="5" cy="12" r="2"/><circle cx="19" cy="5" r="2"/><circle cx="19" cy="19" r="2"/><path d="M7 12h5m0 0V5h5m-5 7v7h5"/>',
 audit:'<path d="M7 3h9l4 4v14H7z"/><path d="M16 3v5h4M10 12h7m-7 4h7m-7-8h2"/>'
};
function uiIcon(name,size=20){
 const path=sidebarIcons[name];
 return path?'<svg class="ui-icon" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'+path+'</svg>':'';
}
function decorateSidebar(){
 $$('.nav-item[data-page]').forEach(btn=>{
  const glyph=btn.querySelector('.nav-glyph');
  if(glyph&&sidebarIcons[btn.dataset.page])glyph.innerHTML=uiIcon(btn.dataset.page);
  if(btn.classList.contains('active'))btn.setAttribute('aria-current','page');
 });
 const controls=[['.search-wrap>span','search'],['#menuToggle','menu'],['#logoutBtn','logout']];
 controls.forEach(([selector,name])=>{const el=$(selector);if(el)el.innerHTML=uiIcon(name);});
}
function decorateActions(root=document){
 const icons={'run-job':'play','edit':'edit','clone':'copy','webhook':'webhook','job-versions':'history','refresh':'refresh','backup-create':'backups','run-resume':'refresh','backup-refresh':'refresh','refresh-updates':'refresh'};
 $$('button.btn[data-action]',root).forEach(btn=>{
  const name=icons[btn.dataset.action];
  if(!name||btn.querySelector('svg')||btn.children.length)return;
  const label=btn.textContent.trim().replace(/^[▶↻⇣⧉↗＋+]+\s*/u,'');
  if(label){btn.textContent=label;btn.insertAdjacentHTML('afterbegin',uiIcon(name,15));}
  else {btn.innerHTML=uiIcon(name,16);if(btn.title)btn.setAttribute('aria-label',btn.title);}
 });
}

function openLayer(id,heading,body){
 const existing=document.getElementById(id);
 if(existing)existing.remove();
 const host=document.createElement('div');host.className='modal-overlay manager-overlay';host.id=id;
 host.innerHTML='<div class="modal manager-dialog" role="dialog" aria-modal="true" aria-label="'+e(heading)+'"><div class="modal-head"><h2>'+e(heading)+'</h2><button type="button" class="close" data-action="layer-close" data-layer="'+id+'" aria-label="Fermer">×</button></div><div class="modal-body">'+body+'</div></div>';
 $('#modalRoot').appendChild(host);
}
function closeLayer(id){document.getElementById(id)?.remove()}
// Build the actual tree from full paths, independent of server ordering or display names.
function folderTree(folders){
 const nodes=new Map();
 for(const folder of folders){
  const parts=folder.path.split('/');
  for(let i=1;i<=parts.length;i++){
   const path=parts.slice(0,i).join('/');
   if(!nodes.has(path))nodes.set(path,{path,name:parts[i-1],depth:i-1,children:[]});
  }
 }
 const roots=[];
 for(const node of nodes.values()){
  const parent=node.path.includes('/')?node.path.slice(0,node.path.lastIndexOf('/')):'';
  (parent?nodes.get(parent).children:roots).push(node);
 }
 const sort=items=>{items.sort((a,b)=>a.name.localeCompare(b.name,'fr',{sensitivity:'base'})||(a.path<b.path?-1:a.path>b.path?1:0));items.forEach(n=>sort(n.children));return items};
 return sort(roots);
}
function folderChoices(folders){
 const rows=[];
 const walk=nodes=>nodes.forEach(n=>{rows.push([n.path,n.path.replaceAll('/',' / ')]);walk(n.children)});
 walk(folderTree(folders));return rows;
}
function folderTreeMarkup(folders,chosen,action,showCounts=false){
 const walk=(nodes,nested=false)=>'<ul class="folder-tree'+(nested?' folder-tree-children':'')+'">'+nodes.map(n=>{
  const count=showCounts?state.jobs.filter(j=>j.folder===n.path||j.folder.startsWith(n.path+'/')).length:0;
  return '<li class="folder-tree-item"><button type="button" class="folder-node '+(chosen===n.path?'active':'')+'" data-action="'+action+'" data-path="'+e(n.path)+'" title="'+e(n.path)+'" '+(chosen===n.path?'aria-current="true"':'')+'><span class="folder-icon" aria-hidden="true">'+uiIcon('folder',16)+'</span><span class="folder-name">'+e(n.name)+'</span>'+(showCounts?'<small>'+count+'</small>':'')+'</button>'+(n.children.length?walk(n.children,true):'')+'</li>';
 }).join('')+'</ul>';
 return walk(folderTree(folders));
}
function folderPanel(){
 const total=state.jobs.length,chosen=state.folderFilter;
 return '<div class="folder-panel"><div class="folder-title"><b>Dossiers</b><button class="btn tiny" data-action="folder-manage" title="Créer, renommer ou supprimer un dossier">Gérer</button></div>'
  +'<button class="folder-node '+(!chosen?'active':'')+'" data-action="folder-filter" data-path="">Tous les dossiers <small>'+total+'</small></button>'
  +folderTreeMarkup(state.folders,chosen,'folder-filter',true)
  +'</div>';
}
function foldersBrowser(){
 if(state.editor)captureEditor();
 state.folderSelected=state.editor?.folder||state.folderFilter||'Général';
 drawFolderBrowser();
}
function drawFolderBrowser(){
 const chosen=state.folderSelected;
 const parentOptions=[['','À la racine'],...folderChoices(state.folders)];
 const rows=folderTreeMarkup(state.folders,chosen,'folder-select');
 const current=state.folders.find(f=>f.path===chosen);
 const body='<div class="manager-grid"><div><p class="hint">Arborescence des dossiers</p><div class="folder-picker-list">'+rows+'</div></div><div>'
  +'<h3>Dossier sélectionné</h3><p class="hint">'+e(chosen)+'</p>'
  +'<div class="tool-row"><button class="btn primary" data-action="folder-use">✓ '+(state.editor?'Utiliser pour ce workflow':'Filtrer ce dossier')+'</button></div>'
  +(roleAdmin()?'<div class="tool-row"><button class="btn" data-action="folder-permissions">Permissions héritées</button></div>':'')
  +'<div class="divider"></div><h3>Créer un sous-dossier</h3>'
  +'<form id="folderCreateForm"><div class="field"><span>Dossier parent</span><select name="parent">'+option(parentOptions,chosen)+'</select></div><div class="field"><span>Nom</span><input name="name" required maxlength="70" placeholder="Exploitation, Production…"></div><button type="submit" class="btn primary">Créer le dossier</button></form>'
  +'<div class="divider"></div><h3>Renommer</h3><form id="folderRenameForm"><div class="field"><span>Nouveau nom</span><input name="name" maxlength="70" required value="'+e(current?.name||'')+'" '+(chosen==='Général'?'disabled':'')+'></div><button type="submit" class="btn" '+(chosen==='Général'?'disabled':'')+'>Renommer</button></form>'
  +'<div class="divider"></div><button class="btn danger" data-action="folder-remove" '+(chosen==='Général'?'disabled':'')+'>Supprimer le dossier</button><p class="hint">La suppression déplace les workflows vers le dossier parent, sans les effacer.</p></div></div>';
 openLayer('folderLayer','Gestion des dossiers',body);
}
async function reloadFolders(){state.folders=(await api('/folders')).items}

async function openFolderPermissions(){
 const path=state.folderSelected;
 const [result,users]=await Promise.all([api('/admin/folder-permissions?'+new URLSearchParams({path})),api('/users')]);
 state.aclUsers=users.items;
 state.folderAclDraft={path,acl:result.acl,parents:result.parents||[]};
 drawFolderPermissions();
}
function aclPrincipalLabel(key,value){
 return key.startsWith('user_')?(state.aclUsers||[]).find(u=>String(u.id)===String(value))?.username||'Utilisateur #'+value:value;
}
function drawFolderPermissions(){
 const draft=state.folderAclDraft;if(!draft)return;
 const actions=[['view','Consultation'],['run','Exécution'],['edit','Modification'],['logs','Journaux'],['cancel','Arrêt']];
 const inherited=key=>draft.parents.flatMap(p=>(p.acl[key]||[]).map(v=>'<span class="chip tag" title="'+e(p.path)+'">'+e(aclPrincipalLabel(key,v))+' · '+e(p.path)+'</span>')).join('');
 const field=(key,label)=>'<div class="field"><span>'+e(label)+'</span><div class="selected-items">'+(draft.acl[key].map(v=>'<button class="chip tag" data-action="folder-acl-remove" data-role="'+e(key)+'" data-name="'+e(v)+'">'+e(aclPrincipalLabel(key,v))+' ×</button>').join('')||'<span class="hint">Aucun droit direct</span>')+'</div><button class="btn tiny" data-action="folder-acl-picker" data-role="'+e(key)+'">Rechercher / ajouter</button><div class="hint">Hérités : '+(inherited(key)||'Aucun')+'</div></div>';
 openLayer('folderPermissionsLayer','Permissions — '+draft.path,'<p class="hint">Droits directs modifiables ; droits hérités des parents en lecture seule. Les droits sont additifs. Retirer un droit direct ne révoque pas un droit hérité.</p>'+actions.map(([key,label])=>'<section class="panel"><h3>'+e(label)+'</h3><div class="editor-meta">'+field(key,'Groupes')+field('user_'+key,'Utilisateurs')+'</div></section>').join('')+'<button class="btn primary" data-action="folder-permissions-save">Enregistrer</button>');
}
async function openFolderAclPicker(key){
 const draft=state.folderAclDraft;
 if(!draft||!Object.hasOwn(draft.acl,key))return;
 state.folderAclPicker={key,query:'',items:[],warning:''};
 drawFolderAclPicker();
 await searchFolderAcl();
}
function drawFolderAclPicker(){
 const p=state.folderAclPicker,d=state.folderAclDraft;if(!p||!d)return;
 const selected=d.acl[p.key];
 openLayer('folderAclPickerLayer','Sélection multiple — '+(p.key.startsWith('user_')?'Utilisateurs':'Groupes'),'<div class="selected-items">'+selected.map(v=>'<button class="chip tag" data-action="folder-acl-toggle" data-name="'+e(v)+'">'+e(aclPrincipalLabel(p.key,v))+' ×</button>').join('')+'</div><div class="tool-row"><input id="folderAclQuery" value="'+e(p.query)+'" placeholder="Rechercher…"><button class="btn" data-action="folder-acl-search">Rechercher</button></div>'+(p.warning?'<p class="notice error">'+e(p.warning)+'</p>':'')+'<div class="group-results">'+p.items.map(x=>'<button class="group-choice" data-action="folder-acl-toggle" data-name="'+e(x.value)+'"><b>'+e(x.label)+'</b><small>'+e(x.source)+'</small><span>'+(selected.some(v=>v.toLowerCase()===x.value.toLowerCase())?'✓':'＋')+'</span></button>').join('')+'</div><button class="btn primary" data-action="folder-acl-done">Terminer</button>');
}
async function searchFolderAcl(){
 const p=state.folderAclPicker;if(!p)return;
 const query=p.query, token=Symbol();p.token=token;
 try{
  if(p.key.startsWith('user_'))p.items=(state.aclUsers||[]).filter(u=>u.enabled&&[u.username,u.display_name].some(v=>String(v||'').toLowerCase().includes(query.toLowerCase()))).slice(0,100).map(u=>({value:String(u.id),label:u.display_name+' ('+u.username+')',source:u.source}));
  else{const r=await api('/directory/groups?q='+encodeURIComponent(query));if(p.token!==token||state.folderAclPicker!==p)return;p.items=r.items.map(g=>({value:g.name,label:g.name,source:g.source}));p.warning=r.warning||'';}
 }catch(ex){p.warning=ex.message;}
 if(p.token===token&&state.folderAclPicker===p&&$('#folderAclPickerLayer'))drawFolderAclPicker();
}
function folderEditorField(value){
 const choices=[['','— Sélectionner un dossier —'],...folderChoices(state.folders)];
 if(value&&!choices.some(x=>x[0]===value))choices.push([value,value]);
 return '<div class="field"><span>Dossier du workflow</span><div class="inline-picker"><select name="job_folder">'+option(choices,value)+'</select><button type="button" class="btn" data-action="folder-manage">Parcourir / gérer</button></div></div>';
}
const workflowRights=['view','run','edit','logs','cancel'];
const workflowAclKeys=[...workflowRights,...workflowRights.map(k=>'user_'+k)];
function workflowAclValues(acl,key){
 if(Array.isArray(acl[key]))return acl[key];
 const prefix=key.startsWith('user_')?'user_':'',action=key.slice(prefix.length);
 const old=action==='logs'?['view','run','edit']:action==='cancel'?['run','edit']:[];
 return [...new Set(old.flatMap(k=>acl[prefix+k]||[]))];
}
function groupEditorField(label,key,groups){
 return '<div class="field"><span>'+e(label)+'</span><div class="inline-picker"><input type="hidden" name="acl_'+key+'" value="'+e(JSON.stringify(groups||[]))+'"><div class="selected-items">'+((groups||[]).map(g=>'<span class="chip tag">'+e(key.startsWith('user_')?(state.aclUsers||[]).find(u=>String(u.id)===g)?.username||'Utilisateur #'+g:g)+'</span>').join('')||'<span class="hint">Aucune sélection</span>')+'</div><button type="button" class="btn" data-action="group-browser" data-role="'+key+'" '+(!roleAdmin()?'disabled':'')+'>Rechercher</button></div></div>';
}
function scheduleFields(schedule){
 const mode=schedule.mode||(schedule.cron?'cron':'manual');
 const modeOptions=[['manual','Manuel / évènement (aucune répétition)'],
    ['once','Une seule exécution programmée'],
    ['interval','Assistant de répétition'],
    ['cron','Expression Cron avancée'],
    ['dependency','Après le résultat d’un autre workflow']];
 const units=[['minutes','minute(s)'],['hours','heure(s)'],['days','jour(s)'],['weeks','semaine(s)']];
 const presets=[['','Personnalisé'],['1:minutes','Toutes les minutes'],
    ['5:minutes','Toutes les 5 minutes'],['10:minutes','Toutes les 10 minutes'],
    ['15:minutes','Toutes les 15 minutes'],['30:minutes','Toutes les 30 minutes'],
    ['1:hours','Toutes les heures'],['6:hours','Toutes les 6 heures'],
    ['1:days','Chaque jour'],['1:weeks','Chaque semaine']];
 const sourceChoices=[['','— Sélectionner un workflow source —'],...state.jobs.filter(x=>x.id!==state.editor?.id).map(x=>[String(x.id),x.name+' (#'+x.id+')'])];
 const currentPreset=(schedule.every||5)+':'+(schedule.unit||'minutes');
 return '<div class="field"><span>Planification</span><select name="job_schedule_mode">'+option(modeOptions,mode)+'</select></div>'
  +'<div class="field schedule-detail" data-schedule-mode="once"><span>Date et heure de la seule exécution</span><input type="datetime-local" name="job_at" value="'+e(schedule.at||'')+'"></div>'
  +'<div class="schedule-detail field full" data-schedule-mode="interval"><span>Assistant de répétition</span><select name="job_interval_preset">'
  +option(presets,presets.some(x=>x[0]===currentPreset)?currentPreset:'')+'</select>'
  +'<div class="inline-picker"><input type="number" name="job_every" min="1" max="100000" value="'+e(schedule.every||5)+'">'
  +'<select name="job_unit">'+option(units,schedule.unit||'minutes')+'</select></div>'
  +'<small class="hint">Exécution récurrente suivant l’intervalle choisi.</small></div>'
  +'<div class="field schedule-detail" data-schedule-mode="cron"><span>Expression Cron (5 champs)</span><input name="job_cron" placeholder="*/5 * * * *" value="'+e(schedule.cron||'')+'">'
  +'<small class="hint">Minute · Heure · Jour du mois · Mois · Jour de semaine</small></div>'
  +'<div class="field schedule-timezone"><span>Fuseau horaire</span><input name="job_timezone" value="'+e(schedule.timezone||'Europe/Paris')+'"></div>'
  +'<div class="schedule-detail field full" data-schedule-mode="dependency"><span>Workflow source</span><select name="job_dependency_source">'
  +option(sourceChoices,String(schedule.source_job_id||''))+'</select>'
  +'<small class="hint">Déclenche une exécution après chaque résultat correspondant du workflow source. Toute boucle est refusée.</small></div>'
  +'<div class="schedule-detail field" data-schedule-mode="dependency"><span>Résultat attendu</span><select name="job_dependency_status">'
  +option([['success','Réussite'],['failed','Échec']],schedule.on_status||'success')+'</select></div>'
  +'<div class="schedule-info hint">En mode manuel, le workflow est lancé à la demande ou par webhook, sans calendrier.</div>';
}
function showScheduleMode(){
 const root=document.querySelector('.modal');
 if(!root)return;
 const mode=root.querySelector('[name="job_schedule_mode"]')?.value||'manual';
 $$('[data-schedule-mode]',root).forEach(el=>el.hidden=el.dataset.scheduleMode!==mode);
 $$('.schedule-timezone',root).forEach(el=>el.hidden=mode==='manual'||mode==='dependency');
 $$('.schedule-info',root).forEach(el=>el.hidden=mode!=='manual');
}
function applySchedulePreset(){
 const form=document.querySelector('.modal');
 if(!form)return;
 const preset=form.querySelector('[name="job_interval_preset"]')?.value;
 if(!preset)return;
 const [every,unit]=preset.split(':');
 const fieldEvery=form.querySelector('[name="job_every"]'),fieldUnit=form.querySelector('[name="job_unit"]');
 if(fieldEvery)fieldEvery.value=every;
 if(fieldUnit)fieldUnit.value=unit;
}

function captureSchedule(v){
 const mode=v('job_schedule_mode')||'manual', timezone=v('job_timezone')||'Europe/Paris';
 const schedule={mode,timezone};
 if(mode==='cron')schedule.cron=v('job_cron').trim();
 if(mode==='once')schedule.at=v('job_at');
 if(mode==='interval'){schedule.every=Number(v('job_every')||1);schedule.unit=v('job_unit')||'minutes'}
 if(mode==='dependency'){schedule.source_job_id=Number(v('job_dependency_source')||0);schedule.on_status=v('job_dependency_status')||'success'}
 return schedule;
}


function reloadCredentials(){return api('/credentials').then(r=>{state.credentials=r.items})}
function openCredentialBrowser(field=null,action=''){
 if(state.editor)captureEditor();
 state.pickerField=field;state.credentialAction=action;state.pickerCredentialId=null;state.credentialSearch='';
 drawCredentialBrowser();
}

const connectionKinds=[
 ['smtp','SMTP · Envoi d’e-mails'],['ssh','SSH / SFTP · Linux et Windows'],
 ['ftp','FTP / FTPS · Transfert'],['ldap','LDAP / Active Directory'],
 ['api','API · Token HTTP'],['matrix','Matrix · Bot'],['proxmox','Proxmox · API'],
 ['generic','Identifiant générique']
];
const connectionSchemas={
 smtp:[
  ['host','Serveur SMTP / FQDN','text','smtp.example.org'],
  ['port','Port TCP','number','587'],
  ['tls_mode','Sécurité de transport','select','starttls',[['starttls','STARTTLS (port 587)'],['ssl','SSL/TLS direct (port 465)'],['none','Aucune (relais SMTP interne seulement)']]],
  ['auth','Le serveur requiert une authentification','checkbox',true],
  ['username','Identifiant SMTP','text','user@example.org'],
  ['password','Mot de passe SMTP','password',''],
  ['from_address','Adresse expéditeur par défaut','email','noreply@example.org']
 ],
 ssh:[
  ['username','Login SSH (identité réutilisable)','text','deploy'],['password','Mot de passe SSH','password',''],
  ['private_key','Clé privée OpenSSH','textarea',''],['passphrase','Phrase secrète de la clé','password','']
 ],
 ftp:[
  ['host','Serveur FTP / FQDN','text','ftp.example.org'],['port','Port FTP / FTPS','number','21'],
  ['tls_mode','Transport','select','explicit',[['explicit','FTPS explicite avec TLS'],['none','FTP non chiffré — à éviter']]],
  ['username','Utilisateur FTP','text',''],['password','Mot de passe FTP','password','']
 ],
 ldap:[
  ['uri','Adresse LDAP avec port','text','ldaps://ldap.example.org:636'],
  ['starttls','Connexion LDAP avec STARTTLS','checkbox',false],
  ['base_dn','Base DN','text','dc=example,dc=org'],
  ['group_base_dn','Base DN des groupes','text','ou=Groups,dc=example,dc=org'],
  ['username','DN du compte de liaison','text','cn=service,ou=Applications,dc=example,dc=org'],
  ['password','Mot de passe de liaison','password','']
 ],
 api:[
  ['base_url','URL de base HTTPS','text','https://api.example.org'],
  ['test_path','Chemin GET de diagnostic (optionnel)','text','/health'],
  ['token','Jeton API','password',''],
  ['username','Utilisateur (si API Basic)','text',''],
  ['password','Mot de passe (si API Basic)','password','']
 ],
 matrix:[
  ['homeserver','URL du homeserver HTTPS','text','https://matrix.example.org'],
  ['token','Jeton du bot Matrix','password',''],
  ['username','Identifiant du bot (facultatif)','text','']
 ],
 proxmox:[
  ['url','URL API Proxmox','text','https://pve.example.org:8006'],
  ['username','Utilisateur / ID de token API','text','user@pve!origamitasks'],
  ['token','Secret du jeton API','password',''],
  ['ca_cert','CA TLS importée dans OrigamiTasks','ca-select',''],
  ['skip_tls_verification','Ignorer la vérification TLS pour cette connexion (déconseillé)','checkbox',false]
 ],
 generic:[
  ['username','Utilisateur','text',''],['password','Mot de passe','password',''],
  ['token','Jeton / clé API','password',''],['private_key','Clé privée SSH','textarea',''],
  ['passphrase','Phrase secrète SSH','password','']
 ]
};
function credentialProfileFields(kind,credential){
 const profile=credential?.public||{},present=credential?.fields||[];
 const schema=connectionSchemas[kind]||connectionSchemas.generic;
 return '<div class="form-grid credential-protocol-fields">'+schema.map(([key,label,typ,fallback,choices])=>{
  const existing=profile[key]??'';
  const value=existing===''?fallback:existing;
  let control='';
  if(typ==='ca-select')control='<select name="'+key+'">'+option(proxmoxCAChoices(existing),existing)+'</select>';
  else if(typ==='checkbox')control='<input type="checkbox" name="'+key+'" '+((typeof existing==='boolean'?existing:fallback)?'checked':'')+'>';
  else if(typ==='select')control='<select name="'+key+'">'+option(choices,existing||fallback)+'</select>';
  else if(typ==='textarea')control='<textarea name="'+key+'" rows="4" placeholder="'+e(present.includes(key)?'Déjà renseigné · vide = conserver':'Clé privée ou secret')+'"></textarea>';
  else control='<input name="'+key+'" type="'+typ+'" '+(typ==='number'?'min="1" max="65535" ':'')
    +' value="'+e(typ==='password'?'':existing||'')+'" placeholder="'+e(typ==='password'&&present.includes(key)?'Déjà renseigné · vide = conserver':fallback||'')+'" '
    +(kind==='smtp'&&key==='host'?'required':'')+'>';
  if(typ==='number')control='<input type="number" name="'+key+'" min="1" max="65535" value="'+e(existing||fallback||'')+'" required>';
  const cls=typ==='textarea'?'field full':typ==='checkbox'?'field checkbox':'field';
  return '<label class="'+cls+'" '+(kind==='smtp'&&['username','password'].includes(key)?'data-smtp-auth-field':'')+'><span>'+e(label)+'</span>'+control+'</label>';
 }).join('')+'</div>'
 +(kind==='smtp'?'<div class="notice">Pour le SMTP, configure le serveur, le port, la sécurité et l’authentification. La tâche utilise automatiquement ces paramètres lorsque sa connexion est sélectionnée.</div>':'')
 +(kind==='matrix'?'<div class="notice">Enregistrer une connexion Matrix autorise ce homeserver HTTPS pour les tests et les workflows utilisant son token. Aucune modification du .env nécessaire. L’URL du serveur doit être une origine HTTPS sans chemin.</div>':'')
 +(kind==='proxmox'?'<div class="field"><span>Importer une CA Proxmox publique</span><input type="file" name="proxmox_ca_file" accept=".crt,.cer,.pem,.der"></div><div class="notice">Le coffre conserve l’URL, le token chiffré et la CA TLS sélectionnée. Ajouter les DC directement dans le menu Proxmox : aucun réglage du .env.</div>':'')
 +(kind==='ssh'?'<div class="field full"><span>Importer le fichier de clé privée SSH du compte</span><input id="sshPrivateKeyFile" type="file" accept=".key,.pem,.openssh,.priv,.txt"><small class="hint">Le fichier reste dans le navigateur jusqu’à l’enregistrement du coffre. Formats OpenSSH ou PEM : BEGIN OPENSSH PRIVATE KEY, RSA PRIVATE KEY ou EC PRIVATE KEY. Pas la clé publique ssh-ed25519 ; jamais /etc/ssh/ssh_host_*_key.</small></div><div class="notice">Identité SSH indépendante des serveurs : indique le login et un mot de passe ou une clé privée utilisateur. La clé publique correspondante doit figurer dans authorized_keys sur le serveur cible. Ne jamais publier une clé privée. '+(profile.host?'Un ancien hôte reste enregistré pour compatibilité.':'')+'</div>':'');
}
function credentialKindForStep(){
 const type=state.editor?.steps_json[state.selectedStep]?.type;
 return ({email:'smtp',ssh:'ssh',sftp:'ssh',ftp:'ftp',ansible:'ssh',matrix:'matrix',directory:'ldap',http:'api',proxmox:'proxmox'})[type]||'generic';
}
function smtpAuthFieldsVisibility(){
 const form=document.getElementById('credentialManageForm');
 if(!form)return;
 const enabled=form.elements.namedItem('auth')?.checked;
 form.querySelectorAll('[data-smtp-auth-field]').forEach(el=>el.hidden=!enabled);
}
function drawCredentialBrowser(){
 const selected=state.credentials.find(c=>c.id===state.pickerCredentialId);
 const clone=state.credentialAction==='clone',edit=state.credentialAction==='edit';
 let body='';
 if(state.credentialAction){
  const kind=selected?.kind||credentialKindForStep();
  const name=clone?(selected?.name||'')+' (copie)':(edit?selected?.name||'':'');
  body='<button class="btn tiny" data-action="credential-list">← Retour aux connexions</button>'
   +'<form id="credentialManageForm"><div class="form-grid">'
   +'<div class="field"><span>Nom de la connexion</span><input name="name" value="'+e(name)+'" maxlength="120" required></div>'
   +'<div class="field"><span>Protocole / type de connexion</span><select name="kind" '+(edit||clone?'disabled':'')+'>'+option(connectionKinds,kind)+'</select></div></div>'
   +(clone?'<div class="notice">La copie conserve les paramètres et secrets chiffrés. Aucune valeur sensible n’est affichée.</div>':
    '<div id="credentialProfile">'+credentialProfileFields(kind,edit?selected:null)+'</div>'
    +'<div class="hint">Les mots de passe et jetons restent masqués ; laisser ces champs vides en modification conserve leurs valeurs.</div>')
   +'<div class="tool-row" style="margin-top:16px"><button class="btn primary" type="submit">'+(clone?'Cloner cette connexion':edit?'Enregistrer les modifications':'Créer et chiffrer la connexion')+'</button>'+(edit?'<button class="btn" type="button" data-action="credential-test" data-id="'+selected.id+'">Tester la connexion enregistrée</button>':'')+'</div>'+(edit?'<p class="hint">Le test utilise les paramètres déjà enregistrés : enregistrer d’abord les éventuelles modifications.</p>':'')+'</form>';
 }else{
  const target=state.pickerField?credentialKindForStep():null;
  body='<div class="tool-row"><input id="credentialSearch" placeholder="Rechercher une connexion (nom, type, hôte…)" value="'+e(state.credentialSearch||'')+'">'
   +'<button class="btn primary" data-action="credential-new">＋ Nouvelle connexion</button></div>'
   +(target?'<p class="hint">Connexions conseillées pour cette tâche : '+e(connectionKinds.find(x=>x[0]===target)?.[1]||target)+'. Les anciennes connexions API ou génériques restent utilisables.</p>':'')
   +'<div class="credential-list">'+(state.credentials.filter(c=>!target||target==='generic'||c.kind===target||(['matrix','proxmox'].includes(target)&&c.kind==='api')).map(c=>{
      const compatible=!target||target==='generic'||c.kind===target||(['matrix','proxmox'].includes(target)&&c.kind==='api');
      return '<div class="credential-entry" data-credential-search="'+e((c.name+' '+c.kind+' '+(c.public?.host||c.public?.uri||c.public?.url||'')).toLowerCase())+'">'
       +'<div><b>'+e(c.name)+'</b><p class="hint">'+e(c.kind.toUpperCase())+' · '+e(c.public?.host||c.public?.uri||c.public?.url||'')+' · #'+c.id+'</p></div>'
       +'<div class="credential-actions">'+(state.pickerField?'<button class="btn tiny primary" data-action="credential-select" data-id="'+c.id+'" '+(compatible?'':'disabled title="Protocole non compatible"')+'>Sélectionner</button>':'')
       +'<button class="btn tiny" data-action="credential-test" data-id="'+c.id+'">Tester</button>'
       +'<button class="btn tiny" data-action="credential-edit" data-id="'+c.id+'">Modifier</button>'
       +'<button class="btn tiny" data-action="credential-clone" data-id="'+c.id+'">Cloner</button>'
       +'<button class="btn tiny danger" data-action="credential-remove" data-id="'+c.id+'">Supprimer</button></div></div>';
    }).join('')||'<p class="hint">Aucune connexion. Crée un profil adapté au protocole.</p>')+'</div>';
 }
 openLayer('credentialLayer',state.pickerField?'Choisir une connexion sécurisée':'Connexions du coffre-fort',body);
 filterCredentialRows();
 smtpAuthFieldsVisibility();
}
function filterCredentialRows(){
 $$('#credentialLayer [data-credential-search]').forEach(row=>{
  row.hidden=!(row.dataset.credentialSearch||'').includes((state.credentialSearch||'').toLowerCase());
 });
}

function testOptionInput(name,label,placeholder='',value='',type='text',hint=''){
 return '<label class="field"><span>'+e(label)+'</span><input name="'+e(name)+'" type="'+type+'" value="'+e(value)+'" placeholder="'+e(placeholder)+'" autocomplete="off">'
 +(hint?'<small class="hint">'+e(hint)+'</small>':'')+'</label>';
}
function testOptionCheck(name,label,hint=''){
 return '<label class="test-wizard-option"><input type="checkbox" name="'+e(name)+'"><span><strong>'+e(label)+'</strong>'
 +(hint?'<small>'+e(hint)+'</small>':'')+'</span></label>';
}
function testAdvancedFields(trigger,html){
 return '<div class="test-wizard-dependent" data-test-requires="'+e(trigger)+'" hidden>'+html+'</div>';
}
function credentialTestFields(entry){
 const kind=entry.kind,publicData=entry.public||{};
 if(kind==='smtp'){
  return '<p>Vérifier la connexion SMTP, TLS et l’authentification. Pour tester également la réception, envoyer un vrai message à une adresse choisie.</p>'
   +testOptionCheck('send_email','Envoyer un e-mail de test réel','Un message sera envoyé uniquement après avoir lancé le diagnostic.')
   +testAdvancedFields('send_email',
     '<div class="form-grid">'+testOptionInput('recipient','Adresse e-mail destinataire','user@example.org','','email')
     +testOptionInput('subject','Objet du message','','[OrigamiTasks] Test SMTP')+'</div>'
     +'<label class="field"><span>Corps du message (facultatif)</span><textarea name="message" rows="3" maxlength="1500" placeholder="Ceci est un test de réception du serveur SMTP."></textarea></label>'
     +'<div class="notice">Le serveur SMTP peut accepter le message sans qu’il soit encore arrivé dans la boîte. Vérifier la réception et les spams à l’aide de la référence renvoyée. Un seul destinataire par test, délai de 30 secondes entre deux envois.</div>'
   )
   +'<p class="hint">Expéditeur configuré : '+e(publicData.from_address||(String(publicData.username||'').includes('@')?publicData.username:'à renseigner dans le profil SMTP'))+'</p>';
 }
 if(kind==='ssh'){
  const modes=[['manual','Saisir un FQDN pour ce test'],['inventory','Choisir dans l’inventaire SSH']];
  if(publicData.host)modes.push(['legacy','Utiliser l’ancien hôte enregistré']);
  return '<p>Cette identité SSH est réutilisable : choisis un serveur seulement pour ce diagnostic. Le FQDN saisi manuellement ne sera pas enregistré.</p>'
   +'<div class="field"><span>Mode de sélection de la cible SSH</span><select name="ssh_target_mode">'+option(modes,'manual')+'</select></div>'
   +'<div class="ssh-test-mode" data-ssh-test-mode="manual"><div class="form-grid">'
   +testOptionInput('manual_host','FQDN du serveur à tester','server.example.org')
   +'<div class="field"><span>Port SSH</span><input name="manual_port" type="number" min="1" max="65535" value="22"></div></div>'
   +'<p class="hint">Connexion ponctuelle : pas de création dans l’inventaire. La première clé publique du serveur est automatiquement mémorisée avec accept-new ; toute clé différente est refusée.</p></div>'
   +'<div class="ssh-test-mode" data-ssh-test-mode="inventory" hidden>'
   +sshTargetPicker('server_id','',false)
   +'<div class="tool-row"><button type="button" class="btn tiny" data-action="ssh-goto-inventory">Gérer les serveurs / groupes</button></div></div>'
   +(publicData.host?'<div class="ssh-test-mode" data-ssh-test-mode="legacy" hidden><p class="hint">Ancien serveur du coffre : '+e(publicData.host)+'. Aucun enregistrement modifié.</p></div>':'')
   +'<div class="ssh-trust-section"><button type="button" class="btn" data-action="ssh-hostkey-inspect">Afficher l’empreinte SSH (facultatif)</button>'
   +'<p class="hint">Identité SSH réutilisable. La validation manuelle n’est pas obligatoire en mode accept-new ; ce contrôle facultatif concerne uniquement la clé publique du serveur.</p>'
   +'<div id="sshHostTrustPanel" aria-live="polite"></div></div>'
   +testOptionCheck('check_sftp','Tester également le sous-système SFTP','Lit uniquement les métadonnées du répertoire courant.')
   +testOptionCheck('check_whoami','Exécuter la commande de diagnostic whoami','Commande fixe, en lecture seule ; aucune autre commande autorisée.');
 }
 if(kind==='ftp'){
  return '<p>Vérification du port FTP/FTPS, de TLS et des identifiants. Aucun fichier ne sera transféré.</p>'
   +testOptionCheck('check_directory','Tester les droits de lecture du répertoire','Utilise uniquement la commande PWD, si FTPS est activé.')
   +'<div class="notice">Sur FTP non chiffré, aucun mot de passe n’est envoyé : la vérification se limite à la connectivité.</div>';
 }
 if(kind==='ldap'){
  return '<p>Vérification LDAPS/STARTTLS, liaison du compte de service et base DN.</p><div class="form-grid">'
   +testOptionInput('test_user','Rechercher un utilisateur (facultatif)','login')
   +testOptionInput('test_group','Rechercher un groupe (facultatif)','exploitation')+'</div>'
   +'<p class="hint">La recherche utilise uniquement des filtres échappés, sans modification LDAP.</p>';
 }
 if(kind==='matrix'){
  return '<p>Vérification du jeton Matrix avec whoami.</p>'
   +'<div class="notice">Le homeserver HTTPS enregistré par un administrateur dans cette connexion du coffre est automatiquement autorisé pour les tests et les messages. Aucun paramètre .env à modifier. Le jeton ne peut pas être utilisé vers un autre serveur.</div>'
   +testOptionInput('room_id','Identifiant de room pour les tests facultatifs','!id:example.org')
   +testOptionCheck('check_room','Tester l’appartenance du bot à la room','Lecture de son état de membre.')
   +testOptionCheck('send_message','Envoyer un vrai message de test dans la room','Aucun message n’est envoyé sans choix explicite.')
   +testAdvancedFields('send_message',
     '<label class="field"><span>Contenu du message de test</span><textarea name="message" rows="3" maxlength="1000" placeholder="[OrigamiTasks] Test de notification Matrix"></textarea></label>'
     +'<div class="notice">L’envoi crée réellement un message dans la room indiquée. Pas de test E2EE.</div>');
 }
 if(kind==='proxmox'){
  return '<p>Authentification du jeton Proxmox et lecture des permissions, sans toucher aux VM. L’URL enregistrée dans le coffre est autorisée automatiquement, sans PROXMOX_ALLOWED_HOSTS.</p>'
   +testOptionCheck('check_nodes','Vérifier également la liste des nœuds','GET /api2/json/nodes, sans action')
   +testOptionInput('node','Tester la lecture du statut d’un nœud (facultatif)','pve01');
 }
 if(kind==='api'){
  return '<p>Test HTTP(S) de lecture seulement, vers un hôte explicitement autorisé.</p>'
   +'<div class="form-grid"><label class="field"><span>Méthode HTTP</span><select name="method">'
   +option([['GET','GET · Lire une ressource'],['HEAD','HEAD · Vérifier les en-têtes']],'GET')
   +'</select></label>'
   +testOptionInput('path','Chemin de diagnostic','/health',publicData.test_path||'/')
   +'</div>'+testOptionInput('expected_status','Code HTTP attendu','2xx ou 200','2xx')
   +'<div class="notice">Un statut HTTP réussi ne garantit pas que le serveur a réellement vérifié le token. Utiliser un endpoint nécessitant l’authentification. Aucun POST/PUT/DELETE autorisé ici.</div>';
 }
 return '<div class="notice">Ce type de coffre ne définit aucun protocole à tester. Créer une connexion typée avec un serveur ou une URL.</div>';
}
function updateCredentialTestVisibility(){
 const form=document.getElementById('credentialTestForm');
 if(!form)return;
 form.querySelectorAll('[data-test-requires]').forEach(el=>{
  const trigger=form.elements.namedItem(el.dataset.testRequires);
  const visible=!!trigger?.checked;
  el.hidden=!visible;
  el.querySelectorAll('input[required],textarea[required]').forEach(input=>input.required=visible);
 });
 const recipient=form.elements.namedItem('recipient');
 if(recipient)recipient.required=!!form.elements.namedItem('send_email')?.checked;
 const room=form.elements.namedItem('room_id');
 if(room)room.required=!!(form.elements.namedItem('check_room')?.checked||form.elements.namedItem('send_message')?.checked);
 if(form.dataset.id){
  const mode=form.elements.namedItem('ssh_target_mode')?.value;
  form.querySelectorAll('[data-ssh-test-mode]').forEach(el=>el.hidden=el.dataset.sshTestMode!==mode);
  const host=form.elements.namedItem('manual_host');
  const port=form.elements.namedItem('manual_port');
  const inventory=form.elements.namedItem('server_id');
  if(host)host.required=mode==='manual';
  if(port)port.required=mode==='manual';
  if(inventory)inventory.required=mode==='inventory';
 }
 const send=!!(form.elements.namedItem('send_email')?.checked||form.elements.namedItem('send_message')?.checked);
 const submit=form.querySelector('button[type="submit"]');
 if(submit)submit.textContent=send?'Envoyer le message de test':'Lancer le diagnostic sans envoi';
}
function openCredentialTestWizard(id){
 const entry=state.credentials.find(c=>c.id===id);
 if(!entry)return toast('Connexion introuvable',false);
 const body='<div class="connection-test-intro"><span class="chip tag">'+e(entry.kind.toUpperCase())+'</span><strong>'+e(entry.name)+'</strong>'
  +'<span class="hint">'+e(entry.public?.host||entry.public?.uri||entry.public?.homeserver||entry.public?.url||entry.public?.base_url||'')+'</span></div>'
  +'<form id="credentialTestForm" data-id="'+id+'"><div class="connection-test-config">'
  +credentialTestFields(entry)+'</div>'
  +'<div class="tool-row"><button class="btn primary" type="submit" '+(entry.kind==='generic'?'disabled':'')+'>Lancer le diagnostic</button>'
  +'<button class="btn" type="button" data-action="layer-close" data-layer="credentialTestLayer">Fermer</button></div>'
  +'<div id="credentialTestResult" aria-live="polite"></div></form>';
 openLayer('credentialTestLayer','Tester une connexion',body);
 updateCredentialTestVisibility();
}
function collectCredentialTestOptions(form,kind){
 const data=new FormData(form),options={};
 const boolKeys={smtp:['send_email'],ssh:['check_sftp','check_whoami'],ftp:['check_directory'],
                 matrix:['check_room','send_message'],proxmox:['check_nodes']};
 const textKeys={smtp:['recipient','subject','message'],ldap:['test_user','test_group'],
                 matrix:['room_id','message'],proxmox:['node'],
                 api:['method','path','expected_status']};
 (boolKeys[kind]||[]).forEach(k=>options[k]=data.has(k));
 (textKeys[kind]||[]).forEach(k=>{const value=String(data.get(k)||'').trim();if(value)options[k]=value});
 if(kind==='ssh'){
  const mode=String(data.get('ssh_target_mode')||'manual');
  if(mode==='manual'){
   options.manual_host=String(data.get('manual_host')||'').trim();
   options.manual_port=Number(data.get('manual_port')||22);
  }else if(mode==='inventory'){
   if(!data.get('server_id'))throw Error('Sélectionner un serveur dans l’inventaire SSH');
   options.server_id=Number(data.get('server_id'));
  }else if(mode!=='legacy')throw Error('Mode SSH inconnu');
 }
 if(options.send_email||options.send_message)options.confirm_send=true;
 return options;
}
async function submitCredentialTest(form){
 const id=Number(form.dataset.id),entry=state.credentials.find(c=>c.id===id);
 if(!entry)return toast('Connexion introuvable',false);
 const target=document.getElementById('credentialTestResult');
 const submit=form.querySelector('button[type="submit"]');
 if(submit)submit.disabled=true;
 if(target)target.innerHTML='<div class="notice">Diagnostic en cours…</div>';
 try{
  const options=collectCredentialTestOptions(form,entry.kind);
  const result=await api('/credentials/'+id+'/test','POST',{options});
  const lines=(result.checks||[]).map(item=>{
   const good=item.status==='success',warn=item.status==='warning';
   return '<div class="connection-test-row"><span class="connection-test-mark '+(good?'passed':warn?'warning':'untested')+'">'+(good?'✓':warn?'!':'—')+'</span><div><strong>'+e(item.name)+'</strong><p class="hint">'+e(item.detail)+'</p></div></div>';
  }).join('');
  if(target)target.innerHTML='<div class="notice"><strong>Diagnostic effectué</strong> — '+e(result.message||'')+(typeof result.elapsed_ms==='number'?' <span class="hint">· '+e(result.elapsed_ms)+' ms</span>':'')+'</div>'
   +'<div class="connection-test-list">'+lines+'</div>'
   +(result.reference?'<p class="hint">Référence à rechercher dans le message : <code>'+e(result.reference)+'</code></p>':'');
 }catch(ex){
  if(target)target.innerHTML='<div class="notice error"><strong>Échec du diagnostic</strong> — '+e(ex.message)+'</div>'
   +'<p class="hint">Vérifier le serveur, les identifiants, les certificats et les listes de destinations autorisées.</p>';
 }finally{if(submit)submit.disabled=false}
}


function sshTrustTarget(form){
 const data=new FormData(form);
 const mode=String(data.get('ssh_target_mode')||'manual');
 if(mode==='manual'){
  const host=String(data.get('manual_host')||'').trim();
  if(!host)throw Error('Renseigner le FQDN du serveur à contrôler');
  const port=Number(data.get('manual_port')||22);
  if(!Number.isInteger(port)||port<1||port>65535)throw Error('Port SSH invalide');
  return {host,port};
 }
 if(mode==='inventory'){
  const id=Number(data.get('server_id'));
  const record=state.sshInventory.servers.find(x=>x.id===id);
  if(!record)throw Error('Sélectionner un serveur dans l’inventaire');
  return {host:record.fqdn,port:record.port};
 }
 if(mode==='legacy'){
  const cred=state.credentials.find(x=>x.id===Number(form.dataset.id));
  const host=cred?.public?.host;
  if(!host)throw Error('Cet identifiant n’a pas d’ancien serveur');
  return {host,port:Number(cred.public.port||22)};
 }
 throw Error('Mode de sélection SSH invalide');
}
async function inspectSSHHostKey(){
 const form=document.getElementById('credentialTestForm');
 const panel=document.getElementById('sshHostTrustPanel');
 if(!form||!panel)return;
 panel.innerHTML='<div class="notice">Lecture de la clé publique SSH présentée par le serveur…</div>';
 try{
  const target=sshTrustTarget(form);
  const result=await api('/ssh/host-key/inspect','POST',target);
  const changed=result.status==='changed';
  panel.innerHTML='<div class="ssh-trust-card" data-host="'+e(result.host)+'" data-port="'+e(result.port)+'" data-fingerprint="'+e(result.fingerprint)+'">'
   +'<strong>Empreinte SSH du serveur</strong>'
   +'<p class="hint">'+e(result.host)+':'+e(result.port)+' · '+e(result.algorithm)+'</p>'
   +'<code class="ssh-trust-fingerprint">'+e(result.fingerprint)+'</code>'
   +(result.trusted?'<div class="notice">Clé d’hôte déjà approuvée pour ce serveur.</div>':
     changed?'<div class="notice error">ATTENTION : la clé d’hôte existante est différente. Aucune approbation possible via l’interface ; contrôler ce changement sur la console du serveur.</div>':
     '<p class="hint">Comparer cette empreinte à celle vérifiée directement sur la console de la cible, par exemple avec <code>ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub -E sha256</code> (adapter l’algorithme si besoin).</p>'
    +'<label class="field"><span>Recopier l’empreinte SHA256 vérifiée sur le serveur</span><input name="verified_fingerprint" autocomplete="off" spellcheck="false" placeholder="SHA256:..." maxlength="110"></label>'
    +'<label class="ssh-trust-checkbox"><input type="checkbox" name="verified_out_of_band"><span>J’ai comparé l’empreinte avec celle obtenue directement sur le serveur, par un canal fiable.</span></label>'
    +'<button type="button" class="btn primary" data-action="ssh-hostkey-approve">Approuver cette clé d’hôte</button>')
   +'</div>';
 }catch(ex){panel.innerHTML='<div class="notice error">'+e(ex.message)+'</div>'}
}
async function approveSSHHostKey(){
 const card=document.querySelector('#sshHostTrustPanel .ssh-trust-card');
 if(!card)return;
 const typed=card.querySelector('[name="verified_fingerprint"]')?.value.trim();
 const confirmed=card.querySelector('[name="verified_out_of_band"]')?.checked;
 if(!confirmed||typed!==card.dataset.fingerprint)
  return toast('Comparer sur la console du serveur puis recopier son empreinte SHA256 exacte',false);
 const button=card.querySelector('[data-action="ssh-hostkey-approve"]');
 if(button)button.disabled=true;
 try{
  const result=await api('/ssh/host-key/approve','POST',{
   host:card.dataset.host,port:Number(card.dataset.port),
   fingerprint:typed,verified_out_of_band:true
  });
  toast(result.already_trusted?'Clé d’hôte déjà approuvée':'Clé d’hôte SSH enregistrée dans known_hosts');
  await inspectSSHHostKey();
 }catch(ex){toast(ex.message,false)}
 finally{if(button)button.disabled=false}
}

function credentialSelected(id){
 const step=state.editor?.steps_json[state.selectedStep];
 if(!step||!state.pickerField)return;
 step.config[state.pickerField]=id;
 closeLayer('credentialLayer');renderEditor();
}
function credentialField(label,key,value){
 const current=state.credentials.find(c=>String(c.id)===String(value));
 return '<div class="field full"><span>'+e(label)+'</span><div class="inline-picker"><input name="cfg_'+e(key)+'" type="hidden" value="'+e(value)+'">'
 +'<div class="selected-items"><span class="chip '+(current?'tag':'')+'">'+e(current?current.name+' · '+current.kind:value?'Identifiant #'+value:'Aucune connexion')+'</span></div>'
 +'<button type="button" class="btn" data-action="credential-browser" data-field="'+e(key)+'">Rechercher / gérer</button>'
 +'<button type="button" class="btn tiny" data-action="credential-clear" data-field="'+e(key)+'" title="Retirer la connexion">×</button></div>'
 +'<small class="hint">Connexion centralisée et chiffrée. « Nouvelle connexion » permet aussi de renseigner les identifiants depuis cette tâche.</small></div>';
}
async function openGroupBrowser(role){
 if(!roleAdmin())return toast('Réservé aux administrateurs',false);
 captureEditor();state.groupRole=role;state.groupQuery='';state.directoryGroups=[];state.groupWarning='';
 drawGroupBrowser();
 await searchGroups();
}
async function searchGroups(){
 const q=state.groupQuery||'',token=Symbol();state.groupRequest=token;
 const individual=state.groupRole.startsWith('user_');
 try{const r=await api(individual?'/users':'/directory/groups?q='+encodeURIComponent(q));if(state.groupRequest!==token)return;const focused=document.activeElement?.id==='groupSearch',caret=focused?document.activeElement.selectionStart:null;if(individual){state.aclUsers=r.items;state.directoryGroups=r.items.filter(u=>u.enabled&&[u.username,u.display_name].some(v=>String(v||'').toLowerCase().includes(q.toLowerCase()))).map(u=>({name:String(u.id),label:u.display_name+' ('+u.username+')',source:u.source}));}else state.directoryGroups=r.items;state.groupWarning=r.warning||'';drawGroupBrowser();if(focused){const input=document.getElementById('groupSearch');input?.focus();if(caret!==null)input?.setSelectionRange(caret,caret)}}
 catch(ex){state.groupWarning=ex.message;drawGroupBrowser()}
}
function drawGroupBrowser(){
 const current=state.editor?.acl_json[state.groupRole]||[];
 const body='<div class="field"><span>Identités sélectionnées (cliquer pour retirer)</span><div class="selected-items">'
   +(current.map(g=>'<button class="chip tag" data-action="group-toggle" data-name="'+e(g)+'">'+e(g)+' ×</button>').join('')||'<span class="hint">Aucun groupe sélectionné : accès selon les règles du workflow</span>')+'</div></div>'
   +'<div class="field"><span>Rechercher un utilisateur ou un groupe selon le champ</span><input id="groupSearch" placeholder="Nom du groupe…" value="'+e(state.groupQuery||'')+'"></div>'
   +(state.groupWarning?'<div class="notice error">'+e(state.groupWarning)+'</div>':'')
   +'<div class="group-results">'+state.directoryGroups.map(g=>'<button class="group-choice" data-action="group-toggle" data-name="'+e(g.name)+'"><b>'+e(g.label||g.name)+'</b><small>'+e(g.source)+(g.dn?' · '+e(g.dn):'')+'</small><span>'+(current.includes(g.name.toLowerCase())?'✓':'＋')+'</span></button>').join('')
   +'</div><div class="tool-row"><button class="btn primary" data-action="group-done">Terminer la sélection</button></div>';
 openLayer('groupLayer','Sélection des identités — '+({view:'Lecture',run:'Exécution',edit:'Modification'}[state.groupRole]||''),body);
}

const CONNECTION_STEP_TYPES={
 email:{manual:['host','port','ssl','tls_mode','from'],vault:['credential_id']},
 ssh:{manual:['host','port'],vault:['ssh_server_id']},
 sftp:{manual:['host','port'],vault:['ssh_server_id']},
 ansible:{manual:['host','port'],vault:['ssh_server_id']},
 ftp:{manual:['host','port','allow_plaintext'],vault:[]},
 matrix:{manual:['homeserver'],vault:[]},
 directory:{manual:['uri','starttls','base_dn'],vault:[]},
 http:{manual:['url'],vault:['path']}
};
const CONNECTION_MODE_HELP={
 email:{vault:'Hôte, port, chiffrement et expéditeur fournis par le coffre SMTP.',
 manual:'Paramètres SMTP du relais saisis ici, sans identifiant ni mot de passe inline. Pour SMTP authentifié, sélectionner le coffre.'},
 ssh:{vault:'Choisir un serveur inventorié et une identité SSH du coffre.',
 manual:'FQDN/port manuels, mais identité SSH du coffre obligatoire pour la clé ou le mot de passe.'},
 sftp:{vault:'Cible d’inventaire et identité SSH du coffre.',manual:'FQDN/port manuels, secrets conservés au coffre.'},
 ansible:{vault:'Runner inventorié et compte SSH du coffre.',manual:'Runner saisi manuellement, identité SSH du coffre.'},
 ftp:{vault:'Hôte, port, sécurité et compte depuis le coffre FTP.',manual:'Hôte/port manuels ; compte FTP du coffre facultatif si connexion anonyme.'},
 matrix:{vault:'Homeserver et token Matrix du coffre.',manual:'Homeserver manuel, token bot toujours issu du coffre.'},
 directory:{vault:'Utiliser le coffre LDAP ou l’administration centrale.',manual:'Paramètres réseau LDAP personnalisés, secrets toujours dans le coffre.'},
 http:{vault:'URL de base et token API depuis le coffre ; chemin relatif par étape.',manual:'URL saisie directement ; pour authentification, utiliser le coffre API.'}
};
function stepConnectionMode(step){
 if(step.config?.connection_mode)return step.config.connection_mode;
 return step.config?.credential_id?'vault':'manual';
}
function connectionModeWidget(step){
 if(!CONNECTION_STEP_TYPES[step.type])return '';
 const mode=stepConnectionMode(step),help=CONNECTION_MODE_HELP[step.type]||{};
 return '<div class="connection-source-select"><div class="field"><span>Configuration de la connexion</span><select name="cfg_connection_mode">'
  +option([['vault','Utiliser le coffre-fort (recommandé)'],['manual','Configuration réseau manuelle']],mode)
  +'</select></div><p class="hint">'+e(help[mode]||'')+'</p></div>';
}
function matrixVariableItems(){
 const items=[['job.name','Nom du workflow',state.editor?.name||'Déploiement de certificats'],['run.id','Numéro de l’exécution','123'],['run.url','Lien vers le journal','Lien cliquable vers les logs'],['run.status','Résultat de la tâche métier','SUCCESS ou FAILED'],['run.duration','Durée écoulée','03 min 24 s'],['run.duration_seconds','Durée en secondes','204'],['last.status','Résultat de la dernière étape','SUCCESS ou FAILED'],['job.id','Numéro du workflow','42'],['job.url','Lien vers le workflow','Lien cliquable vers le workflow']];
 for(const [i,step] of (state.editor?.steps_json||[]).entries()){
  if(!step.id||i===state.selectedStep)continue;
  if(step.type==='set_variable'&&/^[A-Za-z_][A-Za-z0-9_]{0,63}$/.test(step.config?.name||''))items.push(['var.'+step.config.name,'Variable : '+step.name,'Valeur définie par le workflow','custom']);
  for(const [suffix,desc,example] of [['status','Résultat','success / failed / skipped'],['exit_code','Code retour','0 = réussite ; autre code = selon la commande'],['output','Extrait de la sortie','Texte du journal (attention aux données sensibles)']])items.push(['steps.'+step.id+'.'+suffix,desc,example,'step',i+1,step.name]);
 }
 return items;
}
function matrixVariableHelp(){
 const items=matrixVariableItems();
 const row=([key,label,example])=>'<button type="button" class="matrix-variable-row" data-action="matrix-variable" data-value="'+e(key)+'"><strong>'+e(label)+'</strong><span>'+e(example)+'</span><code>'+e('{{ '+key+' }}')+'</code></button>';
 const stepGroups=new Map();
 for(const item of items.filter(x=>x[3]==='step')){const group=stepGroups.get(item[4])||[];group.push(item);stepGroups.set(item[4],group);}
 return '<details class="matrix-variable-help"><summary title="Afficher les variables Matrix">? Variables</summary><div class="matrix-variable-panel"><b>Insérer une information automatique</b><p class="hint">Cliquez sur le nom souhaité. OrigamiTasks remplace la variable par sa valeur au moment de l’envoi. Une étape non exécutée renvoie une valeur vide.</p>'+items.filter(x=>!x[3]||x[3]==='custom').map(row).join('')+'<details class="matrix-variable-advanced"><summary>Variables des étapes (avancé)</summary>'+Array.from(stepGroups.values()).map(group=>'<details><summary>Étape '+group[0][4]+' — '+e(group[0][5])+'</summary>'+group.map(row).join('')+'</details>').join('')+'</details><details class="matrix-variable-advanced"><summary>Autres variables (avancé)</summary>'+row(['workflow.name','Alias du nom du workflow','Identique à job.name'])+row(['workflow.id','Alias du numéro du workflow','Identique à job.id'])+row(['workflow.url','Alias du lien du workflow','Identique à job.url'])+row(['var.nom','Variable personnalisée','Remplacer nom par la variable définie'])+'</details></div></details>';
}
function matrixMessageField(value,format){
 const rich=format==='markdown';
 const tools=[['bold','<b>B</b>','Gras'],['italic','<i>I</i>','Italique'],['strike','<s>S</s>','Barré'],['code','&lt;/&gt;','Code'],['list','• Liste','Liste à puces'],['quote','❝','Citation'],['link','🔗','Lien'],['break','↵','Saut de ligne']];
 const emojis=['✅','❌','⚠️','ℹ️','🚀','⏱️','📁','🔗','🔧','🟢','🔴','🎉','🔔','📊','🔒','🖥️'];
 return '<div class="field full matrix-composer"><div class="matrix-message-heading"><span>Message</span>'+matrixVariableHelp()+'</div>'
 +'<div class="matrix-toolbar" data-matrix-rich '+(rich?'':'hidden')+' role="group" aria-label="Mise en forme Matrix">'
 +tools.map(([key,label,help])=>'<button type="button" class="btn tiny" data-action="matrix-format" data-value="'+key+'" title="'+e(help)+'" aria-label="'+e(help)+'">'+label+'</button>').join('')
 +'<button type="button" class="btn tiny" data-action="matrix-template" data-value="success">✅ Modèle réussite</button><button type="button" class="btn tiny" data-action="matrix-template" data-value="failed">❌ Modèle échec</button><button type="button" class="btn tiny" data-action="matrix-links">🔗 Liens workflow / exécution</button></div>'
 +'<div class="matrix-toolbar matrix-emojis" role="group" aria-label="Insérer un emoji">'+emojis.map(v=>'<button type="button" class="btn tiny" data-action="matrix-emoji" data-value="'+e(v)+'" aria-label="Insérer '+e(v)+'">'+e(v)+'</button>').join('')+'</div>'
 +'<textarea name="cfg_message" rows="8" maxlength="15000" placeholder="Saisir le message Matrix...">'+e(value)+'</textarea>'
 +'<p class="hint">Utilisez ? Variables pour insérer un numéro, un lien ou un résultat. Le statut métier est celui de la dernière opération hors Matrix, avant la fin du workflow.</p>'
 +'<div class="matrix-preview-tools" data-matrix-rich '+(rich?'':'hidden')+'><button type="button" class="btn tiny" data-action="matrix-preview">👁 Aperçu du message</button><span class="hint">Aperçu sans envoi ; liens d’exemple, autres variables non résolues.</span></div>'
 +'<div class="matrix-preview" aria-live="polite" hidden></div></div>';
}
function updateMatrixMode(){
 const form=$('.modal');if(!form)return;
 const rich=form.querySelector('[name="cfg_message_format"]')?.value==='markdown';
 form.querySelectorAll('[data-matrix-rich]').forEach(x=>x.hidden=!rich);
 const preview=form.querySelector('.matrix-preview');if(preview){preview.hidden=true;preview.textContent='';}
}
function matrixInsert(action,value){
 const box=$('.modal [name="cfg_message"]');if(!box)return;
 let start=box.selectionStart,end=box.selectionEnd,selected=box.value.slice(start,end);
 let insert='',offset=null;
 if(action==='matrix-variable'){insert='{{ '+value+' }}';}
 else if(action==='matrix-emoji'){insert=value;}
 else if(action==='matrix-template'){
  if(box.value.trim()&&!confirm('Remplacer le message par le modèle de notification ?'))return;
  start=0;end=box.value.length;
  insert=value==='failed'?"**{{ job.name }}**\n\n❌ **Échec de l'exécution**\n**Exécution :** [#{{ run.id }}]({{ run.url }})\n**Statut :** {{ run.status }}\n**Durée :** {{ run.duration }}\n\n🔗 [Logs de l'exécution]({{ run.url }})\n📁 [Lien du workflow]({{ job.url }})":"**{{ job.name }}**\n\n✅ **Exécution terminée**\n**Exécution :** [#{{ run.id }}]({{ run.url }})\n**Statut :** {{ run.status }}\n**Durée :** {{ run.duration }}\n\n🔗 [Logs de l'exécution]({{ run.url }})\n📁 [Lien du workflow]({{ job.url }})";
 }else if(action==='matrix-links'){
  start=0;end=box.value.length;
  insert=box.value.replace(/^(\*\*Exécution :\*\* *)#\{\{\s*run\.id\s*\}\}[ \t]*$/m,'$1[#{{ run.id }}]({{ run.url }})').replace(/^🔗 \[Lien vers la console\]\(https:\/\/tasks\.example\.org\)[ \t]*$/m,'').trimEnd();
  if(!/\[Logs de l['’]exécution\]\(\{\{\s*run\.url\s*\}\}\)/.test(insert))insert+="\n\n🔗 [Logs de l'exécution]({{ run.url }})";
  if(!/\]\(\{\{\s*(?:job|workflow)\.url\s*\}\}\)/.test(insert))insert+='\n📁 [Lien du workflow]({{ job.url }})';
  insert=insert.trimStart();
 }else{
  const tick=String.fromCharCode(96);
  const wrappers={bold:['**','**','texte'],italic:['_','_','texte'],strike:['~~','~~','texte'],code:[tick,tick,'code'],link:['[','](https://example.org)','Lien']};
  if(wrappers[value]){const [a,b,placeholder]=wrappers[value];insert=a+(selected||placeholder)+b;if(!selected)offset=[a.length,a.length+placeholder.length];}
  else if(value==='list')insert=(start&&box.value[start-1]!=='\n'?'\n':'')+(selected||'Élément').split('\n').map(l=>'- '+l).join('\n')+'\n';
  else if(value==='quote')insert=(start&&box.value[start-1]!=='\n'?'\n':'')+(selected||'Citation').split('\n').map(l=>'> '+l).join('\n')+'\n';
  else if(value==='break')insert='\n';
  else return;
 }
 if(box.value.length-(end-start)+insert.length>15000){toast('Message trop long',false);return;}
 box.setRangeText(insert,start,end,'end');
 box.focus();
 if(offset)box.setSelectionRange(start+offset[0],start+offset[1]);
 const preview=$('.modal .matrix-preview');if(preview){preview.hidden=true;preview.textContent='';}
}
async function previewMatrix(){
 const box=$('.modal [name="cfg_message"]'),preview=$('.modal .matrix-preview');
 if(!box||!preview)return;
 preview.hidden=false;preview.textContent='Calcul de l’aperçu…';
 const source=box.value;
 try{
  const r=await api('/matrix/preview','POST',{message:source,message_format:'markdown'});
  if(!preview.isConnected||box.value!==source||$('.modal [name="cfg_message_format"]')?.value!=='markdown')return;
  const parsed=new DOMParser().parseFromString(r.formatted_body||'','text/html');
  const tags=new Set(['P','BR','STRONG','EM','S','DEL','CODE','PRE','UL','OL','LI','BLOCKQUOTE','H1','H2','H3','H4','H5','H6','HR','A']);
  function append(node,target){
   if(node.nodeType===3){target.appendChild(document.createTextNode(node.textContent));return;}
   if(node.nodeType!==1)return;
   if(!tags.has(node.tagName)){for(const child of node.childNodes)append(child,target);return;}
   const item=document.createElement(node.tagName==='A'?'span':node.tagName.toLowerCase());
   if(node.tagName==='A'){item.className='matrix-preview-link';item.title=node.getAttribute('href')||'';}
   for(const child of node.childNodes)append(child,item);
   target.appendChild(item);
  }
  preview.textContent='';for(const child of parsed.body.childNodes)append(child,preview);
 }catch(ex){if(preview.isConnected)preview.textContent=ex.message;}
}
function ansibleMode(cfg){
 const selected=['check','syntax_check','list_hosts'].filter(k=>cfg[k]===true);
 return selected.length>1?'invalid':selected[0]||'execute';
}
function stepConfigFields(step){
 const schema=CONNECTION_STEP_TYPES[step.type],mode=stepConnectionMode(step);
 const fields=FIELDS[step.type]||[];
 return connectionModeWidget(step)+(step.type==='ansible'?'<div class="notice full">Répertoire de travail vide : anciens chemins /opt/origamitasks/ansible/playbooks et inventories. Renseigner un répertoire de travail absolu pour réutiliser un dépôt existant. Ne pas saisir -l dans la limite ; choisir un seul mode de vérification. Timeout par défaut : 60 s.</div>':'')+fields.filter(([key])=>{
  if(step.type==='ansible'&&['syntax_check','list_hosts'].includes(key))return false;
  if(!schema)return true;
  if(key==='credential_id')return (step.type==='email'||step.type==='http')?mode==='vault':true;
  if(step.type==='email'&&key==='ssl'&&step.config?.connection_mode)return false;
  if(schema.manual.includes(key))return mode==='manual';
  if(schema.vault.includes(key))return mode==='vault';
  return true;
 }).map(([key,label,type])=>{
  const value=(key==='port'&&['ansible','ssh','sftp'].includes(step.type))?(step.config?.[key]||22):(key==='timeout'&&step.type==='ansible')?(step.config?.[key]||60):(step.config?.[key]??'');
  if(type==='matrix-console')return '<div class="field full"><span>'+e(label)+'</span><input name="cfg_console_url" value="'+e(value||(location.protocol==='https:'?location.origin:''))+'" placeholder="https://tasks.example.org"><p class="hint">URL de cette instance. Si vide, utilise l’URL configurée dans les paramètres de connexion des agents. Stockée uniquement dans le workflow.</p></div>';
  if(type==='matrix-format')return selectField(label,'cfg_'+key,[['plain','Texte simple'],['markdown','Texte enrichi (Markdown)']],value||'plain');
  if(type==='matrix-message')return matrixMessageField(value,step.config?.message_format);
  if(type==='textarea')return '<div class="field full"><span>'+e(label)+'</span><textarea name="cfg_'+e(key)+'">'+e(value)+'</textarea></div>';
  if(step.type==='ansible'&&key==='check'){const mode=ansibleMode(step.config||{});return '<div class="field full"><span>Mode d’exécution Ansible</span><select name="cfg_ansible_mode">'+option([...(mode==='invalid'?[['invalid','Configuration incompatible — choisir un mode']]:[]),['execute','Exécution réelle — applique les modifications'],['check','Simulation — --check'],['syntax_check','Vérification de syntaxe — --syntax-check'],['list_hosts','Lister les hôtes — --list-hosts']],mode)+'</select><p class="hint">Un seul mode. La simulation peut exécuter des tâches qui imposent check_mode: false. La synchronisation Git reste réelle.</p></div>';}
  if(type==='checkbox')return field(label,'cfg_'+key,value,'checkbox');
  if(type==='agent')return selectField(label,'cfg_'+key,[['','— Sélectionner —'],...state.agents.filter(a=>a.enrolled&&!a.revoked).map(a=>[a.id,a.name+' ('+a.platform+')'])],value);
  if(type==='datacenter')return selectField(label,'cfg_'+key,[['','— Sélectionner —'],...state.datacenters.map(d=>[d.id,d.name])],value);
  if(type==='ssh-target')return sshTargetPicker('cfg_'+key,value,false);
  if(type==='credential')return credentialField(label,key,value);
  if(type.startsWith('select:'))return selectField(label,'cfg_'+key,type.slice(7).split('|').map(x=>[x,x]),value);
  return field(label,'cfg_'+key,value,type);
 }).join('');
}
function branches(step){const s=state.editor.steps_json;const targets=[['','Automatique (étape suivante)'],['END','Fin avec succès'],['FAIL','Fin avec échec'],...s.filter(x=>x.id!==step.id).map(x=>[x.id,x.name])];return `${selectField('Si réussite','on_success',targets,step.on_success||'')}${selectField('Si échec','on_failure',[['','Arrêt en échec'],...targets.slice(1)],step.on_failure||'')}`}

function notificationFields(job){
 if(!roleAdmin())return '';
 const current=job.notification_json||{},choices=[['','— Choisir une connexion SMTP du coffre —'],
    ...state.credentials.filter(item=>item.kind==='smtp').map(item=>[item.id,item.name])];
 return '<div class="panel" style="margin:12px 0"><div class="panel-title"><h3>Rapport e-mail HTML du workflow</h3></div>'
  +'<p class="hint">Rapport automatique en fin d’exécution : objet [SUCCÈS] ou [ÉCHEC], tableau des étapes, tentatives, codes de retour et extraits des erreurs masquant les secrets du coffre.</p>'
  +'<label class="field checkbox"><input type="checkbox" name="notify_enabled" '+(current.enabled?'checked':'')+'>Activer les notifications</label>'
  +'<div class="form-grid">'+selectField('Connexion SMTP du coffre','notify_smtp',choices,current.credential_id||'')
  +field('Destinataires (séparés par virgules, maximum 5)','notify_recipients',current.recipients||'')+'</div>'
  +'<div class="form-grid"><label class="field checkbox"><input type="checkbox" name="notify_success" '+(current.on_success?'checked':'')+'>Notifier les réussites</label>'
  +'<label class="field checkbox"><input type="checkbox" name="notify_failure" '+(current.on_failure?'checked':'')+'>Notifier les échecs</label></div>'
  +'<p class="hint">Les rapports sont conservés dans Exécutions même si le SMTP échoue. Aucun mot de passe ni jeton du coffre n’est inclus dans les rapports.</p></div>';
}

function renderEditor(){const j=state.editor;const selected=j.steps_json[state.selectedStep];const body=`<div class="editor-meta">${field('Nom du workflow','job_name',j.name)}${folderEditorField(j.folder)}${field('Tags (séparés par des virgules)','job_tags',j.tags_json.join(', '))}</div><div class="editor-meta"><div class="field"><span>Description</span><input name="job_description" value="${e(j.description)}"></div>${scheduleFields(j.schedule_json||{})}</div><section class="panel"><div class="panel-title"><h2>Permissions du workflow</h2></div><p class="hint">Les administrateurs ont tous les droits. Les autres comptes doivent être autorisés. Modifier permet de changer les métadonnées ; les étapes et la planification restent réservées aux administrateurs.</p>${workflowRights.map(k=>'<div class="editor-meta">'+groupEditorField('Groupes · '+({view:'Lecture',run:'Exécution',edit:'Modification',logs:'Journaux',cancel:'Annulation'}[k]),k,workflowAclValues(j.acl_json,k))+groupEditorField('Utilisateurs · '+({view:'Lecture',run:'Exécution',edit:'Modification',logs:'Journaux',cancel:'Annulation'}[k]),'user_'+k,workflowAclValues(j.acl_json,'user_'+k))+'</div>').join('')}</section>${notificationFields(j)}<div class="field checkbox"><input type="checkbox" name="job_enabled" ${j.enabled?'checked':''}><span>Workflow actif</span></div><div class="editor-columns"><section class="editor-graph"><div class="panel-title"><h2>Graphe d’exécution</h2><span class="hint">Succès / échec</span></div><div class="graph-toolbar" role="group" aria-label="Zoom et déplacement du graphe"><button type="button" class="btn tiny" data-action="graph-zoom-out" title="Dézoomer" aria-label="Dézoomer">−</button><output id="graphZoomValue" aria-live="polite">${Math.round((state.graphZoom||1)*100)} %</output><button type="button" class="btn tiny" data-action="graph-zoom-in" title="Zoomer" aria-label="Zoomer">＋</button><button type="button" class="btn tiny" data-action="graph-zoom-reset">100 %</button><button type="button" class="btn tiny" data-action="graph-fit-width">Adapter largeur</button><button type="button" class="btn tiny" data-action="graph-fit-all">Vue globale</button></div><p class="graph-help">Déplacer : glisser le fond · Zoom : Ctrl + molette ou boutons</p><div class="graph-legend"><span>OK : étape réussie</span><span>KO : étape échouée</span></div><p class="graph-help">END = workflow réussi · FAIL = workflow en échec. Les numéros indiquent les destinations.</p><div class="graph-surface" id="workflowGraph">${renderGraph(j.steps_json,state.selectedStep)}</div><div class="step-list">${j.steps_json.map((s,i)=>`<button class="step-pill ${i===state.selectedStep?'selected':''}" data-action="select-step" data-index="${i}">${i+1}. ${e(s.name)}<small>${e(kindLabel[s.type])}</small></button>`).join('')}</div></section><section class="editor-side"><div class="panel-title"><h2>Configurer l’étape ${state.selectedStep+1}</h2><span class="hint">${j.steps_json.length} étapes</span></div><div class="editor-actions"><button class="btn tiny" data-action="add-step">＋ Ajouter</button><button class="btn tiny" data-action="add-success-step">＋ Si réussite</button><button class="btn tiny failure-add" data-action="add-failure-step">＋ Si échec</button><button class="btn tiny" data-action="step-up">↑</button><button class="btn tiny" data-action="step-down">↓</button><button class="btn tiny danger" data-action="delete-step">Supprimer</button></div><div class="form-grid">${field('Nom de l’étape','step_name',selected.name)}${selectField('Type','step_type',kinds.map(k=>[k,kindLabel[k]]),selected.type)}</div><div class="subheading">Paramètres de la tâche</div><div class="step-config">${stepConfigFields(selected)}</div><div class="divider"></div><div class="subheading">Gestion des erreurs</div><div class="form-grid">${field('Nouvelles tentatives (0–5)','step_retries',selected.retries||0,'number')}${field('Attente entre tentatives (s)','step_retry_delay',selected.retry_delay??2,'number')}</div><div class="divider"></div><div class="subheading">Branches de réussite / échec</div><p class="hint">En cas d’échec, le moteur suit la branche rouge. Cliquez sur « ＋ Si échec » pour créer une tâche reliée automatiquement.</p><div class="form-grid">${branches(selected)}</div><div class="divider"></div><div class="subheading">Condition avant exécution</div><div class="field checkbox"><input name="cond_enabled" type="checkbox" ${selected.condition?.enabled?'checked':''}><span>Activer cette condition</span></div><div class="form-grid">${selectField('Source','cond_source',[['last_status','État de la précédente étape'],['last_exit_code','Code retour précédent'],['last_output','Sortie précédente'],['variable','Variable']],selected.condition?.source||'last_status')}${selectField('Comparaison','cond_operator',[['equals','Égal'],['not_equals','Différent'],['contains','Contient'],['not_contains','Ne contient pas'],['exists','Existe']],selected.condition?.operator||'equals')}${field('Valeur attendue','cond_value',selected.condition?.value||'')}${field('Nom de la variable','cond_key',selected.condition?.key||'')}</div></section></div>`;
modal(j.id?'Modifier le workflow':'Nouveau workflow',body,`<button class="btn" data-action="modal-close">Annuler</button>${j.id&&roleAdmin()?`<button class="btn danger" data-action="delete-job" data-id="${j.id}">Supprimer</button>`:''}<button class="btn primary" data-action="save-job">✓ Enregistrer</button>`,true);showScheduleMode();restoreGraphViewport()}
function captureEditor(){const root=$('.modal');if(!root||!state.editor)return;saveGraphViewport();const get=n=>root.querySelector(`[name="${n}"]`),v=n=>get(n)?.value??'',ck=n=>!!get(n)?.checked;const j=state.editor;j.name=v('job_name');j.folder=v('job_folder');j.description=v('job_description');j.tags_json=v('job_tags').split(',').map(x=>x.trim()).filter(Boolean);j.schedule_json=captureSchedule(v);j.enabled=ck('job_enabled');if(roleAdmin())j.acl_json=Object.fromEntries(workflowAclKeys.map(k=>[k,JSON.parse(v('acl_'+k)||'[]')]));if(roleAdmin()){j.notification_json=ck('notify_enabled')?{enabled:true,credential_id:Number(v('notify_smtp')||0),recipients:v('notify_recipients'),on_success:ck('notify_success'),on_failure:ck('notify_failure')}:{}}const s=j.steps_json[state.selectedStep];s.name=v('step_name');s.type=v('step_type');s.retries=Number(v('step_retries')||0);s.retry_delay=Number(v('step_retry_delay')||2);s.on_success=v('on_success');s.on_failure=v('on_failure');s.condition={enabled:ck('cond_enabled'),source:v('cond_source'),operator:v('cond_operator'),value:v('cond_value'),key:v('cond_key')};const keys=(FIELDS[s.type]||[]).map(x=>x[0]);const cfg={...s.config};for(const key of keys){const element=get('cfg_'+key);if(element){cfg[key]=element.type==='checkbox'?element.checked:element.type==='number'?Number(element.value||0):element.value}}const ansible=get('cfg_ansible_mode');if(s.type==='ansible'&&ansible&&ansible.value!=='invalid'){for(const k of ['check','syntax_check','list_hosts'])cfg[k]=ansible.value===k;}const mode=get('cfg_connection_mode');if(mode)cfg.connection_mode=mode.value;s.config=cfg}

function saveGraphViewport(){
 const el=document.getElementById('workflowGraph');
 if(el)state.graphViewport={left:el.scrollLeft,top:el.scrollTop};
}
function restoreGraphViewport(){
 const el=document.getElementById('workflowGraph'),point=state.graphViewport;
 if(el&&point){el.scrollLeft=point.left;el.scrollTop=point.top}
}
function graphZoomTo(scale,clientX=null,clientY=null){
 const el=document.getElementById('workflowGraph');
 if(!el||!state.editor)return;
 const svg=el.querySelector('svg.workflow-svg');
 if(!svg)return;
 const old=state.graphZoom||1;
 const next=Math.min(2.5,Math.max(.08,Math.round(scale*100)/100));
 const rect=el.getBoundingClientRect();
 const x=clientX===null?el.clientWidth/2:clientX-rect.left;
 const y=clientY===null?el.clientHeight/2:clientY-rect.top;
 const left=(el.scrollLeft+x)*(next/old)-x;
 const top=(el.scrollTop+y)*(next/old)-y;
 state.graphZoom=next;
 svg.setAttribute('width',String(Math.round(Number(svg.dataset.baseWidth)*next)));
 svg.setAttribute('height',String(Math.round(Number(svg.dataset.baseHeight)*next)));
 el.scrollLeft=Math.max(0,left);
 el.scrollTop=Math.max(0,top);
 state.graphViewport={left:el.scrollLeft,top:el.scrollTop};
 const label=document.getElementById('graphZoomValue');
 if(label)label.textContent=Math.round(next*100)+' %';
}
function graphFit(mode){
 const el=document.getElementById('workflowGraph');
 const svg=el?.querySelector('svg.workflow-svg');
 if(!el||!svg)return;
 const availableWidth=Math.max(100,el.clientWidth-28);
 const widthRatio=availableWidth/Number(svg.dataset.baseWidth);
 const heightRatio=Math.max(100,el.clientHeight-28)/Number(svg.dataset.baseHeight);
 graphZoomTo(mode==='all'?Math.min(widthRatio,heightRatio):widthRatio);
 el.scrollLeft=0;el.scrollTop=0;
 state.graphViewport={left:0,top:0};
}
let graphPan=null;
function graphPanStart(ev){
 const surface=ev.target.closest('#workflowGraph');
 if(!surface||ev.button!==0||ev.target.closest('.step-node'))return;
 graphPan={surface,id:ev.pointerId,startX:ev.clientX,startY:ev.clientY,
           left:surface.scrollLeft,top:surface.scrollTop};
 surface.classList.add('graph-panning');
 try{surface.setPointerCapture(ev.pointerId)}catch{}
 ev.preventDefault();
}
function graphPanMove(ev){
 if(!graphPan||graphPan.id!==ev.pointerId)return;
 const p=graphPan;
 p.surface.scrollLeft=p.left+ p.startX-ev.clientX;
 p.surface.scrollTop=p.top+ p.startY-ev.clientY;
 state.graphViewport={left:p.surface.scrollLeft,top:p.surface.scrollTop};
}
function graphPanStop(ev){
 if(!graphPan||graphPan.id!==ev.pointerId)return;
 graphPan.surface.classList.remove('graph-panning');
 graphPan=null;
}

function graphEdges(steps){
 const failTargets=new Set(steps.map(s=>s.on_failure));
 return steps.flatMap((s,i)=>[
  {source:i,kind:'success',dest:s.on_success||steps.slice(i+1).find(x=>!failTargets.has(x.id))?.id||'END'},
  {source:i,kind:'fail',dest:s.on_failure||'FAIL'}
 ]);
}
function renderGraph(steps,index){
 const x=135,w=260,h=82,coords=steps.map((_,i)=>({x,y:65+i*132}));
 const edges=graphEdges(steps),height=Math.max(375,steps.length*132+65);
 const linked=edges.filter(edge=>steps.some(s=>s.id===edge.dest));
 const width=Math.max(700, x+w+100+linked.length*19);
 const zoom=state.graphZoom||1;
 let svg='<svg class="workflow-svg" data-base-width="'+width+'" data-base-height="'+height+'" width="'+Math.round(width*zoom)+'" height="'+Math.round(height*zoom)+'" viewBox="0 0 '+width+' '+height+'" xmlns="http://www.w3.org/2000/svg"><defs><marker id="okArrow" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6" fill="none" stroke="#51d5a5"/></marker><marker id="noArrow" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6" fill="none" stroke="#f17883"/></marker></defs>';
 svg+='<rect x="14" y="16" width="78" height="27" rx="7" fill="#ffc34b22"/><text x="26" y="34" font-size="11" fill="#ffc34b">DÉPART</text>';
 if(steps.length)svg+='<path d="M92 30 H115 V105 H135" class="edge-success" marker-end="url(#okArrow)"/>';
 const ports=new Map();
 for(const edge of linked){const list=ports.get(edge.dest)||[];list.push(edge);ports.set(edge.dest,list)}
 let lane=0;
 for(const edge of edges){
  const {source,kind,dest}=edge,ok=kind==='success',target=steps.findIndex(s=>s.id===dest);
  const y=coords[source].y+(ok?24:60),start=x+w;
  const color=ok?'#51d5a5':'#f17883',arrow=ok?'okArrow':'noArrow',label=ok?'OK':'KO';
  const destination=target>=0?('#'+(target+1)+' '+steps[target].name):dest==='END'?'Fin avec succès':dest==='FAIL'?'Fin en échec':'Destination inconnue';
  svg+='<g class="workflow-edge"><title>'+e('#'+(source+1)+' '+label+' → '+destination)+'</title>';
  if(target>=0){
   const list=ports.get(dest),n=list.indexOf(edge),ty=coords[target].y+8+((n+1)*64/(list.length+1));
   const vx=start+90+(lane++)*19;
   svg+='<path d="M'+start+' '+y+' H'+vx+' V'+ty+' H'+start+'" class="edge-'+kind+'" marker-end="url(#'+arrow+')"/>';
   svg+='<text x="'+(start+7)+'" y="'+(y-5)+'" font-size="10" fill="'+color+'">'+label+' → #'+(target+1)+'</text>';
  }else{
   const terminal=dest==='END'?'END':dest==='FAIL'?'FAIL':'?';
   const terminalColor=dest==='END'?'#51d5a5':'#f17883';
   svg+='<path d="M'+start+' '+y+' H'+(start+39)+'" class="edge-'+kind+'" marker-end="url(#'+arrow+')"/><text x="'+(start+7)+'" y="'+(y-5)+'" font-size="10" fill="'+color+'">'+label+'</text><text x="'+(start+45)+'" y="'+(y+4)+'" font-size="11" font-weight="700" fill="'+terminalColor+'">'+terminal+'</text>';
  }
  svg+='</g>';
 }
 for(let i=0;i<steps.length;i++){const step=steps[i],y=coords[i].y;
  svg+='<g class="step-node '+(index===i?'selected':'')+'" data-action="select-step" data-index="'+i+'"><title>'+e(step.name)+'</title><rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="11"/><circle cx="'+(x+22)+'" cy="'+(y+23)+'" r="10" fill="#ffc34b33"/><text x="'+(x+18)+'" y="'+(y+27)+'" font-size="12" fill="#ffc34b">'+(i+1)+'</text><text x="'+(x+41)+'" y="'+(y+28)+'" font-size="13" font-weight="700">'+e(step.name.length>28?step.name.slice(0,27)+'…':step.name)+'</text><text x="'+(x+17)+'" y="'+(y+54)+'" font-size="11" fill="#9396a2">'+e(kindLabel[step.type]||step.type)+'</text></g>';
 }
 return svg+'</svg>';
}
async function openWorkflowVersions(id){
 const data=await api('/jobs/'+id+'/versions');
 openLayer('workflowVersionsLayer','Historique du workflow #'+id,'<p class="hint">Les révisions sont immuables. Restaurer désactive le workflow pour permettre une vérification avant réactivation. Les droits actuels sont conservés.</p><div class="table-wrap"><table><thead><tr><th>Version</th><th>Auteur</th><th>Date</th><th>Commentaire</th><th></th></tr></thead><tbody>'+data.items.map(v=>'<tr><td>v'+v.revision+(v.matches_current?' · Actuelle':'')+'</td><td>'+e(v.actor)+'</td><td>'+e(dt(v.created_at))+'</td><td>'+e(v.comment)+'</td><td><button class="btn tiny" data-action="job-version-compare" data-id="'+id+'" data-revision="'+v.revision+'">Comparer</button> <button class="btn tiny" data-action="job-version-restore" data-id="'+id+'" data-revision="'+v.revision+'">Restaurer</button> <button class="btn tiny" data-action="backup-copy" data-name="'+e(x.name)+'" '+(ext.enabled?'':'disabled')+'>Copier NFS</button> <button class="btn tiny" data-action="backup-sftp-copy" data-name="'+e(x.name)+'" '+(sf.enabled?'':'disabled')+'>Copier SFTP</button><div class="hint">'+(sftpCopies[x.name]?'SFTP : '+labelStatus(sftpCopies[x.name].status)+' '+e(sftpCopies[x.name].message):'')+'</div><div class="hint">'+(copies[x.name]?labelStatus(copies[x.name].status)+' '+e(copies[x.name].message):'')+'</div></td></tr>').join('')+'</tbody></table></div>');
}
async function compareWorkflowVersion(id,revision){
 const v=await api('/jobs/'+id+'/versions/'+revision);
 const keys=Object.keys(v.snapshot).filter(k=>JSON.stringify(v.snapshot[k])!==JSON.stringify(v.current[k]));
 openLayer('workflowCompareLayer','Comparaison v'+revision+' / actuelle',keys.length?keys.map(k=>'<div class="panel"><h3>'+e(k)+'</h3><div class="version-comparison"><div><b>Version '+revision+'</b><pre class="run-live-output">'+e(JSON.stringify(v.snapshot[k],null,2))+'</pre></div><div><b>Actuelle</b><pre class="run-live-output">'+e(JSON.stringify(v.current[k],null,2))+'</pre></div></div></div>').join(''):'<p>Aucune différence.</p>');
}
async function saveEditor(){captureEditor();const j=state.editor;if(!roleAdmin()){const original=state.jobs.find(x=>x.id===j.id);if(original){j.steps_json=original.steps_json;j.schedule_json=original.schedule_json;j.enabled=original.enabled;}}if(j.steps_json.some(s=>s.type==='ansible'&&ansibleMode(s.config||{})==='invalid'))return toast('Choisir un seul mode d’exécution pour chaque étape Ansible',false);if(!j.name.trim())return toast('Saisis un nom de workflow',false);try{if(j.id){await api('/jobs/'+j.id,'PUT',j)}else await api('/jobs','POST',j);toast('Workflow enregistré');closeModal();await refresh();showPage('jobs')}catch(ex){toast(ex.message,false)}}
async function runJob(id){try{const r=await api('/jobs/'+id+'/run','POST');toast('Exécution #'+r.run_id+' mise en file');await refresh();showPage('runs');await openRun(r.run_id)}catch(ex){toast(ex.message,false)}}
// Treat all remote output as text. Only recognized ANSI SGR codes may create markup.
function consoleLines(raw){
 const lines=[[]];let fg='',bold=false,italic=false,underline=false;
 const colors=['#343941','#f87171','#63ce91','#f4c95d','#76a9fa','#d5a5ff','#65d4de','#e4e6eb','#9ca3af','#ff9292','#88e5a7','#ffe08a','#a5c9ff','#ebc4ff','#9be9ef','#ffffff'];
 const pattern=/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\|$)|\x1b\[[0-?]*[ -/]*[@-~]|\x1b[^\n]?|\r\n|\n|\r/g;
 const push=text=>{if(text)lines[lines.length-1].push({text,fg,bold,italic,underline});};
 let last=0;
 for(const m of raw.matchAll(pattern)){
  push(raw.slice(last,m.index).replace(/[\x00-\x08\x0b-\x1f\x7f]/g,''));
  const token=m[0];last=m.index+token.length;
  if(token==='\n'||token==='\r\n'||token==='\r'){lines.push([]);continue;}
  if(!/^\x1b\[[\d;]*m$/.test(token))continue;
  const codes=token.slice(2,-1).split(';').map(Number);
  for(let i=0;i<codes.length;i++){
   const k=codes[i];
   if(k===0){fg='';bold=false;italic=false;underline=false;}
   else if(k===1)bold=true;else if(k===22)bold=false;
   else if(k===3)italic=true;else if(k===23)italic=false;
   else if(k===4)underline=true;else if(k===24)underline=false;
   else if(k===39)fg='';
   else if(k>=30&&k<=37)fg=colors[k-30];
   else if(k>=90&&k<=97)fg=colors[k-90+8];
   else if(k===38||k===48){const mode=codes[++i];if(mode===5)i++;else if(mode===2)i+=3;}
  }
 }
 push(raw.slice(last).replace(/[\x00-\x08\x0b-\x1f\x7f]/g,''));
 return lines;
}
function consoleMarkup(raw,query=''){
 const lines=consoleLines(String(raw||'')),q=query.trim().toLowerCase();
 let count=0;const out=[];
 for(const parts of lines){
  const plain=parts.map(p=>p.text).join('');
  if(q&&!plain.toLowerCase().includes(q))continue;
  count++;
  out.push(parts.map(p=>{const css=(p.fg?'color:'+p.fg+';':'')+(p.bold?'font-weight:700;':'')+(p.italic?'font-style:italic;':'')+(p.underline?'text-decoration:underline;':'');return css?'<span style="'+css+'">'+e(p.text)+'</span>':e(p.text)}).join(''));
 }
 return {html:out.join('\n'),count,total:lines.length};
}
const consoleRaw=new WeakMap();
function updateConsole(output,raw){
 if(!output)return;
 const previous=consoleRaw.get(output);
 if(raw!==undefined)consoleRaw.set(output,raw);
 const source=consoleRaw.get(output)??output.textContent;
 const scope=output.closest('[data-console]'),query=scope?.querySelector('[data-console-search]')?.value||'';
 const result=consoleMarkup(source,query);
 output.innerHTML=result.html;
 const count=scope?.querySelector('[data-console-count]');
 if(count)count.textContent=query.trim()?result.count+' ligne(s) / '+result.total:result.total+' ligne(s)';
}
function consoleSearchBar(){
 return '<div class="tool-row console-search"><input type="search" data-console-search placeholder="Rechercher un hôte, FAILED, fatal…"><span class="hint" data-console-count></span></div>';
}
async function loadFullConsole(button){
 const scope=button.closest('[data-console]'),output=scope?.querySelector('[data-console-output]');
 if(!output)return;
 button.disabled=true;
 try{
  const response=await fetch(button.dataset.url,{credentials:'same-origin',cache:'no-store'});
  if(!response.ok)throw Error('Journal indisponible (HTTP '+response.status+')');
  const raw=await response.text();
  if(!output.isConnected)return;
  updateConsole(output,raw);button.textContent='Journal complet chargé';
 }catch(ex){toast(ex.message,false);button.disabled=false;}
}
async function openRun(id){const token=(state.runPollToken||0)+1;state.runPollToken=token;try{const r=await api('/runs/'+id+'?preview=true');if(token!==state.runPollToken)return;state.selectedRun=r;modal('Exécution #'+r.id+' — '+e(r.job_name),`<div class="tool-row"><span id="runStateLabel">${labelStatus(r.status)}</span><span class="hint">Déclenché par ${e(r.requested_by)} · ${dt(r.queued_at)}</span></div>${r.status==='cancelling'?'<div class="notice error">Arrêt demandé. Attente de la fin de l’étape active ; vérifier les opérations distantes déjà lancées.</div>':''}${r.error?`<div class="notice error">${e(r.error)}</div>`:''}${r.notification_status?`<div class="notice">Notification e-mail : ${e(r.notification_status==='sent'?'envoyée':r.notification_status==='failed'?'échec de l’envoi':r.notification_status==='skipped'?'non demandée pour ce statut':'désactivée')}${r.notification_error?' · '+e(r.notification_error):''}</div>`:''}<section data-console id="runLiveConsole" ${["queued","running","cancelling"].includes(r.status)?"":"hidden"}><div class="tool-row"><b id="runLiveHeading">Console SSH / Ansible en direct</b><label class="hint"><input type="checkbox" id="runLiveFollow" checked> Suivre la fin</label></div>${consoleSearchBar()}<pre data-console-output id="runLiveOutput" class="run-live-output">En attente de la sortie distante…</pre><p class="hint">Actualisation automatique · aperçu des derniers 128 Kio · journal conservé en fin de tentative.</p></section>${r.resume_parent_id?'<div class="notice">Reprise de l’exécution #'+e(r.resume_parent_id)+' · <button class="btn tiny" data-action="run-detail" data-id="'+e(r.resume_parent_id)+'">Voir l’origine</button></div>':''}${r.resume?'<div class="notice"><b>Reprise disponible</b> · '+e(r.resume.completed_count)+' étape(s) réussie(s) conservée(s). <button class="btn primary" data-action="run-resume" data-id="'+r.id+'">Reprendre depuis l’étape en échec</button></div>':''}<h3>Résultats par étape</h3>${r.steps.map(s=>`<div class="step-log" data-console><div class="step-header">${labelStatus(s.status)}<b>${e(s.name)}</b><span class="muted">${e(s.type)} · essai ${s.attempt} · code ${s.exit_code??'—'}</span></div><div class="tool-row"><a class="btn tiny" href="/api/runs/${r.id}/steps/${s.id}/log?inline=true" target="_blank" rel="noopener noreferrer">Ouvrir le journal</a><a class="btn tiny" href="/api/runs/${r.id}/steps/${s.id}/log" download>↓ Télécharger le journal</a>${s.output_preview?'<span class="hint">Aperçu début/fin · '+Math.round(s.output_bytes/1024)+' Ko enregistrés. Télécharger pour voir tout le journal conservé.</span>':''}</div>${s.output_preview?`<button type="button" class="btn tiny" data-action="console-full" data-url="/api/runs/${r.id}/steps/${s.id}/log?inline=true">Charger le journal complet ici</button>`:''}${consoleSearchBar()}<pre data-console-output>${e(s.output||'(aucune sortie)')}</pre></div>`).join('')||'<p class="muted">Exécution en attente. Réactualisez dans quelques secondes.</p>'}`,`<span id="runCancelControl">${cancelRunButton(r,false)}</span><button class="btn" data-action="run-detail" data-id="${id}">↻ Actualiser</button><button class="btn primary" data-action="modal-close">Fermer</button>`,true);$$('[data-console-output]',$('#modalRoot')).forEach(el=>updateConsole(el,el.textContent));if(['queued','running','cancelling'].includes(r.status))pollLiveRun(id,token)}catch(ex){toast(ex.message,false)}}
async function pollLiveRun(id,token){
 const active=()=>state.runPollToken===token&&$('#runLiveConsole');
 if(!active())return;
 try{
  const result=await api('/runs/'+id+'/live');
  if(!active())return;
  if(!['queued','running','cancelling'].includes(result.status)){await openRun(id);return;}
  if(result.status==='cancelling'){$('#runStateLabel').innerHTML=labelStatus('cancelling');$('#runCancelControl').textContent='';}
  const heading=$('#runLiveHeading'),output=$('#runLiveOutput'),follow=$('#runLiveFollow');
  if(result.active){
   heading.textContent=result.active.name+' · tentative '+result.active.attempt+' · en direct';
   const text=result.active.output||'En attente de la sortie distante…';
   if(consoleRaw.get(output)!==text){const scroll=output.scrollTop;updateConsole(output,text);output.scrollTop=follow.checked?output.scrollHeight:scroll;}
  }else{
   heading.textContent='Exécution en cours';
   if(consoleRaw.get(output)!=='En attente de la prochaine sortie distante…')updateConsole(output,'En attente de la prochaine sortie distante…');
  }
 }catch(ex){if(active())$('#runLiveHeading').textContent='Console : '+ex.message;}
 if(active()&&state.user)setTimeout(()=>pollLiveRun(id,token),1000);
}
function zabbixPage(){
 return title('Intégration Zabbix','Déclencher uniquement les workflows explicitement autorisés.','<button class="btn primary" data-action="zabbix-new">＋ Nouvelle règle</button>')+'<div class="notice">Un webhook HTTPS par règle, avec jeton dédié. Les événements de récupération sont ignorés. Les doublons, délais de sécurité et exécutions concurrentes sont bloqués. Aucun acquittement automatique.</div><div id="zabbixRules">Chargement…</div>';
}
async function hydrateZabbix(){
 const data=await api('/admin/zabbix');if(state.page!=='zabbix'||!$('#zabbixRules'))return;
 state.zabbixRules=data.rules;
 $('#zabbixRules').innerHTML='<div class="panel"><h2>Règles de remédiation</h2><div class="table-wrap"><table><thead><tr><th>Trigger ID</th><th>Workflow</th><th>État</th><th>Temporisation</th><th></th></tr></thead><tbody>'+data.rules.map(r=>'<tr><td>'+e(r.trigger_id)+'</td><td>'+e(r.job_name)+'</td><td>'+(r.enabled?'Active':'Désactivée')+'</td><td>'+r.cooldown+' s</td><td><button class="btn tiny" data-action="zabbix-edit" data-id="'+r.id+'">Modifier</button> <button class="btn tiny" data-action="zabbix-rotate" data-id="'+r.id+'">Nouveau jeton</button></td></tr>').join('')+'</tbody></table></div></div><div class="panel"><h2>Derniers événements</h2><div class="table-wrap"><table><thead><tr><th>Date</th><th>Événement</th><th>État</th><th>Exécution</th></tr></thead><tbody>'+data.events.map(r=>'<tr><td>'+e(dt(r.received_at))+'</td><td>'+e(r.event_id)+'</td><td>'+e(r.status)+'</td><td>'+(r.run_id?'<button class="btn tiny" data-action="run-detail" data-id="'+r.run_id+'">#'+r.run_id+'</button>':'—')+'</td></tr>').join('')+'</tbody></table></div></div>';
}
function editZabbixRule(id){
 const r=(state.zabbixRules||[]).find(x=>x.id===id)||{trigger_id:'',job_id:0,enabled:false,cooldown:900};
 openLayer('zabbixLayer','Règle Zabbix','<label class="field"><span>Trigger ID exact</span><input id="zbxTrigger" value="'+e(r.trigger_id)+'"></label><label class="field"><span>Workflow</span><select id="zbxJob">'+option(state.jobs.map(j=>[String(j.id),j.name]),String(r.job_id))+'</select></label><label class="field"><span>Temporisation (secondes)</span><input id="zbxCooldown" type="number" min="60" max="86400" value="'+r.cooldown+'"></label><label class="field checkbox"><input id="zbxEnabled" type="checkbox" '+(r.enabled?'checked':'')+'> Activer la règle</label><button class="btn primary" data-action="zabbix-save" data-id="'+(id||0)+'">Enregistrer</button>');
}
function showZabbixToken(id,token){
 openLayer('zabbixTokenLayer','Configuration du webhook','<p>Copiez le jeton maintenant : il ne sera plus affiché.</p><label class="field"><span>URL HTTPS</span><input readonly value="'+e(location.origin+'/api/hooks/zabbix/'+id)+'"></label><label class="field"><span>X-Origami-Zabbix-Token</span><input readonly value="'+e(token)+'"></label><p class="hint">POST JSON : trigger_id, event_id et event_value (chaînes).</p><pre>'+e(JSON.stringify({trigger_id:'{TRIGGER.ID}',event_id:'{EVENT.ID}',event_value:'{EVENT.VALUE}'},null,2))+'</pre>');
}
const planningFilters={hours:24,page:1,page_size:50,q:'',folder:'',mode:''};
function planningPage(){
 return title('Planification','Prévision des déclenchements horaires, sans modifier les workflows.','<button class="btn" data-action="planning-refresh">Actualiser</button>')
 +'<div class="panel"><div class="editor-meta"><label class="field"><span>Recherche (nom, dossier, tag)</span><input id="planQuery" value="'+e(planningFilters.q)+'"></label><label class="field"><span>Dossier</span><select id="planFolder">'+option([['','Tous'],...(state.planningFolders||state.folders.map(f=>f.path)).map(x=>[x,x])],planningFilters.folder)+'</select></label><label class="field"><span>Type</span><select id="planMode">'+option([['','Tous'],['cron','Cron'],['interval','Intervalle'],['once','Unique']],planningFilters.mode)+'</select></label><label class="field"><span>Horizon</span><select id="planHours">'+option([['6','6 heures'],['24','24 heures'],['48','48 heures'],['72','72 heures'],['168','7 jours']],String(planningFilters.hours))+'</select></label><label class="field"><span>Par page</span><select id="planSize">'+option([15,50,100,200].map(n=>[String(n),String(n)]),String(planningFilters.page_size))+'</select></label></div><button class="btn primary" data-action="planning-filter">Appliquer les filtres</button></div><div id="planningResult">Chargement…</div>';
}
let planningRequest=0;
async function loadPlanning(){
 const token=++planningRequest,params=new URLSearchParams(planningFilters);
 const r=await api('/planning?'+params);
 if(token!==planningRequest||state.page!=='planning'||!$('#planningResult'))return;
 planningFilters.page=r.page;state.planningFolders=r.folders;
 const max=Math.max(1,...r.buckets.map(b=>b.count));
 const bucketLabel=v=>new Date(v).toLocaleString('fr-FR',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'});
 const chart=r.buckets.map(b=>'<div class="planning-bar-cell" title="'+e(bucketLabel(b.start)+' · '+b.count+' déclenchement(s)')+'"><div class="planning-bar" style="height:'+Math.round(b.count/max*100)+'%"></div></div>').join('');
 const rows=r.items.map(j=>'<tr><td>'+e(dt(j.scheduled_at))+(j.overdue?' <span class="status warning">En retard</span>':'')+'</td><td><b>'+e(j.name)+'</b></td><td>'+e(j.folder)+'</td><td>'+e({cron:'Cron',interval:'Intervalle',once:'Unique'}[j.mode])+'</td></tr>').join('');
 $('#planningResult').innerHTML='<div class="stats-grid planning-stats"><div class="stat-card"><span class="label">Déclenchements prévus</span><div class="value">'+(r.truncated?'≥ ':'')+r.total+'</div></div><div class="stat-card"><span class="label">En retard</span><div class="value">'+r.overdue+'</div></div><div class="stat-card"><span class="label">Pic horaire prévu</span><div class="value">'+Math.max(0,...r.buckets.map(b=>b.count))+'</div></div></div>'
 +(r.truncated?'<div class="notice error">Prévision plafonnée : réduisez l’horizon ou filtrez les workflows. Les chiffres sont des minima.</div>':'')+(r.errors?'<div class="notice error">'+r.errors+' planification(s) non calculable(s).</div>':'')
 +'<div class="panel"><h2>Charge horaire prévisionnelle</h2><p class="hint">Nombre de déclenchements, pas durée ni concurrence réelle. Les tâches manuelles, dépendances et webhooks ne sont pas prévisibles.</p><div class="planning-chart" role="img" aria-label="Histogramme du nombre de déclenchements par heure">'+chart+'</div><div class="planning-axis"><span>'+e(bucketLabel(r.start))+'</span><span>'+e(bucketLabel(r.end))+'</span></div></div>'
 +'<div class="panel"><h2>Prochaines exécutions</h2><div class="table-wrap"><table><thead><tr><th>Date prévue</th><th>Workflow</th><th>Dossier</th><th>Type</th></tr></thead><tbody>'+(rows||'<tr><td colspan="4">Aucun déclenchement prévu.</td></tr>')+'</tbody></table></div><div class="tool-row"><button class="btn tiny" data-action="planning-page" data-value="'+(r.page-1)+'" '+(r.page<=1?'disabled':'')+'>Précédent</button><span class="hint">Page '+r.page+' / '+r.pages+'</span><button class="btn tiny" data-action="planning-page" data-value="'+(r.page+1)+'" '+(r.page>=r.pages?'disabled':'')+'>Suivant</button></div></div>';
}
async function importBackupFile(){
 const file=$('#backupImportFile')?.files?.[0];
 if(!file)throw Error('Sélectionnez une archive .fernet');
 if(file.size>256*1024*1024)throw Error('Archive trop volumineuse');
 const r=await fetch('/api/admin/backups/import',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/octet-stream','X-CSRF-Token':decodeURIComponent(cookie('origami_csrf'))},body:file});
 const result=await r.json();
 if(!r.ok)throw Error(typeof result.detail==='string'?result.detail:'Import impossible');
 toast('Archive importée et vérifiée');
 closeLayer('backupImportLayer');
 await hydrateBackups();
}
function backupPage(){
 return title('Sauvegardes','Exporter la base complète dans une archive chiffrée.',roleAdmin()?'<button class="btn primary" data-action="backup-create">＋ Sauvegarder maintenant</button><button class="btn" data-action="backup-import-open">Importer une sauvegarde</button>':'')
 +'<div class="notice">Les exports contiennent les workflows, comptes, droits, configurations et secrets chiffrés en base. Conservez séparément la VAULT_KEY et le .env ; ils ne sont pas inclus. Les fichiers de transfert et la configuration hôte ne sont pas inclus. Téléchargez les archives vers un stockage indépendant.</div><div class="panel"><div class="panel-title"><h2>Planification automatique</h2></div><div id="backupSchedule">Chargement…</div></div><div class="panel"><h2>Destination externe NFS</h2><div id="backupExternal">Chargement…</div></div><div class="panel"><h2>Destination externe SFTP</h2><div id="backupSftp">Chargement…</div></div><div class="panel"><h2>Notifications Matrix</h2><div id="backupAlerts">Chargement…</div></div><div class="panel"><h2>Stockage local</h2><div id="backupStorage">Chargement…</div></div><div class="panel"><div class="panel-title"><h2>Archives disponibles</h2><button class="btn tiny" data-action="backup-refresh">Actualiser</button></div><div id="restoreStatus"></div><div id="backupList">Chargement…</div></div><div class="panel"><div class="panel-title"><h2>Historique des sauvegardes</h2></div><div id="backupEvents">Chargement…</div></div>';
}
async function hydrateBackups(){
 const result=await api('/admin/backups');
 if(state.page!=='backups'||!$('#backupList'))return;
 const s=result.schedule;
 const ext=result.external;
 const sf=result.sftp;
 const alerts=result.alerts,space=result.storage;
 $('#backupAlerts').innerHTML='<label class="field checkbox"><input id="backupAlertsEnabled" type="checkbox" '+(alerts.enabled?'checked':'')+'> Notifier les échecs de sauvegarde et de transfert</label><label class="field checkbox"><input id="backupAlertsSuccess" type="checkbox" '+(alerts.on_success?'checked':'')+'> Notifier aussi les réussites</label><label class="field"><span>Connexion Matrix du coffre</span><select id="backupAlertsCredential">'+option([['','Sélectionner'],...state.credentials.filter(x=>x.kind==='matrix').map(x=>[String(x.id),x.name])],String(alerts.credential_id||''))+'</select></label><label class="field"><span>Salon Matrix</span><input id="backupAlertsRoom" value="'+e(alerts.room_id)+'"></label><button class="btn primary" data-action="backup-alerts-save">Enregistrer</button><p class="hint">'+e(alerts.last_message||'Les notifications ne modifient pas le résultat des sauvegardes.')+'</p>';
 const gb=n=>(n/1073741824).toFixed(2)+' Gio';
 $('#backupStorage').innerHTML='<p><b>'+space.count+' archives</b> · '+gb(space.archive_bytes)+' utilisés par les archives · '+gb(space.free_bytes)+' libres sur '+gb(space.total_bytes)+'</p><div class="bar-track"><span style="width:'+Math.min(100,Math.max(0,100*(1-space.free_bytes/Math.max(1,space.total_bytes))))+'%"></span></div>'+(space.warning?'<p class="notice error">Espace disque faible : vérifiez la rétention et externalisez les archives.</p>':'');
 $('#backupSftp').innerHTML='<label class="field checkbox"><input id="backupSftpEnabled" type="checkbox" '+(sf.enabled?'checked':'')+'> Copier automatiquement vers SFTP</label><label class="field"><span>Connexion SSH du coffre (hôte obligatoire)</span><select id="backupSftpCredential">'+option([['','Sélectionner'],...state.credentials.filter(x=>x.kind==='ssh'&&x.public?.host).map(x=>[String(x.id),x.name])],String(sf.credential_id||''))+'</select></label><label class="field"><span>Répertoire distant absolu</span><input id="backupSftpPath" value="'+e(sf.remote_path)+'"></label><button class="btn primary" data-action="backup-sftp-save">Enregistrer SFTP</button><p class="hint">Clé d’hôte SSH approuvée obligatoire. Répertoire existant ; aucune commande SSH distante. La rétention distante est indépendante.</p>';
 const sftpCopies=Object.fromEntries(sf.copies.map(x=>[x.archive,x]));
 $('#backupExternal').innerHTML='<p class="hint">Montage hôte fixe : '+e(ext.destination)+' · Service '+(ext.worker_online?'actif':'indisponible')+'</p><label class="field checkbox"><input id="backupExternalEnabled" type="checkbox" '+(ext.enabled?'checked':'')+'> Copier automatiquement les nouvelles sauvegardes vers NFS</label><button class="btn primary" data-action="backup-external-save">Enregistrer</button><p class="hint">La rétention distante est indépendante. Les copies échouées restent protégées localement.</p>';
 const copies=Object.fromEntries(ext.copies.map(x=>[x.archive,x]));
 $('#restoreStatus').innerHTML=result.restore_status?.message?'<p class="notice">'+e(result.restore_status.message)+'</p>':'';
 if(!result.restore_supported)$('#restoreStatus').innerHTML+='<p class="notice">Restauration indisponible : redémarrez le service de maintenance hôte après mise à jour.</p>';
 $('#backupSchedule').innerHTML='<div class="editor-meta"><label class="field checkbox"><input id="backupEnabled" type="checkbox" '+(s.enabled?'checked':'')+'> Activer la sauvegarde quotidienne</label><label class="field"><span>Heure</span><input id="backupTime" type="time" value="'+e(s.local_time)+'"></label><label class="field"><span>Fuseau horaire IANA</span><input id="backupZone" value="'+e(s.timezone)+'"></label><label class="field"><span>Archives automatiques à conserver</span><input id="backupRetention" type="number" min="1" max="365" value="'+e(s.retention)+'"></label></div><div class="tool-row"><button class="btn primary" data-action="backup-schedule-save" '+(s.last_status==='running'?'disabled':'')+'>Enregistrer la planification</button></div><p class="hint">Prochaine sauvegarde : '+e(s.next_at?dt(s.next_at):'Non planifiée')+' · Dernière tentative : '+e(s.last_at?dt(s.last_at):'Aucune')+' '+(s.last_status?labelStatus(s.last_status):'')+'</p><p class="hint">'+e(s.last_message||'Les sauvegardes manuelles ne sont jamais supprimées par la rétention.')+'</p>';
 $('#backupEvents').innerHTML=result.events.length?'<div class="table-wrap"><table><thead><tr><th>Date</th><th>Origine</th><th>État</th><th>Message</th></tr></thead><tbody>'+result.events.map(x=>'<tr><td>'+e(dt(x.created_at))+'</td><td>'+e(x.trigger==='scheduled'?'Automatique':x.trigger==='import'?'Importée':'Manuelle')+'</td><td>'+labelStatus(x.status)+'</td><td>'+e(x.message)+'</td></tr>').join('')+'</tbody></table></div>':'<p class="hint">Aucune tentative enregistrée.</p>';
 $('#backupList').innerHTML=result.items.length?'<div class="table-wrap"><table><thead><tr><th>Archive</th><th>Origine</th><th>Date</th><th>Taille</th><th></th></tr></thead><tbody>'+result.items.map(x=>'<tr><td>'+e(x.name)+'</td><td>'+e(x.trigger==='scheduled'?'Automatique':x.trigger==='import'?'Importée':'Manuelle')+'</td><td>'+e(dt(x.created_at))+'</td><td>'+e((x.bytes/1048576).toFixed(2))+' Mio</td><td><a class="btn tiny" href="/api/admin/backups/'+encodeURIComponent(x.name)+'" download>Télécharger</a> <button class="btn tiny" data-action="backup-verify" data-name="'+e(x.name)+'">Vérifier</button> <button class="btn danger tiny" data-action="backup-restore" data-name="'+e(x.name)+'" '+(result.restore_supported?'':'disabled')+'>Restaurer</button> <button class="btn tiny" data-action="backup-copy" data-name="'+e(x.name)+'" '+(ext.enabled?'':'disabled')+'>Copier NFS</button> <button class="btn tiny" data-action="backup-sftp-copy" data-name="'+e(x.name)+'" '+(sf.enabled?'':'disabled')+'>Copier SFTP</button> <button class="btn danger tiny" data-action="backup-delete" data-name="'+e(x.name)+'" '+(result.items.length<=1?'disabled':'')+'>Supprimer</button><div class="hint">'+(copies[x.name]?'NFS : '+labelStatus(copies[x.name].status)+' '+e(copies[x.name].message):'')+'</div><div class="hint">'+(sftpCopies[x.name]?'SFTP : '+labelStatus(sftpCopies[x.name].status)+' '+e(sftpCopies[x.name].message):'')+'</div></td></tr>').join('')+'</tbody></table></div>':'<p class="hint">Aucune sauvegarde disponible.</p>';
}
async function hydrateAdmins(){if(!roleAdmin())return;try{if(state.page==='zabbix')await hydrateZabbix();if(state.page==='backups')await hydrateBackups();if(state.page==='users')await hydrateIdentities();if(state.page==='audit'){const rows=(await api('/audit?category='+encodeURIComponent(state.auditCategory||'all')+'&search='+encodeURIComponent(state.auditSearch||''))).items;$('#auditTable').innerHTML=`<div class="table-wrap"><table><thead><tr><th>Heure</th><th>Auteur</th><th>Action</th><th>Objet</th><th>Détails</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${dt(r.created_at)}</td><td>${e(r.actor)}</td><td>${e(r.action)}</td><td>${e(r.target)}</td><td>${e(r.detail)}</td></tr>`).join('')}</tbody></table></div>`}if(state.page==='updates'){const u=await api('/updates');showUpdateIndicator(u);if(state.page!=='updates'||!$('#updateVersionSummary'))return;$('#updateVersionSummary').innerHTML=renderUpdateVersion(u);$('#updateStatus').innerHTML=`<div class="hint" style="margin-bottom:14px">${u.worker?.message?e(u.worker.message):'Aucune information du service hôte. Lancez ops/update-worker.py.'}</div><div class="table-wrap"><table><thead><tr><th>Action</th><th>Statut</th><th>Auteur</th><th>Date</th><th>Message</th></tr></thead><tbody>${u.requests.map(r=>`<tr><td>${e(r.action)}</td><td>${labelStatus(r.status)}</td><td>${e(r.actor)}</td><td>${dt(r.created_at)}</td><td>${e(r.message)}</td></tr>`).join('')}</tbody></table></div>`}}catch(ex){toast(ex.message,false)}}
function bindLocal(){if(state.page==='planning')loadPlanning().catch(ex=>toast(ex.message,false));if(state.page==='portal'||state.page==='portal-admin')hydratePortal(state.page);hydrateAdmins();if(state.page==='ldap')hydrateLDAP();if(state.page==='sso')hydrateSSO();if(state.page==='agents')scheduleAgentBatchPoll()}
async function refresh(){await load();if(state.page==='runs'){if(document.activeElement?.name?.startsWith('run_'))return;await loadRunPage()}else render()}
async function handleClick(ev){const b=ev.target.closest('[data-action], [data-page]');if(!b)return;const a=b.dataset.action||'page',id=Number(b.dataset.id);try{if(a==='execution-policy'){await openExecutionPolicy();return}if(a==='execution-policy-filter'){drawExecutionPolicies();return}if(a==='execution-policy-save'){await api('/admin/execution-policy','PUT',{max_parallel:Number($('#queueMax').value),prevent_overlap:$('#queueOverlap').checked});toast('Limites enregistrées');return}if(a==='execution-job-save'){const payload={priority:Number($('#queuePriority'+id).value),resource:$('#queueResource'+id).value.trim()};await api('/admin/execution-policy/'+id,'PUT',payload);Object.assign(state.executionPolicies.find(j=>j.id===id),payload);toast('Politique enregistrée');return}if(a==='permission-history'){await openPermissionHistory();return}if(a==='permission-history-page'){await openPermissionHistory(Number(b.dataset.value));return}if(a==='permission-simulator'){await openPermissionSimulator();return}if(a==='permission-simulate'){await simulatePermissions();return}if(a==='permission-page'){await simulatePermissions(Number(b.dataset.value));return}if(a==='folder-permissions'){await openFolderPermissions();return}if(a==='folder-acl-picker'){await openFolderAclPicker(b.dataset.role);return}if(a==='folder-acl-search'){state.folderAclPicker.query=$('#folderAclQuery').value.trim();await searchFolderAcl();return}if(a==='folder-acl-toggle'||a==='folder-acl-remove'){const draft=state.folderAclDraft,key=a==='folder-acl-toggle'?state.folderAclPicker.key:b.dataset.role;const value=b.dataset.name;const arr=draft.acl[key];draft.acl[key]=arr.some(v=>v.toLowerCase()===value.toLowerCase())?arr.filter(v=>v.toLowerCase()!==value.toLowerCase()):[...arr,value];if(a==='folder-acl-toggle')drawFolderAclPicker();else drawFolderPermissions();return}if(a==='folder-acl-done'){closeLayer('folderAclPickerLayer');state.folderAclPicker=null;drawFolderPermissions();return}if(a==='folder-permissions-save'){const draft=state.folderAclDraft;if(!draft)return;if(!confirm('Appliquer ces droits à tous les workflows et sous-dossiers ?'))return;await api('/admin/folder-permissions','PUT',{path:draft.path,acl:draft.acl});closeLayer('folderPermissionsLayer');state.folderAclDraft=null;await refresh();toast('Permissions enregistrées');return}if(a==='planning-filter'){Object.assign(planningFilters,{q:$('#planQuery').value.trim(),folder:$('#planFolder').value,mode:$('#planMode').value,hours:Number($('#planHours').value),page_size:Number($('#planSize').value),page:1});await loadPlanning();return}if(a==='planning-page'){planningFilters.page=Number(b.dataset.value);await loadPlanning();return}if(a==='planning-refresh'){await loadPlanning();return}if(a==='zabbix-new'||a==='zabbix-edit'){editZabbixRule(id||0);return}if(a==='zabbix-save'){const payload={trigger_id:$('#zbxTrigger').value.trim(),job_id:Number($('#zbxJob').value),cooldown:Number($('#zbxCooldown').value),enabled:$('#zbxEnabled').checked};if(payload.enabled&&!confirm('Autoriser Zabbix à déclencher automatiquement ce workflow ?'))return;b.disabled=true;try{const result=await api('/admin/zabbix'+(id?'/'+id:''),id?'PUT':'POST',payload);closeLayer('zabbixLayer');await hydrateZabbix();if(result.token)showZabbixToken(result.id,result.token);}finally{b.disabled=false;}return}if(a==='zabbix-rotate'){if(!confirm('Invalider le jeton actuel ?'))return;const result=await api('/admin/zabbix/'+id+'/rotate','POST');showZabbixToken(id,result.token);return}if(a==='backup-alerts-save'){await api('/admin/backups/alerts','PUT',{enabled:$('#backupAlertsEnabled').checked,on_success:$('#backupAlertsSuccess').checked,credential_id:Number($('#backupAlertsCredential').value)||null,room_id:$('#backupAlertsRoom').value.trim()});await hydrateBackups();toast('Notifications enregistrées');return}if(a==='backup-delete'){if(!confirm('Supprimer définitivement cette archive locale ? Les copies distantes ne seront pas supprimées.'))return;await api('/admin/backups/'+encodeURIComponent(b.dataset.name),'DELETE');await hydrateBackups();toast('Archive supprimée');return}if(a==='backup-sftp-save'){await api('/admin/backups/sftp','PUT',{enabled:$('#backupSftpEnabled').checked,credential_id:Number($('#backupSftpCredential').value)||null,remote_path:$('#backupSftpPath').value.trim()});await hydrateBackups();toast('Destination SFTP enregistrée');return}if(a==='backup-sftp-copy'){await api('/admin/backups/'+encodeURIComponent(b.dataset.name)+'/sftp','POST');await hydrateBackups();toast('Copie SFTP demandée');return}if(a==='backup-external-save'){await api('/admin/backups/external','PUT',{enabled:$('#backupExternalEnabled').checked});await hydrateBackups();toast('Destination enregistrée');return}if(a==='backup-copy'){await api('/admin/backups/'+encodeURIComponent(b.dataset.name)+'/copy','POST');await hydrateBackups();toast('Copie demandée');return}if(a==='backup-import-open'){openLayer('backupImportLayer','Importer une sauvegarde','<p class="hint">Sélectionnez une archive .fernet téléchargée précédemment. La clé VAULT_KEY actuelle doit correspondre. L’import ne remplace pas la base active.</p><input type="file" id="backupImportFile" accept=".fernet"><div class="tool-row"><button class="btn primary" data-action="backup-import-submit">Importer et vérifier</button></div>');return}if(a==='backup-import-submit'){b.disabled=true;try{await importBackupFile();}finally{b.disabled=false;}return}if(a==='backup-restore'){const name=b.dataset.name;const v=await api('/admin/backups/'+encodeURIComponent(name)+'/verify','POST');openLayer('restoreLayer','Restaurer une sauvegarde','<div class="notice error">Cette opération remplace la base actuelle, déconnecte les utilisateurs et désactive les workflows et planifications. Une sauvegarde de sécurité sera créée.</div><p>'+e(v.name)+'</p><p>'+e(v.counts.jobs)+' workflows · '+e(v.counts.users)+' utilisateurs · '+e(v.counts.credentials)+' connexions</p><label class="field"><span>Saisir RESTAURER pour confirmer</span><input id="restoreConfirmation" autocomplete="off"></label><button class="btn danger" data-action="backup-restore-confirm" data-name="'+e(name)+'">Restaurer définitivement</button>');return}if(a==='backup-restore-confirm'){if($('#restoreConfirmation').value!=='RESTAURER')throw Error('Saisir RESTAURER');b.disabled=true;try{await api('/admin/backups/'+encodeURIComponent(b.dataset.name)+'/restore','POST',{confirmation:'RESTAURER'});closeLayer('restoreLayer');toast('Restauration demandée. Reconnectez-vous après le redémarrage.');}finally{b.disabled=false;}return}if(a==='backup-verify'){if(!roleAdmin())return;b.disabled=true;try{const v=await api('/admin/backups/'+encodeURIComponent(b.dataset.name)+'/verify','POST');openLayer('backupVerifyLayer','Vérification de la sauvegarde','<div class="notice"><b>Archive authentifiée et intégrité SQLite validée</b><p>'+e(v.name)+'</p><p>'+e((v.database_bytes/1048576).toFixed(2))+' Mio · '+e(dt(v.verified_at))+'</p></div><div class="table-wrap"><table><tbody>'+Object.entries(v.counts).map(([k,n])=>'<tr><td>'+e(({jobs:'Workflows',users:'Utilisateurs',credentials:'Connexions du coffre',runs:'Exécutions',workflow_versions:'Révisions'})[k]||k)+'</td><td>'+e(n)+'</td></tr>').join('')+'</tbody></table></div><p class="hint">Aucune donnée active modifiée. Ce contrôle ne remplace pas un essai de restauration hors ligne. Consultez la documentation de récupération.</p>');}finally{b.disabled=false;}return}if(a==='backup-schedule-save'){if(!roleAdmin())return;const payload={enabled:$('#backupEnabled').checked,local_time:$('#backupTime').value,timezone:$('#backupZone').value.trim(),retention:Number($('#backupRetention').value)};if(payload.enabled&&!confirm('Activer la sauvegarde quotidienne ? Les anciennes archives automatiques dépassant la rétention seront supprimées après une sauvegarde réussie.'))return;b.disabled=true;try{await api('/admin/backups/schedule','PUT',payload);toast('Planification enregistrée');await hydrateBackups();}finally{b.disabled=false;}return}if(a==='backup-refresh'){await hydrateBackups();return}if(a==='backup-create'){if(!roleAdmin())return;b.disabled=true;try{await api('/admin/backups','POST');toast('Sauvegarde chiffrée créée');await hydrateBackups();}finally{b.disabled=false;}return}if(a==='run-resume'){if(!confirm('Reprendre depuis l’étape en échec ? Vérifiez les effets déjà produits par cette étape. Les étapes réussies ne seront pas rejouées ; les workflows dépendants ne seront pas déclenchés automatiquement.'))return;b.disabled=true;try{const result=await api('/runs/'+id+'/resume','POST',{confirmed:true});await openRun(result.run_id);}finally{b.disabled=false;}return}if(a==='job-versions'){await openWorkflowVersions(id);return}if(a==='job-version-compare'){await compareWorkflowVersion(id,Number(b.dataset.revision));return}if(a==='job-version-restore'){if(!confirm('Restaurer cette version ? Le workflow sera désactivé ; les droits actuels seront conservés.'))return;await api('/jobs/'+id+'/versions/'+Number(b.dataset.revision)+'/restore','POST');closeLayer('workflowVersionsLayer');await refresh();toast('Version restaurée ; workflow désactivé');return}if(a==='overview-tab'){state.dashboardTab=b.dataset.value||'tasks';render();return}
 if(a==='run-cancel'){if(!confirm('Arrêter cette exécution ? Les modifications déjà effectuées ne seront pas annulées. Les opérations distantes peuvent continuer.'))return;b.disabled=true;try{const result=await api('/runs/'+id+'/cancel','POST');toast(result.status==='cancelled'?'Exécution annulée':'Arrêt demandé');await refresh();await openRun(id);}catch(ex){b.disabled=false;throw ex;}return}
 if(a.startsWith('identity-')){await identityAction(a,b,id);return}
 if(a.startsWith('portal-')){await portalAction(a,b,id);return}
 if(a==='console-full'){await loadFullConsole(b);return}
 if(['matrix-format','matrix-emoji','matrix-template','matrix-links','matrix-variable'].includes(a)){matrixInsert(a,b.dataset.value);return}
 if(a==='matrix-preview'){await previewMatrix();return}
 if(a==='graph-zoom-in'){graphZoomTo((state.graphZoom||1)*1.25);return}
 if(a==='graph-zoom-out'){graphZoomTo((state.graphZoom||1)/1.25);return}
 if(a==='graph-zoom-reset'){graphZoomTo(1);return}
 if(a==='graph-fit-width'){graphFit('width');return}
 if(a==='graph-fit-all'){graphFit('all');return}
 if(a==='layer-close'){closeLayer(b.dataset.layer);if(b.dataset.layer==='folderAclPickerLayer'){state.folderAclPicker=null;drawFolderPermissions()}if(b.dataset.layer==='folderPermissionsLayer')state.folderAclDraft=null;return}
 if(a==='ssh-goto-inventory'){closeLayer('credentialTestLayer');closeLayer('credentialLayer');showPage('ssh-inventory');return}
 if(a==='ssh-group-new'){sshGroupForm();return}
 if(a==='ssh-group-edit'){sshGroupForm(id);return}
 if(a==='ssh-server-new'){sshServerForm();return}
 if(a==='ssh-server-edit'){sshServerForm(id);return}
 if(a==='ssh-group-remove'){
  if(!confirm('Supprimer ce groupe SSH ? Les serveurs resteront dans l’inventaire.'))return;
  await api('/ssh/groups/'+id,'DELETE');
  toast('Groupe supprimé, serveurs conservés');await refresh();return
 }
 if(a==='ssh-server-remove'){
  if(!confirm('Retirer ce serveur de l’inventaire ? Les workflows qui le référencent doivent être modifiés avant suppression.'))return;
  await api('/ssh/servers/'+id,'DELETE');
  toast('Serveur retiré de l’inventaire');await refresh();return
 }
 if(a==='folder-manage'){foldersBrowser();return}
 if(a==='folder-filter'){state.folderFilter=b.dataset.path||'';render();return}
 if(a==='folder-select'){state.folderSelected=b.dataset.path;drawFolderBrowser();return}
 if(a==='folder-use'){if(state.editor){state.editor.folder=state.folderSelected;closeLayer('folderLayer');renderEditor()}else{state.folderFilter=state.folderSelected;closeLayer('folderLayer');render()}return}
 if(a==='folder-remove'){
  const path=state.folderSelected;if(!confirm('Supprimer '+path+' et ses sous-dossiers ? Les workflows seront déplacés, jamais supprimés.'))return;
  const r=await api('/folders?path='+encodeURIComponent(path),'DELETE');
  state.folderSelected=r.moved_to;state.folderFilter='';if(state.editor&&state.editor.folder.startsWith(path))state.editor.folder=r.moved_to;
  await reloadFolders();drawFolderBrowser();render();toast('Dossier supprimé, workflows conservés');return
 }
 if(a==='credential-browser'){openCredentialBrowser(b.dataset.field);return}
 if(a==='credential-clear'){captureEditor();state.editor.steps_json[state.selectedStep].config[b.dataset.field]='';renderEditor();return}
 if(a==='credential-select'){credentialSelected(id);return}
 if(a==='credential-new'){state.credentialAction='new';state.pickerCredentialId=null;drawCredentialBrowser();return}
 if(a==='credential-list'){state.credentialAction='';state.pickerCredentialId=null;drawCredentialBrowser();return}
 if(a==='credential-edit'){if(!document.getElementById('credentialLayer'))openCredentialBrowser();state.pickerCredentialId=id;state.credentialAction='edit';drawCredentialBrowser();return}
 if(a==='credential-clone'){if(!document.getElementById('credentialLayer'))openCredentialBrowser();state.pickerCredentialId=id;state.credentialAction='clone';drawCredentialBrowser();return}
 if(a==='credential-test'){openCredentialTestWizard(id);return}
 if(a==='ssh-hostkey-inspect'){await inspectSSHHostKey();return}
 if(a==='ssh-hostkey-approve'){await approveSSHHostKey();return}
 if(a==='credential-remove'){if(!confirm('Supprimer définitivement cette connexion ? Une connexion utilisée par un workflow ne pourra pas être supprimée.'))return;await api('/credentials/'+id,'DELETE');await reloadCredentials();drawCredentialBrowser();if(state.page==='vault')render();toast('Connexion supprimée');return}
 if(a==='group-browser'){await openGroupBrowser(b.dataset.role);return}
 if(a==='group-toggle'){const arr=state.editor.acl_json[state.groupRole]||[],group=b.dataset.name.toLowerCase();state.editor.acl_json[state.groupRole]=arr.includes(group)?arr.filter(x=>x!==group):[...arr,group];drawGroupBrowser();return}
 if(a==='group-done'){closeLayer('groupLayer');renderEditor();return}
 if(a==='sso-group-add'||a==='sso-group-remove'){
  if(!roleAdmin())return;
  ssoGroupChange(b.closest('[data-sso-group]'),a==='sso-group-remove'?b.dataset.value:undefined);return;
 }
 if(a==='sso-save'||a==='sso-test'){
  if(!roleAdmin())return;
  b.disabled=true;
  try{
   if(a==='sso-test'){await api('/admin/sso/test','POST');toast('Découverte OIDC réussie');}
   else{
    const root=$('#ssoSettings'),data={};
    for(const field of $$('[data-sso-group]',root))if(!ssoGroupChange(field))return;
    for(const k of ['issuer','base_url','client_id','client_secret','groups_claim'])data[k]=root.querySelector('[name="'+k+'"]').value.trim();
    for(const k of ['admin_group','operator_group','viewer_group'])data[k]=JSON.parse(root.querySelector('[name="'+k+'"]').value);
    for(const k of ['enabled','link_ldap'])data[k]=root.querySelector('[name="'+k+'"]').checked;
    if(!confirm('Enregistrer la configuration SSO et révoquer les sessions SSO existantes ?'))return;
    await api('/admin/sso','PUT',data);toast('Configuration SSO enregistrée');await hydrateSSO();
   }
  }finally{b.disabled=false;}
  return;
 }
 if(a==='ldap-ca-import'){
  const file=document.getElementById('ldapCAImportFile')?.files?.[0];
  if(!file)return toast('Sélectionner un certificat CA (.crt, .cer, .der ou .pem)',false);
  if(file.size>131072)return toast('Certificat trop volumineux (128 Kio maximum)',false);
  const original=b.textContent;b.disabled=true;b.textContent='Import en cours…';
  try{
   const bytes=new Uint8Array(await file.arrayBuffer());
   if(!bytes.length)throw Error('Fichier certificat vide');
   const textValue=new TextDecoder('utf-8',{fatal:false}).decode(bytes);
   let payload;
   if(textValue.includes('-----BEGIN CERTIFICATE-----')){
    payload={pem:textValue};
   }else{
    // Encode binary DER without large apply() arguments or Unicode corruption.
    let binary='';
    for(let i=0;i<bytes.length;i+=8192){
     binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
    }
    payload={der_base64:btoa(binary)};
   }
   const result=await api('/admin/ldap/ca','POST',payload);
   const input=document.querySelector('#ldapAdminForm [name="ca_cert"]');
   if(input)input.value=result.path;
   const bypass=document.querySelector('#ldapAdminForm [name="skip_cert_verification"]');
   if(bypass)bypass.checked=false;
   toast(result.certificate_count+' certificat(s) CA importé(s).'+(result.ignored_non_ca_count?' '+result.ignored_non_ca_count+' certificat(s) serveur ignoré(s).':'')+' Enregistrer la configuration LDAP.');
   const output=document.getElementById('ldapTestResult');
   if(output)output.innerHTML='<div class="notice"><strong>CA importée</strong> : '+e(result.certificate_count)+' certificat(s) de confiance'
     +(result.ignored_non_ca_count?' · '+e(result.ignored_non_ca_count)+' certificat(s) serveur ignoré(s)':'')
     +'<p class="hint">'+(result.ca_subjects||[]).map(e).join(' · ')+'</p>'
     +'<strong>Vérification TLS réactivée dans le formulaire.</strong> Enregistrer la configuration puis tester LDAP.</div>';
  }catch(ex){toast(ex.message,false)}
  finally{b.disabled=false;b.textContent=original}
  return
 }
 if(a==='ldap-test'){
  const data=readLDAPForm(),target=document.getElementById('ldapTestResult');
  if(target)target.textContent='Test LDAP en cours…';
  try{const result=await api('/admin/ldap/test','POST',data);
   if(target)target.innerHTML='<span class="status success">Test réussi</span> '+e(result.message)+' · '+result.group_sample_count+' groupe(s) échantillonnés'+(result.user_tested?' · Utilisateur '+(result.user_found?'trouvé':'introuvable'):'');
  }catch(ex){if(target)target.innerHTML='<div class="notice error">'+e(ex.message)+'</div>'}return
 }
 if(a==='page'){clearDeepLink();showPage(b.dataset.page);return}if(a==='agent-deploy-form'){agentDeployForm();return}
 if(a==='agent-deploy-bulk-form'){agentBulkDeployForm();return}
 if(a==='agent-update'){openAgentUpdateForm([id]);return}
 if(a==='agent-update-all'){
   const versions=state.agentUpdates?.available_versions||{};
   const ids=(state.agents||[]).filter(x=>x.status==='online'&&agentVersionOutdated(x.version,versions[x.platform])).map(x=>x.id);
   openAgentUpdateForm(ids);return
 }
 if(a==='agent-batch-refresh'){await refresh();return}
 if(a==='agent-batch-clean'){
  if(!confirm('Supprimer les anciens lots terminés ? Les lots actifs et le journal d’audit seront conservés.'))return;
  try{
   const result=await api('/agents/deploy/batches/cleanup','POST',{});
   state.agentDeployBatches=(await api('/agents/deploy/batches')).items;
   const panel=document.getElementById('agentBatchList');if(panel)panel.innerHTML=agentBatchPanel();
   toast(result.removed+' lot(s) terminés nettoyé(s)');
  }catch(ex){toast(ex.message,false)}
  return;
 }
 if(a==='agent-bulk-add-group'){
  const sel=document.getElementById('agentBulkInventoryGroup');
  const group=(state.sshInventory.groups||[]).find(g=>String(g.id)===sel?.value);
  if(!group)return toast('Sélectionner un groupe de serveurs',false);
  const area=document.querySelector('#agentBulkDeployForm [name="targets"]');
  if(!area)return;
  const targets=(state.sshInventory.servers||[]).filter(h=>group.server_ids.includes(h.id))
   .map(x=>x.fqdn+(x.port===22?'':':'+x.port));
  const lines=new Set([...area.value.split(/[\r\n,]+/).map(x=>x.trim()).filter(Boolean),...targets]);
  area.value=[...lines].join('\n');
  toast(targets.length+' serveur(s) ajoutés');return
 }if(a==='agent-modules'){openAgentModulesForm(id);return}
 if(a==='agent-uninstall'){openAgentUninstallForm(id);return}
 if(a==='agent-enroll-form'){agentEnrollForm();return}if(a==='agent-revoke'){if(!confirm('Révoquer cet agent et ses tâches ?'))return;await api('/agents/'+id+'/revoke','POST');toast('Agent révoqué');await refresh();return}if(a==='agent-settings-open'){closeModal();showPage('agents');document.querySelector('#agentConnectionSettingsForm input[name="controller_url"]')?.focus();return}
 if(a==='fleet-open'){await openClusterAgentWizard(id);return}
 if(a==='fleet-preview-refresh'){
   const form=document.getElementById('proxmoxFleetGroupForm');
   await openClusterAgentWizard(id,String(form?.elements.namedItem('domain_suffix')?.value||'').trim());return
 }
 if(a==='fleet-ssh-key'){await inspectClusterSSHKey(b);return}
 if(a==='agents-status-refresh'||a==='agent-status-refresh'){
  state.agentUpdates=await api('/agents/updates');
  state.agents=(await api('/agents')).items;
  render();
  toast('Derniers états enregistrés rechargés ; le prochain heartbeat de chaque agent arrivera automatiquement.');
  return;
 }
 if(a==='audit-refresh'){
   state.auditSearch=document.getElementById('auditSearch')?.value||'';
   state.auditCategory=document.getElementById('auditCategory')?.value||'all';
   hydrateAdmins();return;
  }
  if(a==='new-datacenter'){openDatacenterForm();return}if(a==='edit-datacenter'){openDatacenterForm(id);return}if(a==='test-datacenter'){const result=await api('/datacenters/'+id+'/test');modal('Diagnostic Proxmox · #'+id,'<div class="notice">'+e(result.message)+'</div>'+(result.checks||[]).map(v=>'<p><b>'+e(v.name)+'</b> : '+e(v.detail)+'</p>').join(''),'<button class="btn primary" data-action="modal-close">Fermer</button>');return}if(a==='discover-datacenter'){const result=await api('/datacenters/'+id+'/discover');openProxmoxDiscovery(id,result);return}
 if(a==='proxmox-discovery-prev'||a==='proxmox-discovery-next'){
   if(state.proxmoxDiscovery){state.proxmoxDiscovery.page+=a==='proxmox-discovery-next'?1:-1;renderProxmoxDiscoveryResults();}
   return
 }
 if(a==='proxmox-discovery-refresh'){
   if(!state.proxmoxDiscovery)return;
   const targetId=state.proxmoxDiscovery.dcId;
   const result=await api('/datacenters/'+targetId+'/discover');
   openProxmoxDiscovery(targetId,result);return
 }if(a==='delete-datacenter'){if(!confirm('Supprimer ce datacenter ?'))return;await api('/datacenters/'+id,'DELETE');toast('Datacenter supprimé');await refresh();return}if(a==='filter'){state.filter=b.dataset.value;render();return}if(a==='create'){openEditor();return}if(a==='edit'){openEditor(id);return}if(a==='clone'){openEditor(id,true);return}if(a==='webhook'){await webhookManager(id);return}if(a==='rotate-webhook'){await rotateWebhook(id);return}if(a==='disable-webhook'){await disableWebhook(id);return}if(a==='modal-close'){closeModal();return}if(a==='run-job'){await runJob(id);return}if(a==='run-detail'){await openRun(id);return}if(a==='new-credential'){openCredentialBrowser(null,'new');return}if(a==='save-job'){await saveEditor();return}if(a==='select-step'){captureEditor();state.selectedStep=Number(b.dataset.index);renderEditor();return}if(a==='add-failure-step'){
  captureEditor();
  const step=state.editor.steps_json[state.selectedStep];
  const next=addStep();
  next.name='Si échec · '+step.name.slice(0,35);
  next.on_success=step.on_failure&&step.on_failure!=='FAIL'&&step.on_failure!=='END'?
     step.on_failure:'FAIL';
  step.on_failure=next.id;
  state.editor.steps_json.push(next);
  state.selectedStep=state.editor.steps_json.length-1;
  renderEditor();
  toast('Étape liée à la branche d’échec');return
 }
 if(a==='add-success-step'){captureEditor();const arr=state.editor.steps_json,step=arr[state.selectedStep],next=addStep();next.name='Si réussite · '+step.name.slice(0,35);next.on_success=step.on_success||arr.slice(state.selectedStep+1).find(x=>!arr.some(y=>y.on_failure===x.id))?.id||'END';step.on_success=next.id;arr.push(next);state.selectedStep=arr.length-1;renderEditor();return}if(a==='add-step'){captureEditor();state.editor.steps_json.push(addStep());state.selectedStep=state.editor.steps_json.length-1;renderEditor();return}if(a==='step-up'||a==='step-down'){captureEditor();const arr=state.editor.steps_json,i=state.selectedStep,j=i+(a==='step-up'?-1:1);if(j>=0&&j<arr.length){[arr[i],arr[j]]=[arr[j],arr[i]];state.selectedStep=j}renderEditor();return}if(a==='delete-step'){captureEditor();if(state.editor.steps_json.length<=1)return toast('Un workflow doit conserver une étape dans cet éditeur',false);const removed=state.editor.steps_json.splice(state.selectedStep,1)[0];state.editor.steps_json.forEach(x=>{for(const edge of ['on_success','on_failure'])if(x[edge]===removed.id)x[edge]=''});state.selectedStep=Math.min(state.selectedStep,state.editor.steps_json.length-1);renderEditor();return}if(a==='delete-job'){if(!confirm('Supprimer définitivement ce workflow ? Son historique sera conservé.'))return;await api('/jobs/'+id,'DELETE');closeModal();toast('Workflow supprimé');await refresh();showPage('jobs');return}if(a==='delete-credential'){if(!confirm('Supprimer ce secret ? Les workflows qui l’utilisent ne pourront plus s’authentifier.'))return;await api('/credentials/'+id,'DELETE');toast('Secret supprimé');await refresh();return}if(a==='run-stat'){
 Object.assign(runFilters,{q:'',status:b.dataset.value||'',trigger:'',archive:'current',sort:'date_desc',page:1});
 showPage('runs');return;
 }
 if(a==='run-archive'||a==='run-restore'){
  if(!roleAdmin())return;
  const action=a==='run-archive'?'archive':'restore';
  const scope={action,status:runFilters.status,trigger:runFilters.trigger,q:runFilters.q};
  if(['active','queued','running','cancelling'].includes(scope.status))return toast('Choisir un filtre d’exécutions terminées ou Tous',false);
  b.disabled=true;
  try{
   const preview=await api('/admin/runs/archive','POST',{...scope,preview:true});
   if(!preview.count)return toast('Aucune exécution terminée correspondante');
   const label=action==='archive'?'Archiver':'Restaurer';
   if(!confirm(label+' '+preview.count+' exécution(s) terminée(s) correspondant aux filtres appliqués, sur toutes les pages ? Les logs et workflows sont conservés.'))return;
   const result=await api('/admin/runs/archive','POST',{...scope,max_id:preview.max_id,expected_count:preview.count});
   toast(result.count+' exécution(s) '+(action==='archive'?'archivée(s)':'restaurée(s)'));
   runFilters.archive=action==='archive'?'current':'archived';runFilters.page=1;
   await refresh();
  }finally{b.disabled=false;}
  return;
 }
 if(a==='run-filter'||a==='run-reset'){
 if(a==='run-reset'){Object.assign(runFilters,{q:'',status:'',trigger:'',sort:'date_desc',archive:'current',page:1})}
 else{for(const key of ['q','status','trigger','sort','archive','page_size']){const el=document.querySelector('[name="run_'+key+'"]');if(el)runFilters[key]=key==='page_size'?Number(el.value):el.value}runFilters.page=1;localStorage.setItem(runPreferencesKey(),String(runFilters.page_size))}
 await loadRunPage();return
 }if(a==='run-prev'||a==='run-next'){runFilters.page=Math.max(1,Math.min(runPage.pages,runPage.page+(a==='run-next'?1:-1)));await loadRunPage();return}if(a==='refresh'){await refresh();return }if(a==='update-channel'){
  const branch=$('#updateChannel').value;
  if(!confirm('Suivre le canal '+(branch==='main'?'Production':'Développement')+' ? Aucun déploiement automatique.'))return;
  await api('/updates/channel','PUT',{branch});toast('Canal enregistré ; vérification demandée');await hydrateAdmins();return;
 }if(a==='update-request'){
  if(b.dataset.value==='apply'&&!confirm('Installer le dernier commit de la branche Git AUTORISÉE puis redémarrer les services ? Une sauvegarde SQLite est créée mais toutes les migrations ne sont pas nécessairement réversibles.'))return;
  b.disabled=true;
  try{await api('/updates/request','POST',{action:b.dataset.value});}finally{b.disabled=false;}
  toast(b.dataset.value==='preflight'?'Simulation demandée : aucune installation ne sera effectuée':'Demande envoyée au service de maintenance');
  hydrateAdmins();return
 }if(a==='refresh-updates'){hydrateAdmins();return}}catch(ex){toast(ex.message,false)}}
async function handleSubmit(ev){
 if(ev.target.id==='agentConnectionSettingsForm'){
  ev.preventDefault();
  const f=new FormData(ev.target);
  const input=ev.target.querySelector('button[type="submit"]');
  if(input)input.disabled=true;
  try{
   const result=await api('/admin/agent-settings','PUT',{
    controller_url:String(f.get('controller_url')||'').trim()
   });
   state.agentSettings=result;
   toast('URL HTTPS des agents enregistrée. Les prochains déploiements utiliseront '+result.controller_url);
   render();
  }catch(ex){toast(ex.message,false);if(input)input.disabled=false}
  return
 }

 if(ev.target.id==='proxmoxFleetGroupForm'){
  ev.preventDefault();
  const form=ev.target,f=new FormData(form),dcId=Number(form.dataset.id);
  const button=form.querySelector('[type="submit"]');if(button)button.disabled=true;
  try{
   const selected=f.getAll('fleet_node').map(String);
   if(!selected.length)throw Error('Sélectionner au moins un nœud pour le groupe.');
   const result=await api('/datacenters/'+dcId+'/ssh-group','POST',{
    domain_suffix:String(f.get('domain_suffix')||'').trim(),nodes:selected
   });
   state.sshInventory=await api('/ssh/inventory');
   toast('Groupe SSH #'+result.group_id+' lié au cluster · '+result.count+' nœud(s)');
   await openClusterAgentWizard(dcId,String(f.get('domain_suffix')||'').trim());
  }catch(ex){toast(ex.message,false);if(button)button.disabled=false}
  return
 }
 if(ev.target.id==='proxmoxFleetDeployForm'){
  ev.preventDefault();
  const form=ev.target,f=new FormData(form),dcId=Number(form.dataset.id);
  const fleet=state.proxmoxFleet;
  if(!fleet||fleet.datacenter_id!==dcId||!fleet.group_id)return toast('Synchroniser le groupe avant installation.',false);
  const ids=f.getAll('fleet_server').map(Number);
  if(!ids.length)return toast('Sélectionner les nœuds à équiper.',false);
  if(!f.get('credential_id'))return toast('Choisir une clé SSH du coffre.',false);
  if(!state.agentSettings?.configured)return toast('Configurer d’abord l’URL HTTPS des agents depuis Agents → Paramètres.',false);
  if(!f.has('approved'))return toast('Confirmer explicitement le déploiement.',false);
    if(!confirm('Installer l’agent unique OrigamiTasks sur '+ids.length+' nœud(s) du cluster '+fleet.datacenter+' ?')){
   return
  }
  const button=form.querySelector('[type="submit"]');if(button)button.disabled=true;
  try{
   const result=await api('/datacenters/'+dcId+'/agents/deploy','POST',{
    group_id:fleet.group_id,server_ids:ids,
    credential_id:Number(f.get('credential_id')),
    enable_proxmox:f.has('enable_proxmox'),
    approved:true
   });
   closeModal();
   toast('Lot #'+result.batch_id+' lancé : '+result.total+' nœud(s).');
   await refresh();showPage('agents');
  }catch(ex){toast(ex.message,false);if(button)button.disabled=false}
  return
 }

 if(ev.target.id==='agentModulesForm'){
  ev.preventDefault();
  const f=new FormData(ev.target),id=Number(ev.target.dataset.id);
  const body={standard:true,proxmox:f.has('proxmox')};
  const btn=ev.target.querySelector('[type="submit"]');
  if(btn)btn.disabled=true;
  try{
   const result=await api('/agents/'+id+'/modules','PUT',body);
   closeModal();toast('Modules enregistrés · révision '+result.revision+' ; attente du prochain heartbeat');
   await refresh();
  }catch(ex){toast(ex.message,false);if(btn)btn.disabled=false}
  return;
 }

 if(ev.target.id==='agentUninstallForm'){
  ev.preventDefault();
  const f=new FormData(ev.target),agentId=Number(ev.target.dataset.id);
  const agent=(state.agents||[]).find(x=>x.id===agentId);
  if(!agent||String(f.get('uninstall_confirmation')||'')!==agent.name)
   return toast('Saisir le nom exact de l’agent pour confirmer',false);
  if(!f.has('uninstall_approved'))return toast('Confirmer explicitement la désinstallation',false);
  const host=String(f.get('uninstall_host')||'').trim();
  if(!confirm('Désinstaller réellement '+agent.name+' de '+host+' ? Cette opération arrête son service et révoque son token.'))
   return;
  const button=ev.target.querySelector('[type="submit"]');
  if(button)button.disabled=true;
  try{
   await api('/agents/'+agentId+'/uninstall','POST',{
    host,port:Number(f.get('uninstall_port')||22),
    credential_id:Number(f.get('uninstall_credential')||0),
    installed_controller_url:String(f.get('installed_controller_url')||'').trim(),approved:true
   });
   closeModal();toast('Agent désinstallé sur la cible et token révoqué');
   await refresh();
  }catch(ex){toast(ex.message,false);if(button)button.disabled=false}
  return
 }

 if(ev.target.id==='sshGroupForm'){
  ev.preventDefault();
  const f=new FormData(ev.target),id=Number(ev.target.dataset.id),name=String(f.get('name')||'').trim();
  if(!name)return toast('Renseigner un nom de groupe',false);
  const payload={name,description:String(f.get('description')||'').trim()};
  if(ev.target.dataset.managed!=='1')payload.servers=String(f.get('servers')||'').split(/[\r\n,]+/).map(x=>x.trim()).filter(Boolean);
  try{
   await api(id?'/ssh/groups/'+id:'/ssh/groups',id?'PUT':'POST',payload);
   closeLayer('sshInventoryLayer');toast('Groupe SSH enregistré');await refresh();
  }catch(ex){toast(ex.message,false)}return
 }
 if(ev.target.id==='sshServerForm'){
  ev.preventDefault();
  const f=new FormData(ev.target),id=Number(ev.target.dataset.id);
  const payload={fqdn:String(f.get('fqdn')||'').trim(),port:Number(f.get('port')||22),
                 label:String(f.get('label')||'').trim(),
                 group_ids:f.getAll('group_id').map(Number)};
  try{
   await api(id?'/ssh/servers/'+id:'/ssh/servers',id?'PUT':'POST',payload);
   closeLayer('sshInventoryLayer');toast('Serveur SSH enregistré');await refresh();
  }catch(ex){toast(ex.message,false)}return
 }

 if(ev.target.id==='credentialTestForm'){ev.preventDefault();await submitCredentialTest(ev.target);return}

 if(ev.target.id==='ldapAdminForm'){ev.preventDefault();
  try{const data=readLDAPForm();await api('/admin/ldap','PUT',data.settings);toast('Configuration LDAP enregistrée');await hydrateLDAP()}
  catch(ex){toast(ex.message,false)}return
 }
 
 if(ev.target.id==='credentialManageForm'){
  ev.preventDefault();
  const f=new FormData(ev.target),action=state.credentialAction,id=state.pickerCredentialId,kind=String(f.get('kind')||state.credentials.find(c=>c.id===id)?.kind||'generic');
  try{
   let result;
   if(action==='clone')result=await api('/credentials/'+id+'/clone','POST',{name:f.get('name')});
   else{
    const payload={};
    for(const [key,label,typ] of (connectionSchemas[kind]||connectionSchemas.generic)){
      if(typ==='checkbox'){payload[key]=f.has(key);continue}
      const value=String(f.get(key)??'').trim();
      if(!value)continue;
      payload[key]=typ==='number'?Number(value):value;
    }
    if(kind==='proxmox'&&f.get('proxmox_ca_file')?.size){const ca=await registerProxmoxCA(f.get('proxmox_ca_file'));payload.ca_cert=ca.id;}
    result=await api(action==='edit'?'/credentials/'+id:'/credentials',action==='edit'?'PUT':'POST',
                     {name:f.get('name'),kind,payload});
   }
   await reloadCredentials();toast('Connexion sécurisée enregistrée');
   if(state.editor&&state.pickerField&&result?.id)credentialSelected(result.id);
   else{state.credentialAction='';state.pickerCredentialId=null;drawCredentialBrowser();if(state.page==='vault')render()}
  }catch(ex){toast(ex.message,false)}
  return
 }
 if(ev.target.id==='folderCreateForm'){
  ev.preventDefault();const f=new FormData(ev.target);
  try{const r=await api('/folders','POST',{parent:f.get('parent'),name:f.get('name')});state.folderSelected=r.path;await reloadFolders();drawFolderBrowser();toast('Dossier créé')}catch(ex){toast(ex.message,false)}return
 }
 if(ev.target.id==='folderRenameForm'){
  ev.preventDefault();const f=new FormData(ev.target),old=state.folderSelected;
  try{const r=await api('/folders','PUT',{path:old,name:f.get('name')});state.folderSelected=r.path;
   if(state.editor&&state.editor.folder.startsWith(old))state.editor.folder=r.path+state.editor.folder.slice(old.length);
   if(state.folderFilter.startsWith(old))state.folderFilter=r.path+state.folderFilter.slice(old.length);
   await reloadFolders();drawFolderBrowser();toast('Dossier renommé')}catch(ex){toast(ex.message,false)}return
 }
 if(ev.target.id==='agentEnrollForm'){ev.preventDefault();const f=new FormData(ev.target);try{const r=await api('/agents/enrollments','POST',{name:f.get('name'),platform:f.get('platform'),group:f.get('group')});modal('Jeton agent #'+r.id,'<p class="notice">Copier maintenant : jeton unique expirant dans 15 minutes.</p><div class="field"><span>Identifiant</span><input readonly value="'+e(r.id)+'"></div><div class="field"><span>Jeton</span><textarea readonly>'+e(r.enrollment_token)+'</textarea></div><p class="hint">config.json : {"server":"https://origami.example.org","agent_id":'+r.id+',"enrollment_token":"…"} (droits limités au service).</p>','<button class="btn primary" data-action="modal-close">Fermer</button>');await refresh()}catch(ex){toast(ex.message,false)}return}

 if(ev.target.id==='agentBulkDeployForm'){
  ev.preventDefault();const f=new FormData(ev.target);
  if(!f.has('approved'))return toast('Confirmation requise',false);
  const hosts=String(f.get('targets')||'').split(/[\r\n,]+/).map(x=>x.trim()).filter(Boolean);
  if(!hosts.length||hosts.length>100)return toast('La liste doit contenir entre 1 et 100 FQDN',false);
  if(!f.get('credential_id'))return toast('Choisir une identité SSH du coffre',false);
  const button=ev.target.querySelector('button[type="submit"]');
  if(button)button.disabled=true;
  try{
   const result=await api('/agents/deploy/batch','POST',{
    platform:String(f.get('platform')),credential_id:Number(f.get('credential_id')),
    agent_group:String(f.get('agent_group')||'default'),
    targets:hosts.map(host=>({host})),approved:true
   });
   closeModal();toast('Lot #'+result.batch_id+' accepté : '+result.total+' serveur(s)');
   await refresh();showPage('agents');
  }catch(ex){toast(ex.message,false);if(button)button.disabled=false}
  return
 }
 if(ev.target.id==='agentUpdateForm'){
  ev.preventDefault();const f=new FormData(ev.target);
  const ids=String(f.get('agent_ids')||'').split(',').map(Number);
  if(!f.has('approved'))return toast('Confirmation requise',false);
  try{
   const result=await api('/agents/updates','POST',{agent_ids:ids,credential_id:Number(f.get('credential_id')),approved:true});
   closeModal();state.agentUpdates=await api('/agents/updates');render();
   toast(result.queued+' mise(s) à jour en file');
  }catch(ex){toast(ex.message,false)}return;
 }
 if(ev.target.id==='agentDeployForm'){ev.preventDefault();const f=new FormData(ev.target);if(!f.get('approved'))return toast('Confirmation requise',false);try{const r=await api('/agents/deploy','POST',{name:f.get('name')||f.get('host'),host:f.get('host'),port:Number(f.get('port')||22),platform:f.get('platform'),group:f.get('group'),credential_id:Number(f.get('credential_id')),approved:true});closeModal();toast('Agent #'+r.id+' : installation envoyée');await refresh()}catch(ex){toast(ex.message,false)}return}
 if(ev.target.id==='datacenterForm'){
  ev.preventDefault();
  const f=new FormData(ev.target),id=Number(ev.target.dataset.id)||0;
  const submit=ev.target.querySelector('button[type="submit"]');
  if(submit)submit.disabled=true;
  try{
   const payload={name:String(f.get('dc_name')||'').trim(),
                  kind:String(f.get('dc_kind')||'cluster'),
                  url:String(f.get('dc_url')||'').trim(),
                  ca_cert:String(f.get('dc_ca_cert')||''),
                  skip_tls_verification:f.has('dc_skip_tls')};
   const file=f.get('dc_ca_file');
   if(file&&file.size){
    const ca=await registerProxmoxCA(file);
    payload.ca_cert=ca.id;
   }
   const currentDc=id?(state.datacenters||[]).find(x=>x.id===id):null;
   if(payload.skip_tls_verification&&!currentDc?.skip_tls_verification&&!confirm('La vérification du certificat TLS sera désactivée pour ce serveur ou cluster Proxmox. L’identité du serveur ne pourra plus être authentifiée. Continuer ?')){if(submit)submit.disabled=false;return;}
   if(f.get('dc_auth_mode')==='new'){
    payload.token_username=String(f.get('dc_token_username')||'').trim();
    payload.token_secret=String(f.get('dc_token_secret')||'');
   }else payload.credential_id=Number(f.get('dc_credential')||0);
   await api(id?'/datacenters/'+id:'/datacenters',id?'PUT':'POST',payload);
   closeModal();toast(id?'Serveur / cluster mis à jour':'Serveur / cluster Proxmox ajouté');
   await refresh();showPage('datacenters');
  }catch(ex){toast(ex.message,false);if(submit)submit.disabled=false}
  return
 }if(ev.target.id==='loginForm'){ev.preventDefault();const form=new FormData(ev.target);$('#authError').textContent='';try{await api('/login','POST',{username:form.get('username'),password:form.get('password')});const r=await api('/me');state.user=r.user;$('#auth').hidden=true;$('#application').hidden=false;$('#userAvatar').textContent=initials();$('#adminNav').hidden=!roleAdmin();if(!roleAdmin())$$('.side-admin,.side-admin-only').forEach(x=>x.hidden=true);await refresh();await openStartupLocation()}catch(ex){$('#authError').textContent=ex.message}}else if(ev.target.id==='credentialForm'){ev.preventDefault();const f=new FormData(ev.target);const payload={};for(const k of ['username','password','token','private_key','passphrase'])if(f.get(k)?.trim())payload[k]=f.get(k);try{await api('/credentials','POST',{name:f.get('name'),kind:f.get('kind'),payload});closeModal();toast('Secret chiffré et enregistré');await refresh()}catch(ex){toast(ex.message,false)}}}
function initTheme(){let theme=localStorage.getItem('origami-theme')||'dark';document.body.className='theme-'+theme;$('#themeToggle').innerHTML=uiIcon(['dark','light','cyber'].includes(theme)?theme:'dark')}
function parseDeepLink(hash){
 const match=/^#\/(runs|jobs)\/([1-9]\d{0,14})$/.exec(hash||'');
 return match?{kind:match[1],id:Number(match[2])}:null;
}
function clearDeepLink(){
 if(parseDeepLink(window.location.hash))history.replaceState(null,'','/'+window.location.search);
}
async function openStartupLocation(){
 const target=parseDeepLink(window.location.hash);
 if(!target){showPage('dashboard');return;}
 if(target.kind==='runs'){
  showPage('runs');await openRun(target.id);return;
 }
 showPage('jobs');
 const job=state.jobs.find(j=>j.id===target.id);
 if(!job){toast('Workflow introuvable ou accès refusé',false);return;}
 if(job.permissions.edit){openEditor(job.id);return;}
 const body='<p>'+e(job.description||'Aucune description')+'</p><p class="hint">Dossier : '+e(job.folder)+' · '+(job.enabled?'Actif':'Désactivé')+'</p><h3>Étapes</h3><ol>'+job.steps_json.map(s=>'<li>'+e(s.name)+' · '+e(kindLabel[s.type]||s.type)+'</li>').join('')+'</ol>';
 modal('Workflow #'+job.id+' — '+e(job.name),body,'<button class="btn primary" data-action="modal-close">Fermer</button>',true);
}
async function bootstrap(){document.addEventListener('submit',handleSubmit);
 document.addEventListener('pointerdown',graphPanStart);
 document.addEventListener('pointermove',graphPanMove);
 document.addEventListener('pointerup',graphPanStop);
 document.addEventListener('pointercancel',graphPanStop);
 document.addEventListener('wheel',ev=>{
  if(!ev.ctrlKey||!ev.target.closest('#workflowGraph'))return;
  ev.preventDefault();
  graphZoomTo((state.graphZoom||1)*(ev.deltaY>0?0.9:1.1),ev.clientX,ev.clientY);
 },{passive:false});
try{initTheme();decorateSidebar()}catch(ex){console.error('OrigamiTasks initialisation:',ex)}try{const r=await api('/me');state.user=r.user;$('#auth').hidden=true;$('#application').hidden=false;$('#adminNav').hidden=!roleAdmin();if(!roleAdmin())$$('.side-admin').forEach(x=>x.hidden=true);$('#userAvatar').textContent=initials();await load();await refreshUpdateIndicator();await openStartupLocation()}catch{$('#auth').hidden=false;$('#application').hidden=true}window.addEventListener('hashchange',()=>{if(state.user&&parseDeepLink(window.location.hash))openStartupLocation().catch(ex=>toast(ex.message,false))});document.addEventListener('click',handleClick);document.addEventListener('input',ev=>{
 if(ev.target.id==='identitySearch'){state.identityQuery=ev.target.value;drawIdentities();return;}
 if(ev.target.id==='identityMemberSearch'){identityGroupMembers();return;}
 if(ev.target.id==='portalFormSearch'){state.portalQueries=state.portalQueries||{};state.portalQueries[state.page]=ev.target.value;drawPortalResults();return;}
 if(ev.target.id==='portalPrincipalSearch'){
  const p=state.portalPrincipalPicker;if(!p)return;
  p.query=ev.target.value;clearTimeout(p.timer);
  if(p.kind==='groups'){p.seq++;p.loading=true;p.items=[];drawPortalPrincipalResults();p.timer=setTimeout(()=>searchPortalPrincipals(p),250);}
  else drawPortalPrincipalResults();
  return;
 }
 if(ev.target.matches('[data-console-search]')){updateConsole(ev.target.closest('[data-console]')?.querySelector('[data-console-output]'));return;}
 if(ev.target.name==='cfg_message'){const preview=$('.modal .matrix-preview');if(preview){preview.hidden=true;preview.textContent='';}}
 if(ev.target.id==='credentialSearch'){state.credentialSearch=ev.target.value;filterCredentialRows()}
 if(ev.target.matches('#credentialTestForm [name="manual_host"]')){
  const panel=document.getElementById('sshHostTrustPanel');
  if(panel)panel.innerHTML='';
 }
 if(ev.target.matches('[data-ssh-filter-search]'))sshRefreshPicker(ev.target.closest('[data-ssh-picker]'));
 if(ev.target.id==='sshInventorySearch'){state.sshInventorySearch=ev.target.value;
  $('.ssh-server-row[data-ssh-search]').forEach(row=>row.hidden=!row.dataset.sshSearch.includes(ev.target.value.toLowerCase()));
 }
 if(ev.target.id==='groupSearch'){state.groupQuery=ev.target.value;clearTimeout(state.groupTimer);state.groupTimer=setTimeout(searchGroups,250)}
 if(ev.target.id==='proxmoxResourceSearch'&&state.proxmoxDiscovery){state.proxmoxDiscovery.query=ev.target.value;state.proxmoxDiscovery.page=0;renderProxmoxDiscoveryResults();}
 if(ev.target.id==='proxmoxDcSearch'){const q=ev.target.value.toLowerCase().trim();$$('[data-dc-search]').forEach(card=>card.hidden=!card.dataset.dcSearch.includes(q));}
 if(ev.target.id==='catalogSearch'){const q=ev.target.value.toLowerCase().trim();$$('.catalog-search-item').forEach(card=>card.hidden=!card.dataset.search.includes(q));}});document.addEventListener('change',async ev=>{
 if(ev.target.matches('[data-identity-member]')){const d=state.identityGroupDraft;if(!d)return;const id=Number(ev.target.dataset.identityMember);d.members=ev.target.checked?[...new Set([...d.members,id])]:d.members.filter(x=>x!==id);$('#identityMemberCount').textContent=d.members.length+' membre(s) sélectionné(s)';return;}
 if(ev.target.id==='portalFormStatus'){state.portalStatus=ev.target.value;drawPortalResults();return;}
 if(ev.target.matches('#portalEditor [name="source"],#portalEditor [name="binding"]')){
  const row=ev.target.closest('[data-portal-field]'),idx=$$('[data-portal-field]',$('#portalEditor')).indexOf(row);
  portalCapture();
  const field=state.portalDraft.fields[idx];
  if(field&&field.source==='manual')field.choices=[];
  if(field&&ev.target.name==='binding'&&field.binding==='ansible_limit'){field.source='manual';field.choices=[];field.default='';}
  drawPortalEditor();return;
 }
 if(ev.target.matches('#portalEditor [name="job_id"]')){portalCapture();state.portalDraft.fields=[];drawPortalEditor();return;}
 if(ev.target.name==='cfg_message_format'){updateMatrixMode();return}
 if(ev.target.matches('[data-ssh-filter-group]'))sshRefreshPicker(ev.target.closest('[data-ssh-picker]'));
 if(ev.target.id==='sshInventoryGroupFilter'){state.sshInventoryGroupFilter=ev.target.value;render();}
 if(ev.target.closest('#credentialTestForm')){
   if(ev.target.matches('[name="ssh_target_mode"],[name="manual_host"],[name="manual_port"],[name="server_id"],[data-ssh-filter-group]')){
    const panel=document.getElementById('sshHostTrustPanel');
    if(panel)panel.innerHTML='';
   }
   updateCredentialTestVisibility();
  }
 if(ev.target.name==='kind'&&ev.target.closest('#credentialManageForm')){
  document.getElementById('credentialProfile').innerHTML=credentialProfileFields(ev.target.value);
  smtpAuthFieldsVisibility();
 }
 if(ev.target.id==='sshPrivateKeyFile'){
  const file=ev.target.files?.[0],textarea=ev.target.closest('form')?.elements.namedItem('private_key');
  if(!file||!textarea)return;
  if(file.size>24576){toast('Clé privée trop volumineuse (24 Kio max.)',false);ev.target.value='';return}
  try{
   const raw=new Uint8Array(await file.arrayBuffer());
   const content=new TextDecoder('utf-8',{fatal:true}).decode(raw);
   if(!content.includes('-----BEGIN ')||!content.includes('PRIVATE KEY-----'))
    throw Error('Ce fichier ne contient pas une clé privée OpenSSH/PEM');
   textarea.value=content;
   toast('Fichier de clé privée chargé localement ; enregistrer le coffre pour le conserver');
  }catch(ex){toast(ex.message||'Clé SSH illisible',false)}
 }
 if(ev.target.name==='auth'&&ev.target.closest('#credentialManageForm'))smtpAuthFieldsVisibility();
 if(ev.target.name==='tls_mode'&&ev.target.closest('#credentialManageForm')&&ev.target.closest('form').elements.namedItem('kind')?.value==='smtp'){
  const port=ev.target.closest('form').elements.namedItem('port');
  if(port&&['25','465','587'].includes(port.value))port.value=ev.target.value==='ssl'?465:ev.target.value==='none'?25:587;
 }
 if(ev.target.name==='cfg_connection_mode'&&state.editor){captureEditor();renderEditor();return}
 if(ev.target.name==='job_interval_preset'){applySchedulePreset();return}
 if(['proxmoxResourceType','proxmoxResourceSort','proxmoxResourceDirection'].includes(ev.target.id)&&state.proxmoxDiscovery){
  const d=state.proxmoxDiscovery;
  d.type=document.getElementById('proxmoxResourceType').value;
  d.sort=document.getElementById('proxmoxResourceSort').value;
  d.descending=document.getElementById('proxmoxResourceDirection').value==='desc';
  d.page=0;renderProxmoxDiscoveryResults();
 }
 if(ev.target.name==='dc_auth_mode'&&ev.target.closest('#datacenterForm'))updateProxmoxAuthFields();if(ev.target.name==='job_schedule_mode')showScheduleMode();if(ev.target.name==='step_type'&&state.editor){const s=state.editor.steps_json[state.selectedStep];const newType=ev.target.value;if(s.type!==newType){captureEditor();s.config=CONNECTION_STEP_TYPES[newType]?{connection_mode:'vault'}:{};s.type=newType;renderEditor()}}});$('#themeToggle').addEventListener('click',()=>{const themes=['dark','light','cyber'],current=document.body.className.replace('theme-',''),next=themes[(themes.indexOf(current)+1)%themes.length];localStorage.setItem('origami-theme',next);initTheme()});$('#logoutBtn').addEventListener('click',async()=>{try{await api('/logout','POST')}catch{}state.user=null;$('#application').hidden=true;$('#auth').hidden=false;$('#loginForm').reset();clearDeepLink();window.location.replace('/')});$('#globalSearch').addEventListener('input',ev=>{state.query=ev.target.value;if(state.page!=='jobs'&&state.query)showPage('jobs');else if(state.page==='jobs')render()});$('#menuToggle').addEventListener('click',()=>$('.sidebar').classList.toggle('visible'));document.addEventListener('keydown',ev=>{if((ev.ctrlKey||ev.metaKey)&&ev.key.toLowerCase()==='k'){ev.preventDefault();$('#globalSearch').focus()}if(ev.key==='Escape'&&document.getElementById('groupLayer')){closeLayer('groupLayer');renderEditor()}else if(ev.key==='Escape'&&document.getElementById('credentialLayer'))closeLayer('credentialLayer');else if(ev.key==='Escape'&&document.getElementById('folderLayer'))closeLayer('folderLayer');else if(ev.key==='Escape'&&$('.modal-overlay'))closeModal()});setInterval(refreshUpdateIndicator,30000);setInterval(async()=>{if(!state.user||$('.modal-overlay'))return;if(['dashboard','runs','jobs'].includes(state.page)){try{await refresh()}catch{}}},7000)}
bootstrap();
