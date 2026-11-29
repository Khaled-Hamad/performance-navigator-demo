/* Performance Navigator app. Talks to data through window.claude.use("db") / use("user").
   On claude.ai the platform provides these; locally js/local-db.js provides a stand-in. */
(() => {
/* =================== DATA =================== */
/* All org data lives in the artifact's shared database (db capability) and is loaded by connect(). */
const EG=globalThis.EgyptLabor;
const SA=globalThis.SaudiHolidays;
const TAL=globalThis.NavigatorTalent;
const FILES=globalThis.NavigatorLeaveAttachments;
let HOLIDAYS={}, EGYPT_HOLIDAYS={}, SAUDI_HOLIDAYS={}, KPIS=[], OKRS=[], TEAM_GOALS={}, TEAMDOCS=[], LEAVE={};
const DEFAULT_SKILLS=['Domain knowledge','Tooling','Planning','Documentation','Mentoring','Problem solving'], DEFAULT_CORE=['Communication','Ownership','Mentoring','Delivery'];
let SKILLS={_default:DEFAULT_SKILLS}, CORE=DEFAULT_CORE, POL={allow:{vacation:25,sick:10,personal:3},quarter:'Q4 2026',rtoMinimumDays:0};
const DIMS=['Delivery','Quality','Collaboration','Ownership','Growth'];
const QS=['Q1','Q2','Q3','Q4'];
const LEVELS=['None','Aware','Working','Proficient','Expert'];
const COVERAGE_LEVEL=3;
const WORK_MODES={onsite:'Onsite',remote:'Remote'};
const SITE_CODE={onsite:'O',remote:'R',available:'NA'};
const BASE_LEAVE={vacation:'Annual leave',sick:'Sick leave',personal:'Personal leave'};
const EGYPT_LEAVE={casual:'Casual leave',birth:'Birth-day leave',maternity:'Maternity leave',childcare:'Childcare leave',
  exam:'Exam leave',pilgrimage:'Pilgrimage leave',comp:'Compensatory rest'};
const LEAVE_NAMES={...BASE_LEAVE,...EGYPT_LEAVE};
const isWorkMode=m=>typeof m==='string'&&Object.hasOwn(WORK_MODES,m);
const working=s=>s==='available'||isWorkMode(s);
const away=s=>s==='away'||Object.hasOwn(LEAVE_NAMES,s);
function allowedLeaveTypes(p,date){
  if(date?egyptApplies(p,date):p?.laborPolicy==='egypt'){
    return canManageData()?LEAVE_NAMES:{vacation:BASE_LEAVE.vacation,personal:BASE_LEAVE.personal,casual:EGYPT_LEAVE.casual};
  }
  return BASE_LEAVE;
}
const leaveOptions=(p,date)=>Object.entries(allowedLeaveTypes(p,date)).map(([value,label])=>`<option value="${value}">${label}</option>`).join('');
function kpiMonths(){return [5,4,3,2,1,0].map(i=>new Date(NOW.getFullYear(),NOW.getMonth()-i,1,12).toLocaleDateString(undefined,{month:'short'}))}
const STATUS={on:['On track',''],risk:['At risk','warn'],behind:['Behind','crit'],done:['Done','']};

/* =================== STATE =================== */
const KEY='teamglass.org.v1', SKEY='teamglass.settings.v1', CKEY='teamglass.custom.v2', LKEY='teamglass.leaves.v1', TKEY='teamglass.theme';
const store={get(k){try{return JSON.parse(localStorage.getItem(k))}catch(e){return null}},set(k,v){try{v==null?localStorage.removeItem(k):localStorage.setItem(k,JSON.stringify(v))}catch(e){}}};
let people=[], isSample=false;
const DEF_SET={weekStart:1,weekends:false,allow:{vacation:25,sick:10,personal:3},ooDur:30,theme:'system'};
const DEF_CUS={accent:'template',ga:90,blur:0,radius:12,compact:false,orbs:false,navCollapsed:false,title:'Performance Navigator',widgets:{stats:true,directs:true,teams:true,ones:true,activity:true,hiring:true,org:true}};
let S=Object.assign({},DEF_SET,store.get(SKEY)||{}); S.allow=Object.assign({},DEF_SET.allow,S.allow||{});
let C=Object.assign({},DEF_CUS,store.get(CKEY)||{}); if(C.title==='Team Glass')C.title=DEF_CUS.title; C.widgets=Object.assign({},DEF_CUS.widgets,C.widgets||{});
let added=store.get(LKEY)||[];
const SES='teamglass.session.v1', PKEY='teamglass.photos.v1';
let session=store.get(SES), photos=store.get(PKEY)||{};
const saveS=()=>store.set(SKEY,S), saveC=()=>store.set(CKEY,C);
const newWorkforceView=()=>({date:null,filters:new Set(),filtersOpen:false});
const newTemplateView=()=>({search:'',category:'',page:0,selection:new Map()});
const newScheduleView=()=>({mode:'month',date:null,who:'all',balancePerson:null,holidays:'saudi',workforce:null,filters:new Set()});
const newTalentView=()=>({person:'',stage:''});
const ui={report:{},scoreSort:'overall',cal:newScheduleView(),wf:newWorkforceView(),templates:newTemplateView(),talent:newTalentView(),zoom:1,q:'',tab:'all'};

/* =================== HELPERS =================== */
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon=(n,st='')=>`<svg class="i" style="${st}" aria-hidden="true" focusable="false"><use href="#i-${n}"/></svg>`;
const NOW=new Date(); NOW.setHours(12,0,0,0);
const DAY=864e5;
const pd=s=>{if(!s)return null;const m=/^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?/.exec(s);return m?new Date(+m[1],+m[2]-1,+(m[3]||1),12):null};
const ds=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
const addD=(d,n)=>{const x=new Date(d);x.setDate(x.getDate()+n);return x};
const isWE=d=>d.getDay()===0||d.getDay()===6;
const yrs=p=>{const d=pd(p.start);return d?(NOW-d)/DAY/365.25:null};
const fmtD=d=>d.toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'});
const fmtS=d=>d.toLocaleDateString(undefined,{month:'short',day:'numeric'});
const weekdayDate=(d,full=false)=>d.toLocaleDateString(undefined,{weekday:'long',month:full?'long':'short',day:'numeric',...(full?{year:'numeric'}:{})});
const egyptDateParts=Object.fromEntries(new Intl.DateTimeFormat('en',{timeZone:'Africa/Cairo',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).map(({type,value})=>[type,value]));
const egyptToday=`${egyptDateParts.year}-${egyptDateParts.month}-${egyptDateParts.day}`;
const DAYS=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'], DAYF=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
function rng(seed){let h=1779033703^seed.length;for(const c of seed){h=Math.imul(h^c.charCodeAt(0),3432918353);h=h<<13|h>>>19}
  return()=>{h=Math.imul(h^h>>>16,2246822507);h=Math.imul(h^h>>>13,3266489909);h^=h>>>16;return(h>>>0)/4294967296}}
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const r1=v=>Math.round(v*10)/10;
const avg=a=>a.length?a.reduce((x,y)=>x+y,0)/a.length:0;
const recordedAvg=a=>{const values=a.filter(Number.isFinite);return values.length?r1(avg(values)):null};
const scoreValue=v=>v==null?'&mdash;':v.toFixed(1);

let byId,kids,root;
function index(){
  byId=new Map(people.map(p=>[p.id,p])); kids=new Map(people.map(p=>[p.id,[]]));
  people.forEach(p=>{if(p.manager&&kids.has(p.manager))kids.get(p.manager).push(p)});
  root=people.find(p=>!p.manager&&!p.open)||people[0];
  cacheScores.clear(); cacheLeave.clear(); cacheSkills.clear();
}
const staff=()=>people.filter(p=>!p.open);
const under=id=>{let f=0,o=0;(kids.get(id)||[]).forEach(c=>{c.open?o++:f++;const r=under(c.id);f+=r.f;o+=r.o});return{f,o}};
const directs=()=>(kids.get(root.id)||[]).filter(p=>!p.open);
const teams=()=>[...new Set([...TEAMDOCS.map(t=>t.name),...staff().filter(p=>root&&p.id!==root.id).map(p=>p.team).filter(Boolean)])];
const teamDoc=name=>TEAMDOCS.find(t=>t.name===name);
const teamMembers=t=>staff().filter(p=>p.team===t&&p.id!==root.id);
const nm=p=>p?(p.open?'Open role':p.name):'—';
const first=p=>p.id===root.id&&p.name==='You'?'You':p.name.split(' ')[0];
const initials=p=>p.name.trim().split(/\s+/).slice(0,2).map(w=>w[0]||'').join('').toUpperCase();
const COLORS=[['#c4e8d9','#7fc6aa'],['#f9d6c0','#efa47b'],['#dce8c8','#a8c787'],['#ecdcc6','#cfb18a'],['#d1e2ec','#8fb7cd'],['#ecd3da','#cf9bab'],['#d9d4ee','#a49bd2']];
function av(p,size,extra=''){
  if(p.open) return `<span class="av open" style="--s:${size}px">${icon('plus',`width:${size*.42}px;height:${size*.42}px`)}</span>`;
  if(photos[p.id]) return `<span class="av" style="--s:${size}px"><img src="${photos[p.id]}" alt="">${extra}</span>`;
  let h=0;for(const c of p.name)h=(h*31+c.charCodeAt(0))>>>0;
  const [a,b]=COLORS[h%COLORS.length];
  const ini=p.id===root.id&&p.name==='You'?'You':initials(p);
  return `<span class="av" style="--s:${size}px;background:linear-gradient(140deg,${a},${b})">${esc(ini)}${extra}</span>`;
}
const senior=p=>/senior|staff|lead|principal|manager|director|head/i.test(p.title)?1:0;

/* --- generated scores, skills, leave (deterministic per person) --- */
const cacheScores=new Map(), cacheLeave=new Map(), cacheSkills=new Map();
function scores(p){
  if(cacheScores.has(p.id)) return cacheScores.get(p.id);
  const r=rng('sc'+p.name+p.id); const base=3.1+r()*1.2+senior(p)*.2; const trend=(r()-.35)*.25;
  const started=pd(p.start); const qStart=started&&started.getFullYear()===2026?Math.floor(started.getMonth()/3):0;
  const out={}; DIMS.forEach(d=>{const off=(r()-.5)*1.1; out[d]=QS.map((q,i)=>i<qStart?null:r1(clamp(base+off+trend*(i-3)+(r()-.5)*.35,1.5,5)))});
  const overall=QS.map((q,i)=>{const v=DIMS.map(d=>out[d][i]).filter(x=>x!=null);return v.length?r1(avg(v)):null});
  const res={dims:out,overall}; cacheScores.set(p.id,res); return res;
}
const cur=s=>s.overall[3], prev=s=>s.overall[2];
function skillSet(team){return SKILLS[team]||SKILLS._default}
const trackedSkills=members=>[...new Set(members.flatMap(p=>skillSet(p.team)))];
function skills(p){
  if(cacheSkills.has(p.id)) return cacheSkills.get(p.id);
  const m=p.skills||{}, team=Object.create(null),core=Object.create(null),target=Object.create(null);
  const level=v=>clamp(Math.trunc(Number(v))||0,0,4);
  skillSet(p.team).forEach(s=>{const v=m[s]||[0,0];team[s]=level(v[0]);target[s]=Math.max(team[s],level(v[1]))});
  CORE.forEach(s=>{const v=m[s]||[0,0];core[s]=level(v[0])});
  const result={team,core,target};cacheSkills.set(p.id,result);return result;
}
const workDays=p=>Array.isArray(p.workDays)&&p.workDays.length?p.workDays:[1,2,3,4,5];
const egyptApplies=(p,key)=>p?.laborPolicy==='egypt'&&key>=EG.effective;
const holidayProfile=(p,key)=>p.laborPolicy==='saudi'?'saudi':egyptApplies(p,key)?'egypt':'company';
const saudiHoliday=key=>SAUDI_HOLIDAYS[key]||SA.on(key);
const holidayByProfile=(profile,key)=>profile==='saudi'?saudiHoliday(key):profile==='egypt'?EGYPT_HOLIDAYS[key]:HOLIDAYS[key];
const holidayFor=(p,key)=>holidayByProfile(holidayProfile(p,key),key);
const employedOn=(p,d)=>!(p.start&&pd(p.start)>d);
const regularDay=(p,d,key=ds(d))=>employedOn(p,d)&&workDays(p).includes(d.getDay())&&!holidayFor(p,key);
function leaveDays(p,from,to){
  const days=[];
  for(let d=from;d<=to;d=addD(d,1)){const key=ds(d);if(regularDay(p,d,key))days.push(key)}
  return days;
}
function mapLeaveDates(p,entries,year){
  const m=new Map(),first=new Date(year,0,1,12),last=new Date(year,11,31,12);
  for(const leave of entries){
    const from=plainDate(leave.from),to=plainDate(leave.to);
    if(!from||!to||from>last||to<first) continue;
    for(const key of leaveDays(p,from<first?first:from,to>last?last:to)) m.set(key,leave.type);
  }
  return m;
}
function leaveMap(p,year=NOW.getFullYear()){
  const cacheKey=`${p.id}:${year}`;
  if(!cacheLeave.has(cacheKey))cacheLeave.set(cacheKey,mapLeaveDates(p,LEAVE[p.id]||[],year));
  return cacheLeave.get(cacheKey);
}
const leaveOn=(p,d,key=ds(d))=>leaveMap(p,d.getFullYear()).get(key);
function availability(p,d,key=ds(d)){
  if(!employedOn(p,d)) return 'not-started';
  if(holidayFor(p,key)) return 'holiday';
  if(egyptApplies(p,key)&&p.weeklyRestDay===d.getDay()&&!workDays(p).includes(d.getDay())) return 'rest';
  if(!workDays(p).includes(d.getDay())) return isWE(d)?'weekend':'off';
  const type=leaveOn(p,d,key);
  if(type!=null) return Object.hasOwn(LEAVE_NAMES,type)?type:'away';
  const override=p.workModeOverrides?.[key], mode=p.workModes?.[d.getDay()];
  return isWorkMode(override)?override:isWorkMode(mode)?mode:'available';
}
const scheduled=s=>working(s)||away(s);
function availableOn(team,d,exceptId){
  const key=ds(d);
  return teamMembers(team).filter(p=>p.id!==exceptId&&working(availability(p,d,key))).length;
}
function shortfalls(p,from,to){
  const t=teamDoc(p.team), min=t?+t.minAvailable||0:0, out=[]; if(!min) return out;
  for(let d=new Date(from);d<=to&&out.length<60;d=addD(d,1)){if(working(availability(p,d))&&availableOn(p.team,d,p.id)<min)out.push(d)}
  return out;
}
function balance(p,year=NOW.getFullYear()){
  const anchor=year===Number(egyptToday.slice(0,4))?egyptToday:`${year}-12-31`, egypt=egyptApplies(p,anchor);
  const o=Object.fromEntries(Object.keys(egypt?LEAVE_NAMES:BASE_LEAVE).map(t=>[t,{
    taken:0,booked:0,allow:Object.hasOwn(BASE_LEAVE,t)?p.allow?.[t]!=null&&p.allow[t]!==''?Number(p.allow[t]):POL.allow[t]:null
  }]));
  if(egypt){
    const ref=EG.annualReference(p.start,anchor);
    if(ref.stage==='full') o.vacation.allow=Math.max(o.vacation.allow,ref.days);
    o.vacation.note=ref.stage==='full'?`${ref.days}-day service-based reference (Art. 124). HR confirms enhanced entitlements and carryover.`:
      ref.stage==='proration-review'?'First-year reference: 15 days; HR checks prorating and minimum leave (Arts. 124–125).':
      ref.stage==='under-six-months'?'Under six months at this employer; HR confirms first-year eligibility and any company benefit.':
      'HR confirms your annual entitlement; no service-based band has been applied.';
    o.casual.allow=EG.limits.casualPerYear;
    o.casual.note='Included in annual leave, not additional days (Art. 128).';
    o.sick.allow=null;
    o.sick.note='Duration determined by the competent medical authority (Art. 131).';
  }
  for(const [k,t] of leaveMap(p,year)){
    if(!Object.hasOwn(o,t))continue;
    const category=k<=(egypt?egyptToday:ds(NOW))?'taken':'booked';
    o[t][category]++;
    if(egypt&&t==='casual') o.vacation[category]++;
  }
  return o;
}
function monthlyWorkPlan(p,anchor){
  const month=anchor.getMonth(), plan={onsite:0,remote:0,available:0};
  for(let d=new Date(anchor.getFullYear(),month,1,12);d.getMonth()===month;d=addD(d,1)){
    const s=availability(p,d);
    if(working(s)) plan[s]++;
  }
  const workingDays=plan.onsite+plan.remote+plan.available;
  return {...plan,workingDays,remaining:Math.max(0,POL.rtoMinimumDays-plan.onsite)};
}

/* =================== ACCESS =================== */
const isMgr=()=>!!root&&session?.id===root.id;
const me=()=>byId.get(session?.id);
const canSee=p=>!!p&&(isMgr()||p.id===session?.id);
const canManageData=()=>isMgr()&&canEditData;
const canBookLeaveFor=p=>!!p&&!p.open&&(p.id===session?.id||canManageData());
const canImport=()=>canEditData&&(!root||isMgr());
const talentActor=()=>({id:me()?.id,manager:isMgr(),editor:canManageData()});
const talentAccess=p=>TAL.access(talentActor(),p,byId);

/* =================== REPORTING SCOPE =================== */
const REPORT_DEFAULTS={scorecard:'all',workforce:'all',skills:'team',goals:'all'};
const REPORT_KINDS={all:'All people',individual:'Individual',team:'Team',customer:'Customer',technology:'Technology',manager:'Manager',location:'Location'};
const labelKey=s=>String(s??'').trim().replace(/\s+/g,' ').toLowerCase();
const tags=a=>Array.isArray(a)?a.filter(t=>typeof t==='string'&&t.trim()):[];
function technologyNames(p,includeMatrix){
  const assignments=tags(p.technologies);
  if(!includeMatrix) return assignments;
  const tracked=skillSet(p.team).filter(s=>teamDoc(p.team)?.skills?.length||Object.hasOwn(p.skills||{},s));
  return [...assignments,...tracked];
}
function technologyRating(p,key){
  const skill=skillSet(p.team).find(s=>labelKey(s)===key);
  return skill?skills(p).team[skill]:null;
}
function readTags(value,label){
  const items=new Map();
  for(const item of value.split(',')){
    const text=item.trim().replace(/\s+/g,' ');
    if(text&&!items.has(labelKey(text))) items.set(labelKey(text),text);
  }
  if(items.size>12||[...items.values()].some(x=>x.length>80)) throw `Enter up to 12 ${label}, no more than 80 characters each.`;
  if([...items.values()].some(x=>/^[=+@-]/.test(x))) throw 'Assignment tags cannot begin with =, +, @ or -.';
  return [...items.values()];
}
const reportKey=s=>`${s.kind}:${s.value}`;
function metricScope(raw){
  return raw&&Object.hasOwn(REPORT_KINDS,raw.kind)&&raw.kind!=='all'&&typeof raw.value==='string'&&raw.value?raw:null;
}
function reportValues(p,kind,includeMatrix=false){
  if(kind==='individual') return [p.id];
  if(kind==='team') return p.team?[p.team]:[];
  if(kind==='manager') return p.manager&&byId.has(p.manager)&&!byId.get(p.manager).open?[p.manager]:[];
  if(kind==='location') return p.location?.trim()?[labelKey(p.location)]:[];
  if(kind==='customer'||kind==='technology') return (kind==='customer'?tags(p.customers):technologyNames(p,includeMatrix)).map(labelKey);
  return [];
}
function reportOptions(kind,members,includeMatrix=false){
  const choices=new Map();
  for(const p of members){
    if(kind==='individual') choices.set(p.id,p.name);
    else if(kind==='team'&&p.team) choices.set(p.team,p.team);
    else if(kind==='manager') reportValues(p,kind).forEach(id=>choices.set(id,nm(byId.get(id))));
    else if(kind==='location'&&p.location?.trim()) choices.set(labelKey(p.location),p.location.trim());
    else if(kind==='customer'||kind==='technology'){
      (kind==='customer'?tags(p.customers):technologyNames(p,includeMatrix)).forEach(t=>{const key=labelKey(t);if(!choices.has(key))choices.set(key,t.trim())});
    }
  }
  return choices;
}
function scopeCaption(raw){
  if(raw==null) return 'Company-wide';
  const sc=metricScope(raw);
  if(!sc) return 'Unknown scope';
  const name=reportOptions(sc.kind,staff()).get(sc.value)||
    (sc.kind==='team'&&teams().includes(sc.value)?sc.value:`${sc.value} (not assigned)`);
  return `${REPORT_KINDS[sc.kind]}: ${name}`;
}
function reportScope(page){
  const manager=isMgr(), person=me(), state=ui.report[page]??={kind:REPORT_DEFAULTS[page],value:''};
  const privatePerson=!manager&&(page==='scorecard'||page==='skills');
  const kind=privatePerson?'individual':state.kind;
  const allowed=manager?staff().filter(p=>p.id!==root.id||page!=='workforce'||kind==='individual'):
    staff().filter(p=>p.id===person.id||!privatePerson&&p.id!==root.id&&!!person.team&&p.team===person.team);
  const includeMatrix=page==='workforce'||page==='skills';
  const choices=reportOptions(kind,allowed,includeMatrix);
  if(manager&&kind==='team') teams().forEach(t=>choices.set(t,t));
  if(page==='goals'&&manager){
    for(const r of [...KPIS,...OKRS]){
      const sc=metricScope(r.scope);
      if(sc?.kind===kind&&!choices.has(sc.value)) choices.set(sc.value,`${sc.value} (not assigned)`);
    }
  }
  const options=[...choices].sort((a,b)=>a[1].localeCompare(b[1])||a[0].localeCompare(b[0]));
  const value=privatePerson?person.id:choices.has(state.value)?state.value:options[0]?.[0]||'';
  state.value=value;
  const label=kind==='all'?(manager?'All people':person.team||'My schedule'):choices.get(value)||`No ${REPORT_KINDS[kind].toLowerCase()} options`;
  const members=kind==='all'?allowed:allowed.filter(p=>reportValues(p,kind,includeMatrix).includes(value));
  return {kind,value,label,members,options};
}
function reportSelects({kind,value,options},allLabel=REPORT_KINDS.all){
  return `<div class="report-inputs"><label>View by<select class="sel" id="reportKind">${Object.entries(REPORT_KINDS).map(([id,name])=>`<option value="${id}"${id===kind?' selected':''}>${id==='all'?allLabel:name}</option>`).join('')}</select></label>
    ${kind==='all'?'':`<label>${REPORT_KINDS[kind]}<select class="sel" id="reportValue"${options.length?'':' disabled'}>${options.map(([id,name])=>`<option value="${esc(id)}"${id===value?' selected':''}>${esc(name)}</option>`).join('')||'<option>No options available</option>'}</select></label>`}</div>`;
}
function reportAssignmentsHelp({kind,options}){
  const needsAssignments=!options.length&&(kind==='customer'||kind==='technology');
  return needsAssignments?(canManageData()?`<a class="text-link" href="#manage" data-act="report-assignments">Set employee assignments ${icon('right')}</a>`:
    '<small>No matching assignments in your view.</small>'):'';
}
function reportControls(scope){
  const {label,members}=scope;
  return `<section class="report-bar" aria-label="Reporting view">
    ${reportSelects(scope)}
    <div class="report-context"><strong>${esc(label)}</strong><small>${members.length} ${members.length===1?'person':'people'} in scope</small>${reportAssignmentsHelp(scope)}</div>
  </section>`;
}
function scopedTeamGoals(scope){
  const ids=new Set(scope.members.map(p=>p.id));
  return Object.entries(TEAM_GOALS).flatMap(([team,goals])=>{
    const visible=scope.kind==='all'||scope.kind==='team'&&scope.value===team?goals:
      scope.kind==='team'?[]:goals.filter(g=>ids.has(g[1]));
    return visible.length?[[team,visible]]:[];
  });
}
function renderKeepingFocus(control){
  render();
  document.getElementById(control.id)?.focus({preventScroll:true});
}

/* =================== CUSTOMIZATION =================== */
const ACCENTS={template:['var(--slide-navy)','var(--slide-gold)'],rose:['#b11f4b','#fd8ea1'],cobalt:['#315bea','#8da9ff'],gold:['#926717','#e2be70'],champagne:['#826741','#d8c08f'],bronze:['#a05f2c','#d68e57'],steel:['#3f5f8f','#8fb0de'],emerald:['#23775e','#65c9a7']};
const systemTheme=matchMedia('(prefers-color-scheme: dark)');
const themeParam=new URLSearchParams(location.search).get('clawpilotTheme');
const themeNow=()=>S.theme!=='system'?S.theme:['light','dark'].includes(themeParam)?themeParam:systemTheme.matches?'dark':'light';
function applyCustom(){
  const h=document.documentElement, custom=C.accent!==DEF_CUS.accent&&Object.hasOwn(ACCENTS,C.accent);
  h.toggleAttribute('data-custom-accent',custom);
  if(custom){
    const [light,dark]=ACCENTS[C.accent];
    h.style.setProperty('--accent-l',light); h.style.setProperty('--accent-d',dark);
  }else{
    h.style.removeProperty('--accent-l'); h.style.removeProperty('--accent-d');
  }
  h.style.setProperty('--ga',C.ga+'%'); h.style.setProperty('--blur',C.blur+'px'); h.style.setProperty('--r',C.radius+'px');
  h.classList.toggle('compact',!!C.compact); h.classList.toggle('no-orbs',!C.orbs);
  h.dataset.theme=themeNow();
  document.title=C.title||'Performance Navigator';
}

/* =================== CHART PIECES =================== */
function lineChart(series,labels,{min=1,max=5,ticks=[1,2,3,4,5],h=170}={}){
  const W=420,H=h,L=26,R=12,T=12,B=22, x=i=>L+(W-L-R)*(labels.length===1?.5:i/(labels.length-1)), y=v=>T+(H-T-B)*(1-(v-min)/(max-min));
  let s=`<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Trend chart">`;
  ticks.forEach(t=>{s+=`<line x1="${L}" x2="${W-R}" y1="${y(t)}" y2="${y(t)}" style="stroke:var(--line);stroke-width:1"/><text x="${L-8}" y="${y(t)+3}" text-anchor="end">${t}</text>`});
  labels.forEach((l,i)=>{s+=`<text x="${x(i)}" y="${H-6}" text-anchor="middle">${l}</text>`});
  series.forEach(se=>{
    const pts=se.vals.map((v,i)=>v==null?null:[x(i),y(v)]).filter(Boolean); if(!pts.length) return;
    const d=pts.map((p,i)=>(i?'L':'M')+p[0].toFixed(1)+' '+p[1].toFixed(1)).join(' ');
    if(se.area) s+=`<path d="${d} L${pts[pts.length-1][0]} ${y(min)} L${pts[0][0]} ${y(min)} Z" style="fill:var(--accent-soft);stroke:none"/>`;
    s+=`<path d="${d}" style="fill:none;stroke:${se.color};stroke-width:${se.w||2.5};stroke-linecap:round;stroke-linejoin:round;${se.dash?'stroke-dasharray:5 5':''}"/>`;
    if(!se.dash) s+=pts.map(([px,py])=>`<circle cx="${px}" cy="${py}" r="3.5" style="fill:${se.color};stroke:var(--glass-base);stroke-width:1.5"/>`).join('');
  });
  return s+'</svg>';
}
function spark(vals,lower){
  const W=200,H=46,mn=Math.min(...vals),mx=Math.max(...vals),rg=mx-mn||1,x=i=>4+(W-8)*i/(vals.length-1),y=v=>6+(H-12)*(1-(v-mn)/rg);
  const d=vals.map((v,i)=>(i?'L':'M')+x(i).toFixed(1)+' '+y(v).toFixed(1)).join(' ');
  const lp=[x(vals.length-1),y(vals[vals.length-1])];
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path d="${d} L${lp[0]} ${H} L4 ${H} Z" style="fill:var(--accent-soft)"/><path d="${d}" style="fill:none;stroke:var(--accent);stroke-width:2;stroke-linejoin:round"/><circle cx="${lp[0]}" cy="${lp[1]}" r="3.5" style="fill:var(--accent)"/></svg>`;
}
function radar(axes,sets){
  const W=340,cx=W/2,cy=150,R=100,n=axes.length,ang=i=>-Math.PI/2+i*2*Math.PI/n,pt=(i,v)=>[cx+Math.cos(ang(i))*R*v/4,cy+Math.sin(ang(i))*R*v/4];
  let s=`<svg class="chart radar" viewBox="0 0 ${W} 300" role="img" aria-label="Skill radar">`;
  [1,2,3,4].forEach(l=>{s+=`<polygon points="${axes.map((a,i)=>pt(i,l).join(',')).join(' ')}" style="fill:none;stroke:var(--line)"/>`});
  axes.forEach((a,i)=>{const [x,y]=pt(i,4);const [lx,ly]=pt(i,4.75);s+=`<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" style="stroke:var(--line)"/><text x="${lx}" y="${ly+3}" text-anchor="${Math.abs(lx-cx)<8?'middle':lx>cx?'start':'end'}">${esc(a)}</text>`});
  sets.forEach(st=>{s+=`<polygon points="${st.vals.map((v,i)=>pt(i,v).join(',')).join(' ')}" style="fill:${st.fill};stroke:${st.color};stroke-width:2;${st.dash?'stroke-dasharray:5 4':''}"/>`});
  return s+'</svg>';
}
function heatStyle(v,max=5){
  if(v==null) return 'background:transparent;color:var(--ink-3)';
  if(max===5&&v<3) return `background:color-mix(in srgb,var(--peach) ${30+(3-v)*30}%,transparent);color:var(--ink)`;
  const p=max===5?(v-2.5)/2.5:v/4; return `background:color-mix(in srgb,var(--accent) ${Math.round(8+p*62)}%,transparent);color:var(--ink)`;
}
const statCard=({title,value,unit,change,icon:ic,tone})=>`<article class="glass stat ${tone||''}"><div class="top"><p class="t">${title}</p><span class="ichip ${tone||''}">${icon(ic)}</span></div><div class="v">${value}${unit?`<small>${unit}</small>`:''}</div><p class="c"><span class="stat-indicator" aria-hidden="true"></span>${change}</p></article>`;
const personOpts=(sel,list=staff())=>list.map(p=>`<option value="${esc(p.id)}" ${p.id===sel?'selected':''}>${esc(p.name)}${p.team?' · '+esc(p.team):''}</option>`).join('');

/* =================== ROUTES =================== */
const ROUTES=[
 {id:'home',group:'Workspace',label:'Home',icon:'home',render:vHome,m:1},
 {id:'workforce',group:'Scheduling',label:'Workforce Management',short:'Workforce',icon:'brief',render:vWorkforce,m:2},
 {id:'calendar',group:'Scheduling',label:'Schedule & Leave',short:'Schedule',icon:'cal',render:vCal,m:3},
 {id:'scorecard',group:'Performance',label:'My scorecard',mlabel:'Scorecard',short:'Scorecard',icon:'gauge',render:vScore,m:4},
 {id:'performance',group:'Performance',label:'Performance & 1:1s',icon:'checkin',render:vPerformance},
 {id:'goals',group:'Performance',label:'KPIs & OKRs',icon:'target',render:vGoals,mgr:true},
 {id:'skills',group:'Development',label:'Skills',icon:'grid',render:vSkills},
 {id:'learning',group:'Development',label:'Learning',icon:'book',render:vLearning},
 {id:'hiring',group:'Team operations',label:'Hiring',icon:'brief',render:vHiring,mgr:true},
 {id:'manage',group:'Team operations',label:'Manage',icon:'db',render:vManage,mgr:true},
 {id:'dashboards',group:'Dashboards',label:'Saved dashboards',icon:'chart',render:vDashboards,mgr:true},
 {id:'templates',group:'Dashboards',label:'Template library',icon:'grid',render:vTemplates,mgr:true},
 {id:'preferences',group:'Preferences',label:'Settings',icon:'gear',render:vSettings},
 {id:'appearance',group:'Preferences',label:'Customize',icon:'brush',render:vCustom},
];
const canOpenRoute=r=>!r.mgr||isMgr();
function requestedRoute(){
  const id=location.hash.slice(1);
  if(id.startsWith('dashboards/')) return {...ROUTES.find(r=>r.id==='dashboards'),id,render:vDashboard};
  return ROUTES.find(r=>r.id===id);
}
const route=()=>{const r=requestedRoute();return r&&canOpenRoute(r)?r:ROUTES[0]};
const routeLabel=r=>isMgr()&&r.mlabel?r.mlabel:r.label;
function navGroups(routes,link,prefix){
  const groups=new Map();
  for(const r of routes){
    if(!groups.has(r.group)) groups.set(r.group,[]);
    groups.get(r.group).push(r);
  }
  return [...groups].map(([group,items],i)=>{
    const id=`${prefix}-group-${i}`;
    return `<div class="nav-group" role="group" aria-labelledby="${id}"><p class="nav-label" id="${id}">${group}</p>${items.map(link).join('')}</div>`;
  }).join('');
}
function renderNav(r=route()){
  const visible=ROUTES.filter(canOpenRoute);
  const link=x=>`<a href="#${x.id}" ${x.id===r.id||x.id==='dashboards'&&r.id.startsWith('dashboards/')?'aria-current="page"':''} ${x.m?`data-m style="--o:${x.m}"`:''} aria-label="${esc(routeLabel(x))}"${C.navCollapsed?` title="${esc(routeLabel(x))}"`:''}>${icon(x.icon)}<span${x.short?' class="nav-long"':''}>${esc(x.id==='workforce'?x.short:routeLabel(x))}</span>${x.short?`<span class="nav-short">${esc(x.short)}</span>`:''}</a>`;
  const minimized=C.navCollapsed===true;
  document.documentElement.classList.toggle('nav-minimized',minimized);
  $('#nav').innerHTML=`<div class="nav-start"><a class="brand" href="#home" aria-label="Performance Navigator home" title="Performance Navigator home"><b class="brand-mark" aria-hidden="true">${icon('chart')}</b><span>${esc(C.title||'Performance Navigator')}</span></a>
    <button class="nav-size" id="navCollapse" type="button" data-act="nav-collapse" aria-label="Compact sidebar" aria-pressed="${minimized}" title="${minimized?'Expand sidebar':'Minimize sidebar'}">${icon(minimized?'right':'left')}</button></div>`+
   navGroups(visible.filter(x=>x.group!=='Preferences'),link,'nav')+
   navGroups(visible.filter(x=>x.group==='Preferences'),link,'nav-prefs')+`<div class="sp"></div><p class="nav-footer">Demo workspace</p>`+
   `<button class="more-btn ${r.m?'':'on'}" id="navMore" data-act="more" style="--o:5" aria-label="More screens" aria-haspopup="dialog" aria-controls="sheet" aria-expanded="${overlay?.id==='sheet'}">${icon('more')}<span>More</span></button>`;
  if(overlay?.id!=='sheet') $('#sheet').innerHTML=`<div class="grab" aria-hidden="true"></div><div class="sheet-heading"><h2>More screens</h2><button class="ibtn" data-close aria-label="Close more screens">${icon('x')}</button></div>`+navGroups(visible.filter(x=>!x.m),link,'sheet')+`<button data-act="logout">${icon('logout')}<span>Sign out</span></button>`;
}
const PORTRAIT=`<svg viewBox="0 0 40 40" aria-hidden="true"><defs><linearGradient id="pgr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1f3766"/><stop offset="1" stop-color="#c79a3e"/></linearGradient></defs><rect width="40" height="40" fill="url(#pgr)"/><circle cx="20" cy="16" r="7" fill="#f4ecdc"/><path d="M5 40c1.5-9 8-13 15-13s13.5 4 15 13z" fill="#f4ecdc"/></svg>`;
function photoHtml(p,size){const src=photos[p.id]||(root&&p.id===root.id&&VIEWER&&VIEWER.isOwner&&VIEWER.avatarUrl?VIEWER.avatarUrl:null);return src?`<img class="ph" src="${esc(src)}" alt="${esc(nm(p))}" style="width:${size}px;height:${size}px">`:`<span class="ph" style="width:${size}px;height:${size}px" role="img" aria-label="${esc(nm(p))}">${PORTRAIT}</span>`}
const slug=s=>s.normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z\s-]/g,'').trim().split(/\s+/);
function emailOf(p){if(p.id===root.id&&p.name==='You')return 'you@company.example';const w=slug(p.name);return (w.length>1?w[0]+'.'+w[w.length-1]:w[0])+'@company.example'}
function isDark(){return themeNow()==='dark'}
function renderTop(r=route()){
  const m=me(), n=isMgr()?activity().length:0;
  $('#topbar').innerHTML=`<div class="tb-l"><a class="tb-logo" href="#home" aria-label="Performance Navigator home"><b class="brand-mark" aria-hidden="true">${icon('chart')}</b><span>${esc(C.title||'Performance Navigator')}</span></a><span class="crumb"><span>${esc(r.group)}</span>${icon('right')}<b>${esc(routeLabel(r))}</b></span></div>
  <div class="tb-r">${r.id==='home'?'':`<a class="tb-date" href="#calendar">${icon('cal')}<time datetime="${ds(NOW)}">${esc(weekdayDate(NOW,true))}</time></a>`}
   <button class="ibtn lg" id="themeToggle" data-act="theme" aria-label="Switch to ${isDark()?'light':'dark'} theme">${icon(isDark()?'sun':'moon')}</button>
   ${isMgr()&&C.widgets.activity&&n?`<a class="ibtn lg bell" href="#home" data-act="home-updates" aria-label="${n} team update${n===1?'':'s'}">${icon('bell')}<i aria-hidden="true"></i></a>`:''}
   <div class="me-wrap"><button class="me-btn" id="accountToggle" data-act="menu" aria-controls="meMenu" aria-expanded="false" aria-label="Account menu for ${esc(nm(m))}">${photoHtml(m,40)}<span class="tx"><b>${esc(nm(m))}</b><span>${esc(m.title)}</span></span>${icon('down','width:14px;height:14px')}</button>
    <div class="menu" id="meMenu" hidden><div class="mh">${photoHtml(m,48)}<span style="min-width:0"><b>${esc(nm(m))}</b><span>${esc(emailOf(m))}</span></span></div>
     ${m.id!==root.id?`<a href="#scorecard">${icon('gauge')}My scorecard</a>`:''}
     <button data-act="photo">${icon('user')}${photos[m.id]?'Change photo':'Add your photo'}</button>
     ${photos[m.id]?`<button data-act="rmphoto">${icon('x')}Remove photo</button>`:''}
     <a href="#preferences">${icon('gear')}Settings</a>
     <button data-act="logout">${icon('logout')}Sign out</button></div></div></div>`;
}
function renderLogin(){
  const picks=[root,...directs().slice(0,1),...staff().filter(p=>p.id!==root.id&&p.manager!==root.id).slice(0,2)];
  const identity=esc(C.title||'Performance Navigator');
  $('#login').innerHTML=`<div class="lg-shell">
   <section class="lg-art" aria-labelledby="lg-intro">
    <div class="lg-brand"><span class="brand-mark">${icon('chart')}</span><span>${identity}</span></div>
    <div class="lg-intro"><p class="lg-kicker">Workforce &amp; performance</p><h2 id="lg-intro">Plan the week.<br><em>See the whole team.</em></h2>
     <p class="lg-intro-description">Schedules, skills, and scorecards in one workspace.</p></div>
    <svg class="lg-compass" viewBox="0 0 440 156" fill="none" aria-hidden="true" focusable="false">
     <g class="lg-compass-guides">
      <path d="M8 78h404M8 138h404M278 4v148"/>
      <circle cx="278" cy="78" r="67"/><circle cx="278" cy="78" r="53" stroke-dasharray="1 5"/>
      <path d="M278 11v8m0 118v8m67-67h-8m-118 0h-8M231 31l5 5m84 84 5 5m0-94-5 5m-84 84-5 5"/>
     </g>
     <path class="lg-compass-trail" pathLength="100" d="M12 138h108c16 0 28-5 39-16l48-48"/>
     <circle class="lg-compass-pulse" cx="207" cy="74" r="3"/>
     <circle class="lg-compass-point" cx="207" cy="74" r="3"/>
     <g class="lg-compass-rotor" transform="rotate(32 278 78)">
      <path class="lg-compass-needle" d="m278 26 13 62-13-10-13 10Z"/>
      <path class="lg-compass-tail" d="m278 130-13-62 13 10 13-10Z"/>
     </g>
     <circle class="lg-compass-hub" cx="278" cy="78" r="3"/>
    </svg>
   </section>
   <section class="lg-card">
    <header class="lg-heading"><span class="lg-badge">Demo workspace</span><h1 id="lgTitle" tabindex="-1">Sign in</h1><p>Enter a demo account or choose a view below.</p></header>
    <form id="loginForm" class="form" novalidate autocomplete="off">
     <div class="lg-field"><label for="lgEmail">Demo email</label><input class="inp lg-in" id="lgEmail" type="email" autocapitalize="none" spellcheck="false" placeholder="name@company.example" aria-describedby="lgErr" required></div>
     <div class="lg-field"><label for="lgPw">Demo password</label><div class="pw"><input class="inp lg-in" id="lgPw" type="password" aria-describedby="lg-note lgErr" required><button type="button" class="pw-t" data-act="pw" aria-controls="lgPw" aria-label="Show password" aria-pressed="false">Show</button></div></div>
     <label class="chk lg-remember"><input type="checkbox" id="lgRem" checked>Keep me signed in on this browser</label>
     <div class="err lg-error" id="lgErr" role="alert"></div>
     <button class="btn-peach lg-go" type="submit">Sign in ${icon('right','width:16px;height:16px')}</button>
    </form>
    <section class="lg-demo" aria-labelledby="lg-demo-title"><h2 id="lg-demo-title">Try a demo view</h2>
     <div class="lg-demo-grid">${picks.map((p,i)=>`<button class="dchip" type="button" data-demo="${esc(p.id)}"><span class="lg-demo-icon">${icon(i===0?'users':'user')}</span>
       <span class="lg-demo-label"><b>${i===0?'Manager':`Employee ${i}`}</b><small>${i===0?'Team workspace':'Personal workspace'}</small></span>${icon('right')}</button>`).join('')}</div>
     <p class="lg-note" id="lg-note">${icon('lock')}<span><strong>Do not enter a real password.</strong> Demo passwords are not checked, stored, or sent.</span></p>
    </section>
   </section></div>`;
}
function signIn(){
  const email=$('#lgEmail'),password=$('#lgPw'),err=$('#lgErr');
  err.textContent='';email.removeAttribute('aria-invalid');password.removeAttribute('aria-invalid');
  const reject=(input,message)=>{err.textContent=message;input.setAttribute('aria-invalid','true');input.focus()};
  const address=email.value.trim().toLowerCase();
  if(!address||email.validity.typeMismatch){reject(email,'Enter a valid demo email address.');return}
  if(!password.value){reject(password,'Enter a demo password.');return}
  const person=staff().find(p=>emailOf(p)===address);
  if(!person){reject(email,'No demo account uses that email. Choose a demo view below.');return}
  enterWorkspace(person,$('#lgRem').checked);
}
function enterWorkspace(p,remember){
  session={id:p.id}; store.set(SES,remember?session:null);
  ui.report={}; ui.cal=newScheduleView(); ui.wf=newWorkforceView(); ui.templates=newTemplateView(); ui.talent=newTalentView();
  render(); window.scrollTo(0,0); $('#view').focus({preventScroll:true});
  toast(`Signed in as ${p.id===root.id&&p.name==='You'?'manager':p.name}`);
}
function handlePhoto(f){
  if(!f||!/^image\//.test(f.type)){toast('Choose an image file');return}
  const rd=new FileReader(); rd.onload=()=>{const img=new Image();img.onload=()=>{const z=192,c=document.createElement('canvas');c.width=c.height=z;const k=Math.max(z/img.width,z/img.height),w=img.width*k,h=img.height*k;
    c.getContext('2d').drawImage(img,(z-w)/2,(z-h)/2,w,h);photos[me().id]=c.toDataURL('image/jpeg',.85);store.set(PKEY,photos);render();toast('Photo updated')};
    img.onerror=()=>toast("That image couldn't be read. Try a JPG or PNG.");img.src=rd.result}; rd.readAsDataURL(f);
}
function render(){
  index(); applyCustom();
  const ready=dbState==='ready'&&people.length&&root;
  $('#state').hidden=!!ready;
  if(!ready){if(overlay?.id!=='modal')closeAll(false);watchGrowth();$('#app').hidden=true;$('#login').hidden=true;renderState();return}
  const u=me();
  if(session&&(!u||u.open)){session=null;store.set(SES,null)}
  $('#app').hidden=!session; $('#login').hidden=!!session;
  if(!session){watchGrowth();renderLogin();return}
  if(location.hash==='#team-scorecard'){
    if(isMgr()) ui.report.scorecard={kind:'team',value:''};
    history.replaceState(null,'',isMgr()?'#scorecard':'#home');
  }
  const requested=requestedRoute(),r=route();
  if(requested&&!canOpenRoute(requested)) history.replaceState(null,'','#home');
  watchGrowth(r.id);
  renderNav(r); renderTop(r);
  $('#view').dataset.route=r.id;
  $('#view').innerHTML=r.render();
  if(r.id==='home') afterHome();
}
systemTheme.addEventListener('change',()=>{applyCustom();if(!$('#app').hidden)renderTop()});
window.addEventListener('hashchange',()=>{
  closeAll(false);render();
  const jump=ui.homeJump&&document.getElementById(ui.homeJump);
  ui.homeJump=null;
  if(jump) jump.focus();
  else if(!$('#app').hidden){window.scrollTo(0,0);$('#view').focus({preventScroll:true})}
});
function screenHead(group,title,description,actions='',id=''){
  return `<header class="workspace-head"><div><p class="workspace-kicker">${esc(group)}</p><h1${id?` id="${id}"`:''}>${title}</h1>${description?`<p>${description}</p>`:''}</div>${actions?`<div class="ctl">${actions}</div>`:''}</header>`;
}
const viewHead=(title,description,actions)=>screenHead(route().group,title,description,actions);

/* =================== HOME =================== */
const collapsed=new Set(); let collapsedInit=false;
function recurringOneOnOne(p){
  const manager=byId.get(p.manager), [day,time]=Array.isArray(p.oo)?p.oo:[];
  return manager&&!manager.open&&Number.isInteger(day)&&day>=0&&day<=6&&typeof time==='string'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(time)?{manager,day,time}:null;
}
const meetingPartner=(manager)=>manager.id===root.id&&manager.name==='You'?'your manager':manager.name;
function recurringMeetings(members,days){
  return members.flatMap(p=>{
    const cycle=recurringOneOnOne(p);
    return cycle?days.filter(d=>d.getDay()===cycle.day&&working(availability(p,d))).map(date=>({p,date,...cycle})):[];
  }).sort((a,b)=>a.date-b.date||a.time.localeCompare(b.time)||a.p.name.localeCompare(b.p.name));
}
const homeDate=d=>`<time datetime="${ds(d)}">${esc(weekdayDate(d,true))}</time>`;
const homeActions=(items)=>`<nav class="glass pad home-actions" aria-label="Quick actions"><h2>Quick actions</h2>
  <ul>${items.map(([url,ic,title,desc])=>`<li><a href="#${url}"><span class="ichip">${icon(ic)}</span><span><b>${title}</b><small>${desc}</small></span>${icon('right')}</a></li>`).join('')}</ul></nav>`;
function homeToday(person,roster){
  const states=roster.map(p=>availability(p,NOW));
  const {total,counts}=scheduleCounts(states);
  const nAway=states.filter(away).length, denominator=total+nAway;
  const metrics=[['onsite','Onsite',counts.onsite],['remote','Remote',counts.remote],['available','Location not set',counts.available],['away','On leave',nAway]];
  const date=`<div class="home-date">${icon('cal')}${homeDate(NOW)}</div>`;
  if(person){
    const s=visibleDay(person,states[0]), active=working(s), h=holidayFor(person,ds(NOW));
    const allowance=balance(person).vacation;
    return `<section class="home-today schedule-statuses" aria-labelledby="home-today-title">${date}<h2 id="home-today-title">Today's schedule</h2>
      <p class="home-shift"><strong>${active?'Scheduled to work':s==='holiday'&&h?esc(h):WF_STATUS[s]}</strong>${active?`<span class="home-site" data-wf-state="${s}"${s==='available'?' data-site-code="NA"':''}>${workLocationLabel(s)}</span>`:''}</p>
      <p>${allowance.allow-allowance.taken-allowance.booked} annual leave days available after booked time off.</p>
      ${smallLink('#calendar','Open Schedule &amp; Leave','data-act="home-calendar"')}</section>`;
  }
  return `<section class="home-today" aria-labelledby="home-today-title">${date}<h2 id="home-today-title">Planned availability</h2>
    <p class="home-working"><strong><span data-home-stat="working">${total}</span> working <span class="home-away">/ ${nAway} on leave</span></strong>
      <small>${denominator} scheduled, including leave</small></p>
    ${denominator?`<div class="home-capacity-bar" aria-hidden="true">${metrics.filter(m=>m[2]).map(([mode,,n])=>`<i data-mode="${mode}" style="flex:${n}"></i>`).join('')}</div>`:''}
    <dl class="home-capacity">${metrics.map(([mode,label,n])=>`<div data-mode="${mode}"><dt>${label}</dt><dd>${n}</dd></div>`).join('')}</dl>
    ${smallLink('#workforce','Open today’s workforce plan','data-act="home-workforce"')}</section>`;
}
function homePersonRow(p,sub,showStatus=false){
  const state=showStatus?visibleDay(p,availability(p,NOW)):null;
  return `<button class="rowbtn" type="button" id="home-person-${esc(p.id)}" data-open="${esc(p.id)}"><span aria-hidden="true">${av(p,34)}</span><span class="meta"><b>${esc(nm(p))}</b><span>${esc(sub)}</span></span>${state?wfStatus(state):icon('right')}</button>`;
}
function homeMeetings(meetings,employee){
  return meetings.map(({p,manager,date,time})=>`<li><a class="home-meeting" href="#performance"${employee?'':` data-act="growth-for" data-id="${esc(p.id)}"`}><span class="meeting-date" aria-hidden="true"><small>${DAYS[date.getDay()]}</small><b>${date.getDate()}</b></span>
    <span><strong>${employee?`1:1 with ${esc(meetingPartner(manager))}`:esc(nm(p))}</strong><small>${homeDate(date)} &middot; ${esc(time)} &middot; ${S.ooDur} min</small></span>${icon('right')}</a></li>`).join('');
}
function vHomeEmp(){
  const p=me(), manager=byId.get(p.manager), score=scores(p), peers=teamMembers(p.team).filter(x=>x.id!==p.id&&x.id!==p.manager);
  const sk=skills(p), tracked=skillSet(p.team), atTarget=tracked.filter(s=>sk.team[s]>=sk.target[s]).length;
  const goals=Object.values(TEAM_GOALS).flat().filter(g=>g[1]===p.id);
  const meetings=recurringMeetings([p],Array.from({length:14},(_,i)=>addD(NOW,i))).slice(0,1);
  const leave=(LEAVE[p.id]||[]).filter(x=>plainDate(x.from)&&plainDate(x.to)&&x.to>=ds(NOW)).slice().sort((a,b)=>a.from.localeCompare(b.from)).slice(0,3);
  return workspaceHead('home-title','Workspace','My overview',`${esc(p.name)}${p.title||p.team||p.location?` &middot; ${subjectCaption(p)}`:''}`)+
    `<div class="home-lead">${homeToday(p,[p])}${homeActions([
      ['calendar','cal','Schedule &amp; Leave','Plan work and time off'],['performance','checkin','Performance &amp; 1:1s','Read shared feedback and follow-ups'],
      ['learning','book','Learning','See your development plan'],['scorecard','gauge','My scorecard','Review your quarterly example']
    ])}</div>
    <div class="home-columns"><div class="col">
      <section class="glass pad home-section" aria-labelledby="my-progress"><div class="hd"><div><h2 id="my-progress">Performance snapshot</h2><p class="section-caption">2026 example scores, not recorded ratings.</p></div>${smallLink('#scorecard','View scorecard')}</div>
        <div class="home-summary"><span><b>${scoreValue(cur(score))}</b> Q4 score / 5</span><span><b>${atTarget}/${tracked.length}</b> skills at target</span></div>
        <div aria-hidden="true">${lineChart([{vals:score.overall,color:'var(--accent)',area:true}],QS)}</div>
        ${quarterData(score.overall)}</section>
      <section class="glass pad home-section" aria-labelledby="my-goals"><div class="hd"><h2 id="my-goals">My goals</h2></div><div class="tgoal">${goals.map(goalRow).join('')||'<p class="empty">No personal goals assigned.</p>'}</div></section>
    </div><div class="col">
      <section class="glass pad home-section schedule-statuses" aria-labelledby="my-upcoming"><div class="hd"><h2 id="my-upcoming">Coming up</h2></div>
        <ul class="home-list">${homeMeetings(meetings,true)}${leave.map(x=>`<li class="home-leave"><span>${homeDate(pd(x.from))}${x.from!==x.to?` &ndash; ${homeDate(pd(x.to))}`:''}</span>${wfStatus(away(x.type)?x.type:'away')}</li>`).join('')}</ul>
        ${!meetings.length&&!leave.length?'<p class="empty">No upcoming recurring 1:1 or booked time off.</p>':''}</section>
      <section class="glass pad home-section home-team schedule-statuses" aria-labelledby="my-team"><div class="hd"><h2 id="my-team">My team</h2>${smallLink('#workforce','Team schedule','data-act="home-workforce"')}</div>
        <div class="list">${[...(manager?[manager]:[]),...peers].map(x=>homePersonRow(x,x.id===p.manager?'Manager':x.title,x.team===p.team)).join('')||'<p class="empty">No teammates are listed yet.</p>'}</div></section>
    </div></div>`;
}
function vHome(){
  if(!isMgr()) return vHomeEmp();
  const W=C.widgets, d=directs(), all=staff().filter(p=>p.id!==root.id), open=people.filter(managedVacancy);
  let h=workspaceHead('home-title','Workspace','Team overview','See today’s staffing and keep up with your people.',
    `<a class="btn-ghost icon-link" href="#appearance">${icon('brush')}Customize Home</a>${canManageData()?`<a class="btn-peach" href="#manage">${icon('users')}Manage team</a>`:''}`)+
    `<div class="home-lead">${homeToday(null,all)}${homeActions([
      ['performance','checkin','Performance &amp; 1:1s','Review progress and plan check-ins'],['learning','book','Learning','Manage employee development'],
      ['hiring','brief','Hiring','Track open roles and next steps'],['goals','target','KPIs &amp; OKRs','Review goals and key results']
    ])}</div>`;
  if(W.stats){
    const recent=all.filter(p=>{const s=pd(p.start);return s&&(NOW-s)/DAY<=90&&NOW>=s}).length;
    h+=`<section class="g4 home-stats" aria-label="Organization metrics">${statCard({title:'Headcount',value:all.length,unit:'people',change:`${recent} joined in the last 90 days`,icon:'users'})}
     ${statCard({title:'Direct reports',value:d.length,change:'Reporting to you',icon:'org'})}
     ${statCard({title:'Open roles',value:open.length,change:`Across ${new Set(open.map(p=>p.team)).size} teams`,icon:'brief',tone:'peach'})}
     ${statCard({title:'Example score, Q4',value:scoreValue(recordedAvg(all.map(p=>cur(scores(p))))),unit:'/ 5',change:'From the demo scorecard',icon:'gauge'})}</section>`;
  }
  const primary=[],secondary=[];
  if(W.directs) primary.push(`<section class="glass pad home-section schedule-statuses" aria-labelledby="home-directs"><div class="hd"><div><h2 id="home-directs">Direct reports <span class="count">${d.length}</span></h2><p class="section-caption">Today's planned status</p></div>${canManageData()?smallLink('#manage','View team'):''}</div>
    <div class="list directs">${d.map(p=>homePersonRow(p,[p.title,p.team].filter(Boolean).join(' / '),true)).join('')||'<p class="empty">No direct reports yet.</p>'}</div></section>`);
  if(W.teams){
    const rows=d.map(p=>({p,...under(p.id)})).filter(r=>r.f+r.o).sort((a,b)=>(b.f+b.o)-(a.f+a.o));
    const max=Math.max(1,...rows.map(r=>r.f+r.o));
    secondary.push(`<section class="glass pad home-section" aria-labelledby="home-team-size"><div class="hd"><div><h2 id="home-team-size">Reporting structure</h2><p class="section-caption">Staff and vacancies below each direct report</p></div></div>
      ${rows.length?`<ul class="home-list home-team-size">${rows.map(({p,f,o})=>`<li><b>${esc(p.name)}</b><span>${f} filled &middot; ${o} open</span><div class="track" aria-hidden="true"><span class="f" style="width:${f/max*100}%"></span><span class="o" style="width:${o/max*100}%"></span></div></li>`).join('')}</ul>`:'<p class="empty">No teams are listed below your direct reports.</p>'}</section>`);
  }
  if(W.ones){
    const up=recurringMeetings(d,Array.from({length:7},(_,i)=>addD(NOW,i)));
    primary.push(`<section class="glass pad home-section" aria-labelledby="home-meetings"><div class="hd"><div><h2 id="home-meetings">Recurring 1:1s</h2><p class="section-caption">Next 7 days</p></div>${smallLink('#calendar','Schedule')}</div>
      ${up.length?`<ul class="home-list">${homeMeetings(up.slice(0,5),false)}</ul>`:'<p class="empty">No recurring 1:1s over the next 7 days.</p>'}</section>`);
  }
  if(primary.length)h+=`<div class="${primary.length>1?'home-columns':'col'}">${primary.join('')}</div>`;
  if(W.activity){
    const items=activity();
    h+=`<section class="glass pad home-section" aria-labelledby="home-activity"><div class="hd"><h2 id="home-activity" tabindex="-1">Team updates <span class="count">${items.length}</span></h2></div>
      <div class="list">${items.map(x=>`<button class="rowbtn" data-open="${esc(x.p.id)}"><span aria-hidden="true">${av(x.p,32)}</span><span class="meta"><span class="home-activity-title">${x.html}</span><span>${x.sub}</span></span></button>`).join('')||'<p class="empty">No recent team updates.</p>'}</div></section>`;
  }
  if(W.hiring) secondary.push(`<section class="glass pad home-section" aria-labelledby="home-hiring"><div class="hd"><h2 id="home-hiring">Open roles <span class="count">${open.length}</span></h2>${smallLink('#hiring','View hiring')}</div>
    <div class="list">${open.slice(0,4).map(p=>`<button class="rowbtn" data-open="${esc(p.id)}"><span aria-hidden="true">${av(p,32)}</span><span class="meta"><b>${esc(p.title)}</b><span>${esc(p.team)} &middot; ${shownStatus(TAL.hiringStages,hiringPlanOf(p).stage)}</span></span></button>`).join('')||'<p class="empty">No open roles.</p>'}</div></section>`);
  if(secondary.length)h+=`<div class="${secondary.length>1?'home-columns':'col'}">${secondary.join('')}</div>`;
  if(W.org) h+=`<section class="glass pad home-section" id="org" aria-labelledby="home-org"><div class="hd"><h2 id="home-org">Org chart <span class="count">${people.length}</span></h2>
    <div class="ctl"><label class="search">${icon('search','width:15px;height:15px;color:var(--ink-3)')}<input id="q" type="search" value="${esc(ui.q)}" placeholder="Find a person or team" aria-label="Search the org chart"></label>
    <button class="btn-ghost" data-act="expand">Expand all</button><button class="btn-ghost" data-act="collapse">Collapse</button>
    <div class="zoom"><button data-act="zout" aria-label="Zoom out">−</button><button data-act="zfit">Fit</button><button data-act="zin" aria-label="Zoom in">+</button></div></div></div>
    <p id="orgMatches" class="section-caption home-tree-caption" role="status"></p>
    <div class="tree-wrap" id="treeWrap" role="region" aria-label="Scrollable org chart" tabindex="0"><div class="tree" id="tree"></div></div>
    <details class="home-org-list"><summary>Reporting lines as a list</summary><ul>${people.map(p=>`<li><strong>${esc(p.open?p.title:nm(p))}</strong> &middot; ${p.manager?`Reports to ${esc(nm(byId.get(p.manager)))}`:'Top of the organization'}</li>`).join('')}</ul></details></section>`;
  return h;
}
function afterHome(){ if($('#tree')) renderTree(); const q=$('#q'); if(q) q.oninput=e=>{ui.q=e.target.value.trim(); if(ui.q) people.filter(orgMatch).forEach(p=>expandTo(p.id));renderTree()} }
function activity(){
  const out=[];
  staff().forEach(p=>{ if(p.id===root.id) return; const m=byId.get(p.manager), s=pd(p.start);
    if(s){const ago=Math.round((NOW-s)/DAY); if(ago>=0&&ago<=120) out.push({p,html:`<b>${esc(p.name)}</b> joined ${esc(p.team)}`,sub:`${ago} days ago · reports to ${esc(first(m||root))}`,tag:['New',''],k:ago});
      const y=NOW.getFullYear()-s.getFullYear(); if(y>=1&&s.getMonth()===NOW.getMonth()) out.push({p,html:`<b>${esc(p.name)}</b> reaches ${y} year${y>1?'s':''}`,sub:`Work anniversary · ${fmtS(new Date(NOW.getFullYear(),s.getMonth(),s.getDate()))}`,tag:['Anniv.','mute'],k:Math.abs(NOW.getDate()-s.getDate())});}
    if(away(availability(p,NOW))) out.push({p,html:`<b>${esc(p.name)}</b> is on leave`,sub:'Today',k:-1});
  });
  return out.sort((a,b)=>a.k-b.k);
}
/* org chart */
function initCollapse(){collapsed.clear();people.forEach(p=>{const m=byId.get(p.manager);if(m&&m.id!==root.id&&m.manager!==root.id&&(kids.get(p.id)||[]).length)collapsed.add(p.id)});collapsedInit=true}
const orgMatch=p=>ui.q&&[p.name,p.title,p.team,p.open?'open role':''].some(s=>(s||'').toLowerCase().includes(ui.q.toLowerCase()));
function nodeHtml(p){
  const ch=kids.get(p.id)||[], hit=orgMatch(p),t=under(p.id),expanded=!collapsed.has(p.id);
  return `<div class="node ${p.id===root.id?'me':''} ${p.open?'open':''} ${hit?'match':''}" data-node="${esc(p.id)}">
   <button class="node-person" type="button" data-open="${esc(p.id)}" aria-label="${esc(nm(p))}, ${esc(p.title)}${hit?', search match':''}">
   ${av(p,34)}<span class="nm">${esc(nm(p))}</span><span class="tt">${esc(p.title)}</span>${p.team?`<span class="tg">${esc(p.team)}</span>`:''}
   </button>${ch.length?`<button class="tog" type="button" data-tog="${esc(p.id)}" aria-expanded="${expanded}" aria-label="${expanded?'Hide':'Show'} ${t.f+t.o} reports under ${esc(nm(p))}">${t.f+t.o}${icon('down')}</button>`:''}</div>`;
}
function liHtml(p,depth){
  const ch=kids.get(p.id)||[]; let sub='';
  if(ch.length&&!collapsed.has(p.id)){
    const lv=ch.filter(c=>!(kids.get(c.id)||[]).length), br=ch.filter(c=>(kids.get(c.id)||[]).length), stk=a=>`<ul class="vstack">${a.map(c=>`<li>${nodeHtml(c)}</li>`).join('')}</ul>`;
    sub=depth===0?`<ul>${ch.map(c=>liHtml(c,1)).join('')}</ul>`:!br.length?stk(lv):`<ul>${br.map(c=>liHtml(c,depth+1)).join('')}${lv.length?`<li class="grp">${stk(lv)}</li>`:''}</ul>`;
  }
  return `<li class="${ch.length?'haskids':''}">${nodeHtml(p)}${sub}</li>`;
}
function renderTree(){
  if(!collapsedInit) initCollapse();
  const tree=$('#tree');
  if(!tree) return;
  tree.innerHTML=`<ul>${liHtml(root,0)}</ul>`;
  tree.style.setProperty('--z',ui.zoom);
  $('#orgMatches').textContent=ui.q?`${people.filter(orgMatch).length} matching people or roles.`:'';
}
function expandTo(id){let p=byId.get(id);while(p&&p.manager){collapsed.delete(p.manager);p=byId.get(p.manager)}}
function focusNode(id){
  if(!isMgr())return;
  if(!C.widgets.org){toast('Turn on the org chart in Customize to see it');return}
  if(route().id!=='home'){location.hash='home';setTimeout(()=>focusNode(id),60);return}
  expandTo(id);renderTree();$('#org').scrollIntoView({block:'start'});
  const el=document.querySelector(`[data-node="${CSS.escape(id)}"]`);if(!el)return;const w=$('#treeWrap'),r=el.getBoundingClientRect(),wr=w.getBoundingClientRect();
  w.scrollLeft+=r.left-wr.left-wr.width/2+r.width/2;w.scrollTop+=r.top-wr.top-wr.height/3;el.classList.add('flash');el.querySelector('button')?.focus({preventScroll:true});
}

/* =================== HIRING, LEARNING & CHECK-INS =================== */
const growthPages=new Set(['learning','performance']);
const sharedGrowthPath=pid=>`growth/${pid}`;
const notesPath=(owner,pid)=>`growthNotes/${owner}/employees/${pid}`;
const growthList=(data,key)=>Array.isArray(data?.[key])?data[key].filter(item=>typeof item?.id==='string'&&typeof item.title==='string'):[];
const dateText=date=>plainDate(date)?`<time datetime="${date}">${esc(weekdayDate(pd(date),true))}</time>`:'';
let growth=null;
function growthSubject(){
  const p=isMgr()?byId.get(ui.talent.person):me();
  const access=talentAccess(p);
  return (isMgr()?access.notes:access.read)?p:null;
}
function watchGrowth(page){
  const person=growthPages.has(page)&&growthSubject();
  const key=person?`${session.id}:${page}:${person.id}`:null;
  if((growth?.key??null)===key) return;
  growth?.stops.forEach(stop=>stop());
  growth=null;
  if(!person) return;
  const view=growth={key,person:person.id,state:'loading',record:null,notesState:'loading',notes:null,draft:null,stops:[]};
  function listen(path,dataKey,stateKey){
    const update=(state,value)=>{
      if(growth!==view) return;
      if(view[stateKey]===state&&JSON.stringify(view[dataKey])===JSON.stringify(value)) return;
      view[stateKey]=state;view[dataKey]=value;scheduleRender();
    };
    view.stops.push(DB.doc(path).onSnapshot(s=>update('ready',s.exists?s.data():{}),()=>update('error',null)));
  }
  listen(sharedGrowthPath(person.id),'record','state');
  if(page==='performance'&&talentAccess(person).notes) listen(notesPath(session.id,person.id),'notes','notesState');
}
function workspaceHead(id,group,title,sub,actions=''){
  return screenHead(group,esc(title),sub,actions,id);
}
const optionList=(labels,selected)=>Object.entries(labels).map(([value,label])=>`<option value="${value}"${value===selected?' selected':''}>${label}</option>`).join('');
const shownStatus=(labels,status)=>Object.hasOwn(labels,status)?labels[status]:'Unknown status';
const smallLink=(href,label,extra='')=>`<a class="text-link" href="${href}" ${extra}>${label} ${icon('right')}</a>`;
const safeTextBlock=(label,value)=>value?`<dt>${label}</dt><dd>${esc(value)}</dd>`:'';
const subjectCaption=p=>[p.title,p.team,p.location].filter(Boolean).map(esc).join(' &middot; ');
function growthHeading(title,group,sub){
  const person=growthSubject();
  const selectable=isMgr()?staff().filter(p=>talentAccess(p).notes):[];
  const choose=isMgr()?`<label class="workspace-select" for="talentPerson">Employee
    <select class="sel" id="talentPerson"><option value="">Select an employee</option>${personOpts(person?.id,selectable)}</select></label>`:'';
  return workspaceHead('talent-title',group,title,sub,choose)+
    (person?`<div class="growth-person">${av(person,44)}<div><strong>${esc(person.name)}</strong><span>${subjectCaption(person)}</span></div><span class="growth-badge">${isMgr()?'Employee record':'Your record'}</span></div>`:'');
}
function growthMessage(){
  if(!growth) return isMgr()?'<p class="empty">Select an employee to open their record.</p>':'<p class="empty">Your record is unavailable.</p>';
  return growth.state==='ready'?'':`<p class="empty" role="status">${growth.state==='error'?'Could not load this employee record. Reload the page to try again.':'Loading employee record...'}</p>`;
}
const managedVacancy=p=>isMgr()&&p?.open&&TAL.reportsTo(p,session.id,byId);
const hiringPlanOf=p=>Object.hasOwn(TAL.hiringStages,p.hiringPlan?.stage)?p.hiringPlan:{stage:'planning'};
function vHiring(){
  const roles=people.filter(managedVacancy), active=ui.talent.stage;
  const visible=active?roles.filter(role=>hiringPlanOf(role).stage===active):roles;
  const options=[['','All open roles'],...Object.entries(TAL.hiringStages)];
  return workspaceHead('hiring-title','Team operations','Hiring','Track open roles, pipeline stages, and the next step for each vacancy.',
    canManageData()?`<button class="btn-peach" type="button" id="addHiringRole" data-act="hire-add">${icon('plus')}Add open role</button>`:'')+
    `<div class="hiring-stage" role="group" aria-label="Filter open roles by stage">${options.map(([stage,label])=>`<button type="button" id="hire-${stage||'all'}" data-act="hire-stage" data-stage="${stage}" aria-pressed="${stage===active}"><b>${stage?roles.filter(p=>hiringPlanOf(p).stage===stage).length:roles.length}</b><span>${label}</span></button>`).join('')}</div>
    <section class="glass pad growth-section" aria-labelledby="vacancies-title"><div class="hd"><h2 id="vacancies-title">Open roles <span class="count">${visible.length}</span></h2></div>
      ${visible.length?`<ul class="growth-list">${visible.map(p=>{
        const plan=hiringPlanOf(p);
        return `<li class="growth-item"><div class="growth-item-head"><div><h3>${esc(p.title)}</h3><p>${[p.team,p.location].filter(Boolean).map(esc).join(' &middot; ')}</p></div>
          <span class="growth-badge">${shownStatus(TAL.hiringStages,plan.stage)}</span></div>
          <dl>${plan.target?safeTextBlock('Target date',plainDate(plan.target)?weekdayDate(pd(plan.target),true):'Date unavailable'):''}${safeTextBlock('Next step',plan.next)}</dl>
          ${canManageData()?`<button class="btn-ghost" type="button" id="hire-plan-${esc(p.id)}" data-act="hire-edit" data-id="${esc(p.id)}" aria-label="Edit hiring plan for ${esc(p.title)}">Edit hiring plan</button>`:''}</li>`;
      }).join('')}</ul>`:`<p class="empty">${roles.length?'No open roles in this stage.':'No open roles have been added.'}</p>`}
      <p class="growth-footnote">This board tracks vacancies, not applicants. Do not enter candidate details.</p>
    </section>`;
}
function vLearning(){
  const head=growthHeading('Learning','Development',isMgr()?'Set learning activities for an employee and track their progress.':'View your learning activities, target dates, and next steps.');
  const message=growthMessage();
  if(message) return head+message;
  const p=growthSubject(), edit=talentAccess(p).write;
  const entries=growthList(growth.record,'learning').sort((a,b)=>(a.status==='completed')-(b.status==='completed')||String(a.target||'9999').localeCompare(b.target||'9999'));
  const counts=Object.entries(TAL.learningStatuses).map(([key,label])=>[entries.filter(x=>x.status===key).length,label]);
  return head+growthMetrics(counts,'Learning progress')+
    `<section class="glass pad growth-section" aria-labelledby="learning-title"><div class="hd"><h2 id="learning-title">Learning plan</h2>${edit?`<button class="btn-peach" id="addLearning" data-act="learning-edit">${icon('plus')}Add activity</button>`:''}</div>
      ${entries.length?`<ul class="growth-list learning-list">${entries.map(item=>`<li class="growth-item"><div class="growth-item-head"><div><h3>${esc(item.title)}</h3><p>${item.skill?`Skill: ${esc(item.skill)}`:'No linked skill'}</p></div><span class="growth-badge" data-status="${esc(item.status)}">${shownStatus(TAL.learningStatuses,item.status)}</span></div>
        <dl>${item.target?`<dt>Target date</dt><dd>${dateText(item.target)||'Date unavailable'}${item.status!=='completed'&&item.target<ds(NOW)?' <span class="growth-late">Past target</span>':''}</dd>`:''}${safeTextBlock('Next step',item.next)}</dl>
        ${edit?growthEditButton('learning-edit','Edit activity',item):''}</li>`).join('')}</ul>`:`<p class="empty">${edit?'Add a course, practice activity, or coaching milestone.':'No learning activities have been assigned.'}</p>`}
      <p class="growth-footnote">Learning status does not change Skills Matrix ratings.</p></section>`;
}
const growthMetrics=(counts,label)=>`<dl class="growth-metrics" aria-label="${label}">${counts.map(([value,title])=>`<div><dt>${title}</dt><dd>${value}</dd></div>`).join('')}</dl>`;
const growthEditButton=(act,label,item)=>`<button class="btn-ghost" type="button" id="${act}-${esc(item.id)}" data-act="${act}" data-id="${esc(item.id)}" aria-label="${label}: ${esc(item.title)}">${label}</button>`;
function vPerformance(){
  const head=growthHeading('Performance & 1:1s','Performance',isMgr()?'Plan check-ins and track an employee’s progress over time.':'Read your shared check-ins, ratings, and follow-up actions.');
  const message=growthMessage();
  if(message) return head+message;
  const person=growthSubject(), access=talentAccess(person);
  const entries=growthList(growth.record,'checkins');
  const stamp=x=>`${x.date||''}T${x.time||''}`;
  const latest=entries.filter(x=>x.status==='completed'&&Number.isFinite(x.rating)).sort((a,b)=>stamp(b).localeCompare(stamp(a)))[0];
  const upcoming=x=>x.status==='planned'&&x.date>=ds(NOW);
  const timeline=entries.slice().sort((a,b)=>{
    const x=upcoming(a),y=upcoming(b);
    return x!==y?Number(y)-Number(x):x?stamp(a).localeCompare(stamp(b)):stamp(b).localeCompare(stamp(a));
  });
  const cycle=recurringOneOnOne(person);
  return head+growthMetrics([[latest?`${latest.rating.toFixed(1)} / 5`:'&mdash;','Latest recorded rating'],
    [entries.filter(upcoming).length,'Upcoming check-ins'],[entries.filter(x=>x.status==='completed').length,'Completed check-ins']],'Check-in summary')+
    `<div class="${access.notes?'growth-columns':'col'}"><section class="glass pad growth-section" aria-labelledby="checkins-title">
      <div class="hd"><div><h2 id="checkins-title">Shared check-ins</h2><p class="section-caption">Visible to ${isMgr()?'this employee and to you':'you and the workspace manager'}.</p></div>
      ${access.write?`<button class="btn-peach" id="addCheckIn" data-act="checkin-edit">${icon('plus')}Add check-in</button>`:''}</div>
      ${cycle?`<p class="growth-recurring">${icon('cal')}<span>Recurring 1:1: ${DAYF[cycle.day]} at ${esc(cycle.time)} &middot; ${S.ooDur} min. ${smallLink('#calendar','Schedule &amp; Leave')}</span></p>`:''}
      ${timeline.length?`<ol class="growth-list checkin-list">${timeline.map(item=>`<li class="growth-item"><div class="growth-item-head"><div><h3>${esc(item.title)}</h3><p>${dateText(item.date)||'Date unavailable'}${item.time?` &middot; ${esc(item.time)}`:''}</p></div>
        <span class="growth-badge" data-status="${esc(item.status)}">${shownStatus(TAL.checkInStatuses,item.status)}</span></div>
        <dl>${Number.isFinite(item.rating)?safeTextBlock('Rating',`${item.rating.toFixed(1)} / 5`):''}${safeTextBlock('Summary',item.summary)}${safeTextBlock('Next steps',item.next)}</dl>
        ${access.write?growthEditButton('checkin-edit','Edit check-in',item):''}</li>`).join('')}</ol>`:'<p class="empty">No dated check-ins have been recorded.</p>'}
      <p class="growth-footnote">Dated check-ins are tracked here only. They do not send invites or change the recurring calendar.</p>
    </section>${access.notes?managerNotesView(access.write):''}</div>`;
}
function managerNotesView(edit){
  const title='<h2 id="manager-notes-title">Manager notes</h2>';
  const message=growth.notesState==='error'?'Could not load manager notes. Reload to try again.':
    growth.notesState!=='ready'?'Loading manager notes...':'';
  const notes=growth.draft??growth.notes??{};
  return `<section class="glass pad growth-section manager-notes" aria-labelledby="manager-notes-title">
    <div class="hd">${title}<span class="growth-badge">${icon('lock')} Manager view</span></div>
    <p id="growthNotesHint">Not shown in the employee view. Use fictional notes only; demo data is stored in this browser.</p>
    ${message?`<p class="empty" role="status">${message}</p>`:edit?`<form id="growthNotesForm" class="form" aria-describedby="growthNotesHint">
      <label>Comments<textarea class="inp" name="comments" maxlength="2000" rows="4">${esc(notes.comments)}</textarea></label>
      <label>Analysis<textarea class="inp" name="analysis" maxlength="2000" rows="5">${esc(notes.analysis)}</textarea></label>
      <div class="err" id="growthNotesErr" role="alert"></div><button class="btn-peach" type="submit" id="saveGrowthNotes"${growth.saving?' disabled':''}>Save manager notes</button>
    </form>`:`<dl>${safeTextBlock('Comments',notes.comments)}${safeTextBlock('Analysis',notes.analysis)}</dl>${!notes.comments&&!notes.analysis?'<p class="empty">No manager notes.</p>':''}`}
  </section>`;
}
const formValues=form=>Object.fromEntries(new FormData(form));
function growthFormValues(){
  const form=$('#edForm');
  if(!form.reportValidity()) throw 'Correct the highlighted field.';
  return formValues(form);
}
const dateField=(label,name,value,required='')=>`<label>${label}<input class="inp" name="${name}" type="date" min="1900-01-01" max="9999-12-31" value="${esc(value)}" ${required}></label>`;
const notesField=(label,name,value,limit)=>`<label>${label}<textarea class="inp" name="${name}" maxlength="${limit}" rows="3">${esc(value)}</textarea></label>`;
function assertTalentWriter(owner,pid){
  if(session?.id!==owner||!talentAccess(byId.get(pid)).write) throw 'You cannot edit this employee’s record.';
}
async function changeGrowth(owner,pid,key,id,value){
  const path=sharedGrowthPath(pid);
  await q(path,async()=>{
    assertTalentWriter(owner,pid);
    const ref=DB.doc(path), snap=await ref.get(), data=snap.exists?snap.data():{};
    const items=growthList(data,key);
    const target=id?items.findIndex(item=>item.id===id):-1;
    if(id&&target<0) throw 'This record has been removed. Close the editor and try again.';
    if(target<0) items.push({...value,id:crypto.randomUUID?.()||uid(value.title)});
    else if(value) items[target]={...value,id};
    else items.splice(target,1);
    const record={learning:growthList(data,'learning'),checkins:growthList(data,'checkins'),[key]:items};
    assertTalentWriter(owner,pid);
    await ref.set(record);
  });
  toast(value?'Record saved':'Record removed');
}
function growthEditor(key,id){
  const page=key==='learning'?'learning':'performance', p=growthSubject();
  if(route().id!==page||growth?.state!=='ready'||!talentAccess(p).write){toast('Choose an employee whose record you can edit.');return}
  const item=id?growthList(growth.record,key).find(entry=>entry.id===id):{};
  if(!item){toast('This record is unavailable.');return}
  const isLearning=key==='learning', owner=session.id, title=isLearning?'learning activity':'check-in';
  const skillOptions=isLearning?[...new Set([...skillSet(p.team),...(item.skill?[item.skill]:[])])]:[];
  const body=`<div class="form growth-form"><p>${isLearning?'The activity and next step are visible to the employee.':'The topic, rating, summary, and next steps are visible to the employee. Use Manager notes for comments and analysis.'}</p>
    <label>${isLearning?'Activity':'Topic'}<input class="inp" name="title" maxlength="120" value="${esc(item.title)}" required></label>
    ${isLearning?`<div class="two"><label>Status<select class="inp" name="status">${optionList(TAL.learningStatuses,item.status||'planned')}</select></label>${dateField('Target date (optional)','target',item.target)}</div>
    <label>Linked skill (optional)<select class="inp" name="skill"><option value="">None</option>${skillOptions.map(s=>`<option value="${esc(s)}"${s===item.skill?' selected':''}>${esc(s)}</option>`).join('')}</select></label>${notesField('Next step (optional)','next',item.next,400)}`:
    `<div class="two">${dateField('Date','date',item.date||ds(NOW),'required')}<label>Time (optional)<input class="inp" type="time" name="time" value="${esc(item.time)}"></label></div>
    <div class="two"><label>Status<select class="inp" name="status">${optionList(TAL.checkInStatuses,item.status||'planned')}</select></label><label>Rating (completed only, optional)<input class="inp" type="number" min="1" max="5" step="0.1" name="rating" value="${esc(item.rating)}"></label></div>
    ${notesField('Shared summary (optional)','summary',item.summary,1000)}${notesField('Shared next steps (optional)','next',item.next,1000)}`}</div>`;
  openEditor(`${id?'Edit':'Add'} ${title} for ${p.name}`,body,()=>{
    const input=growthFormValues();
    return changeGrowth(owner,p.id,key,id,isLearning?TAL.learningItem(input,skillOptions):TAL.checkIn(input,ds(NOW)));
  },id?()=>changeGrowth(owner,p.id,key,id,null):null);
}
function hiringEditor(id){
  const p=byId.get(id), owner=session?.id;
  if(!canManageData()||route().id!=='hiring'||!managedVacancy(p)){toast('Choose an open role you can edit.');return}
  const plan=hiringPlanOf(p), path=`people/${id}`;
  openEditor(`Hiring plan: ${p.title}`,`<div class="form growth-form">
    <label>Hiring stage<select class="inp" name="stage">${optionList(TAL.hiringStages,plan.stage)}</select></label>
    ${dateField('Target date (optional)','target',plan.target)}${notesField('Next step (optional)','next',plan.next,400)}</div>`,async()=>{
    const hiringPlan=TAL.hiringPlan(growthFormValues());
    await q(path,async()=>{
      const ref=DB.doc(path), snap=await ref.get();
      if(session?.id!==owner||!canManageData()||!snap.exists||!managedVacancy({...snap.data(),id})) throw 'This vacancy is no longer available to edit.';
      await ref.update({hiringPlan});
    });
    toast('Hiring plan saved');
  });
}
async function saveGrowthNotes(form){
  const person=growthSubject(), view=growth, owner=session?.id;
  const err=$('#growthNotesErr'), button=form.querySelector('button[type="submit"]');
  if(route().id!=='performance'||!view||view.notesState!=='ready'||!talentAccess(person).write){toast('You cannot edit these notes.');return}
  if(view.saving) return;
  let notes;
  try{notes=TAL.managerNotes(formValues(form))}catch(e){if(!(e instanceof RangeError))throw e;err.textContent=e.message;return}
  err.textContent='';button.disabled=true;view.saving=true;
  const path=notesPath(owner,person.id), draft=view.draft;
  try{
    await q(path,()=>{assertTalentWriter(owner,person.id);return DB.doc(path).set(notes)});
    view.notes=notes;if(view.draft===draft)view.draft=null;
    if(growth===view) toast('Manager notes saved');
  }catch(e){err.textContent=typeof e==='string'?e:writeErr(e)}
  finally{view.saving=false;if(growth===view){const control=$('#saveGrowthNotes');if(control)control.disabled=false}}
}
async function deleteGrowth(pid,owner=session?.id){
  for(const path of [sharedGrowthPath(pid),...(owner?[notesPath(owner,pid)]:[])]){
    await q(path,async()=>{const ref=DB.doc(path);if((await ref.get()).exists)await ref.delete()});
  }
}

/* =================== SCORECARD =================== */
const quarterChange=(latest,earlier)=>latest!=null&&earlier!=null?r1(latest-earlier):null;
const signedScore=n=>n==null?'&mdash;':`${n>0?'+':''}${n.toFixed(1)}`;
const SCORE_SORTS=['name','overall',...DIMS];
const scoreSortLabel=k=>k==='name'?'Person':k==='overall'?'Overall':k;
function quarterMetrics(overall){
  const delta=quarterChange(overall[3],overall[2]);
  return `<section class="g3 score-metrics" aria-label="Quarterly score summary">
    ${statCard({title:'Q4 example',value:scoreValue(overall[3]),unit:'/ 5',change:'Latest quarter',icon:'gauge'})}
    ${statCard({title:'Q3 example',value:scoreValue(overall[2]),unit:'/ 5',change:'Previous quarter',icon:'chart'})}
    ${statCard({title:'Quarter change',value:signedScore(delta),change:delta==null?'No comparison available':'Q4 compared with Q3',icon:'arrow',tone:delta<0?'peach':''})}
  </section>`;
}
function quarterData(overall,comparison=null){
  return `<details class="home-trend-data"><summary>Quarterly score data</summary><table class="home-data"><caption class="sr-only">2026 example scores out of five</caption>
    <thead><tr><th scope="col">Quarter</th><th scope="col">Score / 5</th>${comparison?`<th scope="col">${esc(comparison.label)} / 5</th>`:''}</tr></thead>
    <tbody>${QS.map((q,i)=>`<tr><th scope="row">${q}</th><td>${scoreValue(overall[i])}</td>${comparison?`<td>${scoreValue(comparison.values[i])}</td>`:''}</tr>`).join('')}</tbody></table></details>`;
}
function scoreAnalysis(overall,dimensions,comparison=null){
  const hasBenchmark=comparison?.dimensions&&DIMS.some(d=>comparison.dimensions[d]!=null);
  return `<div class="score-analysis">
    <section class="glass pad score-trend"><div class="hd"><div><h2>Quarterly trend</h2><p class="section-caption">2026 example scores out of 5</p></div>
      ${comparison?`<div class="legend"><span><i style="background:var(--accent)"></i>In this view</span><span><i style="background:var(--ink-3)"></i>${esc(comparison.label)}</span></div>`:''}</div>
      <div aria-hidden="true">${lineChart([...(comparison?[{vals:comparison.values,color:'var(--ink-3)',dash:true,w:2}]:[]),{vals:overall,color:'var(--accent)',area:true}],QS,{h:136})}</div>
      ${quarterData(overall,comparison)}
    </section>
    <section class="glass pad score-dimensions"><div class="hd"><div><h2>Q4 dimensions</h2><p class="section-caption">${hasBenchmark?`Line: ${esc(comparison.label.toLowerCase())} average`:'Example scores out of 5'}</p></div></div>
      <dl class="bars">${DIMS.map(dim=>{
        const val=dimensions[dim], benchmark=comparison?.dimensions?.[dim];
        return `<div class="bar-row"><dt class="bn">${dim}</dt><dd class="track" aria-hidden="true">${val!=null?`<span class="${val<3?'o':'f'}" style="flex:0 0 ${val/5*100}%"></span>`:''}${benchmark!=null?`<span class="tick" style="left:${benchmark/5*100}%"></span>`:''}</dd>
          <dd class="bv"><b>${scoreValue(val)}</b>${benchmark!=null?`<span class="sr-only">, ${esc(comparison.label)} average ${scoreValue(benchmark)}</span>`:''}</dd></div>`;
      }).join('')}</dl>
    </section>
  </div>`;
}
function vScore(){
  const scope=reportScope('scorecard');
  const head=viewHead(isMgr()?'Scorecard':'My scorecard','Quarterly example scores on a 1&ndash;5 scale. Recorded check-in ratings are separate.')+
    (isMgr()?reportControls(scope):'');
  if(!scope.members.length) return head+`<p class="empty">No scorecards for this selection.</p>`;
  return head+(scope.kind==='individual'?individualScore(scope.members[0]):groupScore(scope));
}
function individualScore(p){
  const s=scores(p), tm=isMgr()?teamMembers(p.team).filter(x=>x.id!==p.id):[];
  const b=balance(p), sk=skills(p), m=byId.get(p.manager), tenure=yrs(p);
  const dimensions=Object.fromEntries(DIMS.map(dim=>[dim,s.dims[dim][3]]));
  const comparison=tm.length?{label:'Team',values:QS.map((_,i)=>recordedAvg(tm.map(x=>scores(x).overall[i]))),
    dimensions:Object.fromEntries(DIMS.map(dim=>[dim,recordedAvg(tm.map(x=>scores(x).dims[dim][3]))]))}:null;
  const ent=Object.entries(sk.team).sort((a,b)=>b[1]-a[1]);
  const goals=Object.values(TEAM_GOALS).flat().filter(g=>g[1]===p.id);
  const tgoals=isMgr()&&!goals.length?(TEAM_GOALS[p.team]||[]):goals;
  return `<section class="growth-person" aria-label="Employee scorecard">${av(p,44)}<div><strong>${esc(p.name)}</strong><span>${subjectCaption(p)}</span></div>
    ${m?`<span class="pill mute">Reports to ${esc(nm(m))}</span>`:''}${tenure!=null?`<span class="pill mute">${tenure.toFixed(1)} yrs tenure</span>`:''}</section>
  ${quarterMetrics(s.overall)}${scoreAnalysis(s.overall,dimensions,comparison)}
  <div class="g3">
    <section class="glass pad"><div class="hd"><h2>${isMgr()?(goals.length?'Goals owned':'Team goals'):'My goals'}</h2>${isMgr()?'<a href="#goals" class="lbl" style="text-decoration:none">All goals</a>':''}</div><div class="tgoal">${tgoals.map(goalRow).join('')||'<div class="empty">No goals set yet.</div>'}</div></section>
    <section class="glass pad"><div class="hd"><h2>Leave, ${NOW.getFullYear()}</h2><a href="#calendar" class="lbl" style="text-decoration:none" data-act="calfor" data-id="${esc(p.id)}">Calendar</a></div>${balanceHtml(b)}</section>
    <section class="glass pad"><div class="hd"><h2>Skills</h2><a href="#skills" class="lbl" style="text-decoration:none" data-act="skfor" data-id="${esc(p.id)}">View skills</a></div>
      <span class="lbl">Strongest</span><div class="list" style="margin:8px 0 14px">${ent.slice(0,3).map(([k,v])=>skillRow(k,v,sk.target[k])).join('')}</div>
      <span class="lbl">Growth areas</span><div class="list" style="margin-top:8px">${ent.slice(-2).reverse().map(([k,v])=>skillRow(k,v,sk.target[k])).join('')}</div></section>
  </div>`;
}
const skillRow=(k,v,t)=>`<div class="skill-row"><div><strong>${esc(k)}</strong><span>Level ${v}${t>v?` / target ${t}`:''}</span></div>
  <div class="track" aria-hidden="true"><span class="f" style="width:${v/4*100}%"></span>${t>v?`<span class="tick" style="left:calc(${t/4*100}% - 2px)"></span>`:''}</div></div>`;
function goalRow(g){const st=STATUS[g[3]],o=byId.get(g[1]);return `<div class="goal"><div class="top"><span>${esc(g[0])}</span><span class="pill ${st[1]}">${st[0]}</span></div>
  <div class="track"><span class="${g[3]==='behind'?'o':g[3]==='risk'?'w':'f'}" style="flex:0 0 ${g[2]*100}%"></span></div><div class="sub"><span>${o?esc(nm(o)):'Unassigned'}</span><span>${Math.round(g[2]*100)}%</span></div></div>`}
function balanceHtml(b,cards=false){
  const tone={vacation:'f',sick:'o',personal:'w',casual:'w'};
  return `<div class="bal${cards?' cal-balance-grid':''}">${Object.entries(b).filter(([,v])=>cards||v.allow!=null||v.note||v.taken||v.booked).map(([k,v])=>{
    const left=v.allow==null?null:v.allow-v.taken-v.booked;
    if(cards){
      const taken=v.allow>0?Math.min(100,v.taken/v.allow*100):0;
      const booked=v.allow>0?Math.min(100-taken,v.booked/v.allow*100):0;
      return `<article class="cal-balance-card" data-leave-type="${k}" data-wf-state="${k}">
        <h3>${calendarMark(k)} ${LEAVE_NAMES[k]}</h3>
        <p class="cal-balance-total">${left===null?'<strong class="uncapped">HR reference</strong><span>No fixed planning allowance here</span>':`<strong>${left}</strong><span>days remaining of ${v.allow}</span>`}</p>
        ${v.allow>0?`<div class="cal-balance-track" aria-hidden="true"><span style="width:${taken}%"></span><span style="width:${booked}%"></span></div>`:''}
        <dl><div><dt>Taken</dt><dd>${v.taken} days</dd></div><div><dt>Booked</dt><dd>${v.booked} days</dd></div></dl>
        ${left!==null&&left<0?'<p class="cal-balance-warning">Over planning allowance; review with HR.</p>':''}${v.note?`<p class="section-caption">${esc(v.note)}</p>`:''}
      </article>`;
    }
    return `<div class="r" data-leave-balance="${k}"><div class="top"><span>${LEAVE_NAMES[k]}</span>${left==null?'<span class="muted">HR reference</span>':`<span><b>${left}</b> <span class="muted">of ${v.allow} planned days left</span></span>`}</div>
   ${v.allow>0?`<div class="track"><span class="${tone[k]}" style="flex:0 0 ${Math.min(100,v.taken/v.allow*100)}%"></span><span class="${tone[k]}" style="flex:0 0 ${Math.min(100,v.booked/v.allow*100)}%;opacity:.4"></span></div>`:''}
   <div class="legend" style="margin:0"><span>${v.taken} taken</span><span>${v.booked} booked</span>${left<0?'<span style="color:var(--crit)">Over planning allowance; review with HR</span>':''}</div>${v.note?`<p class="section-caption">${esc(v.note)}</p>`:''}</div>`;
  }).join('')}</div>`;
}

function groupScore(scope){
  const mem=scope.members, org=staff(), compare=scope.kind!=='all';
  const rows=mem.map(p=>{const s=scores(p);return{p,s,c:cur(s),d:quarterChange(cur(s),prev(s))}});
  const key=ui.scoreSort; rows.sort((a,b)=>key==='name'?a.p.name.localeCompare(b.p.name):key==='overall'?(b.c??0)-(a.c??0):(b.s.dims[key][3]??0)-(a.s.dims[key][3]??0));
  const qAvg=QS.map((_,i)=>recordedAvg(rows.map(r=>r.s.overall[i])));
  const dimensions=Object.fromEntries(DIMS.map(dim=>[dim,recordedAvg(rows.map(r=>r.s.dims[dim][3]))]));
  const comparison=compare?{label:'Organization',values:QS.map((_,i)=>recordedAvg(org.map(p=>scores(p).overall[i])))}:null;
  const g=scopedTeamGoals(scope).flatMap(([,goals])=>goals), onT=g.filter(x=>x[3]==='on'||x[3]==='done').length;
  const ratios=mem.map(p=>balance(p).vacation).filter(b=>b.allow>0).map(b=>b.taken/b.allow);
  const sk=trackedSkills(mem), levels=mem.map(p=>skills(p).team), cov=sk.filter(s=>levels.some(v=>v[s]>=COVERAGE_LEVEL)).length;
  const th=k=>`<th scope="col"${DIMS.includes(k)?' class="score-extra"':''}${key===k?` aria-sort="${k==='name'?'ascending':'descending'}"`:''}><button id="sort-score-${k.toLowerCase()}" type="button" data-sort="${k}" aria-label="Sort by ${scoreSortLabel(k)}">${scoreSortLabel(k)}${key===k?k==='name'?' &uarr;':' &darr;':''}</button></th>`;
  return `${quarterMetrics(qAvg)}${scoreAnalysis(qAvg,dimensions,comparison)}
  <section class="glass pad score-people"><div class="hd"><div><h2>People</h2><p class="section-caption">Open a scorecard to inspect the person&rsquo;s quarterly details.</p></div>
   <label class="workspace-field score-mobile-sort">Sort by<select class="sel" id="scoreSort">${SCORE_SORTS.map(k=>`<option value="${k}"${key===k?' selected':''}>${scoreSortLabel(k)}</option>`).join('')}</select></label></div>
   <div class="tbl-wrap" role="region" aria-label="Group scorecards" tabindex="0"><table class="tbl"><thead><tr>${th('name')}${DIMS.map(th).join('')}${th('overall')}<th scope="col" class="score-extra">vs Q3</th></tr></thead><tbody>
   ${rows.map(r=>`<tr><td><button class="pc" data-act="sc" data-id="${esc(r.p.id)}" style="background:none;border:0;padding:0;text-align:left">${av(r.p,30)}<span><b>${esc(r.p.name)}</b><span>${esc(r.p.title)}</span></span></button></td>
     ${DIMS.map(d=>{const v=r.s.dims[d][3];return `<td class="score-extra"><span class="heat" style="${heatStyle(v)}">${scoreValue(v)}</span></td>`}).join('')}
     <td><span class="heat" style="${heatStyle(r.c)};font-size:13.5px">${scoreValue(r.c)}</span></td><td class="score-extra"><span class="delta ${r.d>=0?'up':'down'}">${r.d==null?'New':signedScore(r.d)}</span></td></tr>`).join('')}
   </tbody><tfoot><tr><td>Group average</td>${DIMS.map(d=>`<td class="score-extra">${scoreValue(dimensions[d])}</td>`).join('')}<td>${scoreValue(qAvg[3])}</td><td class="score-extra"></td></tr></tfoot></table></div>
   <div class="legend"><span><i style="background:var(--accent)"></i>3.0 and up</span><span><i style="background:var(--peach)"></i>Below 3.0, worth a conversation</span></div></section>
   <section class="g3" aria-label="Supporting indicators">
   ${statCard({title:'Goals on track',value:`${onT}/${g.length}`,change:g.length?`${g.length-onT} need attention`:'No goals set',icon:'target'})}
   ${statCard({title:'Skill coverage',value:sk.length?Math.round(cov/sk.length*100):'&mdash;',unit:sk.length?'%':'',change:`${cov} of ${sk.length} skills have a proficient owner`,icon:'grid'})}
   ${statCard({title:'Vacation used',value:ratios.length?Math.round(avg(ratios)*100):'&mdash;',unit:ratios.length?'%':'',change:'Average share of yearly allowance',icon:'cal',tone:'peach'})}</section>
   <section class="glass pad"><div class="hd"><h2>Team goals</h2></div><div class="tgoal">${g.map(goalRow).join('')||'<p class="empty">No goals set for this team yet.</p>'}</div></section>`;
}

/* =================== CALENDAR =================== */
function weekDates(d){const s=new Date(d);const off=(s.getDay()-S.weekStart+7)%7;s.setDate(s.getDate()-off);return [0,1,2,3,4,5,6].map(i=>addD(s,i))}
function calScope(){
  if(!isMgr()) return [me()];
  const w=ui.cal.who; if(w==='all') return staff();
  if(w===CAL_WF_SCOPE) return staff().filter(p=>ui.cal.workforce?.ids.has(p.id));
  if(w.startsWith('team:')) return staff().filter(p=>p.team===w.slice(5));
  const p=byId.get(w); return p?[p]:staff();
}
const showFullCalendarWeek=scope=>S.weekends||ui.cal.holidays==='saudi'||scope.some(p=>['egypt','saudi'].includes(p.laborPolicy)||workDays(p).some(d=>d===0||d===6));
const CAL_WF_SCOPE='scope:workforce';
const CAL_MODES={day:'Day',week:'Week',month:'Month',year:'Year'};
const CAL_CODES={...SITE_CODE,holiday:'PH',vacation:'AL',sick:'SL',personal:'PL',casual:'CL',birth:'BL',maternity:'ML',
  childcare:'CC',exam:'EX',pilgrimage:'PG',comp:'CR',away:'AW',weekend:'WE',ooo:'OO', 'not-started':'NS',short:'Gap',oo:'1:1'};
const CAL_OFF=['weekend','ooo','not-started'];
const calCodeLabel=state=>working(state)?workLocationLabel(state):({holiday:'Public or reference holiday',ooo:'Out of office',short:'Staffing gap',oo:'Recurring 1:1'})[state]||WF_STATUS[state];
const calendarMark=state=>`<span class="cal-mark" data-wf-state="${state}"${state==='available'?' data-site-code="NA"':''}>${CAL_CODES[state]}</span>`;
function calendarKey(states,label='Calendar key'){
  return `<ul class="cal-key" aria-label="${label}">${states.map(state=>`<li>${calendarMark(state)} <span>${calCodeLabel(state)}</span></li>`).join('')}</ul>`;
}
function calendarHolidays(scope,key){
  const profiles=new Set(scope.map(p=>holidayProfile(p,key)));
  const labels={company:'Company calendar',egypt:'Egypt',saudi:'Saudi Arabia'};
  const reference=ui.cal.holidays==='saudi'&&!profiles.has('saudi');
  if(reference)profiles.add('saudi');
  return [...profiles].flatMap(profile=>{
    const name=holidayByProfile(profile,key);
    return name?[{cls:'hol',tx:`${labels[profile]}${profile==='saudi'&&reference?' (reference)':''}: ${name}`}]:[];
  });
}
function calendarDay(d,scope){
  const key=ds(d);
  const rows=scope.map(p=>({p,states:[availability(p,d,key)]}));
  const states=rows.map(({p,states:[state]})=>visibleDay(p,state));
  const present=new Set(states), holidays=calendarHolidays(scope,key);
  const marks=['holiday',...Object.keys(LEAVE_NAMES),'away'].filter(s=>present.has(s)||s==='holiday'&&holidays.length);
  if(!states.some(s=>working(s)||away(s))) marks.push(...CAL_OFF.filter(s=>present.has(s)));
  return {rows,states,holidays,marks};
}
function dayEvents(d,scope,snapshot){
  const key=ds(d),ev=[...snapshot.holidays], partial=ui.cal.who===CAL_WF_SCOPE&&ui.cal.workforce?.kind!=='all';
  const tl=partial?[]:new Set(scope.map(p=>p.team).filter(Boolean));
  tl.forEach(t=>{const min=Number(teamDoc(t)?.minAvailable)||0;
    if(min&&teamMembers(t).some(p=>scheduled(availability(p,d,key)))){const a=availableOn(t,d);if(a<min)ev.push({cls:'short',tx:`${t}: ${a} of ${min} needed`})}});
  scope.forEach((p,index)=>{const s=snapshot.states[index];if(away(s))ev.push({cls:s,tx:`${first(p)} · ${WF_STATUS[s]}`,p})});
  const ooPeople=(isMgr()?directs():[me()]).filter(p=>scope.some(person=>person.id===p.id));
  recurringMeetings(ooPeople,[d]).forEach(({p,manager,time})=>{
    ev.push({cls:'oo',tx:`${time} 1:1 ${isMgr()?first(p):`with ${meetingPartner(manager)}`}`,p:isMgr()?p:null,t:time});
  });
  return ev;
}
function scheduleEvent(event){
  const state=event.cls==='hol'?'holiday':away(event.cls)?event.cls:null;
  return `<span class="ev cal-status-event" data-wf-state="${state||event.cls}">${esc(event.tx)}</span>`;
}
function scheduleCounts(states){
  const counts={onsite:0,remote:0,available:0};
  for(const state of states){if(working(state))counts[state]++}
  const total=counts.onsite+counts.remote+counts.available;
  return {total,counts,html:`<span class="cal-location-totals" aria-label="${total} working: ${counts.onsite} onsite, ${counts.remote} remote, ${counts.available} location not set">
    ${Object.entries(counts).filter(([,n])=>n>0).map(([state,n])=>`<span class="cal-mark" data-wf-state="${state}"${state==='available'?' data-site-code="NA"':''}>${SITE_CODE[state]} <b>${n}</b></span>`).join('')||'<span class="cal-zero">0 working</span>'}</span>`};
}
function scheduleDay(d,scope){
  const snap=calendarDay(d,scope), {rows,states}=snap, filters=ui.cal.filters;
  const matches=rows.filter(({p,states})=>matchesScheduleFilters(filters,visibleDay(p,states[0])));
  const events=dayEvents(d,scope,snap), meetings=events.filter(e=>e.cls==='oo').sort((a,b)=>a.t.localeCompare(b.t));
  const notices=events.filter(e=>e.cls==='hol'||e.cls==='short');
  const summary=scheduleCounts(states);
  return `<div class="cal-day-panel">
    <div class="cal-day-summary"><div><h3>Daily roster</h3><p class="section-caption">${matches.length} of ${rows.length} people shown &middot; ${summary.total} working</p></div>${summary.html}</div>
    ${notices.length?`<div class="cal-notices">${notices.map(scheduleEvent).join('')}</div>`:''}
    ${wfFilters(filters,rows,d,'Filter daily roster')}
    ${matches.length?`<ul class="cal-roster">${matches.map(({p,states})=>`<li data-schedule-person="${esc(p.id)}">${av(p,30)}<span class="meta"><b>${esc(p.name)}</b><span>${esc(p.team||p.title)}</span></span>${wfDayChip(visibleDay(p,states[0]))}</li>`).join('')}</ul>`:'<p class="empty">No one matches these filters on the selected day.</p>'}
    <section class="cal-meetings"><h3>1:1s</h3><div class="list">${meetings.map(e=>`<div class="rowbtn"><span class="tm">${esc(e.t)}</span>${e.p?av(e.p,28):''}<span class="meta"><b>${esc(e.tx.replace(/^\S+ /,''))}</b><span>${S.ooDur} min</span></span></div>`).join('')||'<p class="section-caption">No 1:1s scheduled.</p>'}</div></section>
  </div>`;
}
function calendarMarks(snap,events){
  return [...snap.marks,...['short','oo'].filter(s=>events.some(e=>e.cls===s))];
}
function calendarMarkStrip(marks){
  return marks.length?`<span class="cal-marks" aria-hidden="true">${marks.slice(0,4).map(calendarMark).join('')}${marks.length>4?`<span class="cal-more">+${marks.length-4}</span>`:''}</span>`:'';
}
function calendarDayLabel(d,counts,marks,holidays){
  const locations=Object.entries(counts.counts).filter(([,n])=>n>0).map(([s,n])=>`${n} ${workLocationLabel(s).toLowerCase()}`);
  return esc([weekdayDate(d,true),`${counts.total} working`,...locations,...marks.filter(s=>s!=='holiday').map(calCodeLabel),...holidays.map(h=>h.tx),'Open daily roster'].join(', '));
}
function balanceSubject(scope){
  return scope.length===1?scope[0]:scope.find(p=>p.id===ui.cal.balancePerson)||scope.find(p=>p.id===session.id);
}
function calendarBalances(scope,year){
  const p=balanceSubject(scope);
  const selector=isMgr()&&scope.length>1?`<label class="cal-field">Employee balance<select class="sel" id="calBalancePerson">
    ${p?'':'<option value="">Select an employee</option>'}${personOpts(p?.id,scope)}</select></label>`:'';
  return `  <section class="cal-balances schedule-statuses" id="leave-balances" aria-labelledby="leave-balances-title">
    <div class="hd"><div><h2 id="leave-balances-title">Leave balances <span class="count">${year}</span></h2><p class="section-caption">${p?`${isMgr()?esc(p.name)+' &middot; ':''}Planned working days by leave type`:'Choose an employee in this schedule.'}</p></div>${selector}</div>
    ${p?`${balanceHtml(balance(p,year),true)}${calendarBookings(p,year)}`:'<p class="empty">No individual balance selected.</p>'}
  </section>`;
}
const localLeaveFiles=()=>DB?.localDemo===true&&FILES.supported();
function calendarBookings(p,year){
  const entries=(LEAVE[p.id]||[]).filter(l=>plainDate(l.from)&&plainDate(l.to)&&l.from<=`${year}-12-31`&&l.to>=`${year}-01-01`)
    .sort((a,b)=>b.from.localeCompare(a.from));
  return `<div class="cal-bookings"><h3>Recorded time off</h3>${entries.length?`<ul>${entries.map(l=>`<li>
    <div>${wfStatus(away(l.type)?l.type:'away')}<span>${dateText(l.from)}${l.from!==l.to?` &ndash; ${dateText(l.to)}`:''}</span></div>
    ${l.localAttachment&&localLeaveFiles()?`<button class="btn-ghost icon-link" type="button" data-act="leave-attachment" data-pid="${esc(p.id)}" data-lid="${esc(l.id)}" aria-label="Download local attachment for ${esc(weekdayDate(pd(l.from),true))}">${icon('attach')}Download attachment</button>`:''}
  </li>`).join('')}</ul>`:'<p class="empty">No time off recorded for this year.</p>'}</div>`;
}
const MAX_LEAVE_SPAN=1096;
const leaveDayLabel=n=>`${n} scheduled workday${n===1?'':'s'}`;
function updateLeaveDialog(refreshTypes=false){
  if(overlay?.id!=='leaveDialog')return;
  const p=byId.get($('#lfP')?.value||session?.id), a=$('#lfFrom').value, b=$('#lfTo').value;
  const start=plainDate(a),end=plainDate(b), select=$('#lfType');
  if(refreshTypes&&canBookLeaveFor(p)){
    const previous=select.value;
    select.innerHTML=leaveOptions(p,a);
    if(Object.hasOwn(allowedLeaveTypes(p,a),previous))select.value=previous;
    $('#lfPolicy').textContent=leavePolicyHint(p);
  }
  const form=$('#leaveForm');
  delete form.dataset.force;
  $('#lfErr').textContent='';
  $('#lfSubmit span').textContent='Book time off';
  $('#lfDays').textContent=canBookLeaveFor(p)&&start&&end&&end>=start&&end<=addD(start,MAX_LEAVE_SPAN-1)?
    `${leaveDayLabel(leaveDays(p,start,end).length)}. Holidays and days off are excluded.`:'Choose a valid date range to see its scheduled workdays.';
}
function openLeaveDialog(){
  const scope=calScope().filter(canBookLeaveFor), p=balanceSubject(scope)||me();
  if(!canBookLeaveFor(p)){toast('No employee is available for this booking.');return}
  const date=ds(ui.cal.date||NOW);
  $('#leaveDialog').innerHTML=`<form class="form leave-dialog-form" id="leaveForm">
    <div class="hd"><div><p class="workspace-kicker">Schedule &amp; Leave</p><h2 id="leave-dialog-title" tabindex="-1">Book time off</h2></div><button class="ibtn" type="button" data-close aria-label="Close booking">${icon('x')}</button></div>
    ${canManageData()?`<label>Employee<select class="inp" id="lfP">${personOpts(p.id,staff())}</select></label>`:`<p class="leave-dialog-person">Booking for <strong>${esc(p.name)}</strong></p>`}
    <label>Leave type<select class="inp" id="lfType" aria-describedby="lfPolicy">${leaveOptions(p,date)}</select></label>
    <div class="two"><label>Start date<input class="inp" type="date" id="lfFrom" required min="1900-01-01" max="9999-12-31" value="${date}"></label>
      <label>End date<input class="inp" type="date" id="lfTo" required min="1900-01-01" max="9999-12-31" value="${date}"></label></div>
    <p id="lfPolicy" class="section-caption">${leavePolicyHint(p)}</p>
    <div class="leave-preview">${icon('cal')}<span id="lfDays" role="status"></span></div>
    ${localLeaveFiles()?`<div class="leave-file"><label for="lfAttachment">${icon('attach')} Attachment <span>(optional)</span></label>
      <input class="inp" type="file" id="lfAttachment" accept="${FILES.accept}" aria-describedby="lfAttachmentHelp">
      <p id="lfAttachmentHelp">PDF, PNG or JPEG up to 2 MB. Fictional files only; stored in this browser, not uploaded. Do not attach medical, identity, or other personal documents.</p></div>`:'<p class="section-caption">Attachments are available only in the local demo with browser storage.</p>'}
    <div class="err" id="lfErr" role="alert"></div>
    <div class="ctl leave-dialog-actions"><button class="btn-ghost" type="button" data-close>Cancel</button><button class="btn-peach" type="submit" id="lfSubmit">${icon('plus')}<span>Book time off</span></button></div>
  </form>`;
  openOverlay('leaveDialog','#leave-dialog-title');
  updateLeaveDialog();
}
async function downloadLeaveAttachment(control){
  const {pid,lid}=control.dataset, actor=session?.id;
  const allowed=()=>route().id==='calendar'&&session?.id===actor&&canSee(byId.get(pid))&&
    (LEAVE[pid]||[]).some(l=>l.id===lid&&l.localAttachment===true);
  if(!localLeaveFiles()||!allowed()){toast('This attachment is not available in your view.');return}
  try{
    const blob=await FILES.get(pid,lid);
    if(!allowed())return;
    if(!blob){toast('The attachment was not found in this browser.');return}
    const url=URL.createObjectURL(blob), link=document.createElement('a');
    link.href=url;link.download=FILES.filename(blob);
    document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30_000);
  }catch(e){toast(writeErr(e))}
}
function vCal(){
  if(!ui.cal.date) ui.cal.date=new Date(NOW);
  if(!isMgr()) ui.cal.who=me().id;
  const c=ui.cal, d=c.date, scope=calScope(), seen=new Set(Object.keys(SITE_CODE));
  const fullWeek=showFullCalendarWeek(scope);
  const title=c.mode==='day'?weekdayDate(d,true):c.mode==='week'?(()=>{const w=weekDates(d);return `${weekdayDate(w[0])} – ${weekdayDate(w[6],true)}`})():c.mode==='month'?d.toLocaleDateString(undefined,{month:'long',year:'numeric'}):String(d.getFullYear());
  const whoSel=isMgr()?`<label>Schedule for<select class="sel" id="calWho"><option value="all" ${c.who==='all'?'selected':''}>Everyone</option>${c.workforce?`<option value="${CAL_WF_SCOPE}"${c.who===CAL_WF_SCOPE?' selected':''}>Workforce: ${esc(c.workforce.label)}</option>`:''}<optgroup label="Teams">${teams().map(t=>`<option value="team:${esc(t)}" ${c.who==='team:'+t?'selected':''}>${esc(t)}</option>`).join('')}</optgroup><optgroup label="People">${personOpts(c.who,staff())}</optgroup></select></label>`:'';
  let body='';
  if(c.mode==='day'){
    body=scheduleDay(d,scope);
  } else if(c.mode==='week'){
    const w=weekDates(d).filter(x=>fullWeek||!isWE(x));
    body=`<div class="wk" style="--cal-cols:${w.length}">${w.map(x=>{
      const snap=calendarDay(x,scope), ev=dayEvents(x,scope,snap), counts=scheduleCounts(snap.states), marks=calendarMarks(snap,ev), key=ds(x);
      marks.forEach(s=>seen.add(s));
      return `<div class="col-d${key===ds(NOW)?' today':''}"><button class="cal-day-link" type="button" data-day="${key}"${key===ds(NOW)?' aria-current="date"':''} aria-label="${calendarDayLabel(x,counts,marks,snap.holidays)}">${DAYF[x.getDay()]}<b>${esc(fmtS(x))}</b></button>
        ${counts.html}${calendarMarkStrip(marks)}${ev.map(scheduleEvent).join('')}</div>`;
    }).join('')}</div>`;
  } else if(c.mode==='month'){
    const f=new Date(d.getFullYear(),d.getMonth(),1,12), w0=weekDates(f)[0], cols=fullWeek?7:5;
    const dows=weekDates(f).filter(x=>fullWeek||!isWE(x)).map(x=>x.getDay());
    const weeks=Math.ceil(((f.getDay()-S.weekStart+7)%7+new Date(d.getFullYear(),d.getMonth()+1,0).getDate())/7);
    let cells='';
    for(let i=0;i<weeks*7;i++){
      const x=addD(w0,i), key=ds(x), current=key===ds(NOW);
      if(!fullWeek&&isWE(x))continue;
      const snap=calendarDay(x,scope), ev=dayEvents(x,scope,snap), counts=scheduleCounts(snap.states), marks=calendarMarks(snap,ev);
      marks.forEach(s=>seen.add(s));
      cells+=`<button class="cell${x.getMonth()!==d.getMonth()?' out':''}${current?' today':''}${!counts.total&&snap.states.some(s=>CAL_OFF.includes(s))?' off':''}${key===ds(d)?' selected':''}" type="button" data-day="${key}"${current?' aria-current="date"':''} aria-label="${calendarDayLabel(x,counts,marks,snap.holidays)}">
        <span class="dn">${x.getDate()}</span>${counts.html}${calendarMarkStrip(marks)}</button>`;
    }
    body=`<div class="cal-month" style="--cal-cols:${cols}"><div class="cal-dow" aria-hidden="true">${dows.map(day=>`<span title="${DAYF[day]}">${DAYS[day]}</span>`).join('')}</div><div class="cal-grid">${cells}</div></div>`;
  } else {
    const y=d.getFullYear();
    seen.clear();
    body=`<div class="yr">${Array.from({length:12},(_,mo)=>{
      const f=new Date(y,mo,1,12),lead=(f.getDay()-S.weekStart+7)%7,dim=new Date(y,mo+1,0).getDate(), month=f.toLocaleDateString(undefined,{month:'long'});
      let cells='<span></span>'.repeat(lead);
      for(let i=1;i<=dim;i++){
        const x=new Date(y,mo,i,12), snap=calendarDay(x,scope), state=snap.marks[0];
        if(state)seen.add(state);
        cells+=`<span class="${ds(x)===ds(NOW)?'today':''}"${state?` data-wf-state="${state}" title="${esc([weekdayDate(x),...snap.marks.map(calCodeLabel)].join(' / '))}"`:''}>${i}</span>`;
      }
      return `<button class="mm" type="button" data-month="${mo}" aria-label="Open ${esc(month)} ${y} schedule"><strong>${esc(month)}</strong><span class="g" aria-hidden="true">${cells}</span></button>`;
    }).join('')}</div>`;
  }
  const keyStates=[...Object.keys(CAL_CODES)].filter(s=>seen.has(s));
  return workspaceHead('schedule-title','Scheduling','Schedule & Leave',isMgr()?'Review planned work, availability, holidays, and time off.':'Your work plan, time off, and recurring 1:1s.',
    `<a class="btn-ghost icon-link" href="#workforce">${icon('brief')} Workforce</a><button class="btn-peach" type="button" id="bookTimeOff" data-act="book-leave" aria-haspopup="dialog" aria-controls="leaveDialog">${icon('plus')}Book time off</button>`)+
    `<section class="glass cal-board schedule-statuses" id="schedule-calendar" aria-labelledby="schedule-date">
      <header class="cal-board-head"><div class="cal-heading"><div><h2 id="schedule-date" tabindex="-1">${esc(title)}</h2><p class="section-caption">${c.mode==='day'?'Daily roster, planned work locations, and leave.':c.mode==='year'?'Select a month for daily details.':'Select a date to see its daily roster.'}</p></div>
      <div class="ctl" role="group" aria-label="Navigate schedule"><button class="ibtn" type="button" id="calPrev" data-act="prev" aria-label="Previous ${c.mode}">${icon('left')}</button><button class="btn-ghost" type="button" id="calToday" data-act="today">Today</button><button class="ibtn" type="button" id="calNext" data-act="next" aria-label="Next ${c.mode}">${icon('right')}</button></div></div>
      <div class="cal-tools"><div class="cal-field"><span id="cal-range-label">View</span><div class="seg" role="group" aria-labelledby="cal-range-label">${Object.entries(CAL_MODES).map(([mode,label])=>`<button type="button" id="calMode-${mode}" data-mode="${mode}" aria-pressed="${c.mode===mode}">${label}</button>`).join('')}</div></div>
      ${whoSel}<label>Jump to date<input class="inp" id="calDate" type="date" min="1900-01-01" max="9999-12-31" value="${ds(d)}"></label>
      <label>Holiday calendar<select class="sel" id="calHolidays"><option value="assigned"${c.holidays==='assigned'?' selected':''}>Assigned only</option><option value="saudi"${c.holidays==='saudi'?' selected':''}>Saudi overlay</option></select></label></div></header>
      <div class="cal-board-body">${keyStates.length?calendarKey(keyStates):''}${body}</div>
    </section>
    ${calendarBalances(scope,d.getFullYear())}${egyptHolidayNotice(scope,d)}${saudiHolidayNotice(scope,d,c.holidays==='saudi')}${egyptReference(false)}`;
}
function shiftCal(dir,control){
  const c=ui.cal,d=new Date(c.date);
  if(c.mode==='day'){do{d.setDate(d.getDate()+dir)}while(!showFullCalendarWeek(calScope())&&isWE(d))}
  else if(c.mode==='week')d.setDate(d.getDate()+7*dir);
  else if(c.mode==='month'){d.setDate(1);d.setMonth(d.getMonth()+dir)}
  else d.setFullYear(d.getFullYear()+dir);
  if(d.getFullYear()<1900||d.getFullYear()>9999){toast('Choose a date between 1900 and 9999.');return}
  c.date=d;renderKeepingFocus(control);
}

/* =================== EGYPT LABOUR REFERENCE =================== */
const overtimeDecree='https://lawhub.info/eg/?p=17302';
const holidayDecree='https://lawhub.info/eg/?p=17019';
const showHours=minutes=>(minutes/60).toLocaleString(undefined,{maximumFractionDigits:2});
function leavePolicyHint(p){
  if(p?.laborPolicy==='saudi') return 'The Saudi private-sector holiday calendar applies. Confirm any employer substitute days with HR.';
  return p?.laborPolicy==='egypt'?
    canManageData()?'Egypt policy. Record HR-confirmed special leave dates; never enter medical or family documents here.':'Egypt policy. For sick leave or other statutory absences, contact HR to record the confirmed dates. Casual leave counts against annual leave.':'Uses the employee’s configured company policy.';
}
function reviewEgyptSchedule(shift,days,rest){
  const plan=EG.regularPlan(shift,days);
  if(!Number.isInteger(rest)||rest<0||rest>6||days.includes(rest)) plan.issues.push('Designate a non-working weekday as the paid weekly rest day (Art. 120).');
  return plan;
}
function egyptPlanNote(p,d){
  if(!egyptApplies(p,ds(d))||!canSee(p))return '';
  const plan=reviewEgyptSchedule(p.egyptShift,workDays(p),p.weeklyRestDay);
  return `<small class="wf-legal-plan">${plan.issues.length?'Egypt plan: HR review needed':`Egypt plan: ${showHours(plan.dailyMinutes)} h/day &middot; ${esc(DAYF[p.weeklyRestDay])} rest`}</small>`;
}
function egyptHolidayNotice(members,d){
  const year=d.getFullYear();
  return members.some(p=>egyptApplies(p,ds(d)))&&!Object.keys(EGYPT_HOLIDAYS).some(k=>k.startsWith(`${year}-`))?
    `<p class="note" style="margin:0">No observed Egyptian holidays are configured for ${year}. Confirm the official private-sector dates before relying on leave or staffing totals.</p>`:'';
}
function saudiHolidayNotice(members,d,reference=false){
  const assigned=members.some(p=>p.laborPolicy==='saudi');
  if(!assigned&&!reference)return '';
  const text=[
    reference?'Saudi holidays are shown for reference; only Saudi profiles use them for staffing and leave.':'',
    !SA.hasConfirmedEids(d.getFullYear())?'This year has no bundled Eid dates. Add announced or approved substitute dates in Manage.':'',
  ].filter(Boolean).join(' ');
  return text?`<p class="note" style="margin:0">${text} <a href="${SA.source}" target="_blank" rel="noopener noreferrer">Saudi holiday rules</a></p>`:'';
}
function egyptReference(withOvertime){
  return `<details class="glass pad egypt-reference"><summary>Egypt Labour Law No. 14 of 2025 &middot; planning reference</summary>
    <p>Private-sector reference from 1 September 2025. Apply it only to employees assigned the Egypt profile. This is not an eligibility decision, attendance record, or payroll calculation.</p>
    <div class="egypt-reference-grid"><div><h3>Leave</h3><ul>
      <li>Annual (Arts. 124–125): 15 days in year one (proration after six months), 21 from year two, 30 after ten full years across employers or over age 50, and 45 for protected groups specified by the law. Eligible hazardous or designated remote-area work adds seven days. HR reviews first-year calculations, the 15-day/6-consecutive-day provision, carryover and enhanced rights.</li>
      <li>Casual (Art. 128): up to seven days a year and two per occurrence, charged to annual leave. Paid birth-day leave is separate and limited to three times during service.</li>
      <li>Sick (Art. 131): duration from the competent medical authority; pay under social insurance rules. Maternity (Art. 54): four paid months, including at least 45 days after birth, up to three times. HR checks childbirth and childcare protections (Arts. 54–57), exam leave (Art. 126) and pilgrimage leave (Art. 130).</li>
    </ul></div><div><h3>Hours and availability</h3><ul>
      <li>Ordinary limits (Arts. 117–120): 8 actual hours a day and 48 a week, excluding breaks; breaks total at least one hour, no more than five consecutive work hours, ordinary shift span up to ten hours, and at least 24 hours of paid weekly rest after at most six workdays.</li>
      <li>Public holidays (Art. 129) and weekly rest are not annual leave. Enter officially observed Egyptian holiday dates, including substitutions, rather than copying another calendar.</li>
      <li>Remote and flexible work retain labour protections (Arts. 96–100). The monthly onsite target is company policy, not a minimum set by this law.</li>
    </ul></div></div>
    ${withOvertime?`<section class="egypt-overtime"><h3>Overtime reference</h3>
    <p>Art. 121 and Decree 291/2025: for exceptional work, ordinary hourly wages plus at least ${EG.limits.dayPremium}% for daytime hours and ${EG.limits.nightPremium}% for nighttime hours. On-premises presence must not exceed 12 hours. Document the reason and duration, notify the competent authority within seven days, and keep the required work and payment records.</p>
    <p>Weekly rest work: compensation equal to the day's wage and a replacement rest day in the following week (Art. 121). Public-holiday work: Art. 129 states twice the day's wage <em>in addition to</em> that day's wage, or a substitute day on the worker's written request. These rules are separate from ordinary hourly overtime.</p>
    <form class="form" id="egOtForm"><p class="section-caption">Ordinary-day estimate only. Enter the employer-verified day/night split. Nothing is saved.</p>
      <div class="egypt-time-fields"><label>Daytime overtime (minutes)<input class="inp" id="egOtDay" type="number" min="0" max="1440" step="1" value="0" required></label>
      <label>Nighttime overtime (minutes)<input class="inp" id="egOtNight" type="number" min="0" max="1440" step="1" value="0" required></label>
      <label>Total on-premises minutes (if applicable)<input class="inp" id="egOtPresence" type="number" min="0" max="1440" step="1"></label></div>
      <div><button class="btn-soft" type="submit">Estimate wage equivalent</button></div><output id="egOtResult" class="section-caption" role="status"></output>
    </form></section>`:''}
    <div class="legend"><a href="${EG.source}" target="_blank" rel="noopener noreferrer">Official Gazette text (Arabic)</a><a href="${overtimeDecree}" target="_blank" rel="noopener noreferrer">Overtime decree</a><a href="${holidayDecree}" target="_blank" rel="noopener noreferrer">Public holidays decree</a></div>
  </details>`;
}

/* =================== WORKFORCE =================== */
const WF_STATUS={available:'Working',...WORK_MODES,holiday:'Public holiday (PH)',...LEAVE_NAMES,away:'Away',ooo:'OoO',weekend:'Weekend','not-started':'Not started'};
const WF_STACK=['away','available','remote','onsite'];
const WF_DAYS_OFF=['holiday','weekend','ooo'];
const WF_FILTER_GROUPS=[
  {title:'Leave &amp; days off',codes:['holiday',...Object.keys(LEAVE_NAMES),'weekend']},
  {title:'Availability within the day',codes:['available','away','ooo','not-started']},
  {title:'Availability per location',codes:['onsite','remote','not-set']},
];
const WF_FILTER_LABELS={...WF_STATUS,available:'Available','not-set':'Not set'};
function visibleDay(p,state){
  if(state==='rest') return 'weekend';
  if(state==='off') return 'ooo';
  return away(state)&&!canSee(p)?'away':state;
}
const wfStatus=s=>`<span class="wf-status" data-wf-state="${s}"><i aria-hidden="true"></i>${WF_STATUS[s]}</span>`;
function wfMatches(filter,state){
  if(filter==='available') return working(state);
  if(filter==='away') return away(state);
  if(filter==='ooo') return away(state)||WF_DAYS_OFF.includes(state);
  if(filter==='not-set') return state==='available';
  return filter===state;
}
function matchesScheduleFilters(filters,state){
  return WF_FILTER_GROUPS.every(({codes})=>{
    const selected=codes.filter(code=>filters.has(code));
    return !selected.length||selected.some(code=>wfMatches(code,state));
  });
}
function wfFilters(filters,rows,d,title='Filter team schedule'){
  const displayed=new Set(rows.flatMap(r=>r.states.map(state=>visibleDay(r.p,state))));
  const optional=s=>Object.hasOwn(EGYPT_LEAVE,s)||s==='not-started';
  return `<section class="wf-filterbar" aria-labelledby="wf-filter-title">
    <div class="wf-filter-top"><div><strong id="wf-filter-title">${title}</strong><span>Selected day: ${esc(weekdayDate(d))}</span></div>
      <button class="btn-ghost" type="button" data-act="wf-clear-filters"${filters.size?'':' disabled'}>Clear filters</button></div>
    <div class="wf-filter-groups">${WF_FILTER_GROUPS.map(({title,codes})=>`<fieldset class="wf-filter-group"><legend>${title}</legend>
      <div class="wf-filter-chips">${codes.filter(s=>!optional(s)||displayed.has(s)||filters.has(s)).map(s=>`<button class="wf-status wf-filter-chip" type="button" id="wf-filter-${s}" data-act="wf-filter" data-wf-filter="${s}" data-wf-state="${s==='not-set'?'available':s}" aria-pressed="${filters.has(s)}"${s==='ooo'?' aria-label="OoO (Out of office)"':''}><i aria-hidden="true"></i>${WF_FILTER_LABELS[s]}</button>`).join('')}</div>
    </fieldset>`).join('')}</div>
    <p>Choose any options within a group; all selected groups must match. Away means on leave. OoO also includes holidays and days off.</p>
  </section>`;
}
const monthLabel=d=>d.toLocaleDateString(undefined,{month:'long',year:'numeric'});
function plainDate(value){
  if(!/^\d{4}-\d{2}-\d{2}$/.test(value))return null;
  const d=pd(value);
  return d&&ds(d)===value?d:null;
}
const workLocationLabel=state=>state==='available'?'Location not set':WORK_MODES[state];
function wfDayChip(state){
  if(!working(state)) return wfStatus(state);
  const code=SITE_CODE[state], label=workLocationLabel(state);
  return `<span class="wf-status wf-working" data-wf-state="${state}" data-site-code="${code}" title="Working: ${label}"><span aria-hidden="true">Working <b>(${code})</b></span><span class="sr-only">Working: ${label}</span></span>`;
}
function wfCell(p,d,raw,selected){
  const state=visibleDay(p,raw), key=ds(d), onDuty=working(state), chip=wfDayChip(state);
  const note=state==='holiday'?` title="${esc(holidayFor(p,key))}"`:state==='available'?' title="Working day; work location not set"':state==='ooo'?' title="Out of office"':'';
  return `<td data-wf-date="${key}" data-wf-state="${state}"${selected?' class="selected"':''}${note}>${onDuty&&canManageData()?
    `<button class="wf-cell-edit" type="button" data-act="wf-edit-mode" data-id="${esc(p.id)}" data-date="${key}" aria-label="Edit work location for ${esc(p.name)}, ${esc(weekdayDate(d))}. Current: ${workLocationLabel(state)}">${chip}</button>`:chip}</td>`;
}
function wfMonthCounts(plan){
  if(!plan)return '<span class="muted">Private</span>';
  const target=POL.rtoMinimumDays, status=!plan.workingDays?'No working days':!target?'No minimum set':
    plan.remaining?`${plan.remaining} more onsite ${plan.remaining===1?'day':'days'} needed`:'Minimum met';
  const tone=target&&plan.workingDays?(plan.remaining?'short':'met'):'';
  return `<div class="wf-month-counts"><div><span data-wf-state="onsite">${plan.onsite} onsite</span><span data-wf-state="remote">${plan.remote} remote</span></div>
    ${plan.available?`<small>${plan.available} location not set</small>`:''}<small class="wf-rto ${tone}">${status}</small></div>`;
}
function wfMonthBand(plans,anchor){
  const target=POL.rtoMinimumDays, eligible=plans.filter(p=>p.workingDays), met=eligible.filter(p=>!p.remaining).length;
  const total=field=>plans.reduce((n,p)=>n+p[field],0);
  const counts=plans.length?`<div class="wf-month-totals"><span data-wf-state="onsite"><b>${total('onsite')}</b> onsite</span><span data-wf-state="remote"><b>${total('remote')}</b> remote</span>
    ${total('available')?`<span data-wf-state="available"><b>${total('available')}</b> location not set</span>`:''}
    ${target&&eligible.length&&isMgr()?`<span class="wf-rto">${met}/${eligible.length} plans meet minimum</span>`:''}</div>`:'';
  return `<div class="wf-month-band"><div><strong>${isMgr()?'Monthly work plan':'My monthly work plan'} &middot; ${esc(monthLabel(anchor))}</strong>
    <small>${target?`Company RTO minimum: ${target} onsite days per person`:'No monthly RTO minimum set'} &middot; Planned, not attendance</small></div>${counts||'<small>No personal plans in this view.</small>'}</div>`;
}
function wfDaySummary(day,dates,selected){
  return `<div class="wf-day-summary"><div><time datetime="${day.key}">${esc(weekdayDate(day.date,true))}</time>
    <strong>${day.onDuty} working <span aria-hidden="true">/</span><span class="sr-only">, </span> ${day.modes.away} away</strong></div>
    <ul class="wf-day-locations" aria-label="Working locations">${Object.entries(SITE_CODE).map(([state,code])=>
      `<li><span class="cal-mark" data-wf-state="${state}"${state==='available'?' data-site-code="NA"':''} aria-hidden="true">${code} <b>${day.modes[state]}</b></span><span class="sr-only">${esc(workLocationLabel(state))}: ${day.modes[state]}</span></li>`).join('')}</ul>
    <label class="workspace-field">Change day<select class="sel" id="wfDaySelect">${dates.map((d,i)=>`<option value="${i}"${i===selected?' selected':''}>${DAYS[d.getDay()]} ${esc(fmtS(d))}</option>`).join('')}</select></label>
  </div>`;
}
function wfMobilePlans(rows){
  const plans=rows.filter(r=>r.plan);
  return plans.length?`<details class="wf-mobile-plans"><summary>Monthly plans by person</summary>
    <ul>${plans.map(({p,plan})=>`<li><strong>${esc(p.name)}</strong>${wfMonthCounts(plan)}</li>`).join('')}</ul>
  </details>`:'';
}
function vWorkforce(){
  const w=ui.wf, person=me(), scope=reportScope('workforce');
  const members=scope.members.sort((a,b)=>(a.team||'').localeCompare(b.team||'')||a.name.localeCompare(b.name));
  const wholeTeam=scope.kind==='all'||scope.kind==='team';
  const technology=scope.kind==='technology'&&!!scope.value, techCoverage=technology&&isMgr();
  const memberTeams=new Set(members.map(p=>p.team));
  const minima=new Map(wholeTeam?TEAMDOCS.filter(t=>memberTeams.has(t.name)&&t.minAvailable>0).map(t=>[t.name,Number(t.minAvailable)]):[]);
  w.date??=new Date(NOW);
  const week=weekDates(w.date), selected=week.findIndex(d=>ds(d)===ds(w.date));
  const rows=members.map(p=>({p,states:week.map(d=>availability(p,d)),plan:canSee(p)?monthlyWorkPlan(p,w.date):null,
    knowledge:technology&&canSee(p)?technologyRating(p,scope.value):null}));
  const days=week.map((date,i)=>{
    const counts=new Map();
    const modes={onsite:0,remote:0,available:0,away:0};
    let qualified=0;
    for(const {p,states,knowledge} of rows){
      const s=states[i];
      if(!scheduled(s)) continue;
      const onDuty=working(s);
      modes[onDuty?s:'away']++;
      if(onDuty&&knowledge!=null&&knowledge>=COVERAGE_LEVEL) qualified++;
      if(minima.has(p.team)) counts.set(p.team,(counts.get(p.team)||0)+(onDuty?1:0));
    }
    const gaps=[...counts].filter(([team,n])=>n<minima.get(team)).map(([team,n])=>({team,n,min:minima.get(team),date}));
    const onDuty=modes.onsite+modes.remote+modes.available;
    return {date,key:ds(date),modes,onDuty,qualified,scheduled:onDuty+modes.away,gaps,checked:counts.size>0};
  });
  const day=days[selected], gaps=days.flatMap(d=>d.gaps);
  const max=Math.max(1,...days.map(d=>d.scheduled));
  const crossesYear=week[0].getFullYear()!==week[6].getFullYear();
  const range=`${esc(weekdayDate(week[0],crossesYear))} &ndash; ${esc(weekdayDate(week[6],crossesYear))}`;
  const filtered=rows.filter(r=>matchesScheduleFilters(w.filters,visibleDay(r.p,r.states[selected])));
  const metrics=[
    ['scheduled','Scheduled',day.scheduled,'Workdays including leave','cal'],
    ['available','Working',day.onDuty,`${day.modes.onsite} onsite &middot; ${day.modes.remote} remote${day.modes.available?` &middot; ${day.modes.available} location not set`:''}`,'users'],
    ['away','Away',day.modes.away,'On leave during a workday','clock'],
    techCoverage?['qualified','Proficient & working',day.qualified,`Skill level ${COVERAGE_LEVEL}+ on the selected date`,'target']:
      ['gaps','Coverage gaps',wholeTeam?day.gaps.length:'&mdash;',wholeTeam?'Teams below their minimum':'Staffing minimums apply to whole teams','target'],
  ];
  const watchNote=!wholeTeam?'Staffing minimums apply only to whole teams. Switch to All people or Team to check coverage.':
    !minima.size?'No staffing minimums set for this roster.':!days.some(d=>d.checked)?'No workdays with a staffing minimum this week.':'Scheduled days meet their staffing minimums.';
  const edit=canManageData()?`<a class="btn-ghost icon-link" href="#manage" data-act="wf-manage">${icon('gear')}Manage availability</a>`:'';
  return `<div class="wf schedule-statuses">
    ${workspaceHead('workforce-title','Scheduling','Workforce Management','Plan team coverage and see where people are scheduled to work.',
      `<a class="btn-peach wf-desktop-handoff" href="#calendar" data-act="wf-calendar">${icon('cal')}Schedule &amp; Leave</a>`)}
    <section class="wf-card wf-roster" aria-labelledby="wf-roster-title">
      <div class="wf-panel-head wf-roster-head"><div><h2 id="wf-roster-title">Team schedule</h2><p role="status">${esc(scope.label)} &middot; ${filtered.length} of ${rows.length} people shown</p>${reportAssignmentsHelp(scope)}</div>
        <div class="wf-roster-controls">${reportSelects(scope,isMgr()?'All people':'My team')}
          <label class="workspace-field">Jump to date<input class="wf-date-input" id="wfDate" type="date" min="1900-01-01" max="9999-12-31" value="${day.key}"></label>
        </div>
      </div>
      ${wfDaySummary(day,week,selected)}
      <div class="wf-tools">
        <div class="wf-range"><span class="wf-range-icon">${icon('cal')}</span><div><strong>${range}</strong><small>Selected: <time datetime="${day.key}">${esc(weekdayDate(day.date))}</time></small></div></div>
        <div class="wf-pagination" role="group" aria-label="Choose schedule week">
          <button class="wf-btn square" id="wfPrev" type="button" data-act="wf-prev" aria-label="Previous week">${icon('left')}</button>
          <button class="wf-btn" id="wfToday" type="button" data-act="wf-today">This week</button>
          <button class="wf-btn square" id="wfNext" type="button" data-act="wf-next" aria-label="Next week">${icon('right')}</button>
        </div>
        <button class="btn-ghost icon-link wf-mobile-filters" id="wfToggleFilters" type="button" data-act="wf-toggle-filters" aria-controls="wfFilterRegion" aria-expanded="${w.filtersOpen}">${icon('grid')}Status &amp; location${w.filters.size?` <span class="count">${w.filters.size}</span>`:''}</button>
      </div>
      <div class="wf-roster-filters" id="wfFilterRegion" data-expanded="${w.filtersOpen}">${wfFilters(w.filters,rows,day.date)}</div>
      ${filtered.length?`<div class="wf-table-wrap" role="region" aria-label="Team schedule" tabindex="0">
        <table class="wf-table">
          <thead><tr><th scope="col">Team member</th>${days.map((d,i)=>`<th scope="col" class="wf-date-column${i===selected?' selected':''}"><time datetime="${d.key}">${DAYF[d.date.getDay()]} <b>${esc(fmtS(d.date))}</b></time></th>`).join('')}<th scope="col" class="wf-month-cell">Monthly work plan <b>${esc(monthLabel(w.date))}</b></th></tr></thead>
          <tbody>${filtered.map(({p,states,plan,knowledge})=>`<tr data-wf-person="${esc(p.id)}"><th scope="row"><div class="wf-person"><span class="wf-avatar" aria-hidden="true">${esc(initials(p))}</span><span><strong>${esc(p.name)}${p.id===person.id?' <small>(you)</small>':''}</strong><small>${esc(p.title)}${scope.kind!=='team'&&p.team?` &middot; ${esc(p.team)}`:''}</small>${egyptPlanNote(p,w.date)}${technology&&canSee(p)?`<a class="wf-knowledge${knowledge!=null&&knowledge>=COVERAGE_LEVEL?' qualified':''}" href="#skills" data-act="skfor" data-id="${esc(p.id)}" title="Open ${esc(p.name)}'s skills">${knowledge==null?'Not rated':`L${knowledge} ${LEVELS[knowledge]}`}</a>`:''}</span></div></th>${states.map((s,i)=>wfCell(p,week[i],s,i===selected)).join('')}<td class="wf-month-cell">${wfMonthCounts(plan)}</td></tr>`).join('')}</tbody>
        </table></div>`:`<p class="wf-roster-empty">${rows.length?'No one matches these filters on the selected day.':'No team members in this view.'}</p>`}
      <div class="wf-roster-key">${calendarKey(Object.keys(SITE_CODE),'Working location codes')}${canManageData()?'<p>Select a working day to edit its location.</p>':''}
        <div class="ctl"><a class="btn-ghost icon-link wf-mobile-handoff" href="#calendar" data-act="wf-calendar">${icon('cal')}Schedule &amp; Leave</a>${edit}</div></div>
      ${wfMonthBand(rows.map(r=>r.plan).filter(Boolean),w.date)}
      ${wfMobilePlans(rows)}
    </section>
    ${egyptHolidayNotice(members,day.date)}${saudiHolidayNotice(members,day.date)}
    <section class="wf-metrics" aria-label="Staffing summary for ${esc(weekdayDate(day.date))}">
      ${metrics.map(([id,title,value,hint,ic])=>`<article class="wf-card wf-stat${id==='gaps'&&value?' has-gap':''}">
        <div><h2>${title}</h2><span class="wf-stat-icon">${icon(ic)}</span></div><strong data-wf-stat="${id}">${value}</strong><p>${hint}</p>
      </article>`).join('')}
    </section>
    <div class="wf-insights">
      <section class="wf-card wf-availability" aria-labelledby="wf-availability-title">
        <div class="wf-panel-head"><div><h2 id="wf-availability-title">Weekly availability</h2><p>Select a day to see its staffing and roster.</p></div><span class="wf-tag">${esc(weekdayDate(day.date))}</span></div>
        <div class="wf-plot" role="group" aria-label="Staffing by day">
          ${days.map((d,i)=>`<button class="wf-day" id="wfDay${i}" data-act="wf-day" data-wf-day="${d.key}" aria-pressed="${i===selected}" aria-label="${esc(weekdayDate(d.date))}: ${d.onDuty} working, ${d.modes.onsite} onsite, ${d.modes.remote} remote, ${d.modes.away} away${techCoverage?`, ${d.qualified} proficient and working`:''}${wholeTeam?`, ${d.gaps.length} coverage gaps`:''}">
            <span class="wf-bar-number" aria-hidden="true">${d.onDuty}</span>
            <span class="wf-bar-stack" aria-hidden="true">${WF_STACK.filter(s=>d.modes[s]).map(s=>`<i data-wf-state="${s}" style="--wf-share:${d.modes[s]/max*100}%"></i>`).join('')}</span>
            <span class="wf-bar-label" aria-hidden="true"><span class="wf-day-long">${DAYF[d.date.getDay()]}</span><span class="wf-day-short">${DAYS[d.date.getDay()]}</span><b>${d.date.getDate()}</b></span>
          </button>`).join('')}
        </div>
        <div class="wf-legend">${wfStatus('onsite')}${wfStatus('remote')}${wfStatus('available')}${wfStatus('away')}<span>Working includes both locations and working days without a location set.</span></div>
      </section>
      <section class="wf-card wf-watch" aria-labelledby="wf-watch-title">
        ${techCoverage?`<div class="wf-panel-head"><div><h2 id="wf-watch-title">Technology coverage</h2><p>${esc(scope.label)} &middot; from the Skills Matrix</p></div><a class="wf-btn" href="#skills" data-act="wf-skills">${icon('grid')}View Skills Matrix</a></div>
        <div class="wf-watch-empty"><span class="wf-stat-icon">${icon('target')}</span><p><b>${day.qualified} of ${day.onDuty} working</b> meet level ${COVERAGE_LEVEL} or higher. A technology assignment alone does not qualify.</p></div>`:
        `<div class="wf-panel-head"><div><h2 id="wf-watch-title">Coverage watch</h2><p>Days below each team's minimum.</p></div><span class="wf-tag${gaps.length?' alert':''}">${wholeTeam?`${gaps.length} this week`:'Team policy'}</span></div>
        ${gaps.length?`<ul class="wf-gaps">${gaps.map(g=>`<li><span class="wf-gap-marker" aria-hidden="true"></span><div><strong>${esc(g.team)}</strong><small>${esc(weekdayDate(g.date))} &middot; ${g.n} working / ${g.min} needed</small></div><b>${g.min-g.n} needed</b></li>`).join('')}</ul>`:
        `<div class="wf-watch-empty"><span class="wf-stat-icon">${icon('target')}</span><p>${watchNote}</p></div>`}`}
      </section>
    </div>
    ${egyptReference(true)}
  </div>`;
}

/* =================== SKILLS =================== */
function vSkills(){
  const scope=reportScope('skills'), mem=scope.members;
  const head=viewHead(isMgr()?'Skills':'My skills','Track proficiency on a 0&ndash;4 scale. Level 3 means proficient.')+
    (isMgr()?reportControls(scope):'');
  if(!mem.length) return head+`<p class="empty">No skills to show for this selection.</p>`;
  if(scope.kind!=='individual'){
    const ed=canManageData(), rows=mem.map(p=>({p,v:skills(p)})), all=trackedSkills(mem);
    const matching=scope.kind==='technology'?all.filter(s=>labelKey(s)===scope.value):[];
    const sk=matching.length?matching:all;
    const colAvg=s=>recordedAvg(rows.map(r=>r.v.team[s])), experts=s=>rows.filter(r=>r.v.team[s]>=COVERAGE_LEVEL).length;
    const gaps=sk.filter(s=>experts(s)<2), strongest=[...sk].sort((a,b)=>(colAvg(b)??0)-(colAvg(a)??0))[0];
    const coreAvg=CORE.map(s=>[s,avg(rows.map(r=>r.v.core[s]))]);
    const below=rows.reduce((n,{v})=>n+sk.filter(s=>Object.hasOwn(v.team,s)&&v.target[s]>v.team[s]).length,0);
    return head+`<section class="g4">${statCard({title:'Group average',value:scoreValue(recordedAvg(rows.flatMap(r=>sk.map(s=>r.v.team[s])))),unit:'/ 4',change:`${mem.length} people · ${sk.length} skills`,icon:'grid'})}
      ${statCard({title:'Strongest skill',value:`<span style="font-size:20px">${esc(strongest||'—')}</span>`,change:strongest?`Avg level ${colAvg(strongest).toFixed(1)}`:'',icon:'target'})}
      ${statCard({title:'Single points of failure',value:gaps.length,change:gaps.length?`Fewer than 2 proficient: ${esc(gaps.slice(0,2).join(', '))}`:'Every skill has 2+ proficient people',icon:'users',tone:'peach'})}
      ${statCard({title:'Below target',value:below,change:'Skill gaps with a growth target set',icon:'arrow'})}</section>
     <section class="glass pad"><div class="hd"><div><h2>Skill matrix</h2>${scope.kind==='technology'&&!matching.length?'<p class="section-caption">No skill with this name is tracked. Showing other skills for the assigned people.</p>':''}</div><span class="lbl">${ed?'Select a level to raise it (4 wraps to 0)':'Select a person to open their profile'}</span></div>
     <div class="tbl-wrap" role="region" aria-label="Scoped skill matrix" tabindex="0"><table class="tbl"><thead><tr><th>Person</th>${sk.map(s=>`<th title="${esc(s)}">${esc(s)}</th>`).join('')}<th>Avg</th></tr></thead><tbody>
      ${rows.map(({p,v})=>`<tr><td><button class="pc" data-act="skp" data-id="${esc(p.id)}" style="background:none;border:0;padding:0;text-align:left">${av(p,28)}<span><b>${esc(p.name)}</b><span>${esc(p.title)}</span></span></button></td>
        ${sk.map(s=>!Object.hasOwn(v.team,s)?'<td><span class="muted" title="Not tracked for this person">&mdash;</span></td>':`<td><${ed?'button':'span'} ${ed?`data-act="lvl" data-id="${esc(p.id)}" data-skill="${esc(s)}" aria-label="${esc(p.name)}, ${esc(s)}: ${LEVELS[v.team[s]]}. Select to raise the level."`:''} class="heat${ed?' hb':''}" style="${heatStyle(v.team[s],4)}" title="${LEVELS[v.team[s]]}${v.target[s]>v.team[s]?' · target '+LEVELS[v.target[s]]:''}">${v.team[s]}${v.target[s]>v.team[s]?'<span style="color:var(--peach);font-size:10px;margin-left:2px">↑</span>':''}</${ed?'button':'span'}></td>`).join('')}<td><b>${scoreValue(recordedAvg(sk.map(s=>v.team[s])))}</b></td></tr>`).join('')}
     </tbody><tfoot><tr><td>Proficient or expert</td>${sk.map(s=>`<td><span class="heat ${experts(s)<2?'gap':''}" style="background:transparent">${experts(s)}</span></td>`).join('')}<td></td></tr></tfoot></table></div>
     <div class="legend"><span><i style="background:var(--accent)"></i>Darker = higher level</span><span><span style="color:var(--peach)">↑</span> Growth target set</span><span><i style="border:1.5px dashed var(--peach)"></i>Fewer than 2 proficient</span><span>&mdash; Not tracked for this person</span></div></section>
     <section class="glass pad"><div class="hd"><h2>Core skills, group average</h2></div><div class="bars" style="margin:0">${coreAvg.map(([s,v])=>`<div class="bar-row"><span class="bn">${esc(s)}</span><div class="track"><span class="f" style="flex:0 0 ${v/4*100}%"></span></div><span class="bv">${v.toFixed(1)}</span></div>`).join('')}</div></section>`;
  }
  const p=mem[0], v=skills(p), tm=isMgr()?teamMembers(p.team):[], ps=skillSet(p.team), ta=ps.map(s=>avg(tm.map(x=>skills(x).team[s])));
  return head+`<section class="growth-person" aria-label="Employee skills">${av(p,44)}<div><strong>${esc(p.name)}</strong><span>${subjectCaption(p)}</span></div></section>
    <div class="score-analysis">
      <section class="glass pad"><div class="hd"><div><h2>${esc(p.team||'Team')} skills</h2><p class="section-caption">Current proficiency and target</p></div></div><div class="list">${ps.map(s=>skillRow(s,v.team[s],v.target[s])).join('')}</div></section>
      <section class="glass pad"><div class="hd"><h2>Core skills</h2></div><div class="list">${CORE.map(s=>skillRow(s,v.core[s],v.core[s])).join('')}</div></section>
    </div>
    <details class="glass pad skill-profile"><summary>Skill radar</summary>
      ${radar(ps,[...(tm.length?[{vals:ta,color:'var(--ink-3)',fill:'transparent',dash:true}]:[]),{vals:ps.map(s=>v.team[s]),color:'var(--accent)',fill:'var(--accent-soft)'}])}
      <div class="legend"><span><i style="background:var(--accent)"></i>${esc(first(p))}</span>${tm.length?'<span><i style="background:var(--ink-3)"></i>Team average</span>':''}</div></details>`;
}

/* =================== GOALS =================== */
const kpiOnTarget=k=>k.lower?k.vals.at(-1)<=k.target:k.vals.at(-1)>=k.target;
function vGoals(){
  const scope=reportScope('goals'), ids=new Set(scope.members.map(p=>p.id));
  const matches=r=>{
    const sc=metricScope(r.scope);
    return scope.kind==='all'||!!sc&&(sc.kind===scope.kind&&sc.value===scope.value||sc.kind==='individual'&&ids.has(sc.value));
  };
  const kpis=KPIS.filter(matches), okrs=OKRS.filter(matches), groupGoals=scopedTeamGoals(scope);
  const hint=scope.kind==='all'?'Company-wide and scoped records':'Records for this scope and its individuals';
  return viewHead('KPIs <em>&amp; OKRs</em>',`${esc(POL.quarter)} &middot; ${hint}`)+reportControls(scope)+
  `<section><div class="hd"><h2>KPIs <span class="count">${kpis.length}</span></h2><span class="lbl">Latest recorded value</span></div>${kpis.length?`<div class="g3">${kpis.map(k=>{const v=k.vals.at(-1),ok=kpiOnTarget(k),close=k.lower?v<=k.target*1.1:v>=k.target*(k.target>99?0.9995:.9);
    return `<article class="glass pad kpi"><p class="section-caption">${esc(scopeCaption(k.scope))}</p><div class="row"><span>${esc(k.name)}</span><span class="pill ${ok?'':close?'warn':'crit'}">${ok?'On target':close?'Close':'Off target'}</span></div><div class="v">${esc(k.fmt(v))}</div>${spark(k.vals,k.lower)}<div class="row"><span>Target ${k.lower?'&le; ':''}${esc(k.fmt(k.target))}</span><span>First value ${esc(k.fmt(k.vals[0]))}</span></div></article>`}).join('')}</div>`:'<p class="empty">No KPIs configured for this view.</p>'}</section>
  <section class="glass pad"><div class="hd"><h2>OKRs <span class="count">${okrs.length}</span></h2><span class="lbl">Objective progress = average of key results</span></div>${okrs.length?`<div class="okr">${okrs.map(o=>{const pr=avg(o.krs.map(k=>k[2]));
    return `<div class="o"><h3><span>${esc(o.o)}</span><span class="pill ${pr>=.6?'':'warn'}">${Math.round(pr*100)}%</span></h3><div class="legend" style="margin:0 0 8px">${esc(scopeCaption(o.scope))} &middot; Owner: ${esc(nm(byId.get(o.owner)))}</div>
     ${o.krs.map(k=>`<div class="kr"><span>${esc(k[0])}<small>${esc(k[1])}</small></span><div class="track"><span class="${k[2]<.4?'o':k[2]<.6?'w':'f'}" style="flex:0 0 ${k[2]*100}%"></span></div><span class="pv">${Math.round(k[2]*100)}%</span></div>`).join('')}</div>`}).join('')}</div>`:'<p class="empty">No OKRs configured for this view.</p>'}</section>
  <section><div class="hd"><h2>Team goals</h2>${scope.kind!=='all'&&scope.kind!=='team'?'<span class="lbl">Goals owned by people in this view</span>':''}</div>
   ${groupGoals.length?`<div class="g3">${groupGoals.map(([team,goals])=>`<article class="glass pad"><div class="hd"><h3>${esc(team)}</h3></div><div class="tgoal">${goals.map(goalRow).join('')}</div></article>`).join('')}</div>`:'<p class="empty">No team goals in this view.</p>'}</section>`;
}

/* =================== DASHBOARDS =================== */
const TEMPLATE_SOURCE='https://www.slideteam.net/tools/Dashboard';
const TEMPLATE_GROUPS=globalThis.PN_DASHBOARD_CATALOG||[];
const TEMPLATE_BUILDERS=new Map(TEMPLATE_GROUPS.flatMap(({name,builders})=>builders.map(([id,title,variants])=>[id,{id,title,variants,category:name}])));
const TEMPLATE_PAGE_SIZE=12;
const WIDGETS={workforce:['Workforce','brief'],scorecard:['Scorecard','gauge'],skills:['Skills','grid'],goals:['KPIs & OKRs','target']};
const TEMPLATE_ACRONYMS=new Set(['AI','AR','AP','CSAT','CRM','DEI','ESG','FCR','FTE','GA','HR','HSE','IT','KPI','NPS','OKR','PMO','QA','ROI','SLA','SEO']);
function variantName(key){
  return key.split(/[-_]/).map((word,i)=>TEMPLATE_ACRONYMS.has(word.toUpperCase())?word.toUpperCase():
    i===0?word.charAt(0).toUpperCase()+word.slice(1):word).join(' ');
}
function templateRef(id,variant){
  const builder=TEMPLATE_BUILDERS.get(id);
  return builder?.variants.includes(variant)?{...builder,variant,url:`${TEMPLATE_SOURCE}/${builder.id}?template=${encodeURIComponent(variant)}`}:null;
}
const templateSelection=b=>ui.templates.selection.get(b.id)||b.variants[0];
const templateLink=(ref,label)=>`<a class="btn-ghost dash-link" href="${esc(ref.url)}" target="_blank" rel="noopener noreferrer">${label} ${icon('arrow')}</a>`;
function templateCard(b){
  const ref=templateRef(b.id,templateSelection(b));
  const select=`<label>Template variant<select class="sel" data-catalog-variant="${b.id}" aria-label="Template variant for ${esc(b.title)}">${b.variants.map(v=>`<option value="${v}"${v===ref.variant?' selected':''}>${esc(variantName(v))}</option>`).join('')}</select></label>`;
  return `<article class="glass tpl-card" data-template-builder="${b.id}">
    <div class="tpl-meta"><span>${esc(b.category)}</span><span class="count">${b.variants.length} variants</span></div>
    <h2>${esc(b.title)}</h2>${select}
    <div class="tpl-actions">${canManageData()&&dashboardState==='ready'?`<button class="btn-peach" type="button" data-act="createDashboard" data-id="${b.id}">Create screen</button>`:''}
      ${templateLink(ref,'Open original')}</div>
  </article>`;
}
function templateResults(){
  const {search,category}=ui.templates, query=labelKey(search);
  const matches=[...TEMPLATE_BUILDERS.values()].filter(b=>(!category||b.category===category)&&
    (!query||labelKey(`${b.title} ${b.category} ${b.variants.map(variantName).join(' ')}`).includes(query)));
  const pages=Math.max(1,Math.ceil(matches.length/TEMPLATE_PAGE_SIZE));
  const page=ui.templates.page=clamp(ui.templates.page,0,pages-1);
  const start=page*TEMPLATE_PAGE_SIZE, shown=matches.slice(start,start+TEMPLATE_PAGE_SIZE);
  return `<p id="tpl-summary" tabindex="-1" class="tpl-result-count" role="status">${matches.length===1?'1 builder':matches.length?`Showing ${start+1}&ndash;${start+shown.length} of ${matches.length} builders`:'No builders match this search.'}</p>
    ${shown.length?`<div class="tpl-grid">${shown.map(templateCard).join('')}</div>`:''}
    ${pages>1?`<nav class="tpl-pager" aria-label="Template pages"><button type="button" class="btn-ghost" data-act="catalogPrev"${page===0?' disabled':''}>${icon('left')} Previous</button>
      <span>Page ${page+1} of ${pages}</span><button type="button" class="btn-ghost" data-act="catalogNext"${page===pages-1?' disabled':''}>Next ${icon('right')}</button></nav>`:''}`;
}
function vTemplates(){
  if(!TEMPLATE_BUILDERS.size) return viewHead('Template library','The local reference catalog could not be loaded.')+
    `<p class="empty">Reload to retry, or <a href="${TEMPLATE_SOURCE}" target="_blank" rel="noopener noreferrer">browse the source catalog</a>.</p>`;
  const variants=[...TEMPLATE_BUILDERS.values()].reduce((n,b)=>n+b.variants.length,0);
  return viewHead('Template library','Choose a SlideTeam reference or use it as a starting point for your own dashboard.',
    `<a class="btn-ghost" href="#dashboards">${icon('chart')} Saved dashboards</a>`)+
    `<section class="tpl-banner"><div><span class="tpl-kicker">Dashboard library</span><h2>Find a starting point</h2><p>Each reference opens the original on SlideTeam. Screens created here use Performance Navigator widgets; no vendor layouts or example data are copied.</p></div>
    <div class="tpl-totals"><span><b>${TEMPLATE_BUILDERS.size}</b> builders</span><span><b>${variants}</b> variants</span></div></section>
    ${dashboardState==='error'?'<p class="note">Dashboard storage is unavailable. You can still browse the library and open source links.</p>':''}
    ${!canManageData()?'<p class="note">Creating a screen requires manager edit access.</p>':''}
    <div class="glass tpl-toolbar"><label>Search templates<input class="inp" type="search" id="tplSearch" maxlength="120" value="${esc(ui.templates.search)}" placeholder="Search by builder, topic or variant"></label>
    <label>Category<select class="sel" id="tplCategory"><option value="">All categories</option>${TEMPLATE_GROUPS.map(g=>`<option value="${esc(g.name)}"${ui.templates.category===g.name?' selected':''}>${esc(g.name)}</option>`).join('')}</select></label></div>
    <div id="tplResults">${templateResults()}</div>`;
}
const validDashboardId=id=>typeof id==='string'&&/^[a-z0-9-]{1,64}$/.test(id);
const myDashboards=()=>isMgr()?dashboardDocs.filter(d=>validDashboardId(d.id)&&d.owner===me().id&&typeof d.title==='string').sort((a,b)=>a.title.localeCompare(b.title)):[];
const dashboardById=id=>myDashboards().find(d=>d.id===id);
const dashboardWidgets=d=>Object.keys(WIDGETS).filter(key=>Array.isArray(d.widgets)&&d.widgets.includes(key));
const getDashboardRef=d=>templateRef(d.builder,d.variant);
function vDashboards(){
  const list=myDashboards();
  return viewHead('Saved dashboards','Original workspace screens with links to their template references.',
    '<a class="btn-peach" href="#templates">Browse templates</a>')+
    (dashboardState==='error'?'<p class="empty">Dashboard storage is unavailable. Reload to retry.</p>':
      dashboardState!=='ready'?'<p role="status">Loading dashboards…</p>':list.length?`<div class="tpl-grid">${list.map(d=>{
        const ref=getDashboardRef(d);
        return `<article class="glass tpl-card"><span class="ichip" aria-hidden="true">${icon('chart')}</span><h2>${esc(d.title)}</h2>
          <p>${ref?`Reference: ${esc(ref.title)} &middot; ${esc(variantName(ref.variant))}`:'Saved workspace screen'}</p>
          <div class="tpl-actions"><a class="btn-peach" href="#dashboards/${d.id}">Open dashboard</a></div></article>`;
      }).join('')}</div>`:'<p class="empty">No dashboards saved yet. Choose a reference in the Template library to create one.</p>');
}
function dashboardCards(keys){
  const roster=staff(), widgets={
    workforce:()=>{const n=roster.filter(p=>p.id!==root.id&&working(availability(p,NOW))).length;return [n,'Scheduled to work today']},
    scorecard:()=>[scoreValue(recordedAvg(roster.map(p=>cur(scores(p))))),'Current average score out of 5'],
    skills:()=>{const all=trackedSkills(roster),count=all.filter(s=>roster.some(p=>skills(p).team[s]>=COVERAGE_LEVEL)).length;return [`${count}/${all.length}`,'Tracked skills with someone proficient']},
    goals:()=>[`${KPIS.filter(kpiOnTarget).length}/${KPIS.length}`,`KPIs on target &middot; ${OKRS.length} objectives`],
  };
  return `<div class="g2">${keys.map(key=>{
    const [label,glyph]=WIDGETS[key],[value,caption]=widgets[key]();
    return `<section class="glass pad dashboard-widget"><div><span class="ichip">${icon(glyph)}</span><h2>${key==='goals'?'KPIs &amp; OKRs':label}</h2></div>
      <strong>${value}</strong><p>${caption}</p><a class="text-link" href="#${key}">Open ${key==='goals'?'KPIs &amp; OKRs':label} ${icon('right')}</a></section>`;
  }).join('')}</div>`;
}
function vDashboard(){
  const id=location.hash.slice('#dashboards/'.length),d=dashboardById(id);
  const back='<a class="btn-ghost" href="#dashboards">Saved dashboards</a>';
  if(!d) return viewHead('Dashboard','',back)+`<p class="empty">${dashboardState==='loading'?'Loading dashboard…':
    dashboardState==='error'?'Dashboard storage is unavailable.':'This dashboard is not available.'}</p>`;
  const ref=getDashboardRef(d),keys=dashboardWidgets(d);
  return viewHead(esc(d.title),'Performance Navigator dashboard',back+
    (canManageData()?`<button class="btn-peach" type="button" data-act="editDashboard" data-id="${d.id}">Edit screen</button>`:''))+
    (ref?`<div class="glass pad tpl-reference"><div><b>Template reference</b><p>${esc(ref.title)} &middot; ${esc(variantName(ref.variant))}</p></div>${templateLink(ref,'Open original')}</div>`:'')+
    (keys.length?dashboardCards(keys):'<p class="empty">No workspace widgets configured.</p>');
}
function dashboardEditor(id,editing){
  const current=editing?dashboardById(id):null, builder=editing?null:TEMPLATE_BUILDERS.get(id);
  const ref=current?getDashboardRef(current):builder&&templateRef(builder.id,templateSelection(builder));
  if(dashboardState!=='ready'||(!current&&!ref)){toast('This dashboard or template is not available.');return}
  const picked=current?dashboardWidgets(current):builder.category==='HR and People'?['workforce','skills']:['scorecard','goals'];
  const body=`<div class="form"><label>Screen title<input class="inp" id="dashboardTitle" maxlength="72" value="${esc(current?current.title:variantName(ref.variant).slice(0,72))}"></label>
    ${ref?`<p class="section-caption">${esc(ref.title)} &middot; ${esc(variantName(ref.variant))}</p>`:''}
    <fieldset class="fs tpl-widget-options"><legend>Workspace widgets</legend>${Object.entries(WIDGETS).map(([key,[label]])=>`<label class="chk"><input type="checkbox" name="dashboardWidget" value="${key}"${picked.includes(key)?' checked':''}>${esc(label)}</label>`).join('')}</fieldset>
    <p class="section-caption">Only existing workspace metrics are shown. No template data is copied.</p></div>`;
  openEditor(current?'Edit dashboard':'Create dashboard',body,async()=>{
    const title=$('#dashboardTitle').value.trim();
    if(!title||title.length>72) throw 'Enter a screen title of up to 72 characters.';
    const widgets=[...document.querySelectorAll('#ed [name=dashboardWidget]:checked')].map(x=>x.value).filter(key=>Object.hasOwn(WIDGETS,key));
    if(!widgets.length) throw 'Choose at least one workspace widget.';
    if(current&&!dashboardById(current.id)) throw 'This dashboard is no longer available.';
    let id=current?.id;
    if(!id){do{id=uid(title)}while(dashboardById(id))}
    const doc={title,widgets,owner:me().id,builder:current?.builder||ref?.id||null,variant:current?.variant||ref?.variant||null};
    await q('dashboards/'+id,()=>DB.doc('dashboards/'+id).set(doc));
    dashboardDocs=dashboardDocs.filter(d=>d.id!==id).concat({id,...doc});
    if(location.hash===`#dashboards/${id}`) render(); else location.hash=`dashboards/${id}`;
    toast('Dashboard saved');
  },current?async()=>{
    if(!dashboardById(current.id)) throw 'This dashboard is no longer available.';
    await q('dashboards/'+current.id,()=>DB.doc('dashboards/'+current.id).delete());
    dashboardDocs=dashboardDocs.filter(d=>d.id!==current.id);location.hash='dashboards';toast('Dashboard deleted');
  }:null,'Delete dashboard');
}

/* =================== SETTINGS =================== */
const sw=(id,on,label)=>`<label class="sw"><input type="checkbox" id="${id}" ${on?'checked':''} aria-label="${label}"><i></i></label>`;
function vSettings(){
  const p=me(), role=isMgr()?'Manager':'Employee';
  return viewHead('Settings','Account, calendar preferences, and browser settings.')+`<div class="g2 settings-grid">
  <section class="glass pad"><div class="hd"><div><h2>Account</h2><p class="section-caption">Demo ${role.toLowerCase()} profile</p></div><span class="growth-badge">${role}</span></div>
   <div class="settings-person">${photoHtml(p,48)}<div><b>${esc(nm(p))}</b><span>${esc(emailOf(p))}</span></div></div>
   <p class="section-caption">${isMgr()?'You can view team calendars and scorecards.':'You can view your own leave, skill ratings, and scorecard, plus team availability.'}</p>
   <div class="ctl settings-actions"><button class="btn-ghost" type="button" data-act="photo">${photos[p.id]?'Change photo':'Add photo'}</button>
    ${photos[p.id]?'<button class="btn-ghost" type="button" data-act="rmphoto">Remove photo</button>':''}
    <button class="btn-ghost icon-link" type="button" data-act="logout">${icon('logout')}Sign out</button></div>
   <p class="note">Demo only. Passwords are not checked. Never enter real account details or employee records.</p></section>
  <section class="glass pad"><div class="hd"><h2>Calendar</h2></div><div class="set">
   <div class="it"><div class="tx"><b>Week starts on</b></div><div class="seg" role="group" aria-label="Week starts on">${[[1,'Monday'],[0,'Sunday']].map(([n,label])=>`<button id="week-start-${n}" type="button" data-ws="${n}" aria-pressed="${S.weekStart===n}">${label}</button>`).join('')}</div></div>
   <div class="it"><div class="tx"><b>Show weekends</b><span>In week and month views</span></div>${sw('stWE',S.weekends,'Show weekends')}</div>
   <div class="it"><div class="tx"><b>1:1 length</b></div><div class="seg" role="group" aria-label="Recurring 1:1 length">${[25,30,45,60].map(m=>`<button type="button" id="meeting-length-${m}" data-dur="${m}" aria-pressed="${S.ooDur===m}">${m} min</button>`).join('')}</div></div></div></section>
  </div>
  <section class="glass pad"><div class="hd"><div><h2>Theme &amp; data</h2><p class="section-caption">${DB?.localDemo?'Demo records are stored in this browser.':'Workspace records are stored by the connected data provider.'}</p></div></div><div class="set">
   <div class="it"><div class="tx"><b>Theme</b></div><div class="seg" role="group" aria-label="Color theme">${['system','light','dark'].map(t=>`<button type="button" id="theme-${t}" data-th="${t}" aria-pressed="${S.theme===t}">${t[0].toUpperCase()+t.slice(1)}</button>`).join('')}</div></div>
   <div class="it"><div class="tx"><b>Reset this browser</b><span>Resets theme, calendar preferences, and customization. Workspace records are not removed.</span></div><button class="btn-ghost" type="button" data-act="resetAll">Reset preferences</button></div></div></section>`;
}

/* =================== CUSTOMIZE =================== */
function vCustom(){
  const W=[['stats','Key numbers'],['directs','Directs'],['teams','Team sizes'],['ones','Upcoming 1:1s'],['activity','Activity'],['hiring','Open roles'],['org','Org chart']];
  return viewHead('Customize','Adjust the look, spacing, and available Home widgets. Changes stay in this browser.')+`<div class="${isMgr()?'g2 ':''}settings-grid">
  <section class="glass pad"><div class="hd"><h2>Appearance</h2></div><div class="set">
   <div class="it"><label class="tx" for="cuTitle"><b>Dashboard name</b><span>Shown in the menu and the browser tab</span></label><input class="inp" id="cuTitle" value="${esc(C.title)}" maxlength="28" style="max-width:220px"></div>
   <div class="it"><div class="tx"><b>Accent color</b></div><div class="sws">${Object.entries(ACCENTS).map(([k,v])=>`<button class="swatch" data-acc="${k}" aria-pressed="${C.accent===k}" aria-label="${k==='template'?'Slide template (navy and gold)':k}" style="background:linear-gradient(135deg,${v[0]},${v[1]})"></button>`).join('')}</div></div>
   <div class="it"><div class="tx"><b>Surface opacity</b><span>${C.ga}%</span></div><input type="range" id="cuGa" min="20" max="90" value="${C.ga}" aria-label="Surface opacity"></div>
   <div class="it"><div class="tx"><b>Surface blur</b><span>${C.blur}px</span></div><input type="range" id="cuBlur" min="0" max="36" value="${C.blur}" aria-label="Surface blur"></div>
   <div class="it"><div class="tx"><b>Corner radius</b><span>${C.radius}px</span></div><input type="range" id="cuRad" min="6" max="32" value="${C.radius}" aria-label="Corner radius"></div>
   <div class="it"><div class="tx"><b>Background glow</b><span>The soft color behind the glass</span></div>${sw('cuOrbs',C.orbs,'Background glow')}</div>
   <div class="it"><div class="tx"><b>Compact spacing</b></div>${sw('cuCompact',C.compact,'Compact spacing')}</div>
   <div class="it"><div class="tx"><b>Start over</b></div><button class="btn-ghost" data-act="resetCus">Restore defaults</button></div></div></section>
  ${isMgr()?`<section class="glass pad"><div class="hd"><div><h2>Home widgets</h2><p class="section-caption">Team overview</p></div><span class="growth-badge">${W.filter(([k])=>C.widgets[k]).length} of ${W.length} shown</span></div><div class="set">
   ${W.map(([k,l])=>`<div class="it"><div class="tx"><b>${l}</b></div>${sw('w-'+k,C.widgets[k],l)}</div>`).join('')}</div></section>`:''}
  </div>
  <section class="glass pad"><div class="hd"><div><h2>Preview</h2><p class="section-caption">An example of your current controls and status colors.</p></div></div>
    <div class="ctl"><span class="btn-peach">${icon('plus')}Primary action</span><span class="btn-ghost">Secondary action</span><span class="pill">On track</span><span class="pill warn">At risk</span></div></section>`;
}

/* =================== DRAWER / MODAL =================== */
let overlay=null, overlayTrigger=null;
function accountOpen(){return $('#meMenu')?.hidden===false}
function setAccountOpen(open,restore=false){
  const menu=$('#meMenu'),button=$('#accountToggle');
  if(!menu||!button)return;
  menu.hidden=!open;
  button.setAttribute('aria-expanded',String(open));
  if(restore) button.focus();
}
function setOverlay(el,open){
  el.classList.toggle('on',open);
  el.setAttribute('aria-hidden',String(!open));
  el.inert=!open;
}
function openOverlay(id,initial){
  const panel=document.getElementById(id);
  if(!overlay) overlayTrigger=document.activeElement;
  else if(overlay!==panel) setOverlay(overlay,false);
  setAccountOpen(false);
  overlay=panel;
  ['#app','#login','#state','.skip-link'].forEach(s=>{$(s).inert=true});
  setOverlay(panel,true);
  $('#scrim').classList.add('on');
  document.body.classList.add('overlay-open');
  if(id==='sheet') $('#navMore')?.setAttribute('aria-expanded','true');
  const focus=panel.querySelector(initial)||panel.querySelector('[data-close]');
  if(focus) focus.focus();
}
function closeAll(restore=true){
  if(ED) ED.armed=false;
  if(overlay){
    const trigger=overlayTrigger;
    setOverlay(overlay,false);
    if(overlay.id==='leaveDialog')overlay.replaceChildren();
    overlay=null;overlayTrigger=null;
    ['#app','#login','#state','.skip-link'].forEach(s=>{$(s).inert=false});
    $('#scrim').classList.remove('on');
    document.body.classList.remove('overlay-open');
    $('#navMore')?.setAttribute('aria-expanded','false');
    if(restore){
      const target=trigger?.isConnected?trigger:trigger?.id?document.getElementById(trigger.id):null;
      (target?.getClientRects().length?target:$('#app').hidden?$('#lgTitle'):$('#view'))?.focus({preventScroll:true});
    }
  }
  if(accountOpen()) setAccountOpen(false,restore&&$('#meMenu').contains(document.activeElement));
}
function openDrawer(id){
  const p=byId.get(id), u=me();
  if(!p||!u||!isMgr()&&(p.open||p.id!==u.id&&p.id!==u.manager&&(!u.team||p.team!==u.team))) return;
  const full=canSee(p), m=byId.get(p.manager), ch=full?kids.get(p.id)||[]:[], t=full?under(p.id):null, y=full?yrs(p):null, s=full?pd(p.start):null;
  const cycle=full?recurringOneOnOne(p):null;
  const row=c=>`<button class="rowbtn" data-open="${esc(c.id)}">${av(c,32)}<span class="meta"><b>${esc(nm(c))}</b><span>${esc(c.title)}</span></span></button>`;
  $('#drawer').innerHTML=`<div style="display:flex;justify-content:flex-end"><button class="ibtn" data-close aria-label="Close person details">${icon('x')}</button></div>
   <div class="dr-hero">${av(p,80)}<h2 id="drawer-title">${esc(nm(p))}</h2><p>${esc(p.title)}</p><div class="chips" style="justify-content:center;margin-top:6px">${p.team?`<span class="pill">${esc(p.team)}</span>`:''}${p.location?`<span class="pill mute">${esc(p.location)}</span>`:''}${p.open?'<span class="pill peach">Open role</span>':''}${!p.open&&away(availability(p,NOW))?'<span class="pill warn">Away today</span>':''}</div></div>
   ${p.open||!full?'':`<div class="kv"><div><span class="lbl">Tenure</span><b>${y!=null?y.toFixed(1)+' yrs':'—'}</b></div><div><span class="lbl">Started</span><b>${s?fmtD(s):'—'}</b></div><div><span class="lbl">Direct reports</span><b>${ch.length}</b></div><div><span class="lbl">Total org</span><b>${t.f+t.o}</b></div></div>`}
   ${cycle?`<div class="sec"><span class="lbl">Recurring 1:1</span><div class="rowbtn">${icon('cal')}<span class="meta"><b>${DAYF[cycle.day]}s at ${esc(cycle.time)}</b><span>${S.ooDur} min</span></span></div></div>`:''}
   ${m&&full?`<div class="sec"><span class="lbl">Reports to</span>${row(m)}</div>`:''}
   ${ch.length?`<div class="sec"><span class="lbl">Direct reports · ${ch.length}</span><div class="list">${ch.map(row).join('')}</div></div>`:''}
   <div class="ctl">${!p.open&&p.id!==root.id&&full?`<button class="btn-soft" data-act="sc" data-id="${esc(p.id)}">${icon('gauge','width:15px;height:15px')}Scorecard</button>`:''}
    ${talentAccess(p).notes||!isMgr()&&p.id===session.id?`<a class="btn-ghost" href="#performance" data-act="growth-for" data-id="${esc(p.id)}">Performance &amp; 1:1s</a>`:''}
    ${isMgr()?`<button class="btn-ghost" data-focus="${esc(p.id)}">Show in org chart</button>`:''}</div>`;
  openOverlay('drawer','[data-close]');
}
function toast(t){const e=$('#toast');e.textContent=t;e.classList.add('on');clearTimeout(e._t);e._t=setTimeout(()=>e.classList.remove('on'),2200)}
function toCSV(){const q=v=>/[",\n]/.test(v||'')?`"${String(v).replace(/"/g,'""')}"`:(v||'');
  return ['name,title,manager,team,location,start,customers,technologies',...people.map(p=>[p.open?'OPEN':p.name,p.title,p.manager?nm(byId.get(p.manager)):'',p.team,p.location,p.start,tags(p.customers).join(', '),tags(p.technologies).join(', ')].map(q).join(','))].join('\n')}
function parseCSV(t){const rows=[];let row=[],f='',q=false;for(let i=0;i<t.length;i++){const c=t[i];
  if(q){if(c==='"'){if(t[i+1]==='"'){f+='"';i++}else q=false}else f+=c}else if(c==='"')q=true;else if(c===','){row.push(f);f=''}
  else if(c==='\n'||c==='\r'){if(c==='\r'&&t[i+1]==='\n')i++;row.push(f);rows.push(row);row=[];f=''}else f+=c}
  if(f||row.length){row.push(f);rows.push(row)}return rows.filter(r=>r.some(x=>x.trim()))}
function importCSV(text){
  const rows=parseCSV(text.trim()); if(rows.length<2) throw new Error('Add a header row and at least one person.');
  const h=rows[0].map(x=>x.trim().toLowerCase()), col=k=>h.indexOf(k);
  for(const k of ['name','title','manager']) if(col(k)<0) throw new Error(`The header is missing the "${k}" column.`);
  const recs=rows.slice(1).map((r,i)=>{const g=k=>col(k)<0?'':(r[col(k)]||'').trim(),name=g('name'),open=!name||/^open\b/i.test(name);
    return {id:'p'+i,name:open?undefined:name,open:open||undefined,title:g('title')||'Untitled role',_m:g('manager'),team:g('team')||'General',location:g('location'),start:g('start')||undefined,customers:readTags(g('customers'),'customer aliases'),technologies:readTags(g('technologies'),'technologies')}});
  const byName=new Map();recs.filter(r=>!r.open).forEach(r=>byName.set(r.name.toLowerCase(),r));
  const roots=recs.filter(r=>!r._m&&!r.open);
  if(roots.length!==1) throw new Error(roots.length?`Only one person can have an empty manager. Found ${roots.length}: ${roots.slice(0,4).map(r=>r.name).join(', ')}.`:'Leave the manager empty for exactly one person: you.');
  const miss=new Set();recs.forEach(r=>{if(!r._m){r.manager=null;return}const m=byName.get(r._m.toLowerCase());if(!m)miss.add(r._m);else r.manager=m.id});
  if(miss.size) throw new Error(`These managers don't match anyone in the name column: ${[...miss].slice(0,5).join(', ')}.`);
  recs.forEach(r=>{if(r.start&&!pd(r.start))throw new Error(`"${r.start}" isn't a date. Use YYYY-MM-DD.`)});
  recs.forEach(r=>{let p=r,seen=new Set();while(p&&p.manager){if(seen.has(p.id))throw new Error(`${r.name||r.title} is in a reporting loop.`);seen.add(p.id);p=recs.find(x=>x.id===p.manager)}});
  recs.forEach(r=>delete r._m); return recs;
}
function openModal(){$('#csv').value=toCSV();$('#csvErr').textContent='';openOverlay('modal','#csv')}


/* =================== DATABASE =================== */
let DB=null, USER=null, VIEWER=null, canEditData=false, dbState='loading', dbErr='';
let dashboardDocs=[], dashboardState='loading';
const RAW={people:null,teams:null,kpis:null,okrs:null,leave:null,config:null};
function writeErr(e){const c=e&&e.code;return c==='invalid_argument'?"You don't have permission to change this. Ask the page owner for access.":c==='quota_exceeded'?'The database is full. Remove old records and try again.':c==='revoked'?'Your access to this page changed. Reload to continue.':c==='attachment_error'?e.message:`Couldn't save (${c||'error'}). Try again.`}
const chains={};
function q(path,fn){if(!DB)return Promise.reject({code:'not_granted'});const p=(chains[path]||Promise.resolve()).then(fn);chains[path]=p.catch(()=>{});return p.catch(e=>{toast(writeErr(e));throw e})}
async function connect(){
  const timer=setTimeout(()=>{if(dbState==='loading'){dbState='slow';render()}},10000);
  try{if(typeof claude!=='undefined'&&claude.use){[DB,USER]=await Promise.all([claude.use('db'),claude.use('user')])}}catch(e){DB=null}
  if(!DB){clearTimeout(timer);dbState='offline';render();return}
  if(USER){try{VIEWER=await USER.me();canEditData=!!VIEWER.canEdit}catch(e){}}
  const fail=e=>{clearTimeout(timer);dbState='error';dbErr=e&&e.code==='revoked'?'Your access to this page changed.':`The database didn't answer (${(e&&e.code)||'error'}). Reload the page to try again.`;render()};
  const done=()=>{if(Object.values(RAW).some(v=>v===null))return;clearTimeout(timer);dbState='ready';rebuild();scheduleRender()};
  ['people','teams','kpis','okrs','leave'].forEach(c=>DB.collection(c).onSnapshot(sn=>{RAW[c]=sn.docs.map(d=>Object.assign({id:d.id},d.data()));done()},fail));
  DB.doc('config/policy').onSnapshot(sn=>{RAW.config=sn.exists?sn.data():{};done()},fail);
  const refreshDashboards=()=>{if(dbState==='ready'&&/^#(?:templates$|dashboards(?:\/|$))/.test(location.hash))scheduleRender()};
  DB.collection('dashboards').onSnapshot(sn=>{
    dashboardDocs=sn.docs.map(d=>({...d.data(),id:d.id}));dashboardState='ready';refreshDashboards();
  },()=>{dashboardDocs=[];dashboardState='error';refreshDashboards()});
}
const byOrder=(a,b)=>(a.order??999)-(b.order??999)||String(a.name||a.objective||'').localeCompare(String(b.name||b.objective||''));
function kfmt(k){const d=+k.decimals||0,sf=k.suffix||'';return v=>{const n=(+v).toFixed(d);return k.format==='money'?'$'+n+sf:k.format==='percent'?n+'%':n+(sf?' '+sf:'')}}
function rebuild(){
  const pol=RAW.config||{};
  POL={allow:Object.assign({vacation:25,sick:10,personal:3},pol.allow||{}),quarter:pol.quarter||'Q4 2026',
    rtoMinimumDays:Number.isInteger(pol.rtoMinimumDays)?clamp(pol.rtoMinimumDays,0,31):0};
  HOLIDAYS=Object.assign({},pol.holidays||{}); EGYPT_HOLIDAYS=Object.assign({},pol.egyptHolidays||{});
  SAUDI_HOLIDAYS=Object.assign({},pol.saudiHolidays||{});
  CORE=Array.isArray(pol.coreSkills)&&pol.coreSkills.length?pol.coreSkills:DEFAULT_CORE;
  people=RAW.people.map(d=>{const x=Object.assign({},d);if(x.open)delete x.name;else x.name=String(x.name||'Unnamed');x.title=x.title||'';x.manager=x.manager||null;return x}).sort(byOrder);
  TEAMDOCS=RAW.teams.filter(t=>t.name).slice().sort((a,b)=>a.name.localeCompare(b.name));
  SKILLS=Object.assign(Object.create(null),{_default:DEFAULT_SKILLS});TEAM_GOALS=Object.create(null);
  TEAMDOCS.forEach(t=>{SKILLS[t.name]=Array.isArray(t.skills)&&t.skills.length?t.skills:DEFAULT_SKILLS;TEAM_GOALS[t.name]=(t.goals||[]).map(g=>[g.title,g.owner,clamp(+g.progress||0,0,1),g.status||'on'])});
  KPIS=RAW.kpis.slice().sort(byOrder).map(k=>Object.assign({},k,{vals:(k.vals||[]).map(Number),target:+k.target,fmt:kfmt(k)})).filter(k=>k.vals.length>=2);
  OKRS=RAW.okrs.slice().sort(byOrder).map(o=>({id:o.id,o:o.objective,owner:o.owner,scope:o.scope,krs:(o.krs||[]).map(k=>[k.label,k.note,clamp(+k.progress||0,0,1)])}));
  LEAVE={};RAW.leave.forEach(d=>LEAVE[d.id]=Array.isArray(d.entries)?d.entries:[]);
  collapsedInit=false;
}
let pendingRender=false,renderQueued=false;
const typing=()=>document.activeElement?.matches('#view input:not([type=checkbox]):not([type=range]),#view textarea,#view select:not(#talentPerson),#login input,#state input,#growthNotesForm *');
function scheduleRender(){
  if(renderQueued) return;
  renderQueued=true;
  queueMicrotask(()=>{
    renderQueued=false;
    if(typing()){pendingRender=true;return}
    pendingRender=false;
    const focus=document.activeElement;
    focus.id?renderKeepingFocus(focus):render();
  });
}
document.addEventListener('focusout',e=>{
  if(accountOpen()&&e.target.closest('.me-wrap')&&!e.relatedTarget?.closest?.('.me-wrap'))setAccountOpen(false);
  if(pendingRender)setTimeout(()=>{if(pendingRender&&!typing())scheduleRender()},0);
});
function renderState(){
  const box=(t,p,extra='',ic='db')=>`<section class="glass lock">${ic==='spin'?'<span class="spin" aria-hidden="true"></span>':`<span class="ichip">${icon(ic,'width:24px;height:24px')}</span>`}<h2>${t}</h2><p>${p}</p>${extra}</section>`;
  let h;
  if(dbState==='loading') h=box('Loading your team','Connecting to the shared database.','','spin');
  else if(dbState==='slow') h=box('Still connecting',"Your team's data hasn't loaded yet. Check your connection. The page keeps trying.",'','spin');
  else if(dbState==='offline') h=box('Open this page on claude.ai',"This dashboard keeps its data in a shared database on claude.ai. Open the page there while signed in to see your team.");
  else if(dbState==='error') h=box("Couldn't load your team",esc(dbErr));
  else if(canEditData) h=box('Set up your org','Add yourself first. Everyone else will report up to you. You can also import your whole org from a CSV.',
    `<form id="setupForm" class="form" style="width:100%;text-align:left"><div class="two"><label>Your name<input class="inp" id="suName" required maxlength="80"></label><label>Your title<input class="inp" id="suTitle" required maxlength="80" placeholder="Director of Engineering"></label></div><div class="err" id="suErr"></div><div class="ctl" style="justify-content:center"><button class="btn-ghost" type="button" data-act="import">Import CSV</button><button class="btn-peach" type="submit">Create my org</button></div></form>`);
  else h=box('No team data yet',"The page owner hasn't added anyone yet. Check back once they have.");
  $('#state').innerHTML=h;
}
const uid=t=>(slug(String(t||'x')).join('-').replace(/[^a-z0-9-]/g,'').slice(0,24)||'x')+'-'+Math.random().toString(36).slice(2,6);
async function setupOrg(){const n=$('#suName').value.trim(),t=$('#suTitle').value.trim(),err=$('#suErr');if(!n||!t){err.textContent='Enter your name and title.';return}
  try{const id=uid(n);await DB.doc('people/'+id).set({name:n,title:t,team:'Leadership',manager:null,location:'',start:null,open:false,oo:null,workDays:[1,2,3,4,5],order:0,skills:{}});
    if(!RAW.config||!RAW.config.allow) await savePolicy({allow:{vacation:25,sick:10,personal:3},holidays:{},coreSkills:DEFAULT_CORE,quarter:'Q4 2026'});
    session={id};store.set(SES,session);location.hash='manage';toast('Org created. Add your team next.')}catch(e){err.textContent=writeErr(e)}}
function savePolicy(patch){return q('config/policy',()=>DB.doc('config/policy').set(Object.assign({},RAW.config||{},patch)))}
async function bookLeave(form,pid,from,to,type,err){
  if(form.dataset.busy)return;
  const p=byId.get(pid),actor=session?.id,dialog=form.id==='leaveForm';
  err.textContent='';
  if(!canBookLeaveFor(p)||dialog&&overlay?.id!=='leaveDialog'){err.textContent='Pick a person whose calendar you can edit.';return}
  const start=plainDate(from),end=plainDate(to);
  if(!start||!end){err.textContent='Pick both valid dates.';return}
  if(!Object.hasOwn(allowedLeaveTypes(p,from),type)){err.textContent='That leave type is not available here. Ask HR to record confirmed statutory leave.';return}
  if(to<from){err.textContent='The end date is before the start date.';return}
  if(end>addD(start,MAX_LEAVE_SPAN-1)){err.textContent='This planner accepts records of up to 1,096 calendar days. Contact HR for longer records.';return}
  const egypt=egyptApplies(p,from);
  if(type==='sick'&&!egypt&&from>ds(NOW)){err.textContent='Sick days can only start today or earlier.';return}
  if(type==='birth'&&from!==to){err.textContent='Record paid birth-day leave on the day of the birth (Art. 128).';return}
  if(!employedOn(p,start)){err.textContent='Choose a start date on or after employment begins.';return}
  const dates=leaveDays(p,start,end);
  if(!dates.length&&!['birth','maternity','childcare','pilgrimage'].includes(type)){err.textContent='No scheduled workdays to charge; public holidays and days off are excluded.';return}
  const btn=form.querySelector('[type=submit]'), file=dialog?form.querySelector('#lfAttachment')?.files[0]:null;
  const stillBooking=()=>actor===session?.id&&canBookLeaveFor(byId.get(pid))&&form.isConnected&&(!dialog||overlay?.id==='leaveDialog');
  const confirmation=[pid,from,to,type].join('|'), path=`leave/${pid}`;
  const id=`l${globalThis.crypto?.randomUUID?.()||uid('leave')}`;
  btn.disabled=true;form.dataset.busy='true';
  try{
    if(file&&!localLeaveFiles()){err.textContent='Local attachment storage is not available.';return}
    const blob=file?await FILES.validateAttachment(file):null;
    const saved=await q(path,async()=>{
      if(!stillBooking())return false;
      const doc=DB.doc(path), snap=await doc.get(), entries=snap.exists?snap.data()?.entries:[];
      const existing=Array.isArray(entries)?entries:[];
      const maps=new Map([...new Set(dates.map(key=>Number(key.slice(0,4))))].map(year=>[year,mapLeaveDates(p,existing,year)]));
      if(dates.some(key=>maps.get(Number(key.slice(0,4))).has(key))){err.textContent='A leave record already covers a scheduled day in this range.';return false}
      if(type==='casual'){
        const usage=new Map([...maps].map(([year,map])=>[year,[...map].filter(([key,t])=>t==='casual'&&key>=EG.effective).length]));
        const issue=EG.casualIssue(dates,usage);
        if(issue){err.textContent=issue;return false}
      }
      if(form.dataset.force!==confirmation){
        const gaps=shortfalls(p,start,end);
        if(gaps.length){const t=teamDoc(p.team);
          err.textContent=`${p.team} would drop below its minimum of ${t.minAvailable} available on ${gaps.slice(0,3).map(fmtS).join(', ')}${gaps.length>3?` and ${gaps.length-3} more days`:''}. Select the button again to book it anyway.`;
          form.dataset.force=confirmation;(btn.querySelector('span')||btn.lastChild).textContent='Book anyway';return false;
        }
      }
      if(!stillBooking())return false;
      if(blob)await FILES.put(pid,id,blob);
      if(!stillBooking()){
        if(blob)await FILES.remove(pid,id);
        return false;
      }
      try{
        await doc.set({pid,entries:[...existing,{id,from,to,type,...(blob?{localAttachment:true}:{})}]});
      }catch(e){
        if(blob)await FILES.remove(pid,id);
        throw e;
      }
      return true;
    });
    if(saved){
      delete form.dataset.force;
      ui.cal.date=start;ui.cal.balancePerson=pid;
      if(dialog&&form===document.getElementById('leaveForm')){closeAll();renderKeepingFocus($('#bookTimeOff'))}
      toast(`Recorded ${LEAVE_NAMES[type].toLowerCase()} for ${p.id===session?.id?'you':p.name}.`);
    }
  }catch(e){
    err.textContent=e instanceof RangeError?e.message:writeErr(e);
    if(!form.isConnected)toast(err.textContent);
  }finally{btn.disabled=false;delete form.dataset.busy}
}
async function removeLocalLeaveFiles(pid,entries){
  if(!DB?.localDemo||!entries.some(l=>l.localAttachment))return;
  for(const entry of entries) if(entry.localAttachment)await FILES.remove(pid,entry.id);
}
async function importToDb(){
  if(!canImport()){$('#csvErr').textContent="Only managers with edit access can import.";return}
  let r;try{r=importCSV($('#csv').value)}catch(e){$('#csvErr').textContent=typeof e==='string'?e:e.message;return}
  const b=$('#mApply');b.disabled=true;b.textContent='Importing…';
  const owner=session?.id;
  try{for(const p of people){await deleteGrowth(p.id,owner);await DB.doc('people/'+p.id).delete()}
    for(const [id,entries] of Object.entries(LEAVE)){await DB.doc('leave/'+id).delete();await removeLocalLeaveFiles(id,entries)}
    const ids={};r.forEach(x=>ids[x.id]=uid(x.name||x.title));
    for(const [i,x] of r.entries()) await DB.doc('people/'+ids[x.id]).set({name:x.name||null,title:x.title,team:x.team,manager:x.manager?ids[x.manager]:null,location:x.location||'',start:x.start||null,customers:x.customers,technologies:x.technologies,open:!!x.open,oo:x.oo||null,workDays:[1,2,3,4,5],order:i,skills:{}});
    for(const t of new Set(r.filter(x=>x.manager).map(x=>x.team))) if(!teamDoc(t)) await DB.doc('teams/'+uid(t)).set({name:t,lead:null,minAvailable:0,skills:[],goals:[]});
    const top=r.find(x=>!x.manager&&!x.open);session={id:ids[top.id]};store.set(SES,session);closeAll();toast(`Imported ${r.length} people`)}
  catch(e){$('#csvErr').textContent=writeErr(e)}finally{b.disabled=false;b.textContent='Apply'}
}

/* =================== MANAGE =================== */
let ED=null;
function openEditor(title,body,save,del,delLabel){
  ED={save,del,armed:false};
  $('#ed').innerHTML=`<form id="edForm" novalidate><div class="hd"><h3 id="edTitle">${esc(title)}</h3><button type="button" class="ibtn" data-close aria-label="Close">${icon('x')}</button></div>${body}
   <div class="err" id="edErr" role="alert"></div><div class="mrow"><div>${del?`<button type="button" class="btn-ghost danger" data-act="edDel" data-label="${esc(delLabel||'Delete')}">${esc(delLabel||'Delete')}</button>`:''}</div>
   <div><button type="button" class="btn-ghost" data-close>Cancel</button><button class="btn-peach" type="submit">Save</button></div></div></form>`;
  openOverlay('ed','.form input:not([type=checkbox]):not([disabled]),.form select:not([disabled]),.form textarea');
}
async function runEd(fn){
  const editor=ED, err=$('#edErr'),bs=[...document.querySelectorAll('#ed button')];
  if(!fn||overlay?.id!=='ed'||editor.saving)return;
  if(!canManageData()){err.textContent='Only managers with edit access can change this.';return}
  err.textContent='';editor.saving=true;bs.forEach(b=>b.disabled=true);
  try{await fn();if(ED===editor&&overlay?.id==='ed')closeAll()}
  catch(e){
    if(ED===editor&&overlay?.id==='ed'){
      err.textContent=typeof e==='string'?e:e instanceof RangeError?e.message:writeErr(e);
      editor.armed=false;const d=$('#ed [data-act=edDel]');if(d)d.textContent=d.dataset.label;
    }else toast(typeof e==='string'?e:writeErr(e));
  }finally{editor.saving=false;bs.forEach(b=>b.disabled=false)}
}
function readRows(cid){return [...document.querySelectorAll('#'+cid+' .erow')].map(r=>{const o={};r.querySelectorAll('[data-k]').forEach(i=>o[i.dataset.k]=i.value.trim());return o})}
const ownerOpts=sel=>`<option value="">Unassigned</option>`+staff().map(p=>`<option value="${esc(p.id)}" ${p.id===sel?'selected':''}>${esc(p.name)}</option>`).join('');
const TPL={
  goal:(g={})=>`<div class="erow"><input class="inp" data-k="title" placeholder="Goal" value="${esc(g.title||'')}" aria-label="Goal"><select class="inp" data-k="owner" aria-label="Owner">${ownerOpts(g.owner)}</select><input class="inp" type="number" min="0" max="100" data-k="progress" value="${g.progress!=null?Math.round(g.progress*100):0}" aria-label="Progress percent"><select class="inp" data-k="status" aria-label="Status">${Object.entries(STATUS).map(([k,v])=>`<option value="${k}" ${k===(g.status||'on')?'selected':''}>${v[0]}</option>`).join('')}</select><button type="button" class="ibtn" data-act="rmRow" aria-label="Remove">${icon('x')}</button></div>`,
  kr:(k={})=>`<div class="erow kr"><input class="inp" data-k="label" placeholder="Key result" value="${esc(k.label||'')}" aria-label="Key result"><input class="inp" data-k="note" placeholder="Where it is now" value="${esc(k.note||'')}" aria-label="Current status"><input class="inp" type="number" min="0" max="100" data-k="progress" value="${k.progress!=null?Math.round(k.progress*100):0}" aria-label="Progress percent"><button type="button" class="ibtn" data-act="rmRow" aria-label="Remove">${icon('x')}</button></div>`,
  hol:(h={})=>`<div class="erow hol"><input class="inp" type="date" data-k="date" value="${esc(h.date||'')}" aria-label="Date"><input class="inp" data-k="name" placeholder="Holiday name" value="${esc(h.name||'')}" aria-label="Holiday name"><button type="button" class="ibtn" data-act="rmRow" aria-label="Remove">${icon('x')}</button></div>`,
};
const workLabel=p=>{const w=workDays(p);return w.join()==='1,2,3,4,5'?'Mon–Fri':[1,2,3,4,5,6,0].filter(d=>w.includes(d)).map(d=>DAYS[d]).join(', ')};
const MG=[['people','Employees'],['teams','Teams'],['kpis','KPIs & OKRs'],['schedule','Schedule & availability'],['skills','Skill lists']];
function vManage(){
  const t=MG.some(m=>m[0]===ui.mg)?ui.mg:'people', ro=!canManageData();
  return viewHead('Manage your org','Edit employees, staffing policies, metrics, and skill lists.')+
   `<div class="seg mg-tabs" role="group" aria-label="What to manage">${MG.map(([k,l])=>`<button type="button" id="manage-tab-${k}" data-mg="${k}" aria-pressed="${t===k}">${l}</button>`).join('')}</div>
    <label class="workspace-field mg-section-select">Manage section<select class="sel" id="manageSection">${MG.map(([k,l])=>`<option value="${k}"${t===k?' selected':''}>${l}</option>`).join('')}</select></label>`+
   (ro?`<p class="note" style="margin:0">You can look but not change anything. Only the page owner and people with Editor access can edit org data.</p>`:'')+
   ({people:mgPeople,teams:mgTeams,kpis:mgKpis,schedule:mgSchedule,skills:mgSkills})[t](ro);
}
function mgPeople(ro){
  const qy=(ui.mgQ||'').toLowerCase(),tf=ui.mgTeam||'all';
  const list=people.filter(p=>(tf==='all'||p.team===tf)&&(!qy||[p.name,p.title,p.team,p.location].some(v=>(v||'').toLowerCase().includes(qy))));
  return `<section class="glass pad"><div class="hd mg-toolbar"><div class="ctl"><label class="workspace-field">Search employees<span class="search">${icon('search','width:15px;height:15px;color:var(--ink-3)')}<input id="mgQ" type="search" value="${esc(ui.mgQ||'')}" placeholder="Name, team, or location"></span></label>
    <label class="workspace-field">Team<select class="sel" id="mgTeam"><option value="all">All teams</option>${teams().map(t=>`<option ${t===tf?'selected':''}>${esc(t)}</option>`).join('')}</select></label></div>
    ${ro?'':`<div class="ctl"><button class="btn-ghost" data-act="import">Import CSV</button><button class="btn-ghost" data-act="edPerson" data-open-role="1">Add open role</button><button class="btn-peach" data-act="edPerson">${icon('plus')}Add employee</button></div>`}</div>
   <div class="tbl-wrap" role="region" aria-label="Employees" tabindex="0"><table class="tbl mg mg-employees"><thead><tr><th scope="col">Person</th><th scope="col">Team</th><th scope="col">Manager</th><th scope="col">Location</th><th scope="col">Started</th><th scope="col">Works</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead><tbody>
   ${list.map(p=>`<tr><td><span class="pc">${av(p,30)}<span><b>${esc(nm(p))}</b><span>${esc(p.title)}</span></span></span>
     <details class="mg-person-more"><summary>${[p.team,p.location].filter(Boolean).map(esc).join(' &middot; ')||'Details'}</summary>
       <span>Manager: ${esc(p.manager?nm(byId.get(p.manager)):'—')}</span><span>Started: ${p.start&&pd(p.start)?fmtD(pd(p.start)):'—'}</span><span>Workdays: ${p.open?'—':workLabel(p)}</span></details>
     </td><td>${esc(p.team||'—')}</td><td>${esc(p.manager?nm(byId.get(p.manager)):'—')}</td><td>${esc(p.location||'—')}</td><td>${p.start&&pd(p.start)?fmtD(pd(p.start)):'—'}</td><td>${p.open?'—':workLabel(p)}</td>
     <td>${ro?'':`<button class="btn-ghost sm" data-act="edPerson" data-id="${esc(p.id)}" aria-label="Edit ${esc(nm(p))}">Edit</button>`}</td></tr>`).join('')||`<tr><td colspan="7"><div class="empty">Nobody matches.</div></td></tr>`}
   </tbody></table></div><p class="legend">Showing ${list.length} of ${people.length} records, including ${people.filter(p=>p.open).length} open roles.</p></section>`;
}
function edPerson(id,openRole){
  const ex=id?byId.get(id):null, p=ex||{open:!!openRole,workDays:[1,2,3,4,5],team:teams()[0]||'',manager:root.id};
  const isRoot=ex&&ex.id===root.id, desc=new Set();
  if(id){const walk=x=>(kids.get(x)||[]).forEach(c=>{desc.add(c.id);walk(c.id)});walk(id)}
  const mgrs=staff().filter(x=>x.id!==id&&!desc.has(x.id)), tl=[...new Set([...teams(),p.team].filter(Boolean))];
  const body=`<div class="form">
   ${isRoot?'':`<label class="chk"><input type="checkbox" id="fOpen" ${p.open?'checked':''}>This is an open role (not hired yet)</label>`}
   <div class="two"><label>Name<input class="inp" id="fName" value="${esc(p.name||'')}" maxlength="80" placeholder="${p.open?'Leave empty for an open role':''}"></label><label>Job title<input class="inp" id="fTitle" value="${esc(p.title||'')}" maxlength="80"></label></div>
   <div class="two"><label>Team<select class="inp" id="fTeam">${tl.map(t=>`<option ${t===p.team?'selected':''}>${esc(t)}</option>`).join('')||'<option value="">Add a team first</option>'}</select></label>
    <label>Reports to<select class="inp" id="fMgr" ${isRoot?'disabled':''}>${isRoot?'<option>Nobody (top of the org)</option>':mgrs.map(x=>`<option value="${esc(x.id)}" ${x.id===p.manager?'selected':''}>${esc(x.name)}</option>`).join('')}</select></label></div>
   <div class="two"><label>Location<input class="inp" id="fLoc" value="${esc(p.location||'')}" maxlength="80"></label><label>Start date<input class="inp" type="date" id="fStart" value="${esc(p.start||'')}"></label></div>
   <div class="two"><label>Customer aliases<input class="inp" id="fCustomers" value="${esc(tags(p.customers).join(', '))}" placeholder="atlas.example.com, harbor.example.com"><span class="muted">Comma-separated. No customer personal data.</span></label><label>Technologies<input class="inp" id="fTechnologies" value="${esc(tags(p.technologies).join(', '))}" placeholder="Kubernetes, SQL"><span class="muted">Comma-separated assignment tags.</span></label></div>
   <fieldset class="fs"><legend>Works on</legend><div class="days">${[1,2,3,4,5,6,0].map(d=>`<label class="dayc"><input type="checkbox" name="fWd" value="${d}" ${workDays(p).includes(d)?'checked':''}>${DAYS[d]}</label>`).join('')}</div></fieldset>
   <div class="two"><label>Weekly 1:1 day<select class="inp" id="fOoD"><option value="">No 1:1</option>${[1,2,3,4,5].map(d=>`<option value="${d}" ${p.oo&&+p.oo[0]===d?'selected':''}>${DAYF[d]}</option>`).join('')}</select></label><label>1:1 time<input class="inp" type="time" id="fOoT" value="${esc(p.oo?p.oo[1]:'10:00')}"></label></div>
   <label>Vacation days per year<input class="inp" type="number" min="0" max="60" id="fAllow" placeholder="Company default (${POL.allow.vacation})" value="${p.allow&&p.allow.vacation!=null?esc(p.allow.vacation):''}"></label></div>`;
  openEditor(ex?'Edit '+nm(ex):(openRole?'Add an open role':'Add an employee'),body,async()=>{
    const open=!isRoot&&$('#fOpen').checked,name=$('#fName').value.trim(),title=$('#fTitle').value.trim();
    if(!open&&!name) throw 'Enter a name, or tick "open role".'; if(!title) throw 'Enter a job title.'; if(!$('#fTeam').value) throw 'Add a team in the Teams tab first.';
    const wd=[...document.querySelectorAll('[name=fWd]:checked')].map(c=>+c.value).sort(); if(!open&&!wd.length) throw 'Pick at least one working day.';
    if(!open&&ex?.laborPolicy==='egypt'){const check=reviewEgyptSchedule(ex.egyptShift,wd,ex.weeklyRestDay);if(check.issues.length)throw check.issues[0]}
    const al=$('#fAllow').value, oD=$('#fOoD').value;
    const doc={name:open?null:name,title,team:$('#fTeam').value,manager:isRoot?null:$('#fMgr').value,location:$('#fLoc').value.trim(),start:$('#fStart').value||null,open,
      customers:readTags($('#fCustomers').value,'customer aliases'),technologies:readTags($('#fTechnologies').value,'technologies'),
      workDays:wd.length?wd:[1,2,3,4,5],oo:oD?[+oD,$('#fOoT').value||'10:00']:null,order:ex&&ex.order!=null?ex.order:Math.max(0,...people.map(x=>+x.order||0))+1,allow:al===''?null:{vacation:clamp(parseInt(al)||0,0,60)}};
    const nid=id||uid(name||title);
    if(ex&&Boolean(ex.open)!==open){await deleteGrowth(nid);doc.hiringPlan=null}
    await q('people/'+nid,()=>ex?DB.doc('people/'+nid).update(doc):DB.doc('people/'+nid).set({...doc,skills:{}})); toast(ex?'Saved':`Added ${name||'open role'}`);
  },ex&&!isRoot?async()=>{const reps=kids.get(id)||[];for(const r of reps) await DB.doc('people/'+r.id).update({manager:ex.manager});
    await deleteGrowth(id);await DB.doc('leave/'+id).delete();await removeLocalLeaveFiles(id,LEAVE[id]||[]);
    await DB.doc('people/'+id).delete(); toast(`Removed ${nm(ex)}${reps.length?`. ${reps.length} reports moved to ${nm(byId.get(ex.manager))}`:''}`)}:null,ex?`Delete ${nm(ex)}`:'');
}
function mgTeams(ro){
  return `<section><div class="hd"><h2>Teams <span class="count">${TEAMDOCS.length}</span></h2>${ro?'':`<button class="btn-peach" data-act="edTeam">${icon('plus')}Add team</button>`}</div><div class="g3">${TEAMDOCS.map(t=>{const mem=teamMembers(t.name),lead=byId.get(t.lead);
    return `<article class="glass pad"><div class="hd"><h2>${esc(t.name)}</h2>${ro?'':`<button class="btn-ghost sm" data-act="edTeam" data-id="${esc(t.id)}">Edit</button>`}</div>
     <div class="list"><div class="rowbtn">${lead?av(lead,30):icon('user')}<span class="meta"><b>${lead?esc(lead.name):'No lead set'}</b><span>Team lead</span></span></div></div>
     <div class="kv" style="margin:12px 0 0"><div><span class="lbl">People</span><b>${mem.length}</b></div><div><span class="lbl">Min. available</span><b>${+t.minAvailable||'—'}</b></div><div><span class="lbl">Skills tracked</span><b>${(t.skills||[]).length}</b></div><div><span class="lbl">Goals</span><b>${(t.goals||[]).length}</b></div></div></article>`}).join('')||'<div class="empty">No teams yet.</div>'}</div></section>`;
}
function edTeam(id){
  const ex=id?TEAMDOCS.find(t=>t.id===id):null,t=ex||{name:'',minAvailable:0,skills:[],goals:[]},mem=ex?teamMembers(ex.name):[];
  const body=`<div class="form"><div class="two"><label>Team name<input class="inp" id="tName" value="${esc(t.name)}" maxlength="60"></label><label>Team lead<select class="inp" id="tLead">${ownerOpts(t.lead)}</select></label></div>
   <label>Minimum people available on any working day<input class="inp" type="number" min="0" max="99" id="tMin" value="${+t.minAvailable||0}"><span class="muted" style="font-size:12px">${mem.length} people on this team. 0 turns the check off. The calendar warns when time off drops the team below this.</span></label>
   <span class="lbl" style="margin-top:6px">Goals this quarter</span><div class="erows" id="goalRows">${(t.goals||[]).map(TPL.goal).join('')}</div>
   <button type="button" class="btn-ghost sm" style="justify-self:start" data-act="addRow" data-tpl="goal" data-target="goalRows">+ Add goal</button></div>`;
  openEditor(ex?'Edit '+ex.name:'Add a team',body,async()=>{
    const name=$('#tName').value.trim(); if(!name) throw 'Enter a team name.';
    if(TEAMDOCS.some(x=>x.name.toLowerCase()===name.toLowerCase()&&x.id!==id)) throw 'Another team already has that name.';
    const goals=readRows('goalRows').filter(g=>g.title).map(g=>({title:g.title,owner:g.owner||null,progress:clamp((parseFloat(g.progress)||0)/100,0,1),status:g.status||'on'}));
    const nid=id||uid(name); await q('teams/'+nid,()=>DB.doc('teams/'+nid).set({name,lead:$('#tLead').value||null,minAvailable:clamp(parseInt($('#tMin').value)||0,0,99),skills:t.skills&&t.skills.length?t.skills:[],goals}));
    if(ex&&ex.name!==name) for(const m of people.filter(p=>p.team===ex.name)) await DB.doc('people/'+m.id).update({team:name});
    toast(ex?'Team saved':`Added ${name}`);
  },ex?async()=>{if(mem.length||people.some(p=>p.team===ex.name)) throw `Move the people on ${ex.name} to another team first.`;await DB.doc('teams/'+id).delete();toast(`Deleted ${ex.name}`)}:null,ex?`Delete ${ex.name}`:'');
}
function mgKpis(ro){
  return `<section class="glass pad"><div class="hd"><h2>KPIs</h2>${ro?'':`<button class="btn-peach" data-act="edKpi">${icon('plus')}Add KPI</button>`}</div>
   <div class="tbl-wrap"><table class="tbl mg"><thead><tr><th>KPI</th><th>Latest</th><th>Target</th><th>Trend</th><th></th></tr></thead><tbody>${RAW.kpis.slice().sort(byOrder).map(k=>{const f=kfmt(k),v=(k.vals||[]);
    return `<tr><td><b>${esc(k.name)}</b><br><small class="muted">${esc(scopeCaption(k.scope))}</small></td><td>${v.length?esc(f(v.at(-1))):'&mdash;'}</td><td>${k.lower?'&le; ':''}${esc(f(k.target))}</td><td style="width:140px">${v.length>=2?spark(v.map(Number)):'&mdash;'}</td><td>${ro?'':`<button class="btn-ghost sm" data-act="edKpi" data-id="${esc(k.id)}">Edit</button>`}</td></tr>`}).join('')||'<tr><td colspan="5"><div class="empty">No KPIs yet.</div></td></tr>'}</tbody></table></div></section>
  <section class="glass pad"><div class="hd"><h2>OKRs</h2>${ro?'':`<button class="btn-peach" data-act="edOkr">${icon('plus')}Add objective</button>`}</div><div class="list">${OKRS.map(o=>{const pr=avg(o.krs.map(k=>k[2]));
    return `<div class="rowbtn"><span class="meta"><b>${esc(o.o)}</b><span>${esc(scopeCaption(o.scope))} &middot; Owner ${esc(nm(byId.get(o.owner)))}</span></span><span class="pill ${pr>=.6?'':'warn'}">${Math.round(pr*100)}%</span>${ro?'':`<button class="btn-ghost sm" data-act="edOkr" data-id="${esc(o.id)}">Edit</button>`}</div>`}).join('')||'<div class="empty">No objectives yet.</div>'}</div>
   <p class="legend">Team goals are edited on each team in the Teams tab.</p></section>`;
}
function metricEditorScope(raw){
  const selected=metricScope(raw), selectKey=selected?reportKey(selected):'', allowed=new Map();
  const groups=Object.entries(REPORT_KINDS).filter(([kind])=>kind!=='all').map(([kind,label])=>{
    const opts=reportOptions(kind,staff());
    if(kind==='team') teams().forEach(t=>opts.set(t,t));
    if(selected?.kind===kind&&!opts.has(selected.value)) opts.set(selected.value,`${selected.value} (not assigned)`);
    return opts.size?`<optgroup label="${label}">${[...opts].sort((a,b)=>a[1].localeCompare(b[1])).map(([value,name])=>{
      const sc={kind,value}, key=reportKey(sc);allowed.set(key,sc);
      return `<option value="${esc(key)}"${key===selectKey?' selected':''}>${esc(name)}</option>`;
    }).join('')}</optgroup>`:'';
  }).join('');
  const invalid=raw!=null&&!selected;
  return {
    html:`<label>Reporting scope<select class="inp" id="metricScope">${invalid?'<option value="invalid" selected disabled>Unknown scope: choose a valid option</option>':''}<option value="">Company-wide</option>${groups}</select></label>`,
    read(){const value=$('#metricScope').value;if(value==='')return null;if(!allowed.has(value))throw 'Choose a valid reporting scope.';return allowed.get(value)},
  };
}
function edKpi(id){
  const k=id?RAW.kpis.find(x=>x.id===id):{name:'',format:'number',decimals:0,suffix:'',vals:[],target:0,lower:false},ms=kpiMonths(),vals=[...Array(6)].map((_,i)=>(k.vals||[])[(k.vals||[]).length-6+i]);
  const scope=metricEditorScope(k.scope);
  const body=`<div class="form"><label>KPI name<input class="inp" id="kName" value="${esc(k.name)}" maxlength="80"></label>${scope.html}
   <div class="two"><label>Format<select class="inp" id="kFmt">${[['number','Number'],['percent','Percent'],['money','Money ($)']].map(([v,l])=>`<option value="${v}" ${k.format===v?'selected':''}>${l}</option>`).join('')}</select></label><label>Decimal places<input class="inp" type="number" min="0" max="3" id="kDec" value="${+k.decimals||0}"></label></div>
   <div class="two"><label>Suffix (optional)<input class="inp" id="kSuf" value="${esc(k.suffix||'')}" maxlength="6" placeholder="M, k, ms…"></label><label>Target<input class="inp" type="number" step="any" id="kTarget" value="${esc(k.target)}"></label></div>
   <label class="chk"><input type="checkbox" id="kLower" ${k.lower?'checked':''}>Lower is better</label>
   <fieldset class="fs"><legend>Monthly values</legend><div class="g3" style="gap:8px">${ms.map((m,i)=>`<label>${m}<input class="inp" type="number" step="any" data-m="${i}" value="${vals[i]!=null?esc(vals[i]):''}"></label>`).join('')}</div></fieldset></div>`;
  openEditor(id?'Edit '+k.name:'Add a KPI',body,async()=>{const name=$('#kName').value.trim();if(!name)throw 'Enter a name.';
    const vs=[...document.querySelectorAll('#ed [data-m]')].map(i=>i.value===''?null:+i.value).filter(v=>v!=null&&!isNaN(v));if(vs.length<2) throw 'Enter at least two monthly values to draw a trend.';
    const reporting=scope.read(),nid=id||uid(name);await q('kpis/'+nid,()=>DB.doc('kpis/'+nid).set({name,format:$('#kFmt').value,decimals:clamp(parseInt($('#kDec').value)||0,0,3),suffix:$('#kSuf').value.trim(),target:+$('#kTarget').value||0,lower:$('#kLower').checked,vals:vs,scope:reporting,order:k.order??RAW.kpis.length}));toast('KPI saved')},
   id?async()=>{await DB.doc('kpis/'+id).delete();toast('KPI deleted')}:null,'Delete KPI');
}
function edOkr(id){
  const o=id?RAW.okrs.find(x=>x.id===id):{objective:'',owner:root.id,krs:[{},{},{}]};
  const scope=metricEditorScope(o.scope);
  const body=`<div class="form"><div class="two"><label>Objective<input class="inp" id="oObj" value="${esc(o.objective)}" maxlength="120"></label><label>Owner<select class="inp" id="oOwner">${ownerOpts(o.owner)}</select></label></div>${scope.html}
   <span class="lbl">Key results (progress in %)</span><div class="erows" id="krRows">${(o.krs||[]).map(TPL.kr).join('')}</div>
   <button type="button" class="btn-ghost sm" style="justify-self:start" data-act="addRow" data-tpl="kr" data-target="krRows">+ Add key result</button></div>`;
  openEditor(id?'Edit objective':'Add an objective',body,async()=>{const obj=$('#oObj').value.trim();if(!obj)throw 'Enter the objective.';
    const krs=readRows('krRows').filter(k=>k.label).map(k=>({label:k.label,note:k.note,progress:clamp((parseFloat(k.progress)||0)/100,0,1)}));if(!krs.length)throw 'Add at least one key result.';
    const reporting=scope.read(),nid=id||uid(obj);await q('okrs/'+nid,()=>DB.doc('okrs/'+nid).set({objective:obj,owner:$('#oOwner').value||null,krs,scope:reporting,order:o.order??RAW.okrs.length}));toast('Objective saved')},
   id?async()=>{await DB.doc('okrs/'+id).delete();toast('Objective deleted')}:null,'Delete objective');
}
function workModeOptions(value,blank='Not set'){
  return `<option value="">${blank}</option>`+Object.entries(WORK_MODES).map(([key,label])=>`<option value="${key}"${value===key?' selected':''}>${label}</option>`).join('');
}
function editWorkLocation(pid,key){
  const d=plainDate(key),p=byId.get(pid);
  if(route().id!=='workforce'||!d||!p||!reportScope('workforce').members.some(person=>person.id===pid)||!working(availability(p,d))){
    toast('Choose a working day in the visible roster.');return;
  }
  const recurring=p.workModes?.[d.getDay()];
  openEditor('Edit work location',`<div class="form"><p class="section-caption">${esc(p.name)} &middot; ${esc(weekdayDate(d,true))}</p><label>Planned location
    <select class="inp" id="wfMode">${workModeOptions(p.workModeOverrides?.[key],'Use weekly plan')}</select></label>
    <small class="muted">Weekly plan for ${DAYF[d.getDay()]}: ${isWorkMode(recurring)?WORK_MODES[recurring]:'Not set'}. This changes only the selected date.</small></div>`,async()=>{
    const member=byId.get(pid), mode=$('#wfMode').value;
    if(!member||member.open||!working(availability(member,d))) throw 'This is no longer a working day.';
    if(mode&&!isWorkMode(mode)) throw 'Choose Onsite, Remote, or Use weekly plan.';
    await q('people/'+pid,()=>DB.doc('people/'+pid).update({workModeOverrides:{[key]:mode||null}}));
    toast('Work location saved');
  });
}
function recurringWorkPlan(p,ro){
  return `<form id="avModesForm" data-id="${esc(p.id)}" class="form av-mode-form">
    <div><h3>Weekly work locations</h3><p class="section-caption">Applies on scheduled workdays unless a date has its own location in Workforce Management.</p></div>
    <div class="av-mode-days">${[1,2,3,4,5,6,0].map(day=>`<label>${DAYF[day]}<select class="inp" name="avMode" data-weekday="${day}"${ro?' disabled':''}>${workModeOptions(p.workModes?.[day])}</select></label>`).join('')}</div>
    <div class="err" id="avModeErr" role="alert"></div>${ro?'':'<div><button class="btn-peach" type="submit">Save work plan</button></div>'}</form>`;
}
function egyptWorkPolicy(p,ro){
  const egypt=p.laborPolicy==='egypt', day=p.weeklyRestDay, shift=p.egyptShift||{}, dis=ro?' disabled':'';
  const fields=[['start','Shift start','09:00'],['end','Shift end','18:00'],['breakStart','Break start','13:00'],['breakEnd','Break end','14:00']];
  return `<form id="avEgyptForm" data-id="${esc(p.id)}" class="form av-mode-form" novalidate>
    <div><h3>Employment policy and hours</h3><p class="section-caption">Apply a country profile only when it covers this employee. The Saudi profile changes public holidays, not hours or entitlement rules.</p></div>
    <label>Applicable policy<select id="avLaborPolicy" class="inp"${dis}><option value="company">Configured company policy</option><option value="egypt"${egypt?' selected':''}>Egypt &mdash; ordinary private-sector work</option><option value="saudi"${p.laborPolicy==='saudi'?' selected':''}>Saudi Arabia &mdash; public holidays only</option></select></label>
    <fieldset id="avEgyptFields" class="fs"${egypt?'':' hidden'}><legend>Regular same-day schedule (Cairo local time)</legend>
      <div class="egypt-time-fields">${fields.map(([k,label,def])=>`<label>${label}<input class="inp" type="time" name="${k}" value="${esc(shift[k]||def)}"${dis}></label>`).join('')}
      <label>Paid weekly rest day<select class="inp" name="rest"${dis}><option value="">Choose a day off</option>${DAYF.map((name,i)=>!workDays(p).includes(i)?`<option value="${i}"${i===day?' selected':''}>${name}</option>`:'').join('')}</select></label></div>
      <p class="section-caption">Set the employee's working days above first. This planner supports one break and ordinary same-day hours; refer reduced-hour protections, split or overnight shifts, and exceptions to HR.</p>
    </fieldset>
    <div class="err" id="avEgyptErr" role="alert"></div>${ro?'':'<div><button class="btn-peach" type="submit">Save employment policy</button></div>'}
  </form>`;
}
const HOLIDAY_EDITORS={
  saveHol:{id:'holRows',key:'holidays',title:'Company holidays',read:()=>HOLIDAYS},
  saveEgHol:{id:'egHolRows',key:'egyptHolidays',title:'Egypt observed public holidays',read:()=>EGYPT_HOLIDAYS},
  saveSaudiHol:{id:'saHolRows',key:'saudiHolidays',title:'Additional Saudi holiday dates',read:()=>SAUDI_HOLIDAYS},
};
function holidayPanel(action,ro){
  const editor=HOLIDAY_EDITORS[action],entries=Object.entries(editor.read()).sort(),id=editor.id;
  return `<section class="glass pad"><div class="hd"><h2>${editor.title}</h2><span class="lbl">${entries.length} dates</span></div>
    ${action==='saveEgHol'?`<p class="section-caption">Enter dates announced for the private sector, including substitutions. <a href="${holidayDecree}" target="_blank" rel="noopener noreferrer">Decree 294/2025</a></p>`:''}
    ${action==='saveSaudiHol'?`<p class="section-caption">Founding Day, National Day, and confirmed 2026 Eid dates are included. Record newly announced Eid dates and verified substitute dates here. <a href="${SA.source}" target="_blank" rel="noopener noreferrer">Saudi holiday rules</a></p>`:''}
    <div class="erows" id="${id}">${entries.map(([d,name])=>TPL.hol({date:d,name})).join('')}</div>
    ${ro?'':`<div class="ctl" style="margin-top:12px"><button class="btn-ghost sm" data-act="addRow" data-tpl="hol" data-target="${id}">+ Add holiday</button><button class="btn-peach" data-act="${action}">Save dates</button></div>`}</section>`;
}
function mgSchedule(ro){
  const dis=ro?'disabled':'', days=Array.from({length:20},(_,i)=>addD(NOW,i));
  if(!ui.avP||!byId.get(ui.avP)||byId.get(ui.avP).open) ui.avP=(staff()[0]||root).id;
  const ap=byId.get(ui.avP), ents=(LEAVE[ap.id]||[]).slice().sort((a,b)=>b.from.localeCompare(a.from)), bal=balance(ap);
  return `<div class="g2"><section class="glass pad"><div class="hd"><h2>Leave and office policy</h2></div><div class="set">
    ${[['pVac','Company annual allowance','vacation'],['pSick','Company sick allowance (non-Egypt)','sick'],['pPer','Company personal allowance','personal']].map(([i,l,k])=>`<div class="it"><div class="tx"><b>${l}</b></div><input class="inp num" type="number" min="0" max="60" id="${i}" value="${POL.allow[k]}" ${dis} aria-label="${l} days"></div>`).join('')}
    <div class="it"><div class="tx"><b>Monthly onsite minimum (RTO)</b><span>Planned onsite days per person. Enter 0 to turn off the check.</span></div><input class="inp num" id="pRto" type="number" min="0" max="31" step="1" required value="${POL.rtoMinimumDays}" ${dis} aria-label="Monthly onsite minimum days"></div>
    <div class="it"><div class="tx"><b>Review period label</b><span>Shown on scorecards and goals</span></div><input class="inp" id="pQ" value="${esc(POL.quarter)}" style="max-width:140px" ${dis}></div></div>
    ${ro?'':'<button class="btn-peach" data-act="savePolicy" style="margin-top:12px">Save policy</button>'}</section>
   ${Object.keys(HOLIDAY_EDITORS).map(action=>holidayPanel(action,ro)).join('')}</div>
  <section class="glass pad"><div class="hd"><h2>Team minimum availability</h2><span class="lbl">Next 20 calendar days &middot; red = below minimum on a scheduled day</span></div>
   <div class="tbl-wrap"><table class="tbl mg"><thead><tr><th>Team</th><th>People</th><th>Minimum</th><th>Coverage from ${fmtS(days[0])}</th></tr></thead><tbody>${TEAMDOCS.map(t=>{const mem=teamMembers(t.name),min=+t.minAvailable||0;
    return `<tr><td><b>${esc(t.name)}</b></td><td>${mem.length}</td><td><input class="inp num" type="number" min="0" max="99" data-tmin="${esc(t.id)}" value="${min}" ${dis} aria-label="Minimum available for ${esc(t.name)}"></td>
     <td><div class="strip">${days.map(d=>{const expected=mem.some(p=>scheduled(availability(p,d))),a=availableOn(t.name,d);return `<i class="${min&&expected&&a<min?'short':''}" title="${esc(weekdayDate(d))}: ${expected?`${a} of ${mem.length} available${min?`, minimum ${min}`:''}`:'No work scheduled'}"></i>`}).join('')}</div></td></tr>`}).join('')}</tbody></table></div></section>
  <section class="glass pad"><div class="hd"><h2>Employee availability</h2><select class="sel" id="avP" aria-label="Employee">${personOpts(ap.id)}</select></div>
   <div class="side"><div class="col"><div class="set">
     <div class="it"><div class="tx"><b>Works on</b><span>Days off outside these aren't counted as leave</span></div><div class="days">${[1,2,3,4,5,6,0].map(d=>`<label class="dayc"><input type="checkbox" name="avWd" value="${d}" ${workDays(ap).includes(d)?'checked':''} ${dis}>${DAYS[d]}</label>`).join('')}</div></div>
     <div class="it"><div class="tx"><b>Vacation allowance</b><span>Empty uses the company default (${POL.allow.vacation})</span></div><input class="inp num" type="number" min="0" max="60" id="avAllow" value="${ap.allow&&ap.allow.vacation!=null?esc(ap.allow.vacation):''}" ${dis} aria-label="Vacation allowance"></div></div>
     <span class="lbl" style="display:block;margin:12px 0 8px">Time off · ${ents.length} bookings</span><div class="list feed">${ents.map(l=>`<div class="rowbtn"><span class="ev ${esc(l.type)}" style="flex:none">${esc(l.type)}</span><span class="meta"><b>${fmtS(pd(l.from))}${l.to!==l.from?' – '+fmtD(pd(l.to)):', '+pd(l.from).getFullYear()}</b></span>${ro?'':`<button class="ibtn" data-act="rmLeave" data-pid="${esc(ap.id)}" data-lid="${esc(l.id)}" aria-label="Remove time off">${icon('x')}</button>`}</div>`).join('')||'<div class="empty">No time off booked.</div>'}</div></div>
    <div class="col">${balanceHtml(bal)}${ro?'':`<form class="form" id="avForm" style="margin-top:8px"><span class="lbl">Add time off</span><div class="two"><label>From<input class="inp" type="date" id="avFrom" required></label><label>To<input class="inp" type="date" id="avTo" required></label></div>
     <label>Type<select class="inp" id="avType">${leaveOptions(ap)}</select></label><p class="section-caption">${leavePolicyHint(ap)}</p><div class="err" id="avErr" style="margin:0"></div><button class="btn-peach" type="submit" style="justify-self:start">${icon('plus')}Add</button></form>`}</div></div>${egyptWorkPolicy(ap,ro)}${recurringWorkPlan(ap,ro)}</section>${egyptReference(false)}`;
}
function mgSkills(ro){
  const chips=(list,team)=>list.map(s=>`<span class="chipx">${esc(s)}${ro?'':`<button type="button" data-act="rmSkill" data-team="${esc(team)}" data-s="${esc(s)}" aria-label="Remove ${esc(s)}">${icon('x')}</button>`}</span>`).join('');
  const add=team=>ro?'':`<form class="addsk" data-team="${esc(team)}"><input class="inp" maxlength="40" placeholder="Add a skill or technology" aria-label="New skill"><button class="btn-ghost sm" type="submit">Add</button></form>`;
  return `<section class="glass pad"><div class="hd"><h2>Core skills</h2><span class="lbl">Rated for everyone</span></div><div class="chips">${chips(CORE,'')}</div>${add('')}</section>
   <div class="g2">${TEAMDOCS.map(t=>`<section class="glass pad"><div class="hd"><h2>${esc(t.name)}</h2><span class="lbl">${(t.skills||[]).length} technologies</span></div><div class="chips">${chips(t.skills||[],t.id)||'<span class="muted">No skills yet. The matrix uses a generic list until you add some.</span>'}</div>${add(t.id)}</section>`).join('')}</div>
   <p class="legend">Removing a skill hides it from the matrix. People's ratings for it are kept in case you add it back. Ratings are changed by selecting cells on the Skills screen.</p>`;
}
function saveSkills(team,list){return team?q('teams/'+team,()=>DB.doc('teams/'+team).update({skills:list})):savePolicy({coreSkills:list})}
function addSkill(f){const team=f.dataset.team,i=f.querySelector('input'),v=i.value.trim();if(!v)return;const cur=team?(TEAMDOCS.find(t=>t.id===team).skills||[]):CORE;
  if(cur.some(x=>x.toLowerCase()===v.toLowerCase())){toast('That skill is already on the list');return}
  saveSkills(team,[...cur,v]).then(()=>toast(`Added ${v}`),()=>{})}
function rmSkill(team,sk){const cur=team?(TEAMDOCS.find(t=>t.id===team).skills||[]):CORE;saveSkills(team,cur.filter(x=>x!==sk)).then(()=>toast(`Removed ${sk}`),()=>{})}

/* =================== EVENTS =================== */
const MANAGER_WRITES=new Set(['edPerson','edTeam','edKpi','edOkr','edDel','addRow','rmRow','lvl','savePolicy',...Object.keys(HOLIDAY_EDITORS),'rmSkill','rmLeave','wf-edit-mode','createDashboard','editDashboard','hire-add','hire-edit','learning-edit','checkin-edit']);
function requireManageData(){
  if(canManageData()) return true;
  toast('Only managers with edit access can change this.');
  return false;
}
function selectIndividual(page,id){
  const p=byId.get(id);
  if(!canSee(p)||p.open){toast('This person is not in your view.');return false}
  ui.report[page]={kind:'individual',value:id};
  return true;
}
function changeScheduleFilter(action,control){
  const routeId=route().id;
  const state=routeId==='workforce'?ui.wf:routeId==='calendar'&&ui.cal.mode==='day'?ui.cal:null;
  if(!state)return;
  if(action==='wf-clear-filters'){
    state.filters.clear();
    render();
    $('#wf-filter-available')?.focus({preventScroll:true});
    return;
  }
  const filter=control.dataset.wfFilter;
  if(!WF_FILTER_GROUPS.some(({codes})=>codes.includes(filter))){toast('Choose an available schedule filter.');return}
  if(state.filters.has(filter)) state.filters.delete(filter); else state.filters.add(filter);
  renderKeepingFocus(control);
}
document.addEventListener('click',e=>{
  const T=e.target, at=s=>T.closest(s);
  let x;
  if(at('.skip-link')){e.preventDefault();$('#view').focus();return}
  if(at('#sheet a'))closeAll();
  if(accountOpen()&&(!at('.me-wrap')||at('#meMenu a'))) setAccountOpen(false,!!at('#meMenu a'));
  if(x=at('#login [data-demo]')){
    const p=byId.get(x.dataset.demo);
    if(!p||p.open){toast('This demo account is no longer available.');return}
    enterWorkspace(p,$('#lgRem').checked);
    return;
  }
  if(x=at('#tree [data-tog]')){
    const id=x.dataset.tog;
    collapsed.has(id)?collapsed.delete(id):collapsed.add(id);
    renderTree();$(`#tree [data-tog="${CSS.escape(id)}"]`)?.focus({preventScroll:true});return;
  }
  if(x=at('[data-focus]')){closeAll();focusNode(x.dataset.focus);return}
  if(at('[data-close]')||T===$('#scrim')){closeAll();return}
  if(x=at('[data-act]')){const a=x.dataset.act,id=x.dataset.id;
    if(MANAGER_WRITES.has(a)&&!requireManageData()) return;
    if(a==='import'){if(!canImport()){toast('Only managers with edit access can import.');return}openModal()}
    else if(a==='nav-collapse'){C.navCollapsed=!C.navCollapsed;saveC();renderNav();$('#navCollapse')?.focus({preventScroll:true})}
    else if(a==='book-leave'&&route().id==='calendar')openLeaveDialog();
    else if(a==='leave-attachment')downloadLeaveAttachment(x);
    else if(a==='edPerson')edPerson(id,x.dataset.openRole);
    else if(a==='edTeam')edTeam(id);
    else if(a==='edKpi')edKpi(id);
    else if(a==='edOkr')edOkr(id);
    else if(a==='createDashboard'||a==='editDashboard')dashboardEditor(id,a==='editDashboard');
    else if(a==='hire-add'&&route().id==='hiring')edPerson(null,true);
    else if(a==='hire-edit')hiringEditor(id);
    else if(a==='hire-stage'&&isMgr()&&route().id==='hiring'&&(!x.dataset.stage||Object.hasOwn(TAL.hiringStages,x.dataset.stage))){
      ui.talent.stage=x.dataset.stage||'';renderKeepingFocus(x);
    }
    else if(a==='learning-edit'||a==='checkin-edit')growthEditor(a==='learning-edit'?'learning':'checkins',id);
    else if(a==='growth-for'){
      const person=byId.get(id), access=talentAccess(person);
      if(!(isMgr()?access.notes:access.read)){e.preventDefault();toast('This employee record is not available.');return}
      if(isMgr())ui.talent.person=id;
      closeAll();
      if(route().id==='performance'){render();$('#view').focus()}
    }
    else if(a==='home-workforce'){
      ui.report.workforce={kind:'all',value:''};ui.wf={...newWorkforceView(),date:new Date(NOW)};
    }
    else if(a==='home-calendar'){
      ui.cal={...newScheduleView(),mode:'day',date:new Date(NOW)};
    }
    else if(a==='home-updates'){
      if(route().id==='home'){e.preventDefault();$('#home-activity')?.focus()}
      else ui.homeJump='home-activity';
    }
    else if(a==='catalogPrev'||a==='catalogNext'){
      ui.templates.page+=a==='catalogPrev'?-1:1;
      $('#tplResults').innerHTML=templateResults();$('#tpl-summary').focus();
    }
    else if(a==='edDel'){if(!ED||!ED.del)return;if(!ED.armed){ED.armed=true;x.textContent='Select again to delete';return}runEd(ED.del)}
    else if(a==='addRow'){const c=document.getElementById(x.dataset.target);c.insertAdjacentHTML('beforeend',TPL[x.dataset.tpl]());c.lastElementChild.querySelector('input,select')?.focus()}
    else if(a==='rmRow'){x.closest('.erow').remove()}
    else if(a==='lvl'){const p=byId.get(id),sk=x.dataset.skill;
      if(!p||p.open||!skillSet(p.team).includes(sk)){toast('This skill is not tracked for that person.');return}
      const c=(p.skills&&p.skills[sk])||[0,0],nl=((+c[0]||0)+1)%5;
      q('people/'+id,()=>DB.doc('people/'+id).update({skills:{[sk]:[nl,Math.max(+c[1]||0,nl)]}})).catch(()=>{})}
    else if(a==='savePolicy'){
      const input=$('#pRto'),rtoMinimumDays=Number(input?.value);
      if(!input?.value||!Number.isInteger(rtoMinimumDays)||rtoMinimumDays<0||rtoMinimumDays>31){toast('Enter a whole number from 0 to 31 for the monthly onsite minimum.');input?.focus();return}
      const g=k=>clamp(parseInt($('#'+k).value)||0,0,60);
      savePolicy({allow:{vacation:g('pVac'),sick:g('pSick'),personal:g('pPer')},quarter:$('#pQ').value.trim()||'Q4 2026',rtoMinimumDays}).then(()=>toast('Policy saved'),()=>{})
    }
    else if(Object.hasOwn(HOLIDAY_EDITORS,a)){
      const editor=HOLIDAY_EDITORS[a], dates=new Map();
      for(const row of readRows(editor.id)){
        if(!plainDate(row.date)||!row.name||dates.has(row.date)){toast('Enter a valid unique date and a name for every holiday.');return}
        dates.set(row.date,row.name);
      }
      savePolicy({[editor.key]:Object.fromEntries(dates)}).then(()=>toast('Holidays saved'),()=>{})
    }
    else if(a==='rmSkill'){rmSkill(x.dataset.team,x.dataset.s)}
    else if(a==='rmLeave'&&route().id==='manage'){
      const {pid,lid}=x.dataset, path=`leave/${pid}`;
      q(path,async()=>{
        const doc=DB.doc(path), snap=await doc.get(), entries=snap.exists?snap.data()?.entries:[];
        const existing=Array.isArray(entries)?entries:[], removed=existing.filter(l=>l.id===lid);
        if(!canManageData()||!removed.length)return false;
        await doc.set({pid,entries:existing.filter(l=>l.id!==lid)});
        await removeLocalLeaveFiles(pid,removed);
        return true;
      }).then(removed=>toast(removed?'Time off removed':'This booking is no longer available'),()=>{});
    }
    else if(a==='menu')setAccountOpen(!accountOpen());
    else if(a==='more')openOverlay('sheet','[data-close]');
    else if(a==='photo'){closeAll();$('#photoIn').click()}
    else if(a==='rmphoto'){delete photos[me().id];store.set(PKEY,photos);render();toast('Photo removed')}
    else if(a==='logout'){session=null;store.set(SES,null);closeAll();render();window.scrollTo(0,0);$('#lgTitle')?.focus({preventScroll:true})}
    else if(a==='theme'){S.theme=isDark()?'light':'dark';saveS();renderKeepingFocus(x)}
    else if(a==='pw'){const f=$('#lgPw'),show=f.type==='password';f.type=show?'text':'password';x.textContent=show?'Hide':'Show';x.setAttribute('aria-label',show?'Hide password':'Show password');x.setAttribute('aria-pressed',String(show))}
    else if(a==='sc'&&selectIndividual('scorecard',id)){
      closeAll();
      if(location.hash==='#scorecard'){render();window.scrollTo(0,0);$('#view').focus({preventScroll:true})}
      else location.hash='scorecard';
    }
    else if(a==='calfor'){ui.cal.who=id}
    else if(a==='skfor'){if(!selectIndividual('skills',id))e.preventDefault()}
    else if(a==='skp'&&selectIndividual('skills',id)){render();window.scrollTo(0,0);$('#view').focus({preventScroll:true})}
    else if(a==='today'&&route().id==='calendar'){ui.cal.date=new Date(NOW);renderKeepingFocus(x)}
    else if((a==='prev'||a==='next')&&route().id==='calendar')shiftCal(a==='prev'?-1:1,x);
    else if(a==='report-assignments'){if(!requireManageData()){e.preventDefault();return}ui.mg='people'}
    else if(a==='wf-manage'){
      if(!requireManageData()){e.preventDefault();return}
      ui.mg='schedule';
      const scope=reportScope('workforce');
      if(scope.kind==='individual'&&scope.value) ui.avP=scope.value;
    }
    else if(a==='wf-edit-mode') editWorkLocation(id,x.dataset.date);
    else if(a==='wf-skills'){
      if(!isMgr()||route().id!=='workforce'){e.preventDefault();toast('You can view your own skills from Skills.');return}
      const scope=reportScope('workforce');
      if(scope.kind==='technology'&&scope.value) ui.report.skills={kind:'technology',value:scope.value};
    }
    else if(a==='wf-calendar'&&route().id==='workforce'){
      ui.cal.date=new Date(ui.wf.date);ui.cal.mode='day';ui.cal.filters=new Set(ui.wf.filters);
      if(isMgr()){
        const scope=reportScope('workforce');
        ui.cal.who=scope.kind==='team'&&scope.value?'team:'+scope.value:
          scope.kind==='individual'&&scope.value?scope.value:CAL_WF_SCOPE;
        ui.cal.workforce={label:scope.label,kind:scope.kind,ids:new Set(scope.members.map(p=>p.id))};
      }
    }
    else if(a==='wf-filter'||a==='wf-clear-filters')changeScheduleFilter(a,x);
    else if(a.startsWith('wf-')&&route().id==='workforce'){
      const w=ui.wf;
      if(a==='wf-toggle-filters') w.filtersOpen=!w.filtersOpen;
      else if(a==='wf-prev'||a==='wf-next') w.date=addD(w.date,a==='wf-prev'?-7:7);
      else if(a==='wf-today') w.date=new Date(NOW);
      else if(a==='wf-day'){
        const date=weekDates(w.date).find(d=>ds(d)===x.dataset.wfDay);
        if(!date) return;
        w.date=date;
      }else return;
      renderKeepingFocus(x);
    }
    else if(a==='expand'){collapsed.clear();renderTree()}
    else if(a==='collapse'){collapsed.clear();directs().forEach(p=>{if((kids.get(p.id)||[]).length)collapsed.add(p.id)});renderTree()}
    else if(a==='zin'||a==='zout'){ui.zoom=clamp(Math.round((ui.zoom+(a==='zin'?.1:-.1))*10)/10,.4,1.4);$('#tree').style.setProperty('--z',ui.zoom)}
    else if(a==='zfit'&&$('#tree')){ui.zoom=1;$('#tree').style.setProperty('--z',1);ui.zoom=clamp(($('#treeWrap').clientWidth-32)/$('#tree').scrollWidth,.4,1);$('#tree').style.setProperty('--z',ui.zoom)}
    else if(a==='clearLeave'){added=[];store.set(LKEY,null);render();toast('Removed the time off you added')}
    else if(a==='resetCus'){C=JSON.parse(JSON.stringify(DEF_CUS));saveC();render();toast('Restored defaults')}
    else if(a==='resetAll'){S=JSON.parse(JSON.stringify(DEF_SET));C=JSON.parse(JSON.stringify(DEF_CUS));added=[];saveS();saveC();store.set(LKEY,null);store.set(TKEY,null);render();toast('Everything reset')}
    return}
  if(x=at('[data-open]')){openDrawer(x.dataset.open);return}
  if(x=at('[data-mg]')){if(isMgr()&&route().id==='manage'&&MG.some(([key])=>key===x.dataset.mg)){ui.mg=x.dataset.mg;renderKeepingFocus(x)}return}
  if(route().id==='calendar'){
    if((x=at('[data-mode]'))&&Object.hasOwn(CAL_MODES,x.dataset.mode)){ui.cal.mode=x.dataset.mode;renderKeepingFocus(x);return}
    if(x=at('[data-day]')){
      const date=plainDate(x.dataset.day);
      if(!date||date.getFullYear()<1900||date.getFullYear()>9999){toast('Choose a date between 1900 and 9999.');return}
      ui.cal.date=date;ui.cal.mode='day';render();$('#schedule-date').focus();return;
    }
    if(x=at('[data-month]')){
      ui.cal.date=new Date(ui.cal.date.getFullYear(),+x.dataset.month,1,12);ui.cal.mode='month';render();$('#schedule-date').focus();return;
    }
  }
  if(x=at('[data-sort]')){
    if(isMgr()&&route().id==='scorecard'&&SCORE_SORTS.includes(x.dataset.sort)){ui.scoreSort=x.dataset.sort;renderKeepingFocus(x)}
    return;
  }
  if(x=at('[data-ws]')){S.weekStart=+x.dataset.ws;saveS();renderKeepingFocus(x);return}
  if(x=at('[data-dur]')){S.ooDur=+x.dataset.dur;saveS();renderKeepingFocus(x);return}
  if(x=at('[data-th]')){S.theme=x.dataset.th;saveS();renderKeepingFocus(x);return}
  if(x=at('[data-acc]')){C.accent=x.dataset.acc;saveC();render();return}
});
document.addEventListener('change',e=>{
  const id=e.target.id, v=e.target.value;
  if(id==='talentPerson'){
    if(!isMgr()||!growthPages.has(route().id)) return;
    if(v&&!talentAccess(byId.get(v)).notes){toast('Choose an employee in your organization.');return}
    ui.talent.person=v;renderKeepingFocus(e.target);
  }
  else if(id==='reportKind'||id==='reportValue'){
    const page=route().id;
    if(!Object.hasOwn(REPORT_DEFAULTS,page)||!me()||!isMgr()&&page!=='workforce') return;
    if(id==='reportKind'&&Object.hasOwn(REPORT_KINDS,v)) ui.report[page]={kind:v,value:''};
    else if(id==='reportValue'&&reportScope(page).options.some(([value])=>value===v)) ui.report[page].value=v;
    else {toast('Choose an available reporting option.');return}
    renderKeepingFocus(e.target);
  }
  else if(id==='calWho'&&isMgr()&&route().id==='calendar'){
    if(v!=='all'&&!(v===CAL_WF_SCOPE&&ui.cal.workforce)&&!(v.startsWith('team:')&&teams().includes(v.slice(5)))&&!staff().some(p=>p.id===v)){toast('Choose an available schedule.');return}
    ui.cal.who=v;renderKeepingFocus(e.target);
  }
  else if(id==='calBalancePerson'&&isMgr()&&route().id==='calendar'){
    if(!calScope().some(p=>p.id===v)){toast('Choose an employee in this schedule.');return}
    ui.cal.balancePerson=v;renderKeepingFocus(e.target);
  }
  else if(id==='calHolidays'&&['assigned','saudi'].includes(v)){ui.cal.holidays=v;renderKeepingFocus(e.target)}
  else if(id==='calDate'&&route().id==='calendar'){
    const d=plainDate(v);
    if(!d||!e.target.checkValidity()){toast('Choose a valid schedule date.');e.target.value=ds(ui.cal.date);return}
    ui.cal.date=d;renderKeepingFocus(e.target);
  }
  else if(id==='tplCategory'){ui.templates.category=v;ui.templates.page=0;$('#tplResults').innerHTML=templateResults()}
  else if(e.target.dataset.catalogVariant){
    const ref=templateRef(e.target.dataset.catalogVariant,v);
    if(!ref){toast('Choose a published template variant.');return}
    ui.templates.selection.set(ref.id,v);e.target.closest('article').querySelector('.dash-link').href=ref.url;
  }
  else if(overlay?.id==='leaveDialog'&&['lfP','lfFrom','lfTo','lfType','lfAttachment'].includes(id)){
    if(id==='lfFrom'&&plainDate(v)&&$('#lfTo').value<v)$('#lfTo').value=v;
    updateLeaveDialog(id==='lfP'||id==='lfFrom');
  }
  else if(id==='avFrom'){
    const p=byId.get(ui.avP),select=$('#avType'),date=e.target.value;
    if(p&&select){
      const previous=select.value;
      select.innerHTML=leaveOptions(p,date);
      if(Object.hasOwn(allowedLeaveTypes(p,date),previous)) select.value=previous;
    }
  }
  else if(id==='wfDate'&&route().id==='workforce'){
    const d=plainDate(v);
    if(!d||!e.target.checkValidity()){toast('Choose a valid schedule date.');e.target.value=ds(ui.wf.date);return}
    ui.wf.date=d;renderKeepingFocus(e.target);
  }
  else if(id==='wfDaySelect'&&route().id==='workforce'&&/^[0-6]$/.test(v)){
    ui.wf.date=weekDates(ui.wf.date)[Number(v)];renderKeepingFocus(e.target);
  }
  else if(id==='scoreSort'&&isMgr()&&route().id==='scorecard'&&SCORE_SORTS.includes(v)){
    ui.scoreSort=v;renderKeepingFocus(e.target);
  }
  else if(id==='manageSection'&&isMgr()&&route().id==='manage'&&MG.some(([key])=>key===v)){
    ui.mg=v;renderKeepingFocus(e.target);
  }
  else if(id==='mgTeam'){ui.mgTeam=v;renderKeepingFocus(e.target)}
  else if(id==='avP'){ui.avP=v;render()}
  else if(id==='avLaborPolicy'){if(requireManageData()) $('#avEgyptFields').hidden=v!=='egypt'}
  else if(e.target.dataset.tmin){if(!requireManageData())return;const tid=e.target.dataset.tmin;q('teams/'+tid,()=>DB.doc('teams/'+tid).update({minAvailable:clamp(parseInt(v)||0,0,99)})).then(()=>toast('Minimum saved'),()=>{})}
  else if(e.target.name==='avWd'){
    if(!requireManageData())return;
    const wd=[...document.querySelectorAll('[name=avWd]:checked')].map(c=>+c.value).sort(),p=byId.get(ui.avP);
    const issue=!wd.length?'Pick at least one working day.':p?.laborPolicy==='egypt'?reviewEgyptSchedule(p.egyptShift,wd,p.weeklyRestDay).issues[0]:'';
    if(issue){toast(issue);e.target.checked=!e.target.checked;return}
    const path='people/'+p.id;
    q(path,()=>DB.doc(path).update({workDays:wd})).then(()=>toast('Working days saved'),()=>{e.target.checked=!e.target.checked})
  }
  else if(id==='avAllow'){if(!requireManageData())return;const n=v===''?null:clamp(parseInt(v)||0,0,60);q('people/'+ui.avP,()=>DB.doc('people/'+ui.avP).update({allow:{vacation:n}})).then(()=>toast('Allowance saved'),()=>{})}
  else if(id.startsWith('al-')){S.allow[id.slice(3)]=clamp(parseInt(v)||0,0,60);saveS();toast('Allowance saved')}
  else if(id==='stWE'){S.weekends=e.target.checked;saveS()}
  else if(id==='cuOrbs'){C.orbs=e.target.checked;saveC();applyCustom()}
  else if(id==='cuCompact'){C.compact=e.target.checked;saveC();applyCustom()}
  else if(id.startsWith('w-')){C.widgets[id.slice(2)]=e.target.checked;saveC();render()}
  else if(id==='cuTitle'){C.title=v.trim()||'Performance Navigator';saveC();renderNav();applyCustom()}
  else if(id==='photoIn'){handlePhoto(e.target.files[0]);e.target.value=''}
  else if(id==='csvFile'){const f=e.target.files[0];if(!f)return;const r=new FileReader();r.onload=()=>{$('#csv').value=r.result;$('#csvErr').textContent=''};r.readAsText(f);e.target.value=''}
});
document.addEventListener('input',e=>{
  const form=e.target.closest('#growthNotesForm');
  if(form&&growth&&talentAccess(growthSubject()).write){growth.draft=formValues(form);return}
  if(e.target.id==='tplSearch'){ui.templates.search=e.target.value;ui.templates.page=0;$('#tplResults').innerHTML=templateResults();return}
  if(e.target.id==='mgQ'){ui.mgQ=e.target.value;render();const i=$('#mgQ');if(i){i.focus();i.setSelectionRange(i.value.length,i.value.length)}return}
  const id=e.target.id,v=+e.target.value, lab=e.target.closest('.it')?.querySelector('.tx span');
  if(id==='cuGa'){C.ga=v;if(lab)lab.textContent=v+'%'}else if(id==='cuBlur'){C.blur=v;if(lab)lab.textContent=v+'px'}else if(id==='cuRad'){C.radius=v;if(lab)lab.textContent=v+'px'}else return;
  applyCustom();saveC();
});
document.addEventListener('submit',e=>{
  if(e.target.id==='loginForm'){e.preventDefault();signIn();return}
  if(e.target.id==='edForm'){e.preventDefault();runEd(ED&&ED.save);return}
  if(e.target.id==='growthNotesForm'){e.preventDefault();saveGrowthNotes(e.target);return}
  if(e.target.id==='setupForm'){e.preventDefault();setupOrg();return}
  if(e.target.classList.contains('addsk')){e.preventDefault();if(requireManageData())addSkill(e.target);return}
  if(e.target.id==='egOtForm'){
    e.preventDefault();
    const result=$('#egOtResult'), presence=$('#egOtPresence');
    try{
      const estimate=EG.overtimeReference($('#egOtDay').valueAsNumber,$('#egOtNight').valueAsNumber,presence.value?presence.valueAsNumber:null);
      const review=estimate.overPresenceLimit?'Entered presence exceeds the 12-hour limit. Review with HR.':estimate.overPresenceLimit===null?
        'On-premises presence not checked.':'Entered presence is within the 12-hour cap, not an approval.';
      result.textContent=`Minimum wage equivalent: ${showHours(estimate.equivalentMinutes)} ordinary hourly wages. ${review}`;
    }catch(error){if(!(error instanceof RangeError))throw error;result.textContent=error.message}
    return;
  }
  if(e.target.id==='avEgyptForm'){
    e.preventDefault();
    if(!requireManageData())return;
    const form=e.target,p=byId.get(form.dataset.id),err=$('#avEgyptErr'),policy=$('#avLaborPolicy').value;
    err.textContent='';
    if(!p||p.open||p.id!==ui.avP||!['company','egypt','saudi'].includes(policy)){err.textContent='Choose an employee and a valid employment policy.';return}
    const patch={laborPolicy:policy};
    if(policy==='egypt'){
      const shift=Object.fromEntries(['start','end','breakStart','breakEnd'].map(key=>[key,form.elements[key].value]));
      const rest=form.elements.rest.value===''?null:Number(form.elements.rest.value);
      const review=reviewEgyptSchedule(shift,workDays(p),rest);
      if(review.issues.length){err.textContent=review.issues.join(' ');return}
      Object.assign(patch,{egyptShift:shift,weeklyRestDay:rest});
    }
    const button=form.querySelector('[type=submit]'),path='people/'+p.id;
    button.disabled=true;
    q(path,()=>DB.doc(path).update(patch)).then(()=>toast('Employment policy saved'),error=>{err.textContent=writeErr(error)}).finally(()=>{button.disabled=false});
    return;
  }
  if(e.target.id==='avModesForm'){
    e.preventDefault();
    if(!requireManageData())return;
    const err=$('#avModeErr'),p=byId.get(e.target.dataset.id), modes=Array(7).fill(null), seen=new Set();
    err.textContent='';
    for(const input of e.target.querySelectorAll('[name=avMode]')){
      const day=Number(input.dataset.weekday);
      if(!Number.isInteger(day)||day<0||day>6||seen.has(day)||input.value&&!isWorkMode(input.value)){err.textContent='Choose valid weekly work locations.';return}
      seen.add(day); modes[day]=input.value||null;
    }
    if(!p||p.open||p.id!==ui.avP||seen.size!==7){err.textContent='Choose an employee with a complete weekly plan.';return}
    const path='people/'+p.id;
    q(path,()=>DB.doc(path).update({workModes:modes})).then(()=>toast('Work plan saved'),e=>{err.textContent=writeErr(e)});
    return;
  }
  if(e.target.id==='avForm'){e.preventDefault();if(requireManageData())bookLeave(e.target,ui.avP,$('#avFrom').value,$('#avTo').value,$('#avType').value,$('#avErr'));return}
  if(e.target.id!=='leaveForm')return; e.preventDefault();
  bookLeave(e.target,$('#lfP')?$('#lfP').value:me()?.id,$('#lfFrom').value,$('#lfTo').value,$('#lfType').value,$('#lfErr'));
});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&(overlay||accountOpen())){
    e.preventDefault();
    if(overlay)closeAll();
    else setAccountOpen(false,true);
  }
  if(e.key==='Tab'&&overlay){
    const controls=[...overlay.querySelectorAll('a[href],button,input,select,textarea,summary,[tabindex="0"]')]
      .filter(x=>!x.disabled&&x.tabIndex>=0&&x.getClientRects().length);
    if(!controls.length){e.preventDefault();return}
    if(!controls.includes(e.target)||e.target===(e.shiftKey?controls[0]:controls.at(-1))){
      e.preventDefault();(e.shiftKey?controls.at(-1):controls[0]).focus();
    }
  }
},true);
matchMedia('(min-width:900px)').addEventListener('change',e=>{if(e.matches&&$('#sheet').classList.contains('on'))closeAll()});
$('#mApply').onclick=importToDb;
$('#copyCsv').onclick=()=>{navigator.clipboard?.writeText($('#csv').value).then(()=>toast('CSV copied')).catch(()=>{$('#csv').select();toast('Press Ctrl+C to copy')})};

render();
connect();
})();
