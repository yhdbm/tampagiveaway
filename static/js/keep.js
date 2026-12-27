/* Respaldo de la llave en el navegador: cookie (la pone el servidor) + localStorage + IndexedDB,
   y se pide al navegador almacenamiento persistente para que no lo borre por falta de espacio.
   Si la cookie desaparece, la llave se recupera sola desde los respaldos. */
(() => {
  'use strict';
  const K = 'tga_key', DB = 'tga_keep', ST = 'kv', FORGOT = 'tga_forgot';
  const ls = {
    get: () => { try { return localStorage.getItem(K); } catch (e) { return null; } },
    set: v => { try { v ? localStorage.setItem(K, v) : localStorage.removeItem(K); } catch (e) {} },
  };
  const openDb = () => new Promise((ok, no) => {
    if (!window.indexedDB) return no(new Error('sin IndexedDB'));
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(ST);
    r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); r.onblocked = () => no(new Error('bloqueado'));
  });
  const idb = {
    async get() {
      try { const d = await openDb(); return await new Promise(res => { const q = d.transaction(ST).objectStore(ST).get(K); q.onsuccess = () => res(q.result || null); q.onerror = () => res(null); }); }
      catch (e) { return null; }
    },
    async set(v) {
      try { const d = await openDb(); await new Promise(res => { const t = d.transaction(ST, 'readwrite'); v ? t.objectStore(ST).put(v, K) : t.objectStore(ST).delete(K); t.oncomplete = res; t.onerror = res; t.onabort = res; }); return true; }
      catch (e) { return false; }
    },
  };
  const csrf = () => (document.querySelector('[name=csrfmiddlewaretoken]') || {}).value || '';
  const post = (url, data) => {
    const fd = new FormData(); Object.entries(data).forEach(([k, v]) => fd.append(k, v)); fd.append('csrfmiddlewaretoken', csrf());
    return fetch(url, {method: 'POST', body: fd, headers: {'X-Requested-With': 'fetch'}, credentials: 'same-origin'});
  };
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const setState = s => { keep.state = s; document.dispatchEvent(new CustomEvent('tga:state', {detail: s})); };

  const keep = window.tgaKeep = {
    state: null, persisted: null, post,
    async save(key) {                                   // respaldar la llave activa
      ls.set(key); await idb.set(key);
      try { localStorage.removeItem(FORGOT); } catch (e) {}
      try {
        if (navigator.storage && navigator.storage.persisted) {
          keep.persisted = await navigator.storage.persisted();
          if (!keep.persisted && navigator.storage.persist) keep.persisted = await navigator.storage.persist();
        }
      } catch (e) {}
    },
    async clear() {                                     // «olvidar llave»: borra también los respaldos
      try { localStorage.setItem(FORGOT, '1'); } catch (e) {}
      ls.set(null); await idb.set(null);
    },
    async status() {
      const meta = document.querySelector('meta[name="tga-key"]'), key = meta ? meta.content : null;
      return {cookie: !!key, local: !!key && ls.get() === key, idb: !!key && (await idb.get()) === key, persisted: keep.persisted};
    },
  };

  (async () => {
    const meta = document.querySelector('meta[name="tga-key"]');
    if (meta) {
      // Con sesión activa se limpian las marcas anti-bucle: si la cookie se pierde otra vez, se vuelve a intentar.
      sessionStorage.removeItem('tga_try'); sessionStorage.removeItem('tga_lost');
      await keep.save(meta.content); setState({kind: 'saved', key: meta.content}); return;
    }

    // Sin llave activa: ¿hay una guardada en este navegador?
    let forgot = null; try { forgot = localStorage.getItem(FORGOT); } catch (e) {}
    const saved = forgot ? null : (ls.get() || await idb.get());
    if (!saved) { setState({kind: 'none'}); return; }
    if (sessionStorage.getItem('tga_lost') === saved) { setState({kind: 'lost', key: saved}); return; }
    if (sessionStorage.getItem('tga_try') === saved) { setState({kind: 'none'}); return; }   // evita bucles de recarga
    sessionStorage.setItem('tga_try', saved);
    setState({kind: 'restoring', key: saved});
    try {
      const r = await post('/llave/restaurar/', {key: saved});
      let d = {}; try { d = await r.json(); } catch (e) {}
      if (d.ok) {
        sessionStorage.setItem('tga_restored_msg', '🔑 Recuperamos tu llave' + (d.name ? ' · ¡Hola, ' + esc(d.name) + '!' : ''));
        location.reload(); return;
      }
      if (d.retired) {                                  // el administrador la reemplazó: se borra el respaldo y no se puede recrear
        await keep.clear(); setState({kind: 'retired', key: saved});
        if (location.pathname !== '/llave/' && window.toast)
          window.toast('🔑 El administrador cambió tu llave. <a href="/llave/">Ver qué hacer</a>');
        return;
      }
      if (r.status === 404) {                           // el servidor ya no conoce esa llave: se conserva el respaldo
        sessionStorage.setItem('tga_lost', saved); setState({kind: 'lost', key: saved});
        if (location.pathname !== '/llave/' && window.toast)
          window.toast('⚠️ Tu llave guardada ya no existe en el servidor. <a href="/llave/">Ver qué hacer</a>');
        return;
      }
    } catch (e) { /* sin red: se reintentará en la próxima visita */ }
    setState({kind: 'none'});
  })();

  window.addEventListener('load', () => {
    const who = sessionStorage.getItem('tga_restored_msg');
    if (who && window.toast) { sessionStorage.removeItem('tga_restored_msg'); window.toast(who); }
  });
})();
