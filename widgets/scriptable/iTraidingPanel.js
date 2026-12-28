// iTraidingPanel · widget para Scriptable (iPhone)
// ------------------------------------------------------------------------------------------
// Lee los mismos datos públicos que tu web:
//   · las velas del US100 y del oro que el puente de tu ordenador sube desde tu MT5 (FTMO)
//   · el calendario de eventos de alto impacto (Forex Factory, copiado por GitHub cada 3 h)
// Calcula el Squeeze + ADX del US100 en 15M igual que tu indicador de MT5 (y que la web), y dice si está
// comprimido (círculo negro: puede venir un movimiento fuerte) o liberado (círculo claro).
// SOLO LEE: no toca tu MetaTrader, tus robots, tu cuenta ni tu web. Tus posiciones no salen
// aquí porque van cifradas con tu contraseña.
// Tamaños: pequeño, mediano y grande; y en la pantalla de bloqueo (rectángulo, círculo y línea).
// Para quitarlo: mantén pulsado el widget y toca «Eliminar widget».
// ------------------------------------------------------------------------------------------

const MT5_URL = 'https://raw.githubusercontent.com/rekis89/itraidingpanel/datos-mt5/';
const CAL_URL = 'https://raw.githubusercontent.com/rekis89/itraidingpanel/main/data/calendario.json';
const WEB_URL = 'https://rekis89.github.io/itraidingpanel/';
const PARADO_MIN = 40;        // sin datos nuevos en este tiempo -> el puente está parado (como en la web)
const REFRESCO_MIN = 15;      // cada cuánto le pedimos a iOS que lo actualice (iOS decide al final)

const C = {   // los colores de tu web
  bg: new Color('#0f1218'), card: new Color('#171b24'), line: new Color('#262c38'),
  text: new Color('#e7eaf0'), muted: new Color('#8b93a5'),
  up: new Color('#22c55e'), down: new Color('#ef4444'), warn: new Color('#eab308'), accent: new Color('#3b82f6'), negro: new Color('#000000'), blanco: new Color('#ffffff'), banda: new Color('#7c8594'),
};

// ===== Squeeze + ADX: copia exacta de tu SQZ_ADX_TTM_Avisos.mq5 (los mismos parámetros que tu gráfico) =====
const SQZ = { bb: 20, mom: 20, adx: 14, di: 14, key: 23, cirBB: 1.5, cirKC: 1.5 };   // si llegan los de tu indicador, mandan esos
const SQZ_HEX = ['#22e07a', '#15803d', '#ff5c5c', '#9f1d1d'];
const SQZ_NOMBRE = ['Verde claro', 'Verde oscuro', 'Rojo claro', 'Rojo oscuro'];
const SQZ_TEXTO = ['impulso alcista que crece', 'impulso alcista que se frena', 'impulso bajista que crece', 'impulso bajista que se frena'];

function squeeze(cd) {
  const { h, l, c } = cd, n = c.length, E = null;
  const sma = (a, i, p) => { if (i < p - 1) return E; let t = 0; for (let k = i - p + 1; k <= i; k++) { if (a[k] === E) return E; t += a[k]; } return t / p; };
  const linreg = (a, i, p) => {
    if (i < p - 1) return E;
    let sx = 0, sy = 0, sxx = 0, sxy = 0;
    for (let j = 0; j < p; j++) { const y = a[i - p + 1 + j]; if (y === E) return E; sx += j; sy += y; sxx += j * j; sxy += j * y; }
    const d = p * sxx - sx * sx; if (d === 0) return sy / p;
    const slope = (p * sxy - sx * sy) / d; return (sy - slope * sx) / p + slope * (p - 1);
  };
  const momSrc = (i, p) => {
    if (i < p - 1) return E;
    let hh = h[i], ll = l[i];
    for (let k = i - p + 1; k <= i; k++) { if (h[k] > hh) hh = h[k]; if (l[k] < ll) ll = l[k]; }
    return c[i] - ((hh + ll) / 2 + sma(c, i, p)) / 2;
  };
  const rma = (x, r, i, p) => { r[i] = x[i] === E ? E : (i > 0 && r[i - 1] !== E) ? (r[i - 1] * (p - 1) + x[i]) / p : sma(x, i, p); };
  const tr = [], src = [], val = [], clr = [], pdm = [], mdm = [], rtr = [], rp = [], rm = [], dip = [], dim = [], dx = [], adx = [];
  for (let i = 0; i < n; i++) {
    tr[i] = i === 0 ? E : Math.max(h[i] - l[i], Math.abs(h[i] - c[i - 1]), Math.abs(l[i] - c[i - 1]));
    src[i] = momSrc(i, SQZ.mom);
    val[i] = linreg(src, i, SQZ.mom);
    const pv = i > 0 && val[i - 1] !== E ? val[i - 1] : 0;
    clr[i] = val[i] === E ? E : val[i] > 0 ? (val[i] > pv ? 0 : 1) : (val[i] < pv ? 2 : 3);
    if (i === 0) { pdm[i] = E; mdm[i] = E; }
    else { const up = h[i] - h[i - 1], dn = l[i - 1] - l[i]; pdm[i] = up > dn && up > 0 ? up : 0; mdm[i] = dn > up && dn > 0 ? dn : 0; }
    rma(tr, rtr, i, SQZ.di); rma(pdm, rp, i, SQZ.di); rma(mdm, rm, i, SQZ.di);
    if (rtr[i] !== E && rtr[i] !== 0 && rp[i] !== E && rm[i] !== E) { dip[i] = 100 * rp[i] / rtr[i]; dim[i] = 100 * rm[i] / rtr[i]; }
    else { dip[i] = i > 0 ? dip[i - 1] : E; dim[i] = i > 0 ? dim[i - 1] : E; }
    dx[i] = dip[i] !== E && dim[i] !== E ? 100 * Math.abs(dip[i] - dim[i]) / ((dip[i] + dim[i]) || 1) : E;
    rma(dx, adx, i, SQZ.adx);
  }
  const events = [];
  for (let i = 2; i < n; i++) {
    if (val[i] === E || val[i - 1] === E || val[i - 2] === E) continue;
    const u = clr[i] === 0 || clr[i] === 3, u1 = clr[i - 1] === 0 || clr[i - 1] === 3;
    if (u1 && !u) events.push({ i, kind: 'baja' });
    if (!u1 && u) events.push({ i, kind: 'alza' });
    if (val[i] > 0 && val[i - 1] <= 0) events.push({ i, kind: 'pos' });
    if (val[i] <= 0 && val[i - 1] > 0) events.push({ i, kind: 'neg' });
  }
  return { val, clr, adx, events };
}

// Los círculos, vela a vela, como en la web: true = comprimido (Bandas de Bollinger dentro de los canales de Keltner), false = liberado
function circulos({ h, l, c }, mB, mK) {
  const p = SQZ.bb, out = [], tr = c.map((x, i) => i ? Math.max(h[i] - l[i], Math.abs(h[i] - c[i - 1]), Math.abs(l[i] - c[i - 1])) : null);
  for (let i = 0; i < c.length; i++) {
    if (i < p) { out.push(null); continue; }
    let m = 0, r = 0, v = 0;
    for (let k = i - p + 1; k <= i; k++) { m += c[k]; r += tr[k]; }
    m /= p; r /= p;
    for (let k = i - p + 1; k <= i; k++) v += (c[k] - m) ** 2;
    out.push(mB * Math.sqrt(v / p) < mK * r);
  }
  return out;
}

// Resumen del Squeeze en la última vela de 15 min cerrada (las mismas 300 velas que usa la web)
function resumenSqueeze(d) {
  const v = (d.velas['15m'] || []).slice(-300);
  if (v.length < 60) return null;
  const cd = { h: v.map(r => r[2]), l: v.map(r => r[3]), c: v.map(r => r[4]) }, q = squeeze(cd);
  const ind = d.squeeze && d.squeeze['15m'], par = (ind && ind.params) || {};   // lo que dice tu indicador en MT5
  const cir = circulos(cd, par.cruz_bb || SQZ.cirBB, par.cruz_kc || SQZ.cirKC);
  const i = v.length - 1, c = q.clr[i], a = q.adx[i], a1 = q.adx[i - 1];
  if (c === null || a === null) return null;
  const ev = q.events[q.events.length - 1];
  let comprimido = cir[i], velas = 0;
  while (velas <= i && cir[i - velas] === comprimido) velas++;
  if (ind && ind.compresion != null && ind.velas_estado > 0 && ind.vela === v[i][0]) { comprimido = ind.compresion; velas = ind.velas_estado; }
  return {
    color: c, adx: a, adxSube: a > a1, fuerte: a > a1 && a > (par.nivel != null ? par.nivel : SQZ.key), comprimido, velas, circulos: cir.slice(-24),
    barras: q.val.slice(-24).map((x, k) => ({ v: x || 0, c: q.clr[i - 23 + k] })),
    evento: ev ? { kind: ev.kind, minutos: (i - ev.i) * 15 } : null,
  };
}

// ===== Precio y cambio del día, igual que la tarjeta de la web (el día empieza a las 0:00 del servidor de MT5) =====
function cotizacion(d) {
  const v5 = d.velas['5m'] || [];
  if (!v5.length) return null;
  const off = (d.desfase_servidor_h || 0) * 3600, last = v5[v5.length - 1];
  const dayStart = last[0] - ((last[0] + off) % 86400);
  const hoy = v5.filter(r => r[0] >= dayStart), antes = v5.filter(r => r[0] < dayStart);
  const cierreAyer = antes.length ? antes[antes.length - 1][4] : hoy[0][1];
  return { precio: last[4], cambio: (last[4] / cierreAyer - 1) * 100, linea: hoy.map(r => r[4]), actualizado: d.actualizado };
}

// ===== Calendario: próximos eventos de alto impacto (traducidos como en la web) =====
const EV_ES = [
  [/FOMC Statement/, 'Comunicado de la Fed'], [/FOMC Press Conference/, 'Rueda de prensa de la Fed'],
  [/FOMC Economic Projections/, 'Previsiones de la Fed'], [/FOMC Meeting Minutes/, 'Actas de la Fed'],
  [/Federal Funds Rate/, 'Tipos de interés de la Fed'], [/Fed Chair(?:man)? (.+) Speaks/, 'Habla $1 (Fed)'],
  [/ADP Non-Farm Employment Change/, 'Empleo privado ADP'], [/Non-Farm Employment Change/, 'Nóminas no agrícolas (NFP)'],
  [/Unemployment Claims/, 'Subsidios por desempleo'], [/Unemployment Rate/, 'Tasa de paro'],
  [/Average Hourly Earnings/, 'Salario medio por hora'], [/JOLTS Job Openings/, 'Ofertas de empleo JOLTS'],
  [/Core PCE Price Index/, 'Inflación PCE subyacente'], [/PCE Price Index/, 'Inflación PCE'],
  [/Core CPI/, 'IPC subyacente'], [/\bCPI\b/, 'IPC'], [/Core PPI/, 'IPP subyacente'], [/\bPPI\b/, 'IPP'],
  [/Core Retail Sales/, 'Ventas minoristas subyacentes'], [/Retail Sales/, 'Ventas minoristas'],
  [/(?:Advance |Prelim |Final )?GDP/, 'PIB'], [/ISM Manufacturing PMI/, 'PMI manufacturero ISM'], [/ISM Services PMI/, 'PMI de servicios ISM'],
  [/CB Consumer Confidence/, 'Confianza del consumidor'], [/(?:Prelim )?UoM Consumer Sentiment/, 'Confianza (Michigan)'],
  [/Main Refinancing Rate/, 'Tipos de interés del BCE'], [/Monetary Policy Statement|Monetary Policy Assessment/, 'Comunicado de política monetaria'],
  [/Rate Statement/, 'Comunicado de tipos'], [/Press Conference/, 'Rueda de prensa'],
  [/Official Cash Rate|Cash Rate|Overnight Rate|Policy Rate|Official Bank Rate/, 'Tipos de interés'],
  [/ m\/m$/, ' mensual'], [/ y\/y$/, ' anual'], [/ q\/q$/, ' trimestral'],
];
const enEspanol = (t) => EV_ES.reduce((s, [re, es]) => s.replace(re, es), t);

function proximosEventos(cal, ahora) {
  if (!cal || !Array.isArray(cal.events)) return [];
  return cal.events.filter(e => e.impact === 'High')
    .map(e => ({ t: new Date(e.date).getTime(), pais: e.country, titulo: enEspanol(e.title) }))
    .filter(e => e.t >= ahora - 5 * 60000)
    .sort((a, b) => a.t - b.t).slice(0, 6);
}

// ===== Utilidades =====
const fmt = (n, d = 2) => Number(n).toLocaleString('es-ES', { minimumFractionDigits: d, maximumFractionDigits: d });
const signo = (n) => (n > 0 ? '+' : n < 0 ? '−' : '') + fmt(Math.abs(n)) + ' %';
const flecha = (n) => (n > 0 ? '▲' : n < 0 ? '▼' : '■');
const colorCambio = (n) => (n > 0 ? C.up : n < 0 ? C.down : C.muted);
const hora = (ms) => new Date(ms).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
const hace = (min) => min < 60 ? `hace ${Math.max(1, Math.round(min))} min` : min < 48 * 60 ? `hace ${Math.round(min / 60)} h` : `hace ${Math.round(min / 1440)} d`;
function diaCorto(ms, ahora) {
  const d = new Date(ms), a = new Date(ahora), m = new Date(ahora + 864e5);
  const igual = (x, y) => x.getFullYear() === y.getFullYear() && x.getMonth() === y.getMonth() && x.getDate() === y.getDate();
  if (igual(d, a)) return 'Hoy';
  if (igual(d, m)) return 'Mañana';
  return ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'][d.getDay()];
}
function mercadoAbierto(ms) {   // los CFD de índices de EE. UU. siguen el horario de los futuros (hora de Nueva York)
  const p = {};
  new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hourCycle: 'h23', weekday: 'short', hour: 'numeric' })
    .formatToParts(new Date(ms)).forEach(x => { p[x.type] = x.value; });
  const wd = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].indexOf(p.weekday), h = +p.hour;
  return (wd >= 1 && wd <= 4 && h !== 17) || (wd === 5 && h < 17) || (wd === 0 && h >= 18);
}
const duracion = (velas) => { const m = velas * 15, h = Math.floor(m / 60); return m < 60 ? `${m} min` : `${h} h${m % 60 ? ` ${m % 60} min` : ''}`; };
const textoEvento = (ev) => !ev ? '' : (ev.kind === 'alza' ? 'Giró al alza' : ev.kind === 'baja' ? 'Giró a la baja'
  : ev.kind === 'pos' ? 'Cruzó a positivo' : 'Cruzó a negativo') + ' ' + (ev.minutos === 0 ? 'en la última vela' : hace(ev.minutos));

// ===== Descarga (con copia guardada por si falla la conexión) =====
const fm = FileManager.local();
const COPIA = fm.joinPath(fm.documentsDirectory(), 'itraidingpanel_widget.json');

async function leerJSON(url) {
  const r = new Request(url + '?m=' + Math.floor(Date.now() / 60000));
  r.timeoutInterval = 20;
  return await r.loadJSON();
}

async function datos() {
  const ahora = Date.now();
  try {
    const [us, xau, cal] = await Promise.all([
      leerJSON(MT5_URL + 'us100.json'), leerJSON(MT5_URL + 'xauusd.json'), leerJSON(CAL_URL).catch(() => null)]);
    const s = { us100: cotizacion(us), oro: cotizacion(xau), sqz: resumenSqueeze(us),
                eventos: proximosEventos(cal, ahora), leido: ahora };
    if (!s.us100) throw new Error('sin velas');
    fm.writeString(COPIA, JSON.stringify(s));
    return s;
  } catch (e) {
    if (fm.fileExists(COPIA)) { const s = JSON.parse(fm.readString(COPIA)); s.sinConexion = true; return s; }
    return null;
  }
}

// Estado del puente, como en la web: parado si hace más de 40 min que no llegan datos
function estadoPuente(s, ahora) {
  const min = (ahora / 1000 - s.us100.actualizado) / 60;
  if (min > PARADO_MIN) return { texto: 'Puente parado · ' + hace(min), color: C.down };
  if (!mercadoAbierto(ahora)) return { texto: 'Mercado cerrado', color: C.muted };
  return { texto: s.sinConexion ? 'Sin conexión' : 'Al día', color: s.sinConexion ? C.warn : C.up };
}

// ===== Dibujos =====
// Histograma del Squeeze: las últimas 24 velas de 15 min con sus 4 colores de MT5. Si se le dan los círculos,
// los pone debajo, uno por vela sobre una banda gris: negro = comprimido, claro = liberado
function dibujoSqueeze(barras, ancho, altoTotal, cir) {
  const dc = new DrawContext();
  dc.size = new Size(ancho, altoTotal); dc.opaque = false; dc.respectScreenScale = true;
  const alto = altoTotal - (cir ? 13 : 0);
  const max = Math.max(...barras.map(b => Math.abs(b.v)), 1e-9), mid = alto / 2, paso = ancho / barras.length;
  dc.setFillColor(C.line); dc.fillRect(new Rect(0, mid - 0.5, ancho, 1));
  barras.forEach((b, k) => {
    const hgt = Math.max(1.5, Math.abs(b.v) / max * (mid - 1));
    dc.setFillColor(new Color(SQZ_HEX[b.c === null ? 1 : b.c]));
    dc.fillRect(new Rect(k * paso + paso * 0.15, b.v >= 0 ? mid - hgt : mid, paso * 0.7, hgt));
  });
  if (cir) {
    const t = Math.min(6, paso * 0.75);
    const banda = new Path(); banda.addRoundedRect(new Rect(0, altoTotal - 10, ancho, 10), 5, 5);
    dc.addPath(banda); dc.setFillColor(C.banda); dc.fillPath();
    cir.forEach((x, k) => {
      dc.setFillColor(x ? C.negro : C.blanco);
      dc.fillEllipse(new Rect(k * paso + (paso - t) / 2, altoTotal - 5 - t / 2, t, t));
    });
  }
  return dc.getImage();
}
// Línea del US100 de hoy (velas de 5 min)
function dibujoLinea(valores, ancho, alto, color) {
  const dc = new DrawContext();
  dc.size = new Size(ancho, alto); dc.opaque = false; dc.respectScreenScale = true;
  if (valores.length < 2) return dc.getImage();
  const lo = Math.min(...valores), hi = Math.max(...valores), r = hi - lo || 1;
  const p = new Path();
  valores.forEach((v, k) => {
    const pt = new Point(k / (valores.length - 1) * (ancho - 2) + 1, alto - 2 - (v - lo) / r * (alto - 4));
    k ? p.addLine(pt) : p.move(pt);
  });
  dc.addPath(p); dc.setStrokeColor(color); dc.setLineWidth(2); dc.strokePath();
  return dc.getImage();
}

// ===== Piezas del widget =====
function texto(pila, t, tam, color, peso = 'regular') {
  const x = pila.addText(t);
  x.font = peso === 'bold' ? Font.boldSystemFont(tam) : peso === 'semibold' ? Font.semiboldSystemFont(tam)
    : peso === 'mono' ? Font.semiboldMonospacedSystemFont(tam) : Font.systemFont(tam);
  x.textColor = color; x.lineLimit = 1; x.minimumScaleFactor = 0.6;
  return x;
}
function activo(pila, nombre, q, tamPrecio) {
  const col = pila.addStack(); col.layoutVertically(); col.spacing = 1;
  texto(col, nombre, 12, C.muted, 'semibold');
  texto(col, fmt(q.precio), tamPrecio, C.text, 'bold');
  texto(col, flecha(q.cambio) + ' ' + signo(q.cambio), 13, colorCambio(q.cambio), 'semibold');
  return col;
}
function lineaSqueeze(pila, sq, tam, largo) {
  const f = pila.addStack(); f.layoutHorizontally(); f.centerAlignContent(); f.spacing = 5;
  const dot = f.addStack(); dot.size = new Size(tam - 2, tam - 2); dot.cornerRadius = 2;
  dot.backgroundColor = new Color(SQZ_HEX[sq.color]);
  const adx = `ADX ${fmt(sq.adx, 1)} ${sq.adxSube ? '↑' : '↓'}`;
  texto(f, largo ? `${SQZ_NOMBRE[sq.color]}: ${SQZ_TEXTO[sq.color]} · ${adx}` : `${SQZ_NOMBRE[sq.color]} · ${adx}`, tam, C.text);
  return f;
}
// «Comprimido» o «Liberado» y desde cuándo, en una etiqueta negra o blanca
function lineaCompresion(pila, sq, tam, largo) {
  if (sq.velas == null) return;   // una copia guardada por la versión anterior no lo trae
  const f = pila.addStack(); f.layoutHorizontally(); f.centerAlignContent(); f.spacing = 5;
  const c = f.addStack(); c.setPadding(0, 7, 0, 7); c.cornerRadius = 8;
  c.backgroundColor = sq.comprimido ? C.negro : C.blanco;
  if (sq.comprimido) { c.borderWidth = 1; c.borderColor = C.muted; }
  texto(c, sq.comprimido ? 'Comprimido' : 'Liberado', tam, sq.comprimido ? C.blanco : C.negro, 'semibold');
  const n = `${sq.velas} vela${sq.velas === 1 ? '' : 's'}`;
  texto(f, largo ? `desde hace ${n} (${duracion(sq.velas)})` : n, tam, C.text, 'semibold');
}
function cabecera(w, puente, titulo) {
  const f = w.addStack(); f.layoutHorizontally(); f.centerAlignContent(); f.spacing = 5;
  texto(f, titulo, 12, C.muted, 'semibold');
  f.addSpacer();
  const dot = f.addStack(); dot.size = new Size(7, 7); dot.cornerRadius = 3.5; dot.backgroundColor = puente.color;
  texto(f, puente.texto, 11, C.muted);
}

function widgetPequeno(w, s, puente) {
  const f = w.addStack(); f.layoutHorizontally(); f.centerAlignContent(); f.spacing = 4;
  texto(f, 'US100', 12, C.muted, 'semibold'); f.addSpacer();
  const dot = f.addStack(); dot.size = new Size(7, 7); dot.cornerRadius = 3.5; dot.backgroundColor = puente.color;
  w.addSpacer(2);
  texto(w, fmt(s.us100.precio), 24, C.text, 'bold');
  texto(w, flecha(s.us100.cambio) + ' ' + signo(s.us100.cambio), 13, colorCambio(s.us100.cambio), 'semibold');
  w.addSpacer();
  if (s.sqz) {
    w.addImage(dibujoSqueeze(s.sqz.barras.slice(-16), 130, 20)).imageSize = new Size(130, 20);
    w.addSpacer(3);
    lineaSqueeze(w, s.sqz, 11, false);
    w.addSpacer(3);
    lineaCompresion(w, s.sqz, 11, false);
  }
  if (puente.color === C.down) { w.addSpacer(2); texto(w, puente.texto, 10, C.down); }
}

function widgetMediano(w, s, puente) {
  cabecera(w, puente, 'iTraidingPanel');
  const fila = w.addStack(); fila.layoutHorizontally(); fila.spacing = 12;
  activo(fila, 'US100', s.us100, 20); fila.addSpacer();
  activo(fila, 'Oro', s.oro, 20);
  w.addSpacer();
  if (s.sqz) {
    const f = w.addStack(); f.layoutHorizontally(); f.centerAlignContent(); f.spacing = 8;
    texto(f, 'Squeeze 15M', 11, C.muted, 'semibold');
    f.addImage(dibujoSqueeze(s.sqz.barras, 180, 25, s.sqz.circulos)).imageSize = new Size(180, 25);
    w.addSpacer(2);
    const g = w.addStack(); g.layoutHorizontally(); g.centerAlignContent(); g.spacing = 12;
    lineaSqueeze(g, s.sqz, 11, false); lineaCompresion(g, s.sqz, 11, false);
  }
  const ev = s.eventos[0];
  if (ev) { w.addSpacer(2); texto(w, `${diaCorto(ev.t, Date.now())} ${hora(ev.t)} · ${ev.pais} · ${ev.titulo}`, 11, C.muted); }
}

function widgetGrande(w, s, puente) {
  cabecera(w, puente, 'iTraidingPanel');
  w.addSpacer(6);
  const fila = w.addStack(); fila.layoutHorizontally(); fila.spacing = 12;
  activo(fila, 'US100 · FTMO', s.us100, 28); fila.addSpacer();
  activo(fila, 'Oro · FTMO', s.oro, 28);
  w.addSpacer(6);
  w.addImage(dibujoLinea(s.us100.linea, 300, 36, colorCambio(s.us100.cambio))).imageSize = new Size(300, 36);   // el US100 de hoy
  w.addSpacer(8);
  if (s.sqz) {
    texto(w, 'Squeeze + ADX · US100 15M', 12, C.muted, 'semibold');
    w.addSpacer(3);
    w.addImage(dibujoSqueeze(s.sqz.barras, 300, 39, s.sqz.circulos)).imageSize = new Size(300, 39);
    w.addSpacer(5);
    lineaCompresion(w, s.sqz, 12, true);
    w.addSpacer(3);
    lineaSqueeze(w, s.sqz, 12, true);
    const extra = [s.sqz.fuerte && (s.sqz.color === 0 || s.sqz.color === 2) ? `Tendencia ${s.sqz.color === 0 ? 'alcista' : 'bajista'} con ADX` : null,
      textoEvento(s.sqz.evento) || null].filter(Boolean).join(' · ');
    if (extra) texto(w, extra, 11, C.muted);
  }
  w.addSpacer(8);
  texto(w, 'Próximos eventos de alto impacto', 12, C.muted, 'semibold');
  w.addSpacer(3);
  if (!s.eventos.length) texto(w, 'Ninguno a la vista', 12, C.muted);
  s.eventos.slice(0, 4).forEach(ev => {
    const f = w.addStack(); f.layoutHorizontally(); f.spacing = 6;
    texto(f, `${diaCorto(ev.t, Date.now())} ${hora(ev.t)}`, 12, C.text, 'mono');
    texto(f, ev.pais, 12, ev.pais === 'USD' ? C.accent : C.muted, 'semibold');
    texto(f, ev.titulo, 12, C.text);
    f.addSpacer();
    w.addSpacer(2);
  });
  w.addSpacer();
}

// Pantalla de bloqueo (iOS la pinta en un solo color)
function bloqueo(w, s, familia) {
  const q = s.us100;
  if (familia === 'accessoryInline') { w.addText(`US100 ${fmt(q.precio, 0)} ${flecha(q.cambio)}${fmt(Math.abs(q.cambio), 1)}%`); return; }
  if (familia === 'accessoryCircular') {
    w.addAccessoryWidgetBackground = true;
    const t1 = w.addText('US100'); t1.font = Font.semiboldSystemFont(10); t1.centerAlignText();
    const t2 = w.addText(flecha(q.cambio)); t2.font = Font.systemFont(10); t2.centerAlignText();
    const t3 = w.addText(signo(q.cambio).replace(' %', '%')); t3.font = Font.boldSystemFont(12); t3.minimumScaleFactor = 0.6; t3.centerAlignText();
    return;
  }
  const corto = (n) => flecha(n) + fmt(Math.abs(n), 1) + '%';
  const l1 = w.addText(`US100 ${fmt(q.precio, 0)} ${corto(q.cambio)}`); l1.font = Font.semiboldSystemFont(13); l1.minimumScaleFactor = 0.7; l1.lineLimit = 1;
  const l2 = w.addText(`Oro ${fmt(s.oro.precio, 0)} ${corto(s.oro.cambio)}`); l2.font = Font.systemFont(13); l2.minimumScaleFactor = 0.7; l2.lineLimit = 1;
  const l3 = w.addText(s.sqz ? s.sqz.velas == null ? `Squeeze ${SQZ_NOMBRE[s.sqz.color].toLowerCase()}` : `${SQZ_NOMBRE[s.sqz.color]}, ${s.sqz.comprimido ? 'comprimido' : 'liberado'}` : 'Squeeze —'); l3.font = Font.systemFont(13); l3.minimumScaleFactor = 0.7; l3.lineLimit = 1;
}

// ===== Montaje =====
async function crear(familia) {
  const w = new ListWidget();
  w.url = WEB_URL;
  w.refreshAfterDate = new Date(Date.now() + REFRESCO_MIN * 60000);
  const s = await datos();
  const enBloqueo = familia && familia.startsWith('accessory');
  if (!enBloqueo) { w.backgroundColor = C.bg; w.setPadding(14, 14, 14, 14); }
  if (!s) {
    const t = w.addText(enBloqueo ? 'US100 —' : 'No se han podido leer los datos. Lo intento en unos minutos.');
    t.font = Font.systemFont(13); if (!enBloqueo) t.textColor = C.muted;
    return w;
  }
  if (enBloqueo) { bloqueo(w, s, familia); return w; }
  const puente = estadoPuente(s, Date.now());
  if (familia === 'small') widgetPequeno(w, s, puente);
  else if (familia === 'large' || familia === 'extraLarge') widgetGrande(w, s, puente);
  else widgetMediano(w, s, puente);
  return w;
}

const familia = config.widgetFamily || 'medium';
const w = await crear(familia);
if (config.runsInWidget) Script.setWidget(w);
else if (familia === 'small') await w.presentSmall();
else if (familia === 'large') await w.presentLarge();
else await w.presentMedium();
Script.complete();
