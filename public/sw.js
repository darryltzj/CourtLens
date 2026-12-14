/* CourtLens service worker: lets the app be installed, never caches, so the hourly data is always fresh */
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.map(n=>caches.delete(n)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',()=>{});
