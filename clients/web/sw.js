// Garde la phrase de sécurité préenregistrée disponible sans réseau (PLAN, règle 16).
const CACHE = "plastron-v1";
const FICHIERS = ["/client/phrases/connexion_perdue_fr.wav", "/client/phrases/connexion_perdue_es.wav",
                  "/client/phrases/connexion_perdue_en.wav"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FICHIERS))));
self.addEventListener("fetch", (e) => {
  if (FICHIERS.some((f) => e.request.url.endsWith(f))) {
    e.respondWith(caches.match(e.request).then((r) => r || fetch(e.request)));
  }
});
