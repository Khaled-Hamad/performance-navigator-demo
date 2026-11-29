const test = require('node:test');
const assert = require('node:assert/strict');
const talent = require('../js/talent.js');

const owner = {id:'lead'}, report = {id:'report',manager:'lead'}, employee = {id:'employee',manager:'report'};
const other = {id:'other'}, vacancy = {id:'vacancy',manager:'report',open:true};
const people = new Map([owner, report, employee, other, vacancy].map(p => [p.id,p]));
const manager = {id:'lead',manager:true,editor:true};

test('employees read only themselves, and never get the manager notes or write controls', () => {
  const viewer = {id:'employee',manager:false,editor:true};
  assert.deepEqual(talent.access(viewer,employee,people), {read:true,write:false,notes:false});
  for (const p of [report,owner,other,vacancy,undefined]) assert.equal(talent.access(viewer,p,people).read,false);
  assert.equal(talent.access({id:null},employee,people).read,false);
});

test('the workspace manager reviews active descendants only and cannot review themself', () => {
  for (const p of [report,employee]) assert.deepEqual(talent.access(manager,p,people), {read:true,write:true,notes:true});
  for (const p of [owner,other,vacancy]) assert.equal(talent.access(manager,p,people).write,false);
  assert.deepEqual(talent.access({...manager,editor:false},employee,people), {read:true,write:false,notes:true});
  assert.equal(talent.reportsTo(vacancy,owner.id,people),true);
  const cycle = new Map([...people,['a',{id:'a',manager:'b'}],['b',{id:'b',manager:'a'}]]);
  assert.equal(talent.reportsTo(cycle.get('a'),owner.id,cycle),false);
  assert.equal(talent.reportsTo({id:'z',manager:'missing'},owner.id,cycle),false);
});

test('hiring uses the existing vacancy with a validated stage and optional real target date', () => {
  assert.deepEqual(talent.hiringPlan({stage:'interview',target:'2028-02-29',next:' Check panel availability. ',candidate:'discard'}),
    {stage:'interview',target:'2028-02-29',next:'Check panel availability.'});
  assert.throws(() => talent.hiringPlan({stage:'__proto__'}), /hiring stage/);
  assert.throws(() => talent.hiringPlan({stage:'planning',target:'2027-02-29'}), /valid target date/);
});

test('learning items track progress only against valid plan states and tracked skills', () => {
  const item = {title:'  Practice network diagnostics ',status:'in-progress',skill:'Networking',target:'2027-04-10'};
  assert.deepEqual(talent.learningItem(item,['Networking']),
    {title:'Practice network diagnostics',status:'in-progress',skill:'Networking',target:'2027-04-10',next:''});
  assert.throws(() => talent.learningItem(item,[]), /tracked skill/);
  assert.throws(() => talent.learningItem({...item,title:'  '},['Networking']), /learning activity/);
  assert.throws(() => talent.learningItem({...item,status:'late'},['Networking']), /learning status/);
});

test('only completed, nonfuture check-ins can include a rating; manager fields are never accepted as shared data', () => {
  const held = {title:'Milestone review',date:'2027-03-12',time:'09:30',status:'completed',rating:'4.5',
    summary:'Reviewed milestones.',next:'Agree on a new milestone.',comments:'private',analysis:'private'};
  const today = '2027-03-12';
  assert.deepEqual(talent.checkIn(held,today),{title:'Milestone review',date:today,time:'09:30',status:'completed',
    rating:4.5,summary:'Reviewed milestones.',next:'Agree on a new milestone.'});
  assert.equal(talent.checkIn({...held,status:'planned',rating:''},today).rating,null);
  assert.throws(() => talent.checkIn({...held,status:'planned'},today), /completed/);
  assert.throws(() => talent.checkIn({...held,date:'2027-03-13'},today), /future/);
  assert.throws(() => talent.checkIn({...held,rating:'6'},today), /rating/);
  assert.throws(() => talent.checkIn({...held,time:'24:00'},today), /valid time/);
});

test('manager comments and analysis stay separate and have bounded text', () => {
  assert.deepEqual(talent.managerNotes({comments:' A note. ',analysis:' Analysis. ',summary:'discard'}),
    {comments:'A note.',analysis:'Analysis.'});
  assert.throws(() => talent.managerNotes({analysis:'x'.repeat(2001)}), /Analysis/);
});
