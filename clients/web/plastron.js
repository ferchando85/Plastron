// Client téléphone de Plastron (phase 0) : micro en PCM 16 kHz, photo JPEG, lecture de l'audio du serveur.
// Le bouton se maintient pendant qu'on parle ; au relâchement, la question part au serveur.
"use strict";
const $ = (id) => document.getElementById(id);
const fil = $("fil"), bouton = $("bouton"), etat = $("etat"), video = $("video");
const AUDIO = 0x01, IMAGE = 0x02, AUDIO_OUT = 0x11;
let ws, ctxEntree, noeudMicro, flux, ctxSortie, finLecture = 0, enParole = false;
let tRelache = null, premierSon = false, langue = "fr", enCours = false;
let modeContinu = false, minuterieContinu = null;

function ajouter(texte, classe) {
  const d = document.createElement("div");
  d.className = classe; d.textContent = texte; fil.appendChild(d); fil.scrollTop = fil.scrollHeight;
  return d;
}

function connecter() {
  ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  ws.binaryType = "arraybuffer";
  ws.onopen = () => { etat.textContent = "prêt"; ws.send(JSON.stringify({type: "evenement", nom: "bonjour"})); };
  ws.onclose = () => {
    etat.textContent = "hors ligne";
    if (enCours) connexionPerdue();      // perte en plein tour : phrase préenregistrée, rien d'inventé
    setTimeout(connecter, 2000);
  };
  ws.onmessage = (e) => (typeof e.data === "string" ? recevoirTexte(JSON.parse(e.data)) : recevoirAudio(e.data));
}

function connexionPerdue() {
  enCours = false;
  new Audio(`/client/phrases/connexion_perdue_${langue}.wav`).play();
  ajouter("Connexion perdue. Ne poursuivez pas sans la procédure.", "plastron fixe");
}

function recevoirTexte(m) {
  if (m.type === "transcription") { langue = m.langue; ajouter("« " + m.texte + " »", "moi"); }
  else if (m.type === "sortie") {
    if (m.genre === "fiche_complete") { const d = ajouter(m.texte, "fiche"); d.id = "fiche"; }
    else if (m.genre === "fiche_ligne") ajouter(m.texte, "fiche ligne-courante");
    else ajouter(m.texte, "plastron" + (m.origine === "llm" ? "" : " fixe"));
  }
  else if (m.type === "fin_tour") { enCours = false; }
  else if (m.type === "cmd" && m.nom === "camera") basculerCamera(m.active);
}

function recevoirAudio(tampon) {
  const v = new DataView(tampon);
  if (v.getUint8(0) !== AUDIO_OUT) return;
  const taux = v.getUint32(1, true), n = (tampon.byteLength - 5) / 2;
  if (!ctxSortie) ctxSortie = new AudioContext();
  const buf = ctxSortie.createBuffer(1, n, taux), canal = buf.getChannelData(0);
  for (let i = 0; i < n; i++) canal[i] = v.getInt16(5 + 2 * i, true) / 32768;
  const src = ctxSortie.createBufferSource(); src.buffer = buf; src.connect(ctxSortie.destination);
  const debut = Math.max(ctxSortie.currentTime, finLecture); src.start(debut); finLecture = debut + buf.duration;
  if (!premierSon && tRelache !== null) {
    premierSon = true;
    const latence = performance.now() - tRelache + Math.max(0, debut - ctxSortie.currentTime) * 1000;
    fetch("/mesures-client", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({latence_ms: Math.round(latence), reseau: navigator.connection ? navigator.connection.effectiveType : null})});
  }
}

async function preparerMicro() {
  if (ctxEntree) return;
  flux = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true},
                                                     video: {facingMode: "environment", width: 640, height: 480}});
  video.srcObject = flux;
  ctxEntree = new AudioContext({sampleRate: 16000});
  const code = `class Capteur extends AudioWorkletProcessor { process(e){ const c=e[0][0]; if(c){ const p=new Int16Array(c.length);
    for(let i=0;i<c.length;i++){ p[i]=Math.max(-1,Math.min(1,c[i]))*32767; } this.port.postMessage(p.buffer,[p.buffer]); } return true; } }
    registerProcessor("capteur", Capteur);`;
  await ctxEntree.audioWorklet.addModule(URL.createObjectURL(new Blob([code], {type: "application/javascript"})));
  noeudMicro = new AudioWorkletNode(ctxEntree, "capteur");
  noeudMicro.port.onmessage = (e) => {
    if (!enParole || ws.readyState !== 1) return;
    const t = new Uint8Array(e.data.byteLength + 1); t[0] = AUDIO; t.set(new Uint8Array(e.data), 1); ws.send(t);
  };
  ctxEntree.createMediaStreamSource(flux).connect(noeudMicro);
}

function photo() {
  if (!video.videoWidth) return Promise.resolve(null);
  const c = document.createElement("canvas"); c.width = 640; c.height = Math.round(640 * video.videoHeight / video.videoWidth);
  c.getContext("2d").drawImage(video, 0, 0, c.width, c.height);
  return new Promise((ok) => c.toBlob((b) => ok(b), "image/jpeg", 0.8));
}

async function envoyerPhoto() {
  const b = await photo(); if (!b || ws.readyState !== 1) return;
  const d = new Uint8Array(await b.arrayBuffer()), t = new Uint8Array(d.length + 1); t[0] = IMAGE; t.set(d, 1); ws.send(t);
}

function basculerCamera(active) { video.style.display = active ? "block" : "none"; etat.classList.toggle("camera", active); }

async function appuyer(e) {
  e.preventDefault();
  await preparerMicro(); ctxEntree.resume(); if (ctxSortie) ctxSortie.resume();
  enParole = true; bouton.classList.add("actif"); bouton.textContent = "J'écoute…";
  basculerCamera(true);
  ws.send(JSON.stringify({type: "evenement", nom: "debut_parole"}));
  envoyerPhoto();
}

async function relacher(e) {
  e.preventDefault();
  if (!enParole) return;
  await envoyerPhoto();
  enParole = false; bouton.classList.remove("actif"); bouton.textContent = "Maintenir pour parler";
  tRelache = performance.now(); premierSon = false; enCours = true;
  ws.send(JSON.stringify({type: "evenement", nom: "fin_parole"}));
  if (!modeContinu) setTimeout(() => basculerCamera(false), 1500);
}

$("continu").onclick = async () => {
  modeContinu = !modeContinu; $("continu").classList.toggle("actif", modeContinu);
  ws.send(JSON.stringify({type: "evenement", nom: "mode", valeur: modeContinu ? "continu" : "demande"}));
  if (modeContinu) { await preparerMicro(); basculerCamera(true); minuterieContinu = setInterval(envoyerPhoto, 1000); }
  else { clearInterval(minuterieContinu); basculerCamera(false); }
};

// Pont Web Bluetooth (Chrome Android) : le capteur BLE notifie une trame de 12 octets, relayée telle quelle au
// serveur avec une photo prise juste avant (pour associer la lecture au point de mesure vu). Seul capteur fourni : SIMULÉ.
const SERVICE_CAPTEUR = "5a1e0001-8c6f-4b3e-9d1a-706c61737472", CARAC_MESURE = "5a1e0002-8c6f-4b3e-9d1a-706c61737472";
$("capteur").onclick = async () => {
  if (!navigator.bluetooth) { ajouter("Web Bluetooth indisponible sur ce navigateur.", "fixe"); return; }
  await preparerMicro();
  const appareil = await navigator.bluetooth.requestDevice({filters: [{services: [SERVICE_CAPTEUR]}]});
  const serveurGatt = await appareil.gatt.connect();
  const carac = await (await serveurGatt.getPrimaryService(SERVICE_CAPTEUR)).getCharacteristic(CARAC_MESURE);
  carac.addEventListener("characteristicvaluechanged", async (e) => {
    const octets = new Uint8Array(e.target.value.buffer);
    basculerCamera(true); await envoyerPhoto();
    ws.send(JSON.stringify({type: "evenement", nom: "capteur", trame: btoa(String.fromCharCode(...octets))}));
  });
  await carac.startNotifications();
  $("capteur").classList.add("actif"); ajouter("Capteur connecté (simulé).", "simule");
};

bouton.addEventListener("pointerdown", appuyer);
bouton.addEventListener("pointerup", relacher);
bouton.addEventListener("pointercancel", relacher);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
connecter();
