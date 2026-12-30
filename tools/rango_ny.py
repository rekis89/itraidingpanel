"""Rango de Nueva York: lo que hace hoy tu robot RangoNY_EA (US100.cash), para el recuadro de la web.

Copia de las reglas de RangoNY_EA.mq5 (v1.01): si cambias el robot, cambia también esto. Horas del servidor de FTMO:

  · De 16:00 a 16:30 (9:00-9:30 en Nueva York) se mide el máximo y el mínimo con velas de 1 minuto (precio bid).
  · Desde las 16:30, en cuanto el bid pasa del máximo -> COMPRA; en cuanto baja del mínimo -> VENTA. Una vez al día.
  · Si a las 19:00 no se ha roto, ese día no se opera.
  · Stop: 3 x ATR 14 de M15 (velas cerradas antes de las 16:30) desde la entrada. Sin objetivo. Cierra a las 22:59.

Se mira con velas de 1 minuto y, en los minutos que importan (la rotura y cuando el precio roza el stop), tick a tick,
porque hay días en que se rompe y salta el stop en el mismo minuto. Solo lee precios: ni opera ni mira tu cuenta, así que
no sabe si tu robot ha entrado de verdad (por ejemplo, si el MT5 estaba cerrado).
"""
import datetime as dt
import math

from primera_vela import atr

RG = {"ini": (16, 0), "fin": (16, 30), "hasta": (19, 0), "salida": (22, 59), "stop": 3.0, "atr15": 14}


def _ticks(mt5, simbolo, desde, hasta):
    """[(segundo, bid, ask), ...] entre dos horas del servidor (sin contar la última)."""
    a, b = (dt.datetime.fromtimestamp(x, dt.timezone.utc) for x in (desde, hasta))
    r = mt5.copy_ticks_range(simbolo, a, b, mt5.COPY_TICKS_INFO)
    return [] if r is None else [(int(t["time"]), float(t["bid"]), float(t["ask"])) for t in r
                                 if desde <= int(t["time"]) < hasta and t["bid"] > 0 and t["ask"] > 0]


def _velas(mt5, simbolo, marco, desde, hasta):
    a, b = (dt.datetime.fromtimestamp(x, dt.timezone.utc) for x in (desde, hasta))
    r = mt5.copy_rates_range(simbolo, marco, a, b)
    return [] if r is None else [[int(v["time"]), float(v["open"]), float(v["high"]), float(v["low"]), float(v["close"])]
                                 for v in r if desde <= int(v["time"]) <= hasta]


def leer(mt5, simbolo, desfase, ahora):
    """Estado del rango del día (horas en UTC) o None si aún no ha empezado (o es fin de semana). MT5 ya conectado.

    fase: 'midiendo', 'espera' (sin romper), 'nada' (no se rompió a tiempo), 'sin_datos' (festivo o hueco) o 'roto'."""
    ns = int(ahora) + desfase                               # ahora en hora del servidor
    dia = ns - ns % 86400
    hora = lambda k: dia + RG[k][0] * 3600 + RG[k][1] * 60
    ini, t0, hasta, salida = hora("ini"), hora("fin"), hora("hasta"), hora("salida")
    if ns < ini or dt.datetime.fromtimestamp(dia, dt.timezone.utc).weekday() >= 5:
        return None
    m1 = _velas(mt5, simbolo, mt5.TIMEFRAME_M1, ini, min(ns, salida - 1))
    rango = [v for v in m1 if v[0] < t0]
    e = {"t0": t0 - desfase, "fase": "midiendo"}
    if rango:
        e.update(max=round(max(v[2] for v in rango), 2), min=round(min(v[3] for v in rango), 2))
    if ns < t0:
        return e
    m15 = _velas(mt5, simbolo, mt5.TIMEFRAME_M15, t0 - 12 * 86400, t0 - 60)
    if len(rango) < 20 or len(m15) < 300 or m15[-1][0] != t0 - 900 or e["max"] <= e["min"]:
        return {**e, "fase": "sin_datos"}
    alto, bajo, dist = e["max"], e["min"], RG["stop"] * atr(m15, RG["atr15"])

    # la rotura: el primer minuto que se sale del rango y, dentro de él, el primer tick
    rotura = None
    for v in (v for v in m1 if t0 <= v[0] < hasta):
        if v[2] > alto or v[3] < bajo:
            t = next((t for t in _ticks(mt5, simbolo, v[0], v[0] + 60) if t[1] > alto or t[1] < bajo), None)
            if t:
                d = 1 if t[1] > alto else -1
                rotura = (t[0], d, t[2] if d > 0 else t[1])                       # compra al ask, vende al bid
            elif not (v[2] > alto and v[3] < bajo):                               # sin ticks: vale la vela si solo toca un lado
                d = 1 if v[2] > alto else -1
                rotura = (v[0], d, max(alto, v[1]) if d > 0 else min(bajo, v[1]))
            else:
                return {**e, "fase": "sin_datos"}
            break
    if not rotura:
        return {**e, "fase": "nada" if ns >= hasta else "espera"}
    seg, d, entrada = rotura
    stop = entrada - d * dist
    stop = (math.floor(stop * 100 + 1e-9) if d > 0 else math.ceil(stop * 100 - 1e-9)) / 100    # al tick y hacia fuera, como el robot

    # ¿ha saltado el stop? (la compra se cierra al bid; la venta, al ask, que va algo por encima de las velas)
    fuera = None
    for v in (v for v in m1 if v[0] >= seg - seg % 60):
        cerca = v[3] <= stop if d > 0 else v[2] >= stop - 10
        if not cerca:
            continue
        ticks = _ticks(mt5, simbolo, v[0], v[0] + 60)
        fuera = next((t[0] for t in ticks if t[0] >= seg and (t[1] <= stop if d > 0 else t[2] >= stop)), None)
        if fuera is None and not ticks and v[0] > seg and (d > 0 or v[2] >= stop):
            fuera = v[0]
        if fuera:
            break
    r = -1.0 if fuera else d * (m1[-1][4] - entrada) / abs(entrada - stop)
    return {**e, "fase": "roto", "dir": d, "rompe": seg - desfase, "entrada": round(entrada, 2), "stop": stop, "r": round(r, 2),
            "fin": "stop" if fuera else "hora" if ns >= salida else None}
