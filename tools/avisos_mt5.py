"""Los avisos que tus MetaTrader mandan al móvil (Squeeze, lector de velas, robots, Vigilante...),
para reenviarlos también a Telegram.

SOLO LEE el registro del terminal (carpeta de datos\\Logs\\AAAAMMDD.log), donde MT5 apunta cada
notificación que manda al móvil («notification '...' sent to ...»). No toca indicadores ni robots:
el móvil los sigue recibiendo igual.
"""
import html
import os
import re
import time
from pathlib import Path

# Tipos de aviso: código (el del mensaje fijado de Telegram) -> (nombre, ¿activado por defecto?)
GRUPOS = {
    "sqz": ("Squeeze (SQZ+ADX)", True),
    "pvn": ("Primera vela NY (tu indicador y tu robot)", True),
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
_LINEA = re.compile(r"^\S+\t\S+\t(\d\d):(\d\d):(\d\d)\.\d+\tNotifications\tnotification '(.*)' sent to '[^']*'\s*$")


def grupo(texto):
    t = texto.strip()
    # Tu indicador del Squeeze: «<nombre que elijas> US100.cash M15 | Squeeze gira… | vela 14:00, cierre …»
    # (se reconoce por lo de dentro, no por el nombre, que puedes cambiar en sus parámetros)
    if t.startswith("SQZ+ADX") or re.search(r" \| [^|]*Squeeze[^|]* \| vela \d\d:\d\d, cierre ", t) or re.search(r": push de prueba, los avisos llegan bien$", t):
        return "sqz"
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


# Los robots lo mandan en una sola línea: se parte antes de cada dato para leerlo mejor en Telegram
_PARTIR = re.compile(r"\s+(?=💵|🛑|📦|⏰|📍|📝|💰|🚀 Objetivo|🔒|📉|📈|ℹ)|\s+\|\s+")


def formato(texto, cuenta, hora):
    """Mensaje para Telegram (HTML): la primera parte en negrita y, al pie, de qué MetaTrader viene y cuándo."""
    texto = texto.strip().replace(" -> ", " → ")
    trozos = [x.strip() for x in _PARTIR.split(texto) if x.strip()] or [texto]
    if len(trozos) == 1 and " · " in texto:      # todo en una línea: el título (hasta el primer «·») aparte
        trozos = texto.split(" · ", 1)
    trozos = [html.escape(x, quote=False) for x in trozos]
    trozos[0] = f"<b>{trozos[0]}</b>"
    return "\n".join(trozos) + f"\n<i>📲 Aviso de tu MT5 · {cuenta['icono']} {cuenta['nombre']} · {hora}</i>"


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
