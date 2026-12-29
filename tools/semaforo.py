"""
El semáforo del panel, calculado en tu ordenador (para los avisos de alineación por Telegram).

Misma cuenta que analyze() de index.html, con las mismas velas (las últimas 300 cerradas):
  - US100 y bitcoin: UT Bot v4 (3.5, 12) + Supertrend (10, 3)
  - Oro:             tu Supertrend_XAU (16, 3) + su filtro H4 (Supertrend 10, 3)
  - Todos:           RSI 14 (<30 suma, >70 resta), MACD 12/26/9, EMA 50 contra EMA 200 y precio contra EMA 20
Cada uno suma +1, resta 1 o nada. Total de -6 a +6: +3 o más es COMPRA, -3 o menos es VENTA, si no, NEUTRAL.

Un activo está ALINEADO cuando todas las temporalidades elegidas dan COMPRA, o todas VENTA.
Solo usa la biblioteca estándar de Python.
"""
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import senales

UMBRAL = 3
MAX_PUNTOS = 6
TFS = ["15m", "1h", "4h", "1d"]                 # las del semáforo del panel
BINANCE = "https://data-api.binance.vision/api/v3/klines"

# Los activos del semáforo que puede calcular el puente (Nasdaq QQQ y oro de Twelve Data necesitan la clave del navegador)
ACTIVOS = {
    "us100":  {"nombre": "US100",         "fuente": "mt5",     "archivo": "us100.json",  "sistema": "clasico"},
    "gold":   {"nombre": "Oro",           "fuente": "mt5",     "archivo": "xauusd.json", "sistema": "xau"},
    "btc":    {"nombre": "Bitcoin",       "fuente": "binance", "simbolo": "BTCUSDT",     "sistema": "clasico"},
    "btceur": {"nombre": "Bitcoin (EUR)", "fuente": "binance", "simbolo": "BTCEUR",      "sistema": "clasico"},
}


# ---- indicadores (los mismos pasos que en el panel, para que redondeen igual)

def ema(valores, n):
    k = 2 / (n + 1)
    out, prev = [], None
    for i, v in enumerate(valores):
        if i < n - 1:
            out.append(None)
            continue
        prev = senales._suma(valores[:n]) / n if i == n - 1 else v * k + prev * (1 - k)
        out.append(prev)
    return out


def rsi(valores, n=14):
    gain = loss = 0.0
    for i in range(1, n + 1):
        d = valores[i] - valores[i - 1]
        if d > 0:
            gain += d
        else:
            loss -= d
    gain /= n
    loss /= n
    for i in range(n + 1, len(valores)):
        d = valores[i] - valores[i - 1]
        gain = (gain * (n - 1) + max(d, 0)) / n
        loss = (loss * (n - 1) + max(-d, 0)) / n
    return 100 if loss == 0 else 100 - 100 / (1 + gain / loss)


def macd_hist(valores):
    e12, e26 = ema(valores, 12), ema(valores, 26)
    linea = [e12[i] - e26[i] for i in range(len(valores)) if e26[i] is not None]
    sig = ema(linea, 9)
    return linea[-1] - sig[-1]


def ut_tendencia(h, l, c, key, n):
    """Precio sobre el trailing del UT Bot: +1, debajo: -1."""
    atr = senales.atr_rma(h, l, c, n)
    trail = [None] * len(c)
    for i in range(1, len(c)):
        if atr[i] is None:
            continue
        loss = key * atr[i]
        prev = trail[i - 1] if trail[i - 1] is not None else 0
        s, s1 = c[i], c[i - 1]
        if s > prev and s1 > prev:
            trail[i] = max(prev, s - loss)
        elif s < prev and s1 < prev:
            trail[i] = min(prev, s + loss)
        else:
            trail[i] = s - loss if s > prev else s + loss
    t = trail[-1]
    if t is None:
        return 0
    return 1 if c[-1] > t else -1 if c[-1] < t else 0


def puntuacion(velas, sistema, velas_h4=None):
    """(total, 'buy'/'sell'/'neutral') de la última vela cerrada, o None si no hay velas suficientes."""
    velas = velas[-senales.VENTANA:]
    if len(velas) < 210:                       # el panel tampoco analiza con menos
        return None
    t, h, l, c = senales._columnas(velas)
    n = len(c) - 1
    puntos = []
    if sistema == "xau":
        x = senales.XAU
        puntos.append(senales.super_trend(h, l, c, x["atr"], x["mult"])[n])
        h4 = (velas_h4 or [])[-senales.VENTANA:]
        puntos.append(senales._filtro_h4(t, senales._duracion(t), h4)[n])
    else:
        puntos.append(ut_tendencia(h, l, c, senales.UT["key"], senales.UT["atr"]))
        puntos.append(senales.super_trend(h, l, c, senales.ST["atr"], senales.ST["mult"])[n])
    r = rsi(c)
    puntos.append(1 if r < 30 else -1 if r > 70 else 0)
    puntos.append(1 if macd_hist(c) > 0 else -1)
    puntos.append(1 if ema(c, 50)[n] > ema(c, 200)[n] else -1)
    puntos.append(1 if c[n] > ema(c, 20)[n] else -1)
    total = sum(puntos)
    return total, veredicto(total)


# ---- velas

def velas_binance(simbolo, tf, ahora=None, espera=10):
    """Las últimas 300 velas CERRADAS de Binance como [t, o, h, l, c] (t en segundos, hora universal)."""
    url = f"{BINANCE}?symbol={simbolo}&interval={tf}&limit=300"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "iTraidingPanel"}), timeout=espera) as r:
        datos = json.loads(r.read().decode("utf-8"))
    ahora_ms = (ahora or time.time()) * 1000
    if datos and float(datos[-1][6]) > ahora_ms:   # la última aún se está formando
        datos = datos[:-1]
    return [[int(k[0]) // 1000, float(k[1]), float(k[2]), float(k[3]), float(k[4])] for k in datos]


def velas_activo(clave, datos_mt5, tfs, ahora=None):
    """{tf: velas} del activo (más 4h si es el oro, para su filtro). Las de MT5, de lo que acaba de leer el puente."""
    a = ACTIVOS[clave]
    pedir = list(tfs) + (["4h"] if a["sistema"] == "xau" and "4h" not in tfs else [])
    if a["fuente"] == "mt5":
        d = (datos_mt5 or {}).get(a["archivo"])
        if not d:
            return None
        return {tf: d["velas"].get(tf) or [] for tf in pedir}
    return {tf: velas_binance(a["simbolo"], tf, ahora) for tf in pedir}


def velas_varios(claves, datos_mt5, tfs, ahora=None):
    """{clave: {tf: velas} | None | Exception} de varios activos, con las descargas de Binance a la vez
    (8 series una tras otra son ~12 s; a la vez, lo que tarde la más lenta)."""
    trabajos = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for clave in claves:
            a = ACTIVOS[clave]
            if a["fuente"] == "mt5":
                continue
            pedir = list(tfs) + (["4h"] if a["sistema"] == "xau" and "4h" not in tfs else [])
            trabajos[clave] = {tf: pool.submit(velas_binance, a["simbolo"], tf, ahora) for tf in pedir}
    out = {}
    for clave in claves:
        if clave not in trabajos:
            out[clave] = velas_activo(clave, datos_mt5, tfs, ahora)
            continue
        try:
            out[clave] = {tf: f.result() for tf, f in trabajos[clave].items()}
        except Exception as e:
            out[clave] = e
    return out


def estado(clave, velas, tfs):
    """{'v': 'buy'/'sell'/None, 'tfs': {tf: (total, veredicto)}} o None si falta algún marco."""
    sistema = ACTIVOS[clave]["sistema"]
    res = {}
    for tf in tfs:
        p = puntuacion(velas.get(tf) or [], sistema, velas.get("4h"))
        if not p:
            return None
        res[tf] = p
    vs = {p[1] for p in res.values()}
    v = vs.pop() if len(vs) == 1 and vs <= {"buy", "sell"} else None
    return {"v": v, "tfs": res}


def veredicto(total):
    return "buy" if total >= UMBRAL else "sell" if total <= -UMBRAL else "neutral"


def cambio(total, antes, elegidas):
    """+1 / -1 si la puntuación ENTRA en las elegidas de compra o de venta (antes no estaba en ese lado); 0 si no."""
    lado = lambda x: 0 if x not in elegidas else 1 if x > 0 else -1
    return lado(total) if lado(total) and lado(total) != lado(antes) else 0


def lista_es(cosas):
    cosas = list(cosas)
    return cosas[0] if len(cosas) == 1 else ", ".join(cosas[:-1]) + " y " + cosas[-1]


def texto(clave, e, tfs, precio_txt, panel):
    """Aviso de Telegram (HTML, formato común de plantilla.py) de un activo alineado."""
    import plantilla as T
    compra = e["v"] == "buy"
    puntos = " · ".join(f"{senales.NOMBRE_TF[tf]} {e['tfs'][tf][0]:+d}" for tf in tfs)
    return T.mensaje(T.SEMAFORO, ACTIVOS[clave]["nombre"], f"Alineado {'al alza' if compra else 'a la baja'} {T.punto(compra)}", [
        ("📶", f"{'COMPRA' if compra else 'VENTA'} en {lista_es(senales.NOMBRE_TF[t] for t in tfs)} a la vez"),
        ("🧮", f"Puntos: {puntos}"),
        ("💵", f"Precio {precio_txt}")], T.PANEL_ORIGEN, "Semáforo", enlace=panel)


def texto_cambio(clave, compra, cambios, precio_txt, cierre, panel):
    """Aviso de Telegram de un activo que pasa a COMPRA o a VENTA. cambios: [(tf, puntuación, la de antes)] del mismo lado."""
    import plantilla as T
    n = lambda x: f"{'+' if x > 0 else '−' if x < 0 else ''}{abs(x)}"
    nombre = {"buy": "compra", "sell": "venta", "neutral": "neutral"}
    lado = "COMPRA" if compra else "VENTA"
    nuevo = any(veredicto(antes) != veredicto(total) for _, total, antes in cambios)
    titulo = f"Pasa a {lado} {T.punto(compra)}" if nuevo else f"{lado} con {n(cambios[0][1])} {T.punto(compra)}"
    return T.mensaje(T.SEMAFORO, ACTIVOS[clave]["nombre"], titulo, [
        *(("🧮", f"{senales.NOMBRE_TF[tf]}: <b>{n(total)}</b> de ±{MAX_PUNTOS} (antes {n(antes)}, {nombre[veredicto(antes)]})") for tf, total, antes in cambios),
        ("💵", f"Precio {precio_txt}")], T.PANEL_ORIGEN, "Semáforo", cierre, enlace=panel)
