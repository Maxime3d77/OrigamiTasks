/* Browser-independent login regression: no libraries beyond Node's standard modules. */
'use strict';
const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const path=require('node:path');
const base=path.resolve(__dirname,'..');
const html=fs.readFileSync(path.join(base,'static/index.html'),'utf8');
const script=fs.readFileSync(path.join(base,'static/login.js'),'utf8');

assert.match(html,/<form id="loginForm" method="post" action="\/api\/login"/);
assert(!html.includes('<form id="loginForm"><label>'));
assert(html.indexOf('/assets/login.js')<html.indexOf('/assets/app.js'));


assert(html.includes('id="ssoLoginLink"'));
assert(html.includes('id="standardLoginToggle"'));
{
 const handlers={};
 const form={hidden:true,addEventListener(){},elements:{namedItem:()=>({focus(){}})}};
 const toggle={addEventListener:(name,fn)=>handlers.toggle=fn,setAttribute(){}};
 const link={addEventListener:(name,fn)=>handlers.link=fn};
 const document={getElementById:id=>({loginForm:form,standardLoginToggle:toggle,ssoLoginLink:link}[id]||null)};
 vm.runInNewContext(script,{document,window:{location:{hash:'#/runs/42'}}});
 handlers.toggle();assert.equal(form.hidden,false);
 handlers.toggle();assert.equal(form.hidden,true);
 handlers.link();assert.equal(link.href,'/api/auth/sso/start?next=%23%2Fruns%2F42');
}
async function runScenario(response,hash=''){
  let handler,request,navigated, prevented=false,stopped=false, reset=false;
  const error={textContent:''},button={disabled:false};
  const form={
    elements:{namedItem(name){return {value:name==='username'?'admin':'example-not-real-password'}}},
    querySelector(){return button},
    reset(){reset=true},
    addEventListener(type,callback,capture){
      assert.equal(type,'submit');assert.equal(capture,true);handler=callback;
    }
  };
  const document={getElementById(id){return id==='loginForm'?form:id==='authError'?error:null}};
  const fetch=async(url,options)=>{request={url,options};return response};
  const window={location:{hash,replace(url){navigated=url}}};
  vm.runInNewContext(script,{document,fetch,window});
  assert.equal(typeof handler,'function');
  await handler({preventDefault(){prevented=true},stopPropagation(){stopped=true}});
  assert(prevented&&stopped,'default GET submission must be blocked');
  assert.equal(request.url,'/api/login');
  assert.equal(request.options.method,'POST');
  assert.equal(request.options.headers['Content-Type'],'application/json');
  assert.equal(request.options.credentials,'same-origin');
  assert.equal(JSON.parse(request.options.body).username,'admin');
  assert(!request.url.includes('password='));
  assert.equal(button.disabled,false);
  return {navigated,error:error.textContent,reset};
}

(async()=>{
  const success=await runScenario({ok:true,status:200,json:async()=>({user:{role:'admin'}})});
  assert.equal(success.navigated,'/');
  assert(success.reset);
  for(const hash of ['#/runs/123','#/jobs/42']){
    const routed=await runScenario({ok:true,status:200,json:async()=>({})},hash);
    assert.equal(routed.navigated,'/'+hash);
  }
  const rejected=await runScenario({ok:true,status:200,json:async()=>({})},'#/runs/123?token=bad');
  assert.equal(rejected.navigated,'/');
  const failure=await runScenario({ok:false,status:401,json:async()=>({detail:'Identifiants incorrects'})});
  assert.equal(failure.navigated,undefined);
  assert.equal(failure.error,'Identifiants incorrects');

  // Exercise the real SPA deep-link dispatcher without requiring a browser.
  const source=fs.readFileSync(path.join(base,'static/app.js'),'utf8');
  const begin=source.indexOf('function parseDeepLink('), end=source.indexOf('async function bootstrap()',begin);
  assert(begin>=0&&end>begin);
  const calls=[];
  const location={hash:'#/runs/123',search:''};
  const state={jobs:[{id:42,name:'Example',description:'Example',folder:'General',enabled:true,steps_json:[],permissions:{edit:true}},{id:43,name:'Read only',description:'',folder:'General',enabled:true,steps_json:[],permissions:{edit:false}}]};
  const sandbox={window:{location},state,history:{replaceState(){}},showPage:p=>calls.push(['page',p]),openRun:async id=>calls.push(['run',id]),openEditor:id=>calls.push(['edit',id]),modal:title=>calls.push(['modal',title]),toast:msg=>calls.push(['toast',msg]),e:String,kindLabel:{}};
  vm.createContext(sandbox);vm.runInContext(source.slice(begin,end),sandbox);
  await sandbox.openStartupLocation();
  assert.deepEqual(calls.splice(0),[['page','runs'],['run',123]]);
  location.hash='#/jobs/42';await sandbox.openStartupLocation();
  assert.deepEqual(calls.splice(0),[['page','jobs'],['edit',42]]);
  location.hash='#/jobs/43';await sandbox.openStartupLocation();
  assert.deepEqual(calls.splice(0),[['page','jobs'],['modal','Workflow #43 — Read only']]);
  location.hash='#/jobs/99';await sandbox.openStartupLocation();
  assert.deepEqual(calls.splice(0),[['page','jobs'],['toast','Workflow introuvable ou accès refusé']]);
  location.hash='#/runs/123?token=bad';await sandbox.openStartupLocation();
  assert.deepEqual(calls.splice(0),[['page','dashboard']]);

  // Execute the actual notification template button handler.
  const templateBegin=source.indexOf('function matrixInsert(');
  const templateEnd=source.indexOf('async function previewMatrix()',templateBegin);
  assert(templateBegin>=0&&templateEnd>templateBegin);
  const message={value:'old notification',selectionStart:0,selectionEnd:0,focus(){},setRangeText(value,start,end){this.value=this.value.slice(0,start)+value+this.value.slice(end)}};
  let approve=true;
  const composer={ $:selector=>selector.includes('cfg_message')?message:null,confirm:()=>approve,toast:msg=>{throw Error(msg)} };
  vm.createContext(composer);vm.runInContext(source.slice(templateBegin,templateEnd),composer);
  composer.matrixInsert('matrix-template');
  const expected="**{{ job.name }}**\n\n✅ **Exécution terminée**\n**Exécution :** [#{{ run.id }}]({{ run.url }})\n**Statut :** {{ run.status }}\n**Durée :** {{ run.duration }}\n\n🔗 [Logs de l'exécution]({{ run.url }})\n📁 [Lien du workflow]({{ job.url }})";
  assert.equal(message.value,expected);
  composer.matrixInsert('matrix-links');
  assert.equal(message.value,expected,'Adding links to the template must be idempotent');
  composer.matrixInsert('matrix-template','failed');
  assert.equal(message.value,"**{{ job.name }}**\n\n❌ **Échec de l'exécution**\n**Exécution :** [#{{ run.id }}]({{ run.url }})\n**Statut :** {{ run.status }}\n**Durée :** {{ run.duration }}\n\n🔗 [Logs de l'exécution]({{ run.url }})\n📁 [Lien du workflow]({{ job.url }})");
  composer.matrixInsert('matrix-links');
  assert.equal(message.value,"**{{ job.name }}**\n\n❌ **Échec de l'exécution**\n**Exécution :** [#{{ run.id }}]({{ run.url }})\n**Statut :** {{ run.status }}\n**Durée :** {{ run.duration }}\n\n🔗 [Logs de l'exécution]({{ run.url }})\n📁 [Lien du workflow]({{ job.url }})");
  approve=false;message.value='custom message';composer.matrixInsert('matrix-template');
  assert.equal(message.value,'custom message');

  // Folder hierarchy must be correct even if the API sends all roots first.
  const treeStart=source.indexOf('function folderTree(folders)');
  const treeEnd=source.indexOf('function folderPanel()',treeStart);
  assert(treeStart>=0&&treeEnd>treeStart);
  const treeCtx={state:{jobs:[{folder:'Operations/Certificates'}]},e:x=>String(x)};
  vm.createContext(treeCtx);vm.runInContext(source.slice(source.indexOf('const sidebarIcons='),source.indexOf('function decorateSidebar()'))+source.slice(treeStart,treeEnd),treeCtx);
  const folders=['Operations','Test','Operations/Certificates','Operations/Certificates/Archive','Test/Certificates'].map(path=>({path}));
  assert.deepEqual(JSON.parse(JSON.stringify(treeCtx.folderChoices(folders))),[
    ['Operations','Operations'],['Operations/Certificates','Operations / Certificates'],
    ['Operations/Certificates/Archive','Operations / Certificates / Archive'],
    ['Test','Test'],['Test/Certificates','Test / Certificates']]);
  const htmlTree=treeCtx.folderTreeMarkup(folders,'Operations/Certificates','folder-filter',true);
  assert(htmlTree.indexOf('data-path="Operations/Certificates"')<htmlTree.indexOf('data-path="Test"'));
  assert(htmlTree.includes('folder-tree-children'));
  assert(htmlTree.includes('data-path="Operations/Certificates" title="Operations/Certificates" aria-current="true"'));
  // Both connection modes must display all Ansible execution fields.
  const fieldsLine=source.split('\n').find(line=>line.trimStart().startsWith('ansible:[['));
  assert(fieldsLine);
  for(const key of ['workdir','ansible_binary','playbook','inventory','timeout','syntax_check','list_hosts','load_profile']){
    assert(fieldsLine.includes("['"+key+"'"),'Missing Ansible field '+key);
  }
  const cfgStart=source.indexOf('function ansibleMode(cfg)');
  const cfgEnd=source.indexOf('function branches(step)',cfgStart);
  const fields=vm.runInNewContext('({'+fieldsLine+'})');
  const fieldCtx={FIELDS:fields,CONNECTION_STEP_TYPES:{ansible:{manual:['host','port'],vault:['ssh_server_id']}},stepConnectionMode:s=>s.config.connection_mode,connectionModeWidget:()=>'',field:(label,name,value)=>name+'='+value+';',e:String,option:(items,selected)=>items.map(x=>x[0]+':'+(x[0]===selected)).join(','),sshTargetPicker:()=>'',credentialField:()=>''};
  vm.createContext(fieldCtx);vm.runInContext(source.slice(cfgStart,cfgEnd),fieldCtx);
  for(const mode of ['manual','vault']){
    const output=fieldCtx.stepConfigFields({type:'ansible',config:{connection_mode:mode}});
    for(const key of ['workdir','ansible_binary','playbook','inventory','timeout','load_profile'])assert(output.includes('cfg_'+key+'='),mode+' missing '+key);
    assert(output.includes('name="cfg_ansible_mode"'));assert(output.includes('syntax_check:'));
    assert(output.includes('cfg_timeout=60;'));
    if(mode==='manual')assert(output.includes('cfg_port=22;'));
  }

  // Variable picker uses actual step identifiers and inserts at the cursor.
  const varStart=source.indexOf('function matrixVariableItems()');
  const varEnd=source.indexOf('function matrixMessageField(',varStart);
  const vars={state:{editor:{steps_json:[{id:'deploy_1',name:'Deploy',type:'ansible'},{id:'save_1',name:'Save',type:'set_variable',config:{name:'target'}},{id:'notice',name:'Notify',type:'matrix'}]},selectedStep:2},e:String};
  vm.createContext(vars);vm.runInContext(source.slice(varStart,varEnd),vars);
  const variableMarkup=vars.matrixVariableHelp();
  assert(variableMarkup.includes('data-value="run.url"'));
  assert(variableMarkup.includes('data-value="steps.deploy_1.exit_code"'));
  assert(variableMarkup.includes('data-value="var.target"'));
  assert(!variableMarkup.includes('data-value="steps.notice.output"'));
  message.value='Status: ';message.selectionStart=8;message.selectionEnd=8;
  composer.matrixInsert('matrix-variable','run.status');
  assert.equal(message.value,'Status: {{ run.status }}');

  // The graph uses the same implicit success routing as the engine.
  const graphStart=source.indexOf('function graphEdges(steps)');
  const graphEnd=source.indexOf('async function saveEditor()',graphStart);
  const graphCtx={state:{graphZoom:1},kindLabel:{ssh:'SSH',ansible:'Ansible',matrix:'Matrix'},e:String};
  vm.createContext(graphCtx);vm.runInContext(source.slice(graphStart,graphEnd),graphCtx);
  const flow=[
    {id:'git',name:'Git',type:'ssh',on_failure:'git_ko'},
    {id:'deploy',name:'Deploy',type:'ansible',on_failure:'deploy_ko'},
    {id:'git_ko',name:'Git error',type:'matrix',on_success:'FAIL',on_failure:'FAIL'},
    {id:'deploy_ko',name:'Deploy error',type:'matrix',on_success:'FAIL',on_failure:'FAIL'},
    {id:'ok',name:'Success',type:'matrix',on_success:'END',on_failure:'FAIL'}
  ];
  const edges=JSON.parse(JSON.stringify(graphCtx.graphEdges(flow)));
  assert.deepEqual(edges.map(edge=>edge.dest),['deploy','git_ko','ok','deploy_ko','FAIL','FAIL','FAIL','FAIL','END','FAIL']);
  const graph=graphCtx.renderGraph(flow,0);
  assert(graph.includes('OK → #2')&&graph.includes('KO → #3')&&graph.includes('OK → #5')&&graph.includes('KO → #4'));
  const lanes=Array.from(graph.matchAll(/H(\d+) V[\d.]+ H395/g),m=>m[1]);
  assert.equal(lanes.length,4);
  assert.equal(new Set(lanes).size,4);
  assert(graph.includes('Fin en échec'));

  assert.equal(fieldCtx.ansibleMode({check:true,syntax_check:true}),'invalid');
  assert.equal(fieldCtx.ansibleMode({check:true}),'check');
  assert.equal(fieldCtx.ansibleMode({}),'execute');
  const conStart=source.indexOf('function consoleLines(raw)');
  const conEnd=source.indexOf('async function openRun(id)',conStart);
  const conCtx={e:v=>String(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')};
  vm.createContext(conCtx);vm.runInContext(source.slice(conStart,conEnd),conCtx);
  const colored=conCtx.consoleMarkup('\x1b[31mFAILED\x1b[0m <script>\n\x1b[32mok\x1b[0m','failed');
  assert.equal(colored.count,1);assert.equal(colored.total,2);
  assert(colored.html.includes('color:#f87171'));assert(colored.html.includes('&lt;script&gt;'));assert(!colored.html.includes('<script>'));
  assert.equal(conCtx.consoleMarkup('\x1b]8;;https://example.org\x07text\x1b]8;;\x07').html,'text');

  // Stop action matches standard footer buttons; table rows stay compact.
  const cancelStart=source.indexOf('function canCancelRun(r)');
  const cancelEnd=source.indexOf('function runsTable(items)',cancelStart);
  assert(cancelStart>=0&&cancelEnd>cancelStart);
  const cancelCtx={roleAdmin:()=>true,state:{jobs:[]}};
  vm.createContext(cancelCtx);vm.runInContext(source.slice(cancelStart,cancelEnd),cancelCtx);
  const activeRun={id:123,status:'running'};
  assert(cancelCtx.cancelRunButton(activeRun,false).includes('class="btn danger"'));
  assert(cancelCtx.cancelRunButton(activeRun).includes('class="btn danger tiny"'));
  assert.equal(cancelCtx.cancelRunButton({id:123,status:'success'},false),'');
  assert(source.includes('${cancelRunButton(r,false)}'));

  const principalStart=source.indexOf('function portalPrincipalValues(values)');
  const principalEnd=source.indexOf('function portalEditor(id)',principalStart);
  assert(principalStart>=0&&principalEnd>principalStart);
  const principalCtx={e:v=>String(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')};
  vm.createContext(principalCtx);vm.runInContext(source.slice(principalStart,principalEnd),principalCtx);
  assert.deepEqual(Array.from(principalCtx.portalPrincipalValues([' Team ','team','Operator',''])),['team','operator']);
  const principals=[{username:'operator',display_name:'Example User',source:'ldap'},{username:'admin',display_name:'Administrator',source:'local'}];
  assert.equal(principalCtx.portalPrincipalRows('users',principals,'example')[0].key,'operator');
  assert.equal(principalCtx.portalPrincipalRows('users',principals,'admin').length,1);
  assert.equal(principalCtx.portalPrincipalRows('groups',[{name:'Operations',source:'LDAP'}],'oper')[0].key,'Operations');
  const fieldMarkup=principalCtx.portalPrincipalField('groups','Groups',['team','ops']);
  assert(fieldMarkup.includes('type="hidden" name="groups"'));
  assert(fieldMarkup.includes('data-action="portal-principal-open"'));
  assert(fieldMarkup.includes('team')&&fieldMarkup.includes('ops'));
  assert(!principalCtx.portalPrincipalChips(['<script>']).includes('<script>'));

  const portalStart=source.indexOf('function portalSearchText(value)');
  const portalEnd=source.indexOf('function drawPortalResults()',portalStart);
  const portalCtx={};vm.createContext(portalCtx);vm.runInContext(source.slice(portalStart,portalEnd),portalCtx);
  const formItems=[{id:1,name:'Déploiement SSL',description:'Certificates',enabled:true,job_id:12},{id:2,name:'Restart service',enabled:false,job_id:13},{id:3,name:'Backup',enabled:true,stale:true,job_id:14}];
  assert.deepEqual(Array.from(portalCtx.filterPortalForms(formItems,'deploiement ssl'),x=>x.id),[1]);
  assert.deepEqual(Array.from(portalCtx.filterPortalForms(formItems,'certificates'),x=>x.id),[1]);
  assert.deepEqual(Array.from(portalCtx.filterPortalForms(formItems,'',true,'À revalider'),x=>x.id),[3]);
  assert.deepEqual(Array.from(portalCtx.filterPortalForms(formItems,'example job',true,'',[{id:13,name:'Example job'}]),x=>x.id),[2]);
  assert.equal(portalCtx.filterPortalForms(formItems,'nothing').length,0);

  const statStart=source.indexOf('function runStat('),statEnd=source.indexOf('function dashboardTasks()',statStart);
  const statCtx={e:String};vm.createContext(statCtx);vm.runInContext(source.slice(statStart,statEnd),statCtx);
  assert(statCtx.runStat('Errors',3,'History','!', 'errors').includes('data-action="run-stat" data-value="errors"'));
  assert(source.includes("archive:'current',sort:'date_desc',page:1"));
  assert(source.includes('data-action="run-archive"'));
  // Exercise the real SSO hydration and group editor with DOM doubles.
  const ssoStart=source.indexOf('function ssoGroupValues('),ssoEnd=source.indexOf('function ldapPage()',ssoStart);
  const selectorStart=source.indexOf('const $='),selectorEnd=source.indexOf('const e=',selectorStart);
  const entries=['admin_group','operator_group','viewer_group'].map(name=>{
    const hidden={value:JSON.stringify(name==='admin_group'?['/admins']:[])},chips={innerHTML:''},entry={value:'',addEventListener(type,fn){this[type]=fn},closest(){return field}};
    const field={hidden,chips,entry,querySelector(sel){return sel==='input[type="hidden"]'?hidden:sel==='[data-sso-entry]'?entry:chips}};
    return field;
  });
  const host={isConnected:true,innerHTML:'',textContent:'',querySelectorAll(sel){assert.equal(sel,'[data-sso-entry]');return entries.map(f=>f.entry)}};
  const ctx={document:{querySelector:()=>host},roleAdmin:()=>true,api:async()=>({admin_group:['/admins'],operator_group:[],viewer_group:[]}),ldapInput:()=>'',ldapCheck:()=>'',e:String,toast:msg=>{throw Error(msg)}};
  vm.createContext(ctx);vm.runInContext(source.slice(selectorStart,selectorEnd)+source.slice(ssoStart,ssoEnd),ctx);
  await ctx.hydrateSSO();
  assert.equal(host.textContent,'');
  assert(host.innerHTML.includes('/admins'));
  for(const field of entries)assert.equal(typeof field.entry.keydown,'function');
  entries[0].entry.value='/SECOND';
  entries[0].entry.keydown({key:'Enter',preventDefault(){}});
  assert.deepEqual(JSON.parse(entries[0].hidden.value),['/admins','/second']);
  entries[0].entry.value='/second';ctx.ssoGroupChange(entries[0]);
  assert.deepEqual(JSON.parse(entries[0].hidden.value),['/admins','/second']);
  ctx.ssoGroupChange(entries[0],'/admins');
  assert.deepEqual(JSON.parse(entries[0].hidden.value),['/second']);
  // Execute the actual save loop, including pending unsubmitted entries.
  const saveLine=source.split('\n').find(line=>line.includes("for(const field of ")&&line.includes('[data-sso-group]'));
  assert(saveLine);
  entries[1].entry.value='/ops';
  ctx.root={querySelectorAll:()=>entries};
  vm.runInContext('(function(){'+saveLine+'})()',ctx);
  assert.deepEqual(JSON.parse(entries[1].hidden.value),['/ops']);
  console.log('login smoke: secure POST, no GET leakage, success and error paths OK');
})().catch(ex=>{console.error(ex);process.exitCode=1});
