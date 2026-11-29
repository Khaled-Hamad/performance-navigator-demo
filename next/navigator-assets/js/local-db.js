/*
 * Local stand-in for claude.ai's `db` and `user` capabilities.
 *
 * The app only talks to data through `await claude.use("db")`, a small
 * Firestore-style API: db.doc(path) / db.collection(path) with
 * get, set, update (deep merge), delete and onSnapshot. This file implements that
 * API on top of localStorage so the app runs anywhere. To move to a real
 * backend (Firebase Firestore, Supabase, your own API), replace this file with an
 * adapter exposing the same methods. app.js needs no changes.
 *
 * Data lives in localStorage under "teamglass.db.v1". It is seeded from
 * data/seed.js the first time. Run `localStorage.removeItem("teamglass.db.v1")`
 * in the browser console to reset it to the seed.
 */
(() => {
  if (typeof window.claude !== "undefined") return; // running on claude.ai: use the real platform
  const KEY = "teamglass.db.v1";
  let store = null;
  try { store = JSON.parse(localStorage.getItem(KEY)); } catch (e) {}
  const seed = window.TEAMGLASS_SEED || {};
  const fixture = Object.fromEntries(Object.entries(seed).flatMap(([col,docs]) =>
    Object.entries(docs).map(([id,d]) => [col + "/" + id, d])));
  function unmodifiedLegacyDemo() {
    // Only upgrade the exact previous fixture; never fill in assignments in an edited org.
    const previous = Object.entries(fixture).filter(([path,doc]) => !(/^(kpis|okrs)\//.test(path) && doc.scope));
    return Object.keys(store).length === previous.length && previous.every(([path,doc]) => {
      const {customers,technologies,...unscoped} = doc;
      return JSON.stringify(store[path]) === JSON.stringify(unscoped);
    });
  }
  if (!store || unmodifiedLegacyDemo()) store = fixture;

  const clone = (v) => JSON.parse(JSON.stringify(v));
  const listeners = new Set();
  const notify = () => setTimeout(() => listeners.forEach((f) => f()), 0);
  const meta = { fromCache: false, hasPendingWrites: false };
  const snapDoc = (path) => ({ id: path.split("/").pop(), exists: path in store, data: () => (path in store ? clone(store[path]) : undefined), metadata: meta });
  const isDocPath = (p) => p.split("/").length % 2 === 0;
  const merge = (a, b) => { for (const k in b) { if (b[k] && typeof b[k] === "object" && !Array.isArray(b[k]) && a[k] && typeof a[k] === "object" && !Array.isArray(a[k])) merge(a[k], b[k]); else a[k] = b[k]; } return a; };
  const err = (code, message) => Object.assign(new Error(message), { code });
  const persist = (next) => {
    const encoded = JSON.stringify(next);
    try { localStorage.setItem(KEY, encoded); }
    catch (e) { throw err(e.name === "QuotaExceededError" ? "quota_exceeded" : "storage_unavailable", "Could not save local database"); }
    store = next;
  };
  try { persist(store); } catch (e) { console.warn(e.message); }

  // Other tabs on the same machine stay in sync
  window.addEventListener("storage", (e) => { if (e.key === KEY && e.newValue) { store = JSON.parse(e.newValue); notify(); } });

  function doc(path) {
    if (!isDocPath(path)) throw new TypeError("Document paths need an even number of segments: " + path);
    return {
      id: path.split("/").pop(), path,
      get: async () => snapDoc(path),
      set: async (d) => { persist({...store, [path]:clone(d)}); notify(); },
      update: async (d) => { if (!(path in store)) throw err("invalid_argument", "update() needs an existing document: " + path); persist({...store, [path]:merge(clone(store[path]), clone(d))}); notify(); },
      delete: async () => { const next = {...store}; delete next[path]; persist(next); notify(); },
      onSnapshot: (next) => { const f = () => next(snapDoc(path)); listeners.add(f); setTimeout(f, 0); return () => listeners.delete(f); },
      collection: (c) => collection(path + "/" + c),
    };
  }
  function collection(path) {
    if (isDocPath(path)) throw new TypeError("Collection paths need an odd number of segments: " + path);
    const depth = path.split("/").length + 1;
    const docsIn = () => Object.keys(store).filter((k) => k.startsWith(path + "/") && k.split("/").length === depth).sort().map(snapDoc);
    const snap = () => { const docs = docsIn(); return { docs, size: docs.length, empty: !docs.length, docChanges: () => [], metadata: meta }; };
    return {
      path,
      doc: (id) => doc(path + "/" + (id || Math.random().toString(36).slice(2, 12))),
      add: async (d) => { const r = doc(path + "/" + Math.random().toString(36).slice(2, 12)); await r.set(d); return r; },
      get: async () => snap(),
      onSnapshot: (next) => { const f = () => next(snap()); listeners.add(f); setTimeout(f, 0); return () => listeners.delete(f); },
      // where/orderBy/limit aren't used by app.js; add them here if you need them
    };
  }
  const db = { doc, collection, localDemo: true };

  // Local "viewer": always the owner with edit rights. Replace with your auth provider.
  const viewer = { id: "local-user", name: "Local user", avatarUrl: "", color: "#b8892c", email: null, isOwner: true, canEdit: true };
  const user = {
    me: async () => viewer, id: async () => viewer.id, name: async () => viewer.name,
    isOwner: async () => true, canEdit: async () => true, can: async () => true,
    profiles: async (ids) => Object.fromEntries([].concat(ids).map((id) => [id, { id, name: "", avatarUrl: "", color: "#888", email: null, isMe: id === viewer.id, guest: false }])),
    search: async () => [],
  };

  window.claude = { use: async (name) => (name === "db" ? db : name === "user" ? user : null) };
})();
