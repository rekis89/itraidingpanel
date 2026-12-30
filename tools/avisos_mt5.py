"""Los avisos que tus MetaTrader mandan al móvil (Squeeze, lector de velas, robots, Vigilante...),
para reenviarlos también a Telegram.

SOLO LEE el registro del terminal (carpeta de datos\\Logs\\AAAAMMDD.log), donde MT5 apunta cada
notificación que manda al móvil («notification '...' sent to ...»). No toca indicadores ni robots:
el móvil los sigue recibiendo igual.
"""
import os
import re
import time
from pathlib import Path

import plantilla as T

# Tipos de aviso: código (el del mensaje fijado de Telegram) -> (nombre, ¿activado por defecto?)
GRUPOS = {
    "sqz": ("Squeeze (giros, cruces y ADX)", True),
    "sqc": ("Squeeze comprimido", True),
    "sql": ("Squeeze liberado", True),
    "pvn": ("Primera vela NY (tu indicador y tu robot)", True),
    "rgn": ("Rango NY (tu robot)", True),
    "vel": ("Lector de velas", True),
    "sen": ("Señales de los robots", True),
    "ges": ("Gestión: break even, trailing, stops y guardián", True),
    "res": ("Entradas y resultados de los robots", False),   # ya te llegan con «Tus operaciones»
    "vig": ("Vigilante", True),
    "otr": ("Otros", True),
}
POR_DEFECTO = [g for g, (_, si) in GRUPOS.items() if si]
VIEJO = 20 * 60          # lo apuntado hace más de 20 min no se manda (p. ej. si el puente estuvo apagado)

# Decisión del día de tu indicador y tu robot PrimeraVelaNY, con el nombre que les pongas en sus parámetros:
# «NY Ind · hoy compra floja en US100.cash (fuerza 0.54 < 1.36 ATR)…», «NY Bot · 2026.12.16: COMPRA floja (fuerza …»
_PVN = re.compile(r" · (?:hoy )?(?:compra|venta|COMPRA|VENTA) (?:FUERTE|floja) en \S+ \(fuerza "
                  r"| · \d{4}\.\d\d\.\d\d: (?:(?:compra|venta|COMPRA|VENTA) floja \(fuerza |hora de entrada pasada sin poder decidir"
                  r"|spread \d+ > \d+: no se opera|el precio ya está más allá del stop|ni el volumen mínimo cabe|margen insuficiente)")
# Tu robot RangoNY, con su nombre de fábrica o por lo de dentro (la rotura y los días que no opera). El guardián va con los demás.
_RGN = re.compile(r"^(?!.*GUARDIÁN FTMO: equity)(?:Rango NY · |.+? · (?:COMPRA|VENTA) \S+ [\d.]+ lotes a [\d.]+ \| rompe |.+? · (?:RG9 )?\d{4}\.\d\d\.\d\d: "
                  r"(?:el rango |sin datos del rango|no se pudo entrar a tiempo))")
_LINEA = re.compile(r"^\S+\t\S+\t(\d\d):(\d\d):(\d\d)\.\d+\tNotifications\tnotification '(.*)' sent to '[^']*'\s*$")


# Los círculos de tu indicador del Squeeze (1.09 o más): «Squeeze COMPRIMIDO: empieza la compresión (histograma verde claro)»,
# «Squeeze LIBERADO tras 15 velas comprimido (histograma …)» y, si en la misma vela cambia el color, uno solo:
# «Squeeze LIBERADO y cambia de color a la vez: ALZA (rojo claro -> rojo oscuro)»
_CIRCULO = re.compile(r" \| Squeeze (COMPRIMIDO|LIBERADO)\b( y cambia de color a la vez)?[^|]* \| vela \d\d:\d\d, cierre ")


def se_manda(g, texto, elegidos):
    """¿Has elegido este aviso? El que junta el círculo y el cambio de color vale también para el Squeeze de siempre
    (si no, apagando los círculos te perderías ese cambio de color)."""
    c = _CIRCULO.search(texto)
    return g in elegidos or bool(c and c[2] and "sqz" in elegidos)


def grupo(texto):
    t = texto.strip()
    c = _CIRCULO.search(t)
    if c:
        return "sqc" if c[1] == "COMPRIMIDO" else "sql"
    # Tu indicador del Squeeze: «<nombre que elijas> US100.cash M15 | Squeeze gira… | vela 14:00, cierre …»
    # (se reconoce por lo de dentro, no por el nombre, que puedes cambiar en sus parámetros)
    if t.startswith("SQZ+ADX") or re.search(r" \| [^|]*Squeeze[^|]* \| vela \d\d:\d\d, cierre ", t) or re.search(r": push de prueba, los avisos llegan bien$", t):
        return "sqz"
    if _RGN.search(t):
        return "rgn"   # antes que la primera vela: algunos avisos (spread, margen...) dicen lo mismo
    if _PVN.search(t):
        return "pvn"   # se reconoce por lo de dentro, no por el nombre (NY Ind, NY Bot…), que puedes cambiar
    if t.startswith("🕯") or "PROMETEDOR" in t or re.search(r"histórico .*azar", t):
        return "vel"
    if t.startswith("VIGILANTE"):
        return "vig"
    if re.match(r"(✅ GANADA|❌ PERDIDA|⚪ BREAK EVEN [+-]|🟢 COMPRA |🔴 VENTA )", t):
        return "res"
    if re.match(r"(🛡|🚀 TRAILING)", t):
        return "ges"
    if re.search(r"SEÑAL|\b(BUY|SELL|COMPRA|VENTA|Long|Short)\b", t):
        return "sen"
    return "otr"


# ---- formato: el texto de cada robot o indicador se lee y se ordena con el formato común (plantilla.py)

_SIM = re.compile(r"\b(US100\.cash|US100|NAS100|USTEC|XAUUSD|BTCUSD|ETHUSD|US30\.cash|US500\.cash|GER40\.cash|EURUSD)\b")
_TF = re.compile(r"\b(M1|M5|M15|M30|H1|H4|D1|W1)\b")
_COMPRA = re.compile(r"\b(COMPRA|BUY|Long|compra)\b")
_VENTA = re.compile(r"\b(VENTA|SELL|Short|venta)\b")
_EMOJIS = re.compile(r"^[^\wÁÉÍÓÚÑ¿¡(+\-−]+")       # emojis y signos del principio


def _limpio(x):
    return _EMOJIS.sub("", x).strip()


def _direccion(t):
    """True (compra), False (venta) o None, según lo que aparezca antes en el texto."""
    c, v = _COMPRA.search(t), _VENTA.search(t)
    if c and (not v or c.start() < v.start()):
        return True
    return False if v else None


def _sujeto(t):
    m = _SIM.search(t)
    return T.activo(m.group(1)) if m else ""


def _cap(x):
    x = x.strip().rstrip(".")
    return x[:1].upper() + x[1:]


def _duracion(n, tf):
    """« (3 h 45 min)»: lo que duran n velas de esa temporalidad."""
    u = {"M": 1, "H": 60, "D": 1440}.get(tf[0])
    if not u:
        return ""
    m = n * u * int(tf[1:])
    return f" ({m} min)" if m < 60 else f" ({m // 60} h{f' {m % 60} min' if m % 60 else ''})"


def _squeeze(t):
    m = re.match(r"^(?P<n>.+?) (?P<s>\S+) (?P<tf>[MHDW]\d+): push de prueba", t)
    if m:
        return T.PRUEBA, T.activo(m["s"]), "Los avisos llegan bien ✅", [("📍", f"{T.esc(m['n'])} en {T.tf(m['tf'])}")], m["n"]
    m = re.match(r"^(?P<n>.+?) (?P<s>\S+) (?P<tf>[MHDW]\d+) \| (?P<q>.+?) \| vela (?P<h>\d\d:\d\d), cierre (?P<c>[\d.]+)"
                 r"(?:, VWAP (?P<v>[\d.]+))?$", t)
    if not m:
        return None
    q, lineas = m["q"], []
    vela = ("🕯️", f"Vela de {T.tf(m['tf'])} recién cerrada · cierre {T.num(m['c'])}")
    c = re.match(r"^Squeeze (COMPRIMIDO|LIBERADO)(?: tras (\d+) velas comprimido| y cambia de color a la vez: (ALZA|BAJA)|: [^(]*)?\s*(?:\(([^)]*)\))?$", q)
    if c:
        comprimido, color = c[1] == "COMPRIMIDO", (c[4] or "").replace("histograma ", "").replace(" -> ", " → ")
        sube = c[3] == "ALZA" if c[3] else None if comprimido or not color else color.startswith("verde")
        lineas.append(vela)
        if c[2]:
            n = int(c[2])
            lineas.append(("⏳", f"Ha estado comprimido {n} vela{'' if n == 1 else 's'}{_duracion(n, m['tf'])}"))
        if color:
            lineas.append(("🎨", ("Cambia de color: " if c[3] else "Histograma ") + T.esc(color)))
        lineas.append(("💡", "El precio se aprieta: puede venir un movimiento fuerte, aún sin saber hacia dónde." if comprimido
                       else "Sale de la compresión: el precio vuelve a moverse con holgura."))
        titulo = f"Squeeze {c[1]}" + (f" y cambia de color, {'al ALZA' if sube else 'a la BAJA'}" if c[3] else "") + f" {T.punto(sube)}"
        return T.SQUEEZE, T.activo(m["s"]), titulo, lineas, m["n"]
    sube = True if re.search(r"ALZA|POSITIVO|ALCISTA|ENCIMA", q) else False if re.search(r"BAJA|NEGATIVO|BAJISTA|DEBAJO|RECHAZO", q) else None
    par = re.search(r"\s*\(([^)]*)\)\s*$", q)
    if par:
        q = q[:par.start()]
    adx = re.match(r"ADX ([\d.]+) subiendo: (.+?)(?: alineada con el Squeeze)?$", q)
    if adx:
        q = adx[2]
        lineas.append(("📶", f"ADX {T.num(adx[1])} subiendo" + (f", a favor del Squeeze ({T.esc(par[1])})" if par else "")))
    elif par:
        colores = re.search(r"rojo|verde", par[1])
        lineas.append(("🎨", T.esc(par[1].replace(" -> ", " → "))) if colores else ("💡", T.esc(_cap(par[1])) + "."))
    vwap = m["v"] is not None or m["n"].upper().startswith("VWAP")
    cierre = f"cierre {T.num(m['c'])}" + (f" · VWAP {T.num(m['v'])}" if m["v"] else "")
    lineas.insert(0, ("🕯️", f"Vela de {T.tf(m['tf'])} recién cerrada · {cierre}"))
    titulo = f"{T.esc(_cap(q.replace(' -> ', ' → ')))} {T.punto(sube)}"
    return (T.VWAP if vwap else T.SQUEEZE), T.activo(m["s"]), titulo, lineas, m["n"]


def _lector(t):
    m = (re.match(r"^🕯\S*\s*(?P<n>.+?) · (?P<s>\S+) (?P<tf>[MHDW]\d+) (?P<p>.+?)\s*\((?P<d>[a-z]+)\) (?P<tier>.+?)"
                  r"(?: histórico (?P<h>[\d.]+)% vs (?P<b>[\d.]+)% azar)?$", t)
         or re.match(r"^(?P<n>)(?P<s>\S+) (?P<tf>[MHDW]\d+): (?P<p>.+?)\s*\((?P<d>[a-z]+)\) · (?P<tier>.+?)"
                     r"(?: · histórico (?P<h>[\d.]+)% vs (?P<b>[\d.]+)% azar)?$", t))
    if not m:
        return None
    patron = m["p"] if m["d"] in m["p"].lower() else f"{m['p']} {m['d']}"
    sube = True if m["d"] == "alcista" else False if m["d"] == "bajista" else None
    lineas = [("⏱️", f"Vela de {T.tf(m['tf'])} recién cerrada"), ("🏅", f"Fiabilidad: {T.esc(m['tier'])}")]
    if m["h"]:
        lineas.append(("🎲", f"Ha acertado el {T.num(m['h'])} % de las veces (al azar, el {T.num(m['b'])} %)"))
    return T.LECTOR, T.activo(m["s"]), f"{T.esc(patron)} {T.punto(sube)}", lineas, m["n"] or "Lector de velas"


def _primera_vela(t):
    n, _, resto = t.partition(" · ")
    if not resto:
        return None
    resto = re.sub(r"^(?:PV5 )?(?:\d{4}\.\d\d\.\d\d: )?(?:hoy )?", "", resto)
    m = re.match(r"(?P<d>compra|venta|COMPRA|VENTA) (?P<f>FUERTE|floja)(?: en \S+)? \(fuerza (?P<fz>[\d.]+)(?: < (?P<min>[\d.]+))? ATR\)"
                 r"(?P<resto>.*)$", resto)
    if m and m["f"] == "floja":
        return (T.PRIMERA_VELA, "US100", f"Primera vela: {m['d'].lower()} floja ⚪",
                [("💤", f"Hoy no se opera: fuerza {T.num(m['fz'])} ATR y necesita {T.num(m['min'] or '?')}")], n)
    if m:
        lineas = [("💪", f"Señal fuerte (fuerza {T.num(m['fz'])} ATR): el robot entra ahora")]
        c = re.search(r"Cierre ([\d.]+) \| stop ([\d.]+) \((\d+) puntos\)", m["resto"])
        if c:
            lineas += [("🕯️", f"Cierre de la vela {T.num(c[1])}"), ("🛑", f"Stop {T.num(c[2])} ({c[3]} puntos)")]
        h = re.search(r"cierra a las (\d\d:\d\d)", m["resto"])
        if h:
            lineas.append(("⏰", f"Cierra la operación a las {h[1]}"))
        compra = m["d"].lower() == "compra"
        return T.PRIMERA_VELA, "US100", f"Primera vela: {T.lado(compra, m['d'].upper() + ' fuerte')}", lineas, n
    return T.PRIMERA_VELA, "US100", "Primera vela: hoy no se opera ⚪", [("⚠️", T.esc(_cap(resto)))], n


def _rango(t):
    """Los días que tu robot RangoNY no opera (la entrada y el cierre los lee _operacion)."""
    n, _, resto = t.partition(" · ")
    m = re.match(r"^(?:RG9 )?(?:\d{4}\.\d\d\.\d\d(?: (?P<d>COMPRA|VENTA))?: )(?P<x>.+)$", resto)
    if not m:
        return None
    x = re.sub(r":? (?:hoy )?no se opera$|, hoy no se opera$", "", m["x"])
    x = re.sub(r"(\d\d:\d\d):\d\d \(", r"\1 del servidor (", x)
    x = re.sub(r"\d{4,}\.\d+", lambda y: T.num(y[0]), x)
    return T.RANGO, "US100", "Rango NY: hoy no se opera ⚪", [("⚠️", T.esc(_cap((f"{m['d']}: " if m["d"] else "") + x)))], n


def _senal(t):
    compra = _direccion(t)
    if compra is None:
        return None
    no_op = bool(re.search(r"NO OPERADA|DESCARTADA|\(descartada\)", t))
    nombre = re.search(r"⏰ (?:\d\d/\d\d )?\d\d:\d\d · (.+)$", t) or re.search(r"(?:NO OPERADA|DESCARTADA) · (.+?) (?:COMPRA|VENTA)\b", t)
    if nombre:
        nombre = nombre[1]
    else:
        inicio = min([x.start() for x in (_SIM.search(t), _COMPRA.search(t), _VENTA.search(t)) if x])
        nombre = _limpio(t[:inicio]).rstrip(" ·|")
    nombre = re.sub(r"^SEÑAL (?:NO OPERADA|DESCARTADA|DE COMPRA|DE VENTA)\W*", "", nombre).strip() or "UT Bot"
    marco = re.search(_SIM.pattern + r"\s+(M1|M5|M15|M30|H1|H4|D1|W1)\b", t)      # el que va justo detrás del símbolo
    lineas = [("📍", T.esc(nombre) + (f" · vela de {T.tf(marco[2])} recién cerrada" if marco else ""))]
    precio = re.search(r"(Cierre de vela:|cierre|entrada aprox\.)\s*([\d.,]+\d)", t)
    if precio:
        lineas.append(("💵", f"{'Entrada aprox.' if 'entrada' in precio[1] else 'Precio'} {T.num(precio[2])}"))
    if re.search(r"Stop: omitido", t):
        lineas.append(("🛑", "Sin stop (señal sin operación)"))
    else:
        sl = re.search(r"(?:Stop:|SL)\s*([\d.,]+\d)(?:\s*\(([^)]*)\))?", t)
        if sl:
            nota = (sl[2] or "").replace("limitado_max", "limitado al máximo").replace("_", " ")
            lineas.append(("🛑", f"Stop {T.num(sl[1])}" + (f" · {T.esc(nota)}" if nota else "")))
    tp = re.search(r"TP ([\d.,]+) R:? ([\d.,]+\d)", t)
    if tp:
        lineas.append(("🎯", f"Objetivo {T.num(tp[2])} ({T.num(tp[1])} R)"))
    motivo = re.search(r"Motivo: (.+)$", t) or re.search(r"ℹ\S*\s*(.+?)\s*El robot no abrirá esta operación", t)
    if no_op:
        lineas.append(("💡", f"El robot no la opera{': ' + T.esc(motivo[1].rstrip('.')) if motivo else ''}."))
        return T.NO_OPERADA, _sujeto(t), f"{T.lado(compra)} que el robot no opera", lineas, nombre
    return T.SENAL, _sujeto(t), f"Señal de {T.lado(compra)}", lineas, nombre


def _operacion(t):
    m = re.match(r"^(?:🟢|🔴)?\s*(?P<d>COMPRA|VENTA) (?P<s>\S+) · (?P<n>.+?) 💵 Entrada: (?P<e>\S+) 🛑 Stop: (?P<sl>\S+)"
                 r"(?: \((?P<r>[^)]*)\))?(?: 🚀 Objetivo: (?P<tp>\S+))?(?: 📦 (?P<l>\S+) lotes(?: · riesgo (?P<pct>.+?))?)?"
                 r"(?: ⏰ .+)?$", t)
    if m:
        riesgo = " · arriesga " + T.esc(m["r"].lstrip("-−")) + (f" ({T.esc(m['pct'].strip())})" if m["pct"] else "") if m["r"] else ""
        lineas = [("💵", f"Entrada {m['e']}" + (f" · 📦 {m['l']} lotes" if m["l"] else "")), ("🛑", f"Stop {m['sl']}{riesgo}")]
        if m["tp"]:
            lineas.append(("🎯", f"Objetivo {m['tp']}"))
        return T.ABIERTA, T.activo(m["s"]), f"{T.lado(m['d'] == 'COMPRA')} abierta", lineas, m["n"]
    m = re.match(r"^(?:✅|❌|⚪)?\s*(?P<q>GANADA|PERDIDA|BREAK EVEN) (?P<eur>\S+ €) \((?P<r>\S+) R\) · (?P<n>.+?) (?:📉|📈)\s*"
                 r"(?P<d>COMPRA|VENTA) (?P<s>\S+) (?P<a>\S+) → (?P<b>\S+)(?: 📝 Motivo: (?P<mot>.+?))?(?: 💰 Balance: (?P<bal>.+))?$", t)
    if m:
        emoji = {"GANADA": T.GANADA, "PERDIDA": T.PERDIDA}.get(m["q"], T.A_CERO)
        lineas = [(T.punto(m["d"] == "COMPRA"), f"{m['d']} · {m['a']} → {m['b']} · {T.num(m['r'])} R")]
        if m["mot"]:
            lineas.append(("📝", f"Motivo: {T.esc(m['mot'])}"))
        if m["bal"]:
            lineas.append(("💰", f"Balance {T.esc(m['bal'])}"))
        return emoji, T.activo(m["s"]), f"{m['q']} {T.num(m['eur'])}", lineas, m["n"]
    m = re.match(r"^(?P<n>.+?) · (?:PV5 |RG9 )?CIERRE (?:\d{4}\.\d\d\.\d\d )?(?:\d\d:\d\d )?(?P<s>\S+) \| (?P<mot>[^|]+) \| "
                 r"(?P<eur>[+-][\d.]+) EUR \| R=(?P<r>[+-][\d.]+)$", t)
    if m:
        v = float(m["eur"])
        emoji, que = (T.GANADA, "GANADA") if v > 0 else (T.PERDIDA, "PERDIDA") if v < 0 else (T.A_CERO, "A CERO")
        return (emoji, T.activo(m["s"]), f"{que} {'+' if v > 0 else ''}{T.num(v)} €",
                [("📝", f"Motivo: {T.esc(_MOTIVO.get(m['mot'].strip(), m['mot'].strip()))} · {T.num(m['r'])} R")], m["n"])
    m = re.match(r"^(?P<n>.+?) · (?:PV5 |RG9 )?(?P<d>COMPRA|VENTA) (?P<s>\S+) (?P<l>[\d.]+) lotes a (?P<e>[\d.]+)(?: \| rompe (?P<rompe>[\d.]+))? \| stop (?P<sl>[\d.]+) "
                 r"\((?P<pts>\d+) puntos, (?P<eur>[\d.]+) EUR\)(?: \| fuerza (?P<fz>[\d.]+) ATR| \| rango [\d.]+ puntos)?$", t)
    if m:
        return (T.ABIERTA, T.activo(m["s"]), f"{T.lado(m['d'] == 'COMPRA')} abierta",
                [("💵", f"Entrada {T.num(m['e'])} · 📦 {T.num(m['l'])} lotes"),
                 ("🛑", f"Stop {T.num(m['sl'])} · {m['pts']} puntos · arriesga {T.num(m['eur'])} €")], m["n"])
    return None


_MOTIVO = {"hora": "hora de salida", "stop": "stop loss", "objetivo": "objetivo alcanzado"}


def _gestion(t):
    m = re.match(r"^\S*\s*(?P<q>BREAK EVEN|TRAILING activado|STOP COLOCADO|OPERACIÓN MANUAL DETECTADA|GUARDIÁN FTMO) · (?P<r>.+)$", t)
    if not m:
        m2 = re.match(r"^(?P<n>.+?) · (?:PV5 )?GUARDIÁN FTMO: equity ([\d.]+) <= suelo (diario|total) ([\d.]+)\. (.+)$", t)
        if m2:
            return (T.FTMO, "Guardián FTMO", f"{_cap(m2[5])} 🔴",
                    [("📉", f"Equidad {T.num(m2[2])} € (suelo {m2[3]} {T.num(m2[4])} €)")], m2["n"])
        return None
    q, r = m["q"], m["r"]
    if q == "GUARDIÁN FTMO":
        g = re.match(r"^(?P<n>.+?) 🔒 (?P<b>Bloqueo [^E]+?) Equity (?P<eq>\S+ €?) \((?P<suelo>[^)]*)\) (?P<x>.+)$", r)
        if not g:
            return T.FTMO, "Guardián FTMO", "Bloqueo 🔴", [("💡", T.esc(r))], ""
        return (T.FTMO, "Guardián FTMO", f"{T.esc(g['b'].strip())} 🔴",
                [("📉", f"Equidad {T.esc(g['eq'])} ({T.esc(g['suelo'])})"), ("💡", T.esc(g["x"]))], g["n"])
    d = re.search(r"\b(COMPRA|VENTA)\b", r)
    if not d:
        return None
    nombre, despues = r[:d.start()].strip(), r[d.end():].strip()
    s = _SIM.search(despues)
    sujeto = T.activo(s[1]) if s else ""
    despues = despues[s.end():].lstrip(" :") if s else despues
    explicacion = re.search(r"\s((?:Esta|El|La|Se) .+)$", despues)
    dato = despues[:explicacion.start()] if explicacion else despues
    lineas = []
    if q == "BREAK EVEN":
        lineas.append(("🛑", T.esc(_cap(dato))))
    elif q == "TRAILING activado":
        lineas.append(("📈", T.esc(_cap(dato))))
    elif q == "STOP COLOCADO":
        lineas.append(("🛑", T.esc(_cap(re.sub(r"^manual:\s*", "", dato)))))
    else:
        e = re.match(r"@ (\S+) Stop: (\S+?)\.?$", dato.strip())
        lineas += [("💵", f"Entrada {e[1]}"), ("🛑", f"Stop {e[2]}")] if e else [("📍", T.esc(dato))]
    if explicacion:
        lineas.append(("💡", T.esc(explicacion[1])))
    titulo = {"BREAK EVEN": "Break even", "TRAILING activado": "Trailing activado", "STOP COLOCADO": "Stop colocado",
              "OPERACIÓN MANUAL DETECTADA": "Operación manual detectada"}[q]
    return (T.TRAILING if q.startswith("TRAILING") else T.GESTION), sujeto, f"{titulo} en la {T.lado(d[1] == 'COMPRA')}", lineas, nombre


def _vigilante(t):
    m = re.match(r"^VIGILANTE(?: (?P<q>OK|AVISO|DETENIDO))? · (?P<r>.+)$", t)
    if not m:
        return None
    q, r = m["q"], m["r"]
    ini = re.match(r"^(?P<n>.+?) iniciado\. Vigila: (?P<l>.+)$", r)
    if ini:
        robots = [x.split("@") for x in ini["l"].split(",") if x.strip()]
        lista = ", ".join(f"{T.esc(x[0])} ({T.activo(x[1])})" if len(x) > 1 else T.esc(x[0]) for x in robots)
        return T.VIGILANTE, "", "Vigilante en marcha ✅", [("🤖", f"Vigila {len(robots)} robots: {lista}")], f"Vigilante ({ini['n']})"
    if q == "OK":
        o = re.match(r"^(?P<n>.+?) (?P<t>Todo [^:]+): (?:.+? \| )?conexión (?P<c>\S+) \| trading algorítmico (?P<a>\S+) \| robots (?P<r>\S+)$", r)
        if o:
            return (T.VIGILANTE, "", f"{_cap(o['t'])} ✅",
                    [("📶", f"Conexión {o['c']} · ⚙️ Algo Trading {o['a']} · 🤖 Robots {o['r']}")], f"Vigilante ({o['n']})")
    if q == "AVISO":
        n, _, resto = r.partition(" - ")
        problemas = [_SIM.sub(lambda x: f"({T.activo(x[1])})", p.strip()) for p in resto.split(" - ") if p.strip()]
        return (T.VIGILANTE, "", "Algo no va bien 🔴", [("⚠️", T.esc(x)) for x in problemas] or [("⚠️", T.esc(r))],
                f"Vigilante ({n.strip()})")
    if q == "DETENIDO":
        d = re.match(r"^(?P<n>.+?) (?P<w>(?:se ha|MetaTrader|El|La|Se).+?)\. Los robots pueden no estar funcionando\.?$", r)
        if d:
            return (T.VIGILANTE, "", "Vigilante detenido 🔴",
                    [("⚠️", T.esc(_cap(d["w"]))), ("💡", "Los robots pueden no estar funcionando.")], f"Vigilante ({d['n']})")
    return None


def _otro(t):
    if t.startswith("Test message from "):
        return T.PRUEBA, "MT5", "Mensaje de prueba de MetaTrader ✅", [("💡", "Las notificaciones de este MT5 llegan bien.")], ""
    trozos = [x.strip() for x in re.split(r"\s+(?=💵|🛑|📦|⏰|📍|📝|💰|🚀|🔒|📉|📈|ℹ)|\s+\|\s+", t) if x.strip()]
    titulo, _, resto = trozos[0].partition(" · ")
    lineas = ([("📍", T.esc(resto))] if resto else []) + [T.esc(x) for x in trozos[1:]]
    return T.OTRO, _sujeto(t), T.esc(_limpio(titulo) or titulo), lineas, ""


_LECTORES = {"sqz": [_squeeze], "sqc": [_squeeze], "sql": [_squeeze], "pvn": [_primera_vela], "rgn": [_rango, _operacion], "vel": [_lector], "sen": [_operacion, _senal, _squeeze],
             "res": [_operacion], "ges": [_gestion], "vig": [_vigilante]}


def formato(texto, cuenta, hora, g=None):
    """Mensaje para Telegram (HTML) con el formato común: se lee el texto del robot o indicador y se ordena
    (emoji del tipo · activo · qué pasa, los datos y, al pie, de qué cuenta viene, quién lo dice y a qué hora)."""
    t = " ".join(texto.replace(" -> ", " → ").split())
    g = g or grupo(t)
    for leer in _LECTORES.get(g, []) + [_squeeze, _operacion, _gestion, _senal, _otro]:
        try:
            r = leer(t)
        except Exception:
            r = None
        if r:
            emoji, sujeto, titulo, lineas, fuente = r
            if not sujeto:
                sujeto = f"Cuenta {cuenta.get('nombre', '')}" if emoji == T.VIGILANTE else "MT5"
            return T.mensaje(emoji, sujeto, titulo, lineas, T.cuenta(cuenta), fuente, hora)
    return T.mensaje(T.OTRO, "", T.esc(t), [], T.cuenta(cuenta), "", hora)


def carpeta_datos(terminal):
    """La carpeta de datos de ese MT5 (%APPDATA%\\MetaQuotes\\Terminal\\<código>), buscando su origin.txt."""
    instalado = str(Path(terminal).parent).lower().rstrip("\\")
    base = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal"
    for d in base.glob("*"):
        try:
            origen = (d / "origin.txt").read_bytes().decode("utf-16").strip().lstrip("﻿").lower().rstrip("\\")
        except Exception:
            continue
        if origen == instalado:
            return d
    portable = Path(terminal).parent            # MT5 instalado en modo portátil: los datos están junto al programa
    return portable if (portable / "Logs").is_dir() else None


def _leer(archivo, desde):
    """Las líneas completas desde la posición «desde» (bytes) y hasta dónde se leyó. El registro va en UTF-16."""
    with open(archivo, "rb") as f:
        f.seek(desde)
        datos = f.read()
    corte = len(datos)
    while True:                                   # último salto de línea completo (en posición par: UTF-16)
        corte = datos.rfind(b"\n\x00", 0, corte)
        if corte < 0 or corte % 2 == 0:
            break
    if corte < 0:
        return [], desde
    trozo = datos[:corte + 2]
    texto = trozo.decode("utf-16-le", errors="replace").lstrip("﻿")
    return texto.splitlines(), desde + len(trozo)


def nuevos(estado, cuenta, carpeta, ahora=None):
    """Avisos apuntados desde la última mirada: [(grupo, texto, "HH:MM")]. «estado» guarda por dónde va cada cuenta.
    La primera vez empieza por el final (no manda lo de antes)."""
    ahora = ahora or time.time()
    hoy = time.strftime("%Y%m%d", time.localtime(ahora))
    st = estado.get(cuenta["id"])
    archivo = lambda dia: Path(carpeta) / "Logs" / f"{dia}.log"
    if st is None:
        f = archivo(hoy)
        estado[cuenta["id"]] = {"dia": hoy, "pos": f.stat().st_size if f.exists() else 0}
        return []
    lineas = []
    if st["dia"] != hoy:                          # cambio de día: lo que quedase del anterior y se empieza el nuevo
        if archivo(st["dia"]).exists():
            lineas += [(st["dia"], l) for l in _leer(archivo(st["dia"]), st["pos"])[0]]
        st.update(dia=hoy, pos=0)
    f = archivo(hoy)
    if f.exists():
        if f.stat().st_size < st["pos"]:          # el archivo es otro (más corto): desde el principio
            st["pos"] = 0
        leidas, st["pos"] = _leer(f, st["pos"])
        lineas += [(hoy, l) for l in leidas]
    avisos = []
    for dia, l in lineas:
        m = _LINEA.match(l)
        if not m:
            continue
        hh, mm, ss, texto = m.groups()
        cuando = time.mktime(time.strptime(f"{dia} {hh}:{mm}:{ss}", "%Y%m%d %H:%M:%S"))
        if ahora - cuando > VIEJO:
            continue
        avisos.append((grupo(texto), texto, f"{hh}:{mm}"))
    return avisos
