/* Egypt Labour Law No. 14 of 2025: ordinary adult private-sector planning. */
(() => {
  'use strict';

  const effective = '2025-09-01';
  const source = 'https://www.eta.gov.eg/sites/default/files/2026-03/law.no_.14.of_.2025.pdf';
  const limits = Object.freeze({
    daily:480, weekly:2880, break:60, continuous:300, span:600, presence:720,
    casualPerYear:7, casualPerOccurrence:2, dayPremium:35, nightPremium:70,
  });

  function validDay(key) {
    if (typeof key !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(key)) return false;
    const d = new Date(`${key}T00:00:00Z`);
    return Number.isFinite(+d) && d.toISOString().slice(0,10) === key;
  }

  function anniversary(key, months) {
    const [y,m,day] = key.split('-').map(Number);
    const d = new Date(`${key}T00:00:00Z`);
    d.setUTCFullYear(y, m-1+months, 1);
    const end = new Date(d);
    end.setUTCMonth(end.getUTCMonth()+1, 0);
    d.setUTCDate(Math.min(day, end.getUTCDate()));
    return d.toISOString().slice(0,10);
  }

  function annualReference(start, on) {
    if (!validDay(on) || !validDay(start) || start > on) return {stage:'unknown', days:null};
    if (on < effective) return {stage:'outside', days:null};
    if (on < anniversary(start,6)) return {stage:'under-six-months', days:15};
    if (on < anniversary(start,12)) return {stage:'proration-review', days:15};
    return {stage:'full', days:on < anniversary(start,120) ? 21 : 30};
  }

  function casualIssue(days, usedByYear) {
    if (days.length > limits.casualPerOccurrence) return 'Casual leave is limited to two days per occurrence (Art. 128).';
    const counts = new Map(usedByYear);
    for (const day of days) {
      const year = Number(day.slice(0,4)), total = (counts.get(year)||0)+1;
      if (total > limits.casualPerYear) return `Casual leave would exceed seven days in ${year} (Art. 128).`;
      counts.set(year,total);
    }
    return '';
  }

  const minutes = s => typeof s === 'string' && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(s) ?
    Number(s.slice(0,2))*60+Number(s.slice(3)) : null;

  function regularPlan(shift, days) {
    const issues=[], [start,end,bs,be]=['start','end','breakStart','breakEnd'].map(k=>minutes(shift?.[k]));
    if (!Array.isArray(days) || !days.length || new Set(days).size!==days.length ||
        days.some(d=>!Number.isInteger(d)||d<0||d>6)) {
      return {issues:['Choose valid recurring workdays.'], dailyMinutes:null, weeklyMinutes:null};
    }
    if ([start,end,bs,be].some(v=>v===null)||!(start<bs&&bs<be&&be<end)) {
      return {issues:['Enter a same-day shift and a break that falls inside it. Overnight or split shifts require HR review.'], dailyMinutes:null, weeklyMinutes:null};
    }
    const span=end-start, pause=be-bs, dailyMinutes=span-pause, weeklyMinutes=dailyMinutes*days.length;
    if (dailyMinutes>limits.daily) issues.push('Ordinary work cannot exceed eight hours a day (Art. 117).');
    if (weeklyMinutes>limits.weekly) issues.push('Ordinary work cannot exceed 48 hours a week (Art. 117).');
    if (pause<limits.break) issues.push('Include at least 60 minutes of breaks (Art. 118).');
    if (Math.max(bs-start,end-be)>limits.continuous) issues.push('Do not schedule more than five consecutive hours without a break (Art. 118).');
    if (span>limits.span) issues.push('The ordinary shift span cannot exceed ten hours (Art. 119).');
    if (days.length>6) issues.push('Allow at least 24 consecutive hours of paid weekly rest after at most six workdays (Art. 120).');
    return {issues,dailyMinutes,weeklyMinutes};
  }

  function overtimeReference(day, night, presence) {
    if (![day,night].every(v=>Number.isInteger(v)&&v>=0) || day+night>1440 ||
        (presence!==null&&(!Number.isInteger(presence)||presence<0||presence>1440))) {
      throw new RangeError('Enter non-negative whole minutes within one 24-hour day.');
    }
    if (!day&&!night) throw new RangeError('Enter at least one minute of overtime.');
    return {
      equivalentMinutes:(day*(100+limits.dayPremium)+night*(100+limits.nightPremium))/100,
      overPresenceLimit:presence===null?null:presence>limits.presence,
    };
  }

  globalThis.EgyptLabor=Object.freeze({effective,source,limits,validDay,annualReference,casualIssue,regularPlan,overtimeReference});
})();
