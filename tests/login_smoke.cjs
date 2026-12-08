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
  console.log('login smoke: secure POST, no GET leakage, success and error paths OK');
})().catch(ex=>{console.error(ex);process.exitCode=1});
