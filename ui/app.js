// Interfaccia della mascotte. Python chiama aggiorna(stato) a ogni evento;
// i clic su Consenti / Nega tornano a Python con ponte.decidi (QWebChannel).

const $ = (id) => document.getElementById(id);

// Da Coucou (views.ts): la card compare sotto un cursore che stava facendo altro,
// quindi i clic nei primi istanti vengono ignorati.
const GUARDIA_MS = 600;

let richiestaId = null;
let mostrataAlle = 0;
let domande = null; // AskUserQuestion: array di Claude Code, o null per un permesso normale
let indice = 0; // domanda corrente
let risposte = {};
let scelte = []; // indici delle opzioni attive nella multi-select
let chiaveDomanda = "";
let ultimaPill = "";
let ultimaMisura = "";
let chiusura = null;
let ultimoSeq = 0;
let ponte = null; // oggetto Python esposto da QWebChannel
let sessionePill = ""; // sessione mostrata nella pill: il clic porta avanti la sua finestra
// Bolla discreta (predefinita): la pill di stato si vede solo col mouse sopra mascotte o
// bolla. Le richieste compaiono comunque, perché fermano Claude finché non rispondi.
let ridotta = localStorage.getItem("bollaRidotta") !== "0";
let sopra = false; // cursore su mascotte o bolla
let lascia = null;

// Micro-SFX: pool da 2 slot per suono così i clic rapidi non si tagliano a vicenda.
let suoniAttivi = false; // resta disattivo finché ponte.aspetto() non carica le preferenze
let inizializzato = false;
let statoPrecedente = null;
const SUONI_NOMI = [
  "card_perm", "card_question", "allow", "deny", "option_select",
  "focus_terminal", "done", "error", "toggle_pill", "resize_tick",
];
const suoniPool = new Map();
for (const nome of SUONI_NOMI) {
  try {
    const slot = [0, 1].map(() => {
      const a = new Audio(`suoni/${nome}.wav`);
      a.volume = 0.72;
      a.preload = "auto";
      return a;
    });
    suoniPool.set(nome, { slot, indice: 0 });
  } catch {
    // Ambiente senza supporto Audio: ignora in silenzio.
  }
}

function suona(nome) {
  if (!suoniAttivi) return;
  const voce = suoniPool.get(nome);
  if (!voce) return;
  const a = voce.slot[voce.indice];
  voce.indice = (voce.indice + 1) % voce.slot.length;
  try {
    a.currentTime = 0;
    a.play()?.catch?.(() => {});
  } catch {
    // Ignora errori di riproduzione.
  }
}

function aggiorna(s) {
  if (s.seq <= ultimoSeq) return; // stato più vecchio di quello già mostrato
  ultimoSeq = s.seq;
  const r = s.riassunto;
  $("mascotte").dataset.stato = r.stato;
  $("pill").dataset.stato = r.stato;
  sessionePill = r.sessione || "";
  $("pill").classList.toggle("cliccabile", !!sessionePill);

  // Pill: progetto e attività della sessione che conta di più. Senza sessioni (per esempio
  // appena avviata) c'è una bolla di riposo, così la bolla e il pulsante per ridurla ci sono sempre.
  const [progetto, msg] = r.progetto || r.testo
    ? [r.progetto, r.testo + (r.altre ? `  +${r.altre}` : "")]
    : ["SharClaude", "nessuna sessione attiva"];
  const testo = `${progetto}|${msg}`;
  if (testo !== ultimaPill) {
    ultimaPill = testo;
    const pill = $("pill");
    const riga = (classe, t) => {
      const el = document.createElement("span");
      el.className = classe;
      el.textContent = t;
      return el;
    };
    const righe = [];
    if (progetto) righe.push(riga("n", progetto));
    if (msg) righe.push(riga("t", msg));
    $("pill-testo").replaceChildren(...righe);
    pill.title = [progetto, msg].filter(Boolean).join("\n");
    pill.classList.remove("nuova");
    void pill.offsetWidth; // riavvia l'animazione di comparsa
    pill.classList.add("nuova");
  }

  // Card del permesso.
  const q = s.richiesta;
  const card = $("card");
  if (q) {
    if (q.id !== richiestaId) {
      if (inizializzato) suona(q.domande ? "card_question" : "card_perm");
      richiestaId = q.id;
      mostrataAlle = performance.now();
      indice = 0;
      risposte = {};
      scelte = [];
    }
    domande = q.domande || null;
    for (const id of ["card-codice", "nega", "consenti"]) $(id).hidden = !!domande;
    for (const id of ["domanda-testo", "domanda-opzioni", "terminale"]) $(id).hidden = !domande;
    card.style.setProperty("--wash", domande ? "var(--wash-cyan)" : "var(--wash-amber)");
    if (domande) mostraDomanda();
    else {
      $("card-azione").textContent = "chiede il permesso";
      $("fatto").hidden = true;
    }
    clearTimeout(chiusura);
    $("card-progetto").textContent = q.progetto || "Claude";
    $("card-obiettivo").textContent = q.obiettivo;
    $("card-obiettivo").title = q.obiettivo;
    $("card-coda").textContent = s.in_coda ? `+${s.in_coda} in coda` : "";
    if (card.hidden) {
      card.hidden = false;
      dimensiona();
      requestAnimationFrame(() => requestAnimationFrame(() => card.classList.add("on")));
    } else {
      card.classList.add("on"); // stava chiudendosi: torna visibile e cliccabile
    }
  } else if (!card.hidden) {
    richiestaId = null;
    card.classList.remove("on");
    clearTimeout(chiusura);
    chiusura = setTimeout(() => { card.hidden = true; mostraPill(); }, 170);
  }
  if (inizializzato) {
    if (r.stato === "finito" && statoPrecedente !== "finito") suona("done");
    else if (r.stato === "errore" && statoPrecedente !== "errore") suona("error");
  }
  statoPrecedente = r.stato;
  inizializzato = true;
  mostraPill();
}

// La pill si vede se c'è un testo, la bolla non è ridotta e non c'è una richiesta: la card
// prende il suo posto, così la bolla resta una sola. Il pulsante c'è se c'è qualcosa da
// ridurre o la bolla è già ridotta.
function mostraPill() {
  const vuota = !ultimaPill, b = $("riduci");
  $("pill").hidden = vuota || (ridotta && !sopra) || !$("card").hidden;
  b.hidden = vuota && !ridotta;
  b.classList.toggle("su", ridotta);
  b.title = ridotta ? "Tieni la bolla sempre aperta" : "Bolla discreta: si apre col mouse sopra";
  dimensiona();
}

// Il ritardo in uscita lascia il tempo di passare dalla mascotte alla bolla appena aperta:
// finché Python non riceve i rettangoli nuovi, quella zona lascia passare il mouse.
$("riga").addEventListener("mouseenter", () => {
  clearTimeout(lascia);
  if (sopra) return;
  sopra = true;
  mostraPill();
  inviaRettangoli();
});
$("riga").addEventListener("mouseleave", () => {
  clearTimeout(lascia);
  lascia = setTimeout(() => { sopra = false; mostraPill(); inviaRettangoli(); }, 400);
});

$("riduci").addEventListener("click", () => {
  suona("toggle_pill");
  ridotta = !ridotta;
  localStorage.setItem("bollaRidotta", ridotta ? "1" : "0");
  mostraPill();
  inviaRettangoli();
});

// Ogni pulsante della card passa da qui: ignora i clic nei primi istanti.
const conGuardia = (fn) => () => {
  if (richiestaId !== null && performance.now() - mostrataAlle >= GUARDIA_MS) fn();
};
const decidi = (scelta, suono) => conGuardia(() => {
  if (suono) suona(suono);
  ponte.decidi(richiestaId, scelta);
});

// Si ricostruisce solo se cambia la chiave: aggiorna() gira a ogni evento e rifare i pulsanti
// tra mousedown e mouseup farebbe perdere il clic (come in Coucou).
function mostraDomanda() {
  const n = domande.length, i = Math.min(indice, n - 1), d = domande[i];
  const chiave = `${richiestaId}|${indice}|${scelte}`;
  if (chiave === chiaveDomanda) return;
  chiaveDomanda = chiave;
  $("card-azione").textContent = n > 1 ? `ti chiede (${i + 1} di ${n})` : "ti chiede";
  $("domanda-testo").textContent = d.question;
  const bottone = (classe, testo, fn) => {
    const b = document.createElement("button");
    b.className = classe;
    b.textContent = testo;
    // Dopo l'ultima risposta la richiesta è già partita: i clic non fanno più nulla.
    b.addEventListener("click", conGuardia(() => { if (indice < n) { suona("option_select"); fn(); } }));
    return b;
  };
  const bottoni = d.options.map((o, k) => {
    const on = scelte.includes(k);
    const b = bottone(`btn ${on ? "primary" : "secondary"}`, o.label, () => {
      if (!d.multiSelect) return rispondi(d, o.label);
      scelte = on ? scelte.filter((x) => x !== k) : [...scelte, k];
      mostraDomanda();
      dimensiona();
    });
    b.title = o.description || "";
    return b;
  });
  // Fatto sta fra le azioni, non fra le opzioni: viola come un'opzione scelta, lì si confonderebbe.
  $("fatto").hidden = !d.multiSelect;
  $("fatto").classList.toggle("off", !scelte.length);
  $("domanda-opzioni").replaceChildren(...bottoni);
}

function rispondi(d, valore) {
  risposte[d.question] = valore;
  scelte = [];
  indice += 1;
  mostrataAlle = performance.now(); // i pulsanti della domanda dopo compaiono sotto il cursore
  if (indice >= domande.length) ponte.decidi(richiestaId, JSON.stringify({ answers: risposte }));
  mostraDomanda();
  dimensiona();
}

// La finestra ha la misura del contenuto; le zone vuote sono comunque trasparenti ai clic.
// La finestra ha già lo spazio per la bolla più grande, così aprire o chiudere la bolla non
// la ridimensiona: ogni ridimensionamento faceva comparire la mascotte spostata per un
// fotogramma. Cambia misura solo con la scala della mascotte o con una bolla fuori misura.
const RISERVA_BOLLA = { w: 440, h: 380 }; // card larga 420 px più i margini; altezza tipica massima
function dimensiona() {
  const r = $("scena").getBoundingClientRect(), m = $("base").getBoundingClientRect();
  const w = Math.ceil(Math.max(r.width, m.width + 16, RISERVA_BOLLA.w));
  const h = Math.ceil(Math.max(r.height, m.height + 24 + RISERVA_BOLLA.h));
  const misura = `${w}x${h}`;
  if (misura === ultimaMisura || !ponte) return;
  ultimaMisura = misura;
  ponte.dimensione(w, h);
}

// Rettangoli che ricevono i clic: Python lascia passare il resto ai programmi sotto.
let ultimiRett = "";
function inviaRettangoli() {
  if (!ponte) return;
  const el = [$("mascotte")];
  if (!$("pill").hidden) el.push($("pill"));
  if (!$("riduci").hidden) el.push($("riduci"));
  if (!$("card").hidden && $("card").classList.contains("on")) el.push($("card"));
  const j = JSON.stringify(el.map((e) => {
    const q = e.getBoundingClientRect();
    return [q.left, q.top, q.right, q.bottom];
  }));
  if (j !== ultimiRett) { ultimiRett = j; ponte.rettangoli(j); }
}
setInterval(inviaRettangoli, 200);

$("consenti").addEventListener("click", decidi("allow", "allow"));
$("terminale").addEventListener("click", decidi("terminale", "focus_terminal"));
$("fatto").addEventListener("click", conGuardia(() => {
  const d = domande?.[indice]; // dopo l'ultima risposta non c'è più: nessun secondo invio
  if (d?.multiSelect && scelte.length) {
    suona("option_select");
    rispondi(d, d.options.filter((_, k) => scelte.includes(k)).map((o) => o.label));
  }
}));
$("pill").addEventListener("click", () => {
  if (sessionePill) {
    suona("focus_terminal");
    ponte?.attiva(sessionePill);
  }
});
$("mascotte").addEventListener("mousedown", (e) => {
  if (e.button === 0) ponte?.trascina();
});

// Ctrl + rotella sulla mascotte: cambia la scala dal vivo (Python la limita e la salva).
let rotella = 0;
let ultimoTickResize = 0;
$("mascotte").addEventListener("wheel", (e) => {
  if (!e.ctrlKey) return;
  e.preventDefault();
  rotella -= e.deltaY; // una tacca vale circa 100 (96 con scala di sistema 125%); i touchpad si sommano
  const passi = Math.trunc(rotella / 90);
  if (!passi) return;
  rotella -= passi * 90;
  const ora = performance.now();
  if (ora - ultimoTickResize >= 45) {
    ultimoTickResize = ora;
    suona("resize_tick");
  }
  ponte?.ruota(passi); // Python limita, salva e rimanda la scala con applicaScala()
}, { passive: false });
$("nega").addEventListener("click", decidi("deny", "deny"));

// Aspetto "a sprite" (pacchetto pet di Codex, vedi pet.py): una riga della griglia per
// stato, i fotogrammi scorrono da sinistra. Le righe che non ripetono si fermano sull'ultimo.
const SPRITE_ALTEZZA_BASE = 64; // px a schermo con scala 1
const SVG_LATO_BASE = 56;
const SPRITE_FPS = 8;
let scalaUtente = 1;
let sprite = null; // descrizione del pacchetto pet (incluso SharClaude predefinito), o null = skin SVG
let spriteW = 0, spriteH = 0;
// Il fotogramma si disegna su una tela: scalare tutta la griglia come sfondo CSS a ogni
// cambio costava circa il 15% di un core, con la tela meno di un decimo.
const tela = document.createElement("canvas");
const immagine = new Image();
let ultimoFotogramma = "";

function applicaScala() {
  const el = $("mascotte");
  if (sprite) {
    const [cw, ch] = sprite.cella;
    spriteH = Math.round(SPRITE_ALTEZZA_BASE * scalaUtente);
    spriteW = Math.round(cw * spriteH / ch);
    Object.assign(el.style, { width: `${spriteW}px`, height: `${spriteH}px` });
    tela.width = Math.round(spriteW * devicePixelRatio);
    tela.height = Math.round(spriteH * devicePixelRatio);
    tela.style.width = `${spriteW}px`;
    tela.style.height = `${spriteH}px`;
    ultimoFotogramma = "";
  } else {
    const lato = `${Math.round(SVG_LATO_BASE * scalaUtente)}px`;
    Object.assign(el.style, { width: lato, height: lato });
  }
  dimensiona();
  inviaRettangoli();
}

function avviaSprite() {
  const el = $("mascotte");
  el.classList.add("sprite");
  el.title = `${sprite.nome} · trascinami · Ctrl + rotella per la dimensione`;
  tela.style.display = "block";
  el.append(tela);
  immagine.src = sprite.url;
  const ctx = tela.getContext("2d");
  const fermo = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let stato = null, f = 0;
  setInterval(() => {
    const s = el.dataset.stato;
    const anim = sprite.stati[s] || sprite.stati.pronto;
    if (s !== stato) { stato = s; f = 0; }
    else if (!fermo) f = anim.ripete ? (f + 1) % anim.fotogrammi : Math.min(f + 1, anim.fotogrammi - 1);
    const chiave = `${f},${anim.riga}`;
    if (chiave === ultimoFotogramma || !immagine.complete) return; // niente da ridisegnare
    ultimoFotogramma = chiave;
    const [cw, ch] = sprite.cella;
    ctx.clearRect(0, 0, tela.width, tela.height);
    ctx.drawImage(immagine, f * cw, anim.riga * ch, cw, ch, 0, 0, tela.width, tela.height);
  }, 1000 / SPRITE_FPS);
}

new QWebChannel(qt.webChannelTransport, (canale) => {
  ponte = canale.objects.ponte;
  ponte.aspetto((json) => {
    const a = JSON.parse(json);
    scalaUtente = a.scala;
    suoniAttivi = a.suoni !== false;
    sprite = a.sprite;
    if (sprite) avviaSprite();
    else if (a.svg) $("mascotte").innerHTML = a.svg;
    if (!sprite) $("mascotte").title = "Trascinami · Ctrl + rotella per la dimensione";
    applicaScala();
    ponte.stato((j) => aggiorna(JSON.parse(j)));
  });
});
