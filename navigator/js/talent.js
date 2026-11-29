(() => {
  const hiringStages = Object.freeze({
    planning:'Planning', recruiting:'Recruiting', interview:'Interviewing', offer:'Offer', paused:'On hold'
  });
  const learningStatuses = Object.freeze({planned:'Planned','in-progress':'In progress',completed:'Completed'});
  const checkInStatuses = Object.freeze({planned:'Planned',completed:'Completed',cancelled:'Cancelled'});

  function reportsTo(person, managerId, people) {
    const seen = new Set([person?.id]);
    let parent = person?.manager;
    while (parent && !seen.has(parent)) {
      const manager = people.get(parent);
      if (!manager || manager.open) break;
      if (parent === managerId) return true;
      seen.add(parent);
      parent = manager.manager;
    }
    return false;
  }

  function access(actor, person, people) {
    const valid = Boolean(actor.id && people.has(actor.id) && person && !person.open);
    const notes = valid && actor.manager === true && reportsTo(person, actor.id, people);
    return {read:valid && (person.id === actor.id || notes), write:notes && actor.editor === true, notes};
  }

  function text(value, label, limit, required = false) {
    const clean = typeof value === 'string' ? value.trim() : '';
    if (required && !clean) throw new RangeError(`Enter ${label}.`);
    if (clean.length > limit) throw new RangeError(`${label} must be ${limit} characters or fewer.`);
    return clean;
  }

  function date(value, label, required = false) {
    if (value == null || value === '') {
      if (!required) return '';
    } else if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) && value >= '1900-01-01') {
      const parsed = new Date(`${value}T12:00:00Z`);
      if (Number.isFinite(+parsed) && parsed.toISOString().slice(0,10) === value) return value;
    }
    throw new RangeError(`Choose a valid ${label}.`);
  }

  function status(value, choices, label) {
    if (typeof value !== 'string' || !Object.hasOwn(choices, value)) throw new RangeError(`Choose a valid ${label}.`);
    return value;
  }

  function hiringPlan(input) {
    return {stage:status(input.stage,hiringStages,'hiring stage'), target:date(input.target,'target date'),
      next:text(input.next,'Next step',400)};
  }

  function learningItem(input, skills) {
    const skill = input.skill || '';
    if (skill && !skills.includes(skill)) throw new RangeError('Choose a tracked skill, or leave it blank.');
    return {title:text(input.title,'a learning activity',120,true), status:status(input.status,learningStatuses,'learning status'),
      skill, target:date(input.target,'target date'), next:text(input.next,'Next step',400)};
  }

  function checkIn(input, today) {
    const when = date(input.date,'check-in date',true), time = input.time || '';
    if (time && !/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) throw new RangeError('Choose a valid time.');
    const state = status(input.status,checkInStatuses,'check-in status');
    if (state === 'completed' && when > today) throw new RangeError('A completed check-in cannot be in the future.');
    let rating = null;
    if (input.rating != null && input.rating !== '') {
      if (state !== 'completed') throw new RangeError('Only completed check-ins can have a rating.');
      if (!/^[1-5](\.\d)?$/.test(String(input.rating)) || +input.rating > 5) throw new RangeError('Enter a rating from 1 to 5 with at most one decimal place.');
      rating = Number(input.rating);
    }
    return {title:text(input.title,'a topic',120,true), date:when, time, status:state, rating,
      summary:text(input.summary,'Shared summary',1000), next:text(input.next,'Shared next steps',1000)};
  }

  function managerNotes(input) {
    return {comments:text(input.comments,'Comments',2000), analysis:text(input.analysis,'Analysis',2000)};
  }

  const api = Object.freeze({hiringStages,learningStatuses,checkInStatuses,reportsTo,access,hiringPlan,learningItem,checkIn,managerNotes});
  if (typeof module === 'object' && module.exports) module.exports = api;
  else globalThis.NavigatorTalent = api;
})();
