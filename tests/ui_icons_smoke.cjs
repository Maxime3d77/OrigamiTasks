const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync('static/app.js','utf8');
const html=fs.readFileSync('static/index.html','utf8');
const start=source.indexOf('const sidebarIcons=');
const end=source.indexOf('function decorateSidebar()',start);
const context=vm.createContext({});
vm.runInContext(source.slice(start,end)+';this.getIcon=uiIcon;',context);
for(const match of html.matchAll(/class="nav-item[^"]*" data-page="([^"]+)"/g)){assert.match(context.getIcon(match[1]),/<svg/);assert.match(context.getIcon(match[1]),/aria-hidden="true"/);}
assert.equal(context.getIcon('unknown'),'');
