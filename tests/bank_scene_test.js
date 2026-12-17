const fs=require('fs');
const posted=[];const handlers={};
function stub(){const t=function(){};return new Proxy(t,{get(o,p){if(p===Symbol.toPrimitive)return()=>0;if(p==='then')return undefined;if(!(p in o))o[p]=stub();return o[p]},set(o,p,v){o[p]=v;return true},apply(){return stub()},construct(){return stub()}})}
class V3{constructor(x=0,y=0,z=0){this.x=x;this.y=y;this.z=z}set(x,y,z){this.x=x;this.y=y;this.z=z;return this}copy(v){this.x=v.x;this.y=v.y;this.z=v.z;return this}lerp(v,k){this.x+=(v.x-this.x)*k;this.y+=(v.y-this.y)*k;this.z+=(v.z-this.z)*k;return this}}
const THREE=new Proxy({},{get(o,p){if(p==='Vector3')return V3;if(!(p in o))o[p]=function(){return stub()};return o[p]}});
global.THREE=THREE;
const els={};
function el(id){return els[id]||(els[id]={id,style:{},classList:{toggle(){},add(){},remove(){}},dataset:{},children:[],textContent:'',className:'',
 appendChild(c){this.children.push(c)},addEventListener(){},setPointerCapture(){},getBoundingClientRect(){return{left:0,top:0,width:800,height:600}},querySelectorAll(){return[]},getContext(){return stub()},remove(){}})}
global.window={devicePixelRatio:1,innerWidth:900,innerHeight:600,parent:{postMessage:m=>posted.push(m)},addEventListener(t,f){handlers[t]=f}};
global.document={getElementById:el,createElement:()=>el('x'+Math.random()),querySelectorAll:()=>[],body:{insertAdjacentHTML(){}}};
global.performance={now:()=>0};let raf=null;global.requestAnimationFrame=f=>{raf=f};global.Date=Date;
const html=fs.readFileSync(require('path').join(__dirname,'..','component_bank','index.html'),'utf8');
const code=html.match(/<script>\n([\s\S]*?)<\/script>/g).pop().replace(/<\/?script>/g,'');
(0,eval)(code.replace(/^'use strict';/,''));
const B=window.__bank;const out=[];const ok=(c,m)=>{out.push((c?'ok   ':'FAIL ')+m);if(!c)process.exitCode=1};
ok(posted.some(m=>m.type==='streamlit:componentReady'),'componentReady sent');
ok(B.emps.length===4&&B.visitors.length===3,'4 named employees + 3 visitors');
// المسارات لازم تعدّي من الأبواب
const p1=B.route('sd0','seN0'),p2=B.route('sd1','so0'),p3=B.route('sd_m','pp_b'),p4=B.route('seS4','cb3');
ok(['dM_w','dM_e'].every(n=>p1.includes(n)),'desk→meeting goes through the meeting door: '+p1.join('>'));
ok(['dL_w','dL_e'].every(n=>p2.includes(n)),'desk→lounge goes through the lounge door');
ok(p3[0]==='sd_m'&&p3.at(-1)==='pp_b'&&p3.includes('dL_e'),'reception→ping-pong reachable');
ok(p4.includes('dM_e')&&p4.includes('dL_e'),'meeting→coffee goes meeting door → offices → lounge door');
ok(Object.keys(B.N).filter(k=>!['ent','rec_f','lbA','lbB'].includes(k)).every(k=>B.route('sd0',k).at(-1)===k),'every staff node is reachable from a desk');
// محاكاة 20 دقيقة
const visits={};B.emps.forEach(a=>visits[a.id]={desk:0,meeting:0,lounge:0,walk:0});let bad=0,maxJump=0;const last={};
for(let i=0;i<24000;i++){B.step(.05);for(const a of B.emps.concat(B.visitors)){
  const {x,z}=a.pos;if(!isFinite(x)||!isFinite(z)||Math.abs(x)>22.5||Math.abs(z)>14.6)bad++;
  const l=last[a.id];if(l){maxJump=Math.max(maxJump,Math.hypot(x-l[0],z-l[1]))}last[a.id]=[x,z];
  if(visits[a.id]){const v=visits[a.id];if(a.pose==='walk')v.walk++;else if(a.loc==='meeting')v.meeting++;else if(a.loc==='lounge')v.lounge++;else v.desk++}}}
ok(bad===0,'positions stay inside the building for 20 simulated minutes');
ok(maxJump<.2,'no teleporting between frames (max step '+maxJump.toFixed(3)+' m)');
for(const id in visits){const vv=visits[id],tot=vv.desk+vv.meeting+vv.lounge+vv.walk;ok(vv.walk/tot<.45&&vv.desk/tot>.3,id+' walking share '+(100*vv.walk/tot).toFixed(0)+'% / desk share '+(100*vv.desk/tot).toFixed(0)+'%');const v=visits[id];ok(v.desk>0&&v.walk>0&&(v.meeting>0||v.lounge>0),id+' works at desk, walks, and uses meeting/lounge: '+JSON.stringify(v))}
const busy=B.SPOTS.meeting.concat(B.SPOTS.lounge).filter(s=>s.busy).length;ok(busy<=B.emps.length,'spot occupancy is consistent ('+busy+' busy)');
// تفاعل
const n0=posted.length;B.select('omar',true);ok(posted.slice(n0).some(m=>m.type==='streamlit:setComponentValue'&&m.value.id==='omar'),'clicking an employee emits selection to Streamlit');
handlers.message({data:{type:'streamlit:render',args:{payload:{height:640,statuses:{omar:{state:'working'},maryam:{state:'done'}},badges:{abqarino:2},selected:'designer'}}}});
ok(posted.some(m=>m.type==='streamlit:setFrameHeight'&&m.height===640),'frame height follows payload');
console.log(out.join('\n'));
