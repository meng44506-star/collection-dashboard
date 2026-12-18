const fs=require('fs');
const sent=[];const reg={};
function mkEl(id){return {id:id,classList:{_s:new Set(),contains(c){return this._s.has(c)},add(c){this._s.add(c)},remove(c){this._s.delete(c)}},dataset:{},style:{setProperty(){}},clientWidth:1600,children:[],innerHTML:'',onclick:null,value:'',
 querySelectorAll(){return []},querySelector(){return null},appendChild(c){this.children.push(c)},remove(){},replaceWith(){},insertBefore(){},insertAdjacentHTML(_,h){this.innerHTML+=h},firstElementChild:null,parentNode:null}}
global.$=id=>reg[id]||(reg[id]=mkEl(id));
global.document={body:mkEl('body'),createElement:()=>mkEl(),querySelectorAll:()=>[],querySelector:()=>null};
global.window={parent:{postMessage:m=>sent.push(m)},addEventListener(){},};
global.document.documentElement={attrs:{},setAttribute(k,v){this.attrs[k]=v},removeAttribute(k){delete this.attrs[k]}};global.document.head=mkEl('head');global.document.getElementById=id=>null;
global.MutationObserver=class{observe(){}};
global.setInterval=()=>0;global.setTimeout=(f,ms)=>{if(!ms)Promise.resolve().then(f);return 0};global.clearTimeout=()=>{};
global.esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
global.fmt=n=>String(n);
const went=[];global.go=id=>went.push(id);
global.store={riyad:{},sab:{}};global.gS=b=>store[b].S||(store[b].S={});global.gA=b=>store[b].A||(store[b].A={});
const loaded=[];global.load=(S,rows)=>{loaded.push(rows.length)};
global.QX={tab:'pf',d:{}};global.AN={view:'home'};
global.qLoad=()=>{const c=QX.d[QX.tab];if(c)Object.assign(AN,c);else{AN.rows=null;AN.raw=null}};
global.qSave=()=>{QX.d[QX.tab]={rows:AN.rows,raw:AN.raw,name:AN.name,qs:AN.qs,qi:AN.qi}};
global.anPrep=(k,rows)=>{AN.rows=rows;AN.kind=k};
global.LOGO={riyad:'x',sab:'y'};global.BANKS={riyad:{n:'بنك الرياض'},sab:{n:'بنك ساب'}};
global.rview=null;global.renderTabs=()=>{};global.cur='riyad';global.tab='reports';global.renderPage=()=>{};global.anRender=()=>{};
global.openBank=b=>{};global.openAn=()=>{};
const path=require('path'),zlib=require('zlib');
const HTML=fs.readFileSync(path.join(__dirname,'..','component','index.html'),'utf8');
const gs=HTML.indexOf('/* ================= اتصال اللوحة'),ge=HTML.indexOf('</script>',gs);
const ca=HTML.indexOf('const colTok='),cb=HTML.indexOf('\n',HTML.indexOf('const aliasCol='));
const PRE="const nm=s=>String(s??'').toLowerCase().replace(/[\\s\\u200b-\\u200f]+/g,'').replace(/[–—]/g,'-');const cn=s=>nm(s).replace(/[-_\\/]/g,'');\n";
const code=PRE+HTML.slice(ca,cb)+'\n'+HTML.slice(gs,ge);
const test=`
(async()=>{
 const rows=[];for(let i=1;i<=3000;i++)rows.push(['عميل '+i,1000+i]);const p={b64:zlib.gzipSync(JSON.stringify({columns:['Debitor','Net Amount'],rows:rows})).toString('base64')};
 const P1={banks:['RIB'],isAdmin:true,canRefresh:true,names:{RIB:'بنك الرياض'},logo:'',height:900,
  sets:{RIB:{pf:{state:'done',v:'v1',rows:3000,updated:'t1',ar:'المحفظة',b64:p.b64,warnings:['w']},pay:{state:'running',done:5,total:10,ar:'السدادات'}}}};
 odOnMessage({data:{type:'streamlit:render',args:{payload:P1}}});await OD.chain;
 const out=[];const ok=(c,m)=>{out.push((c?'ok   ':'FAIL ')+m);if(!c)process.exitCode=1};
 ok(sent.some(m=>m.type==='streamlit:componentReady'),'componentReady sent');
 ok(sent.some(m=>m.type==='streamlit:setFrameHeight'&&m.height===900),'frame height');
 ok(OD.data['RIB|pf'].length===3000,'pf rows decoded');
 ok(store.riyad.r0.length===3000&&store.riyad.r2.length===3000,'reports data assigned to bank store');
 ok(OD.meta['RIB|pay'].state==='running','meta pay running');
 const bar=odBarHtml('RIB','pay');ok(bar.includes('جاري السحب')&&bar.includes('5 / 10'),'bar shows progress');
 const bpf=odBarHtml('RIB','pf');ok(bpf.includes('3000')&&bpf.includes('🧩 القالب')&&bpf.includes('1 تنبيه'),'bar for admin shows rows/template button/warnings');
 // supervisor view
 OD.args=Object.assign({},P1,{isAdmin:false,canRefresh:false});ok(!odBarHtml('RIB','pf').includes('🧩')&&!odBarHtml('RIB','pf').includes('🔄 تحديث'),'no buttons for read-only user');
 OD.args=Object.assign({},P1,{isAdmin:false,canRefresh:true});ok(odBarHtml('RIB','pay').includes('📅 الفترة')&&!odBarHtml('RIB','pf').includes('data-odpick'),'range button only for pay/act when not admin');
 OD.args=P1;
 // picker
 const flush=()=>{let g=0;while((OD.q.length||OD.inflight)&&g++<20){OD.inflight=null;odPump()}};
 const n0=sent.length;odOpenPicker('RIB','pay');flush();
 ok(sent.slice(n0).some(m=>m.type==='streamlit:setComponentValue'&&m.value.type==='templates'),'templates requested');
 ok($('odmodal').innerHTML.includes('جاري جلب القوالب'),'modal shows loading');
 const P2=Object.assign({},P1,{templates:{pay:[{name:'payment RiB',fields:7},{name:'Other',fields:3}],pf:[],act:[]},sets:{RIB:{pf:{state:'done',v:'v1',rows:3000,updated:'t1',ar:'المحفظة'},pay:{state:'done',v:'v2',rows:5,updated:'t2',ar:'السدادات'}}}});
 odOnMessage({data:{type:'streamlit:render',args:{payload:P2}}});await OD.chain;flush();
 ok($('odmodal').innerHTML.includes('payment RiB')&&$('odmodal').innerHTML.includes('Other')&&$('odmodal').innerHTML.includes('الافتراضي'),'modal lists templates');
 ok(sent.some(m=>m.type==='streamlit:setComponentValue'&&m.value.type==='need'&&m.value.items.some(i=>i.kind==='pay')),'need command when version has no data');
 // confirm pull
 OD.modal.sel='payment RiB';const nn=sent.length;$('odgo').onclick();flush();
 const cmd=sent.slice(nn).find(m=>m.value&&m.value.type==='pull').value;
 ok(cmd.bank==='RIB'&&cmd.kinds[0]==='pay'&&cmd.sel.pay.template==='payment RiB'&&cmd.force===true,'pull command carries template');
 ok(OD.modal===null,'modal closed');
 // ensure doesn't spam
 const c1=sent.length;odEnsure('RIB',['pf']);odEnsure('RIB',['act']);odEnsure('RIB',['act']);flush();
 ok(sent.slice(c1).filter(m=>m.value&&m.value.type==='pull').length===1,'odEnsure asks once per kind');
 // analysis pick
 odPickBank('RIB');ok(OD.anBank==='RIB'&&__went.includes('an')&&QX.d.pf&&QX.d.pf.rows.length===3000,'analysis loads bank data into question tabs');

 // ---- أعمدة مرنة
 ok(fcol(['Debitor','Follow-up Last Date'],'Follow up Last Date')==='Follow-up Last Date','column match ignores hyphen');
 ok(fcol(['FOLLOWUP LAST  DATE'],'Follow up Last Date')==='FOLLOWUP LAST  DATE','column match ignores case/spaces');
 ok(fcol(['Last Follow up Date'],'Follow up Last Date')==='Last Follow up Date','column match ignores word order');
 ok(fcol(['Internal Notes'],'Notes')===undefined,'single-word names stay strict');
 ok(aliasCol(['x','Last Follow-up Date'],'last')==='Last Follow-up Date','alias for report columns');
 // ---- طابور الأوامر مع ack
 flush();const s0=sent.length;odCmd({type:'a'});odCmd({type:'b'});
 const first=sent.slice(s0).filter(m=>m.type==='streamlit:setComponentValue');
 ok(first.length===1&&first[0].value.type==='a','second command waits for ack');
 const idA=first[0].value.id;
 const P3=Object.assign({},P2,{ack:idA,theme:{name:'ocean',css:'html[data-theme]{--a:#38bdf8}'},themes:[{k:'default',label:'x',emoji:'e',a:'#fff',b:'#000',bg:'#000',light:false}]});
 odOnMessage({data:{type:'streamlit:render',args:{payload:P3}}});await OD.chain;await new Promise(r=>setImmediate(r));
 ok(sent.slice(s0).filter(m=>m.type==='streamlit:setComponentValue').length===2,'next command sent after ack');
 ok(document.documentElement.attrs['data-theme']==='ocean','theme applied');
 // ---- need batching: كذا نسخة ناقصة في رسالة واحدة -> أمر واحد
 const s1=sent.length;OD.inflight=null;OD.q=[];OD.needSent={};
 const P4={banks:['RIB'],isAdmin:true,canRefresh:true,names:{},sets:{RIB:{pf:{state:'done',v:'vX',rows:1,updated:'u',ar:'x'},pay:{state:'done',v:'vY',rows:1,updated:'u',ar:'y'}}}};
 odOnMessage({data:{type:'streamlit:render',args:{payload:P4}}});await OD.chain;
 const needCmds=sent.slice(s1).filter(m=>m.value&&m.value.type==='need');
 ok(needCmds.length===1&&needCmds[0].value.items.length===2,'need commands batched into one');

 // ---- بناء الداش بورد: البيانات من Odoo، وشاشة Analysis الرئيسية رجعت
 odPickBank('RIB');ok(AN.view==='home','picking a bank opens Analysis home (dashboard builder), not questions');
 AN.view='build';AN.kind='pf';AN.rows=null;AN.name='';
 ok(odBuilderLoad(false)===true&&AN.rows&&AN.rows.length>0&&AN.name.startsWith('Odoo'),'builder gets Odoo rows instead of Excel upload');
 AN.rows=[{x:1}];AN.name='manual.xlsx';ok(odBuilderLoad(false)===false,'manually uploaded sheet is not overwritten');
 AN.view='home';const snap=AN.rows;odApplyAnalysis('RIB',['pf']);ok(AN.rows===snap,'applying question data never touches builder dataset');

 // ---- الواجهة الرئيسية (الصورة) والأيقونات الأربعة
 ok(__went.includes('home'),'after boot the image home screen is shown');
 flush();odHomeGo('reports');
 ok($('anpickh').textContent==='التقارير'&&$('anrow').innerHTML.includes('data-pb="RIB"'),'Reports icon → bank picker titled التقارير');
 OD.pk.cb('RIB');ok(tab==='reports'&&rview===null,'choosing a bank opens its reports tab');
 odHomeGo('view');ok($('anpickh').textContent==='العرض','View icon → bank picker titled العرض');
 OD.pk.cb('RIB');
 ok(OD.pkStep===2&&$('anrow').innerHTML.includes('السدادات')&&$('anrow').innerHTML.includes('النشاط')&&$('anrow').innerHTML.includes('ملخص التقرير'),'View → payments / activity / report-summary pages');
 odOpenBankTab('RIB','summary');ok(tab==='summary','summary page opens');odOpenBankTab('RIB','activity');ok(tab==='activity','activity page opens');
 odHomeGo('analysis');ok($('anpickh').textContent==='Analysis','Analysis icon → bank picker for analysis');
 const nb=sent.length;odHomeGo('banking','omar');flush();
 ok(sent.slice(nb).some(m=>m.value&&m.value.type==='nav'&&m.value.view==='bank'&&m.value.emp==='omar'),'Banking icon (admin) asks Streamlit to open the Banking page');
 OD.args=Object.assign({},OD.args,{isAdmin:false});const nc=sent.length;odHomeGo('banking');flush();
 ok(!sent.slice(nc).some(m=>m.value&&m.value.type==='nav'),'Banking icon is blocked for non-admin');
 console.log(out.join('\\n'));
})().catch(e=>{console.error('ERR',e);process.exit(1)});
`;
fs.writeFileSync(require('os').tmpdir()+'/gluerun.js','const zlib=require("zlib");const sent=global.__sent;\n'+code+'\n'+test);
global.__sent=sent;global.__went=went;
require(require('os').tmpdir()+'/gluerun.js');
