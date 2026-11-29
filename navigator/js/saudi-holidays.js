/* Saudi private-sector dates; dated Eid notices are not extrapolated. */
(() => {
  'use strict';

  const source='https://www.hrsd.gov.sa/en/knowledge-centre/articles/322';
  const fixed=Object.freeze({'02-22':'Saudi Founding Day','09-23':'Saudi National Day'});
  const eid2026=Object.freeze({
    '2026-03-19':'Eid al-Fitr','2026-03-20':'Eid al-Fitr','2026-03-21':'Eid al-Fitr','2026-03-22':'Eid al-Fitr',
    '2026-05-26':'Eid al-Adha','2026-05-27':'Eid al-Adha','2026-05-28':'Eid al-Adha','2026-05-29':'Eid al-Adha',
  });

  function on(key) {
    if(typeof key!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(key)||key<'2026-01-01') return null;
    return eid2026[key]||fixed[key.slice(5)]||null;
  }

  globalThis.SaudiHolidays=Object.freeze({on,source,hasConfirmedEids:year=>year===2026});
})();
