"""
Cierre del día por Telegram (lo manda el puente a la hora que elijas, 21:00 si no dices otra cosa).

Junta en un solo mensaje:
  - cada cuenta: resultado del día (cerradas + flotante, desde las 0:00 de Praga como FTMO), las operaciones
    cerradas hoy con su robot, lo que queda abierto y cómo vas con los límites de FTMO;
  - las señales de hoy de tus avisos (las mismas que te habrían llegado), las alineaciones del semáforo
    y la decisión de la primera vela NY;
  - los eventos de alto impacto de mañana.
Solo da forma al texto: los datos los recoge mt5_puente.py.
"""
import datetime as dt
import html

import posiciones as pos
import resumen_semanal as rs
import senales

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
NOMBRE_TIPO = {"ut": "UT Bot", "st": "Supertrend", "ok": "Supertrend_XAU (la opera el robot)",
               "no": "Supertrend_XAU (la descarta)"}
MAX_SENALES = 6                 # por temporalidad; si hay más, se dice cuántas faltan


def barra(fraccion, n=10):
    llenos = max(0, min(n, round(fraccion * n)))
    return "▰" * llenos + "▱" * (n - llenos)


def _hora(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%H:%M")


def bloque_cuenta(f, ops_hoy, inicio_dia):
    """Texto de una cuenta: resultado del día, cerradas, abiertas y límites de FTMO."""
    cab = f"{f.get('icono', '')} <b>Cuenta {html.escape(f.get('nombre', ''))}</b>"
    if not f or f.get("sin_datos"):
        return f"{cab}\nSu MetaTrader está cerrado: no he podido leerla."
    div = f["divisa"]
    lineas = []
    lim = pos.limites_ftmo(f)
    if lim:                                           # como FTMO: equidad de ahora contra el balance a las 0:00
        dia = f["equidad"] - f["ftmo"]["balance_dia"]
        lineas.append(f"{cab} · hoy <b>{pos.dinero(dia, div)}</b> {'🟢' if dia > 0 else '🔴' if dia < 0 else '⚪'}")
    else:
        lineas.append(cab)
    if ops_hoy:
        total = sum(o[8] for o in ops_hoy)
        ganadas = sum(1 for o in ops_hoy if o[8] > 0)
        lineas.append(f"✅ Cerradas: {len(ops_hoy)} ({ganadas} {'ganada' if ganadas == 1 else 'ganadas'}) · "
                      f"<b>{pos.dinero(total, div)}</b>")
        for o in ops_hoy:
            r = f" · {pos.num(o[8] / o[9], 1)} R" if o[9] else ""
            quien = "a mano" if o[2] == "a mano" else html.escape(o[2])
            lineas.append(f"   {'🟢' if o[8] > 0 else '🔴'} {pos.nombre(o[3])} {'compra' if o[4] > 0 else 'venta'} "
                          f"{pos.num(o[5])} · {quien} · {pos.dinero(o[8], div)}{r} <i>({html.escape(o[10])})</i>")
    else:
        lineas.append("✅ Cerradas: ninguna hoy")
    abiertas = f.get("posiciones") or []
    if abiertas:
        lineas.append(f"⏳ Abiertas: {len(abiertas)} · flotante <b>{pos.dinero(f['flotante'], div)}</b>")
        for p in abiertas:
            quien = "" if p["robot"] == "a mano" else f" · {html.escape(p['robot'])}"
            lineas.append(f"   {'🟢' if p['tipo'] == 'compra' else '🔴'} {pos.nombre(p['simbolo'])} {p['tipo']} "
                          f"{pos.num(p['lotes'])}{quien} · {pos.dinero(p['beneficio'], div)}")
    else:
        lineas.append("⏳ Abiertas: ninguna")
    lineas.append(f"💶 Equidad {pos.dinero(f['equidad'], div, False)} · Balance {pos.dinero(f['balance'], div, False)}")
    if lim:
        aviso = lambda u: " ⚠️" if u >= 0.7 else ""
        lineas.append(f"🛡 FTMO {lim['fase']}: hoy quedan {pos.dinero(max(lim['queda_dia'], 0), div, False)}{aviso(lim['usado_dia'])}"
                      f" · en total {pos.dinero(max(lim['queda_max'], 0), div, False)}{aviso(lim['usado_max'])}")
        if lim["objetivo"]:
            frac = max(0.0, lim["ganado"]) / lim["objetivo"]
            lineas.append(f"🎯 Objetivo {barra(frac)} {pos.dinero(lim['ganado'], div)} de "
                          f"{pos.dinero(lim['objetivo'], div, False)}{' · ¡conseguido!' if frac >= 1 else ''}")
    return "\n".join(lineas)


def bloque_senales(datos, avisos, desde):
    """Las señales de hoy de tus avisos (mismo cálculo que los avisos y el resumen semanal)."""
    lineas = []
    for d in datos.values():
        simbolo = d["simbolo"]
        quiero = avisos.get(simbolo)
        if not quiero:
            continue
        for tf in quiero.get("temporalidades", []):
            velas = d["velas"].get(tf) or []
            if len(velas) < 210:
                continue
            todas = [s for s in rs.senales_de_la_semana(simbolo, tf, velas, d["velas"].get("4h"),
                                                        d["desfase_servidor_h"], desde)
                     if s[1] in quiero.get("tipos", [])]
            nombre = f"{senales.NOMBRE.get(simbolo, simbolo)} {senales.NOMBRE_TF[tf]}"
            if not todas:
                lineas.append(f"• {nombre}: ninguna")
                continue
            lineas.append(f"• {nombre}: {len(todas)} {'señal' if len(todas) == 1 else 'señales'}")
            for cierre, tipo, d_, motivo, precio in todas[-MAX_SENALES:]:
                lineas.append(f"   {_hora(cierre)} {'🟢 compra' if d_ > 0 else '🔴 venta'} · {NOMBRE_TIPO.get(tipo, tipo)}"
                              f" · {pos.num(precio)}")
            if len(todas) > MAX_SENALES:
                lineas.append(f"   … y {len(todas) - MAX_SENALES} más antes")
    return lineas


def bloque_pv(e):
    if not e or e.get("fase") == "espera":
        return None
    if e["fase"] == "sin_vela":
        return "🕞 Primera vela NY: hoy no hubo vela de las 9:30 (festivo en EE. UU.)"
    if e["fase"] != "hecha":
        return None
    lado = "COMPRA" if e["dir"] > 0 else "VENTA" if e["dir"] < 0 else "nada"
    if e.get("fuerte"):
        return (f"🕞 Primera vela NY: <b>{lado} fuerte</b> ({pos.num(e['fuerza'])} ATR) · stop {pos.num(e['stop'])}"
                " · el robot la opera")
    return f"🕞 Primera vela NY: {lado.lower()} floja ({pos.num(e['fuerza'])} ATR) · hoy no se operó"


def bloque_rango(datos, hoy):
    """El rango NY de hoy (lo que calcula rango_ny.py), si ya se ha resuelto."""
    e = ((datos or {}).get("us100.json") or {}).get("rango")
    if not e or dt.date.fromtimestamp(e["t0"]) != hoy or e["fase"] not in ("roto", "nada"):
        return None
    if e["fase"] == "nada":
        return "📐 Rango NY: no se rompió · hoy no se operó"
    fin = {"stop": "saltó el stop", "hora": "cerró a su hora"}.get(e["fin"], "en curso")
    return (f"📐 Rango NY: <b>{'COMPRA' if e['dir'] > 0 else 'VENTA'}</b> a las {_hora(e['rompe'])} · stop {pos.num(e['stop'])}"
            f" · {fin} ({pos.num(e['r'], 1).replace('-', '−')} R)")


def bloque_manana(eventos, manana, pais, traducir):
    """Eventos de alto impacto de mañana (horas de España)."""
    if manana.weekday() >= 5:
        return ["😴 Fin de semana: los mercados de CFD están cerrados."]
    lista = []
    for e in eventos:
        try:
            cuando = dt.datetime.fromisoformat(e["date"]).astimezone()
        except (KeyError, ValueError):
            continue
        if e.get("impact") == "High" and cuando.date() == manana:
            bandera = pais.get(e.get("country"), e.get("country", "")).split(" ")[0]
            lista.append((cuando, f"• {cuando:%H:%M} {bandera} {html.escape(traducir(e['title']))}"))
    if lista:
        return [t for _, t in sorted(lista)]
    if manana.weekday() == 0:
        return ["• El calendario de la semana que viene aún no está publicado: míralo mañana con /eventos."]
    return ["• Ninguno de alto impacto. Día tranquilo de noticias."]


def informe(fotos, historial, datos, avisos, alineaciones, pv, eventos, pais, traducir, panel, ahora=None):
    """Mensaje del cierre del día (HTML de Telegram).

    fotos: [foto de cada cuenta] (lista_cuentas) · historial: {id: {"ops": [...]}} o None
    datos: velas del puente · avisos: {símbolo: {tipos, temporalidades}} · alineaciones: [(ts, nombre, 'buy'/'sell')]
    pv: estado de la primera vela NY de hoy (o None) · eventos: calendario de la semana."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    inicio = pos.medianoche_praga(ahora.timestamp())   # el día de FTMO (0:00 en España)
    partes = [f"🌙 <b>Cierre del día</b> · {DIAS[hoy.weekday()]} {hoy.day} de {rs.MESES[hoy.month - 1]}"]

    for f in fotos:
        ops = [o for o in ((historial or {}).get(f.get("id")) or {}).get("ops", []) if o[1] >= inicio]
        partes.append(bloque_cuenta(f, ops, inicio))

    mercado = []
    if datos:
        sen = bloque_senales(datos, avisos, inicio)
        if sen:
            mercado += ["📈 <b>Señales de hoy</b>"] + sen
    if alineaciones:
        mercado.append("🧭 <b>Alineaciones del semáforo</b>")
        mercado += [f"• {_hora(ts)} {'🟢' if v == 'buy' else '🔴'} {html.escape(n)} {'al alza ▲' if v == 'buy' else 'a la baja ▼'}"
                    for ts, n, v in alineaciones]
    linea_pv = bloque_pv(pv)
    if linea_pv:
        mercado.append(linea_pv)
    linea_rg = bloque_rango(datos, hoy)
    if linea_rg:
        mercado.append(linea_rg)
    if mercado:
        partes.append("\n".join(mercado))

    manana = hoy + dt.timedelta(days=1)
    partes.append("\n".join([f"📅 <b>Mañana, {DIAS[manana.weekday()]} {manana.day}</b>"]
                            + bloque_manana(eventos, manana, pais, traducir)))
    partes.append(f"<i>Datos de las {ahora:%H:%M}. Buen descanso 😉</i> · <a href=\"{panel}\">Abrir el panel</a>")
    return "\n\n".join(partes)
