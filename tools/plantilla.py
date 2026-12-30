"""Formato común de TODOS los avisos de Telegram, para que se lean igual vengan de donde vengan.

    ⚡ US100 · Señal de COMPRA 🟢          ← 1. emoji del tipo de aviso · activo · qué pasa (en negrita)
    📍 UT Bot en 15M                       ← 2. los datos, uno por línea y cada uno con su emoji
    💵 Precio 27.015,53
    🛑 Stop 26.900,00 · a 115 puntos
    💡 Qué significa o qué hacer            ← 3. la explicación, si hace falta
    🤖 Robots · IK Bot · 08:30             ← 4. pie (en cursiva): cuenta o de dónde sale · quién lo dice · hora

El emoji del principio dice qué tipo de aviso es (la lista, en LEYENDA); 🟢 / 🔴 al final del título, hacia dónde.
"""
import datetime as dt
import html
import re

# Emoji de cada tipo de aviso (el primero del mensaje)
SENAL, NO_OPERADA, SEMAFORO, ZONA, SQUEEZE, VWAP, LECTOR, PRIMERA_VELA, RANGO = "⚡", "⏸️", "🚦", "🧱", "🌀", "🟣", "🕯️", "🗽", "📐"
ABIERTA, GANADA, PERDIDA, A_CERO, PARCIAL = "📥", "✅", "❌", "⚖️", "✂️"
GESTION, TRAILING, FTMO, OBJETIVO = "🛡️", "🚀", "🚨", "🏆"
NOTICIA, VIGILANTE, PUENTE, PRUEBA, OTRO = "📰", "👁️", "🔌", "🔔", "📲"
GEMINI, PAUSA, ORDEN = "🧠", "⏯️", "🛒"

LEYENDA = [
    (SENAL, "Señal de compra o venta (robots, indicadores y panel)"),
    (NO_OPERADA, "Señal que el robot no opera"),
    (SEMAFORO, "Semáforo: un activo pasa a compra o venta, o se alinea"),
    (ZONA, "Zona clave de soporte o resistencia"),
    (SQUEEZE, "Squeeze (SQZ+ADX)"),
    (VWAP, "VWAP"),
    (LECTOR, "Lector de velas"),
    (PRIMERA_VELA, "Primera vela NY"),
    (RANGO, "Rango NY"),
    (ABIERTA, "Operación abierta"),
    (f"{GANADA} {PERDIDA} {A_CERO}", "Operación cerrada: ganada, perdida o a cero"),
    (PARCIAL, "Cierre parcial"),
    (GESTION, "Gestión: break even, stop puesto, operación manual detectada"),
    (TRAILING, "Trailing activado"),
    (FTMO, "Límites de FTMO y guardián"),
    (OBJETIVO, "Objetivo de FTMO alcanzado"),
    (NOTICIA, "Noticia de alto impacto"),
    (VIGILANTE, "Vigilante de los robots"),
    (PUENTE, "El puente o MT5 dejan de funcionar (o vuelven)"),
    (GEMINI, "Análisis con Gemini (cuando falla)"),
    (PAUSA, "Fin de la pausa de los avisos"),
    (ORDEN, "Orden de compra o venta desde la web"),
    (PRUEBA, "Mensaje de prueba"),
    (OTRO, "Otros avisos de tus MT5"),
]

# De dónde sale el aviso (primer dato del pie)
PANEL_ORIGEN = "📊 Panel"
PUENTE_ORIGEN = "🖥️ Puente"
NUBE_ORIGEN = "☁️ Vigilancia en la nube"

ACTIVOS = {"US100.cash": "US100", "US100": "US100", "NAS100": "US100", "USTEC": "US100", "XAUUSD": "Oro",
           "BTCUSD": "Bitcoin", "BTCUSDT": "Bitcoin", "ETHUSD": "Ethereum", "US30.cash": "US30", "US500.cash": "US500",
           "GER40.cash": "DAX", "EURUSD": "EUR/USD"}
TFS = {"M1": "1M", "M5": "5M", "M15": "15M", "M30": "30M", "H1": "1H", "H4": "4H", "D1": "D", "W1": "S", "MN1": "Mes"}


def esc(x):
    return html.escape(str(x), quote=False)


def activo(simbolo):
    """«US100.cash» -> «US100», «XAUUSD» -> «Oro»."""
    s = str(simbolo).strip()
    return ACTIVOS.get(s) or ACTIVOS.get(s.split(".")[0]) or s


def tf(nombre):
    """«M15» -> «15M» (lo que ya viene como «15M» se queda igual)."""
    return TFS.get(nombre, nombre)


def lado(compra, palabra=None):
    """«COMPRA 🟢» / «VENTA 🔴» (o la palabra que se dé, con el punto del color). compra=None -> «⚪»."""
    if compra is None:
        return f"{palabra} ⚪" if palabra else "⚪"
    return f"{palabra or ('COMPRA' if compra else 'VENTA')} {'🟢' if compra else '🔴'}"


def punto(compra):
    return "⚪" if compra is None else "🟢" if compra else "🔴"


def num(x, dec=2):
    """Número a la española: 27015.5 -> «27.015,50». Un texto que ya viene a la española se deja igual."""
    if isinstance(x, str):
        s = x.strip()
        if "," in s or not re.fullmatch(r"[+-]?\d+(\.\d+)?", s):
            return "−" + s[1:] if s.startswith("-") else s
        dec = len(s.split(".")[1]) if "." in s else 0
        mas = s.startswith("+")
        x = float(s)
    else:
        mas = False
    t = f"{abs(x):,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if x < 0 else "+" if mas and x > 0 else "") + t


def hora(cuando=None):
    """«HH:MM» de un instante (segundos), de un texto ya hecho, o de ahora."""
    if isinstance(cuando, str):
        return cuando
    d = dt.datetime.fromtimestamp(cuando) if cuando else dt.datetime.now()
    return f"{d:%H:%M}" if d.date() == dt.date.today() else f"{d:%d/%m %H:%M}"


def mensaje(emoji, sujeto, titulo, lineas=(), origen="", fuente="", cuando=None, enlace=None):
    """El aviso en HTML de Telegram.
    lineas: textos en HTML ya escapado o (emoji, texto en HTML); las vacías se saltan.
    origen: cuenta o sitio de donde sale («🤖 Robots», «📊 Panel»...); fuente: quién lo dice (robot, indicador...).
    enlace: dirección del panel para añadir «👀 Revisa el gráfico antes de operar»."""
    out = [f"{emoji} <b>{esc(sujeto)} · {titulo}</b>" if sujeto else f"{emoji} <b>{titulo}</b>"]
    for l in lineas:
        if isinstance(l, tuple):
            if l[1]:
                out.append(f"{l[0]} {l[1]}")
        elif l:
            out.append(l)
    if enlace:
        out.append(f'👀 <a href="{esc(enlace)}">Revisa el gráfico</a> antes de operar')
    pie = " · ".join(x for x in (origen, esc(fuente) if fuente else "", hora(cuando)) if x)
    out.append(f"<i>{pie}</i>")
    return "\n".join(out)


def cuenta(c):
    """Pie de una de tus cuentas: «🤖 Robots», «✋ Manual»."""
    return f"{c.get('icono', '')} {esc(c.get('nombre', ''))}".strip()


def plano(texto):
    """El aviso sin formato, en una línea (para el registro del puente)."""
    t = re.sub(r"<[^>]+>", "", texto.splitlines()[0])
    return html.unescape(t)
