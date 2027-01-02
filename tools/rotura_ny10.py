"""Rotura NY 10: lo que hace hoy tu robot RoturaNY10_EA (US100.cash), para el recuadro de la web y los avisos.

Copia de las reglas de RoturaNY10_EA.mq5 (v1.00): si cambias el robot, cambia también esto. Horas del servidor de FTMO:

  · De 16:20 a 16:30 (9:20-9:30 en Nueva York) se mide el máximo y el mínimo con velas de 1 minuto (precio bid).
  · Desde las 16:30, en cuanto el bid pasa del máximo -> COMPRA; en cuanto baja del mínimo -> VENTA. Una vez al día.
  · Si a las 19:00 no se ha roto, ese día no se opera. Tampoco en festivos ni medias sesiones de Estados Unidos.
  · Stop inicial: 4 x ATR 14 de M15 (velas cerradas al entrar) desde la entrada.
  · Al ganar 1 R (con el mejor precio), el stop pasa a la entrada + 1 punto.
  · Cada 5 minutos, el stop se pone a 5 x ATR 14 de M15 del mejor precio, solo si mejora. Sin objetivo.
  · Cierra a las 22:59.

La rotura se busca con velas de 1 minuto y se afina tick a tick; la operación se sigue tick a tick, como el robot. Solo lee
precios: ni opera ni mira tu cuenta, así que no sabe si tu robot ha entrado de verdad (por ejemplo, con el MT5 cerrado).
"""
import datetime as dt
import math

RN = {"ini": (16, 20), "fin": (16, 30), "hasta": (19, 0), "salida": (22, 59), "stop": 4.0, "atr15": 14,
      "be_r": 1.0, "be_margen": 1.0, "sigue": 5.0, "tramo": 300}


def atr(velas, n):
    """ATR de Wilder (alfa 1/n), como ATRAt del robot."""
    a, x = 1.0 / n, velas[1][2] - velas[1][3]
    for i in range(1, len(velas)):
        h, l, c0 = velas[i][2], velas[i][3], velas[i - 1][4]
        tr = max(h - l, abs(h - c0), abs(l - c0))
        x = tr if i == 1 else x + a * (tr - x)
    return x


def festivo(dia):
    """¿La bolsa de Estados Unidos cierra o hace media sesión? Copia de EsFestivo del robot (y de rnFestivo en index.html)."""
    f = dia if isinstance(dia, dt.date) else dt.datetime.fromtimestamp(dia, dt.timezone.utc).date()
    d, m, s, orden = f.day, f.month, f.isoweekday() % 7, (f.day - 1) // 7 + 1          # s: 0 = domingo, como en MT5
    if (m == 1 and (d == 1 or (d == 2 and s == 1)) or m == 1 and s == 1 and orden == 3      # Año Nuevo, Martin Luther King
            or m == 2 and s == 1 and orden == 3 or m == 5 and s == 1 and d >= 25            # Presidentes, Memorial Day
            or m == 6 and (d == 19 or (d == 18 and s == 5) or (d == 20 and s == 1))         # Juneteenth
            or m == 7 and (d in (3, 4) or (d == 5 and s == 1))                              # Independencia y víspera
            or m == 9 and s == 1 and orden == 1                                             # Labor Day
            or m == 11 and (s == 4 and orden == 4 or s == 5 and 23 <= d <= 29)              # Acción de Gracias y su viernes
            or m == 12 and (d in (24, 25) or (d == 26 and s == 1))):                        # Navidad y víspera
        return True
    y = f.year                                                                             # Viernes Santo
    a, b, c = y % 19, y // 100, y % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    q = (a + 11 * h + 22 * l) // 451
    pascua = dt.date(y, (h + l - 7 * q + 114) // 31, (h + l - 7 * q + 114) % 31 + 1)
    return f + dt.timedelta(days=2) == pascua


def _ticks(mt5, simbolo, desde, hasta):
    """[(segundo, bid, ask), ...] entre dos horas del servidor (sin contar la última)."""
    a, b = (dt.datetime.fromtimestamp(x, dt.timezone.utc) for x in (desde, hasta))
    r = mt5.copy_ticks_range(simbolo, a, b, mt5.COPY_TICKS_INFO)
    if r is None or not len(r):
        return []
    return [(t, bid, ask) for t, bid, ask in zip(r["time"].tolist(), r["bid"].tolist(), r["ask"].tolist())
            if desde <= t < hasta and bid > 0 and ask > 0]


def _velas(mt5, simbolo, marco, desde, hasta):
    """[[hora, apertura, máximo, mínimo, cierre, spread], ...] con las velas que empiezan entre dos horas del servidor."""
    a, b = (dt.datetime.fromtimestamp(x, dt.timezone.utc) for x in (desde, hasta))
    r = mt5.copy_rates_range(simbolo, marco, a, b)
    return [] if r is None else [[int(v["time"]), float(v["open"]), float(v["high"]), float(v["low"]), float(v["close"]), int(v["spread"]) * 0.01]
                                 for v in r if desde <= int(v["time"]) <= hasta]


def horas(desfase, ahora):
    """Las horas de hoy en UTC (inicio y fin del rango, última entrada y salida), o None si es fin de semana o festivo."""
    ns = int(ahora) + desfase
    dia = ns - ns % 86400
    if dt.datetime.fromtimestamp(dia, dt.timezone.utc).weekday() >= 5 or festivo(dia):
        return None
    return _horas(dia, desfase)


def _horas(dia, desfase):
    return {k: dia + RN[k][0] * 3600 + RN[k][1] * 60 - desfase for k in ("ini", "fin", "hasta", "salida")}


def _al_tick(precio, d):
    """Redondea el stop a 0,01 y hacia fuera, como el robot."""
    return (math.floor(precio * 100 + 1e-6) if d > 0 else math.ceil(precio * 100 - 1e-6)) / 100


def _atr_en(m15, ts, memoria):
    """ATR de la última vela de M15 cerrada en ese momento (None sin datos), como ATRNow del robot."""
    bloque = ts - ts % 900
    if bloque not in memoria:
        v = [x for x in m15 if bloque - 12 * 86400 <= x[0] < bloque]
        memoria[bloque] = atr(v, RN["atr15"]) if len(v) >= 300 and bloque - v[-1][0] <= 3600 else None
    return memoria[bloque]


def _seguir(s, ticks, m15, salida):
    """Mueve la operación «s» con los precios que llegan, en el mismo orden que el robot (ManagePosition)."""
    d, entrada, riesgo, memoria = s["dir"], s["entrada"], abs(s["entrada"] - s["stop0"]), {}
    for ts, bid, ask in ticks:
        precio = s["precio"] = bid if d > 0 else ask            # la compra se cierra al bid; la venta, al ask
        if d * (precio - s["stop"]) <= 0:
            s.update(fin="stop", sale=ts)
            return
        if ts >= salida:
            s.update(fin="hora", sale=ts)
            return
        tramo = ts // RN["tramo"]
        if tramo != s["tramo"]:                                 # al empezar cada tramo, con el mejor precio hasta ahora
            a = _atr_en(m15, ts, memoria)
            if a:
                s["tramo"] = tramo
                nivel = _al_tick(s["mejor"] - d * RN["sigue"] * a, d)
                if d * (nivel - s["stop"]) > 0:
                    s["stop"] = nivel
        if d * (precio - s["mejor"]) > 0:
            s["mejor"] = precio
        if d * (s["mejor"] - entrada) >= RN["be_r"] * riesgo:
            cero = _al_tick(entrada + d * RN["be_margen"], d)
            if d * (cero - s["stop"]) > 0:
                s["stop"] = cero
        if d * (precio - s["stop"]) <= 0:                       # el precio ya ha pasado el stop nuevo: cierra
            s.update(fin="stop", sale=ts)
            return


def _sin_ticks(velas, d):
    """Precios aproximados con las velas de 1 minuto, si MT5 no tiene los ticks (primero lo malo y después lo bueno)."""
    for v in velas:
        for p in (v[1], v[3] if d > 0 else v[2], v[2] if d > 0 else v[3], v[4]):
            yield v[0], p, p + v[5]


_OP = {}   # la operación del día por donde va: solo se leen los precios nuevos


def leer(mt5, simbolo, desfase, ahora):
    """Estado del día (horas en UTC) o None si aún no ha empezado (o es fin de semana). MT5 ya conectado.

    fase: 'midiendo', 'espera' (sin romper), 'nada' (no se rompió a tiempo), 'festivo', 'sin_datos' (hueco) o 'roto'."""
    ns = int(ahora) + desfase                               # ahora en hora del servidor
    dia = ns - ns % 86400
    h = _horas(dia, desfase)
    if dt.datetime.fromtimestamp(dia, dt.timezone.utc).weekday() >= 5 or ahora < h["ini"]:
        return None
    ini, t0, hasta, salida = (h[k] + desfase for k in ("ini", "fin", "hasta", "salida"))
    if festivo(dia):
        return {"t0": t0 - desfase, "fase": "festivo"}
    m1 = _velas(mt5, simbolo, mt5.TIMEFRAME_M1, ini, min(ns, salida - 1))
    rango = [v for v in m1 if v[0] < t0]
    e = {"t0": t0 - desfase, "fase": "midiendo"}
    if rango:
        e.update(max=round(max(v[2] for v in rango), 2), min=round(min(v[3] for v in rango), 2), precio=round(m1[-1][4], 2))
    if ns < t0:
        return e
    m15 = _velas(mt5, simbolo, mt5.TIMEFRAME_M15, t0 - 12 * 86400, ns)
    antes = [v for v in m15 if v[0] <= t0 - 60]
    if len(rango) < 6 or len(antes) < 300 or antes[-1][0] != t0 - 900 or e["max"] <= e["min"]:
        return {**e, "fase": "sin_datos"} if ns > t0 + 600 else e     # 10 minutos sin datos: el robot tampoco opera
    alto, bajo = e["max"], e["min"]

    clave = (simbolo, t0)
    s = _OP.get(clave)
    if s and s["visto"] > ns:                               # se pregunta por una hora anterior (pruebas): desde el principio
        s = None
    if not s:
        # la rotura: el primer minuto que se sale del rango y, dentro de él, el primer tick
        for v in (v for v in m1 if t0 <= v[0] < hasta):
            if v[2] > alto or v[3] < bajo:
                t = next((t for t in _ticks(mt5, simbolo, v[0], min(v[0] + 60, ns + 1)) if t[1] > alto or t[1] < bajo), None)
                if t:
                    d = 1 if t[1] > alto else -1
                    seg, entrada = t[0], t[2] if d > 0 else t[1]                       # compra al ask, vende al bid
                elif v[0] + 60 > ns:
                    break                                  # minuto en curso y sus ticks aún no han llegado: a la próxima
                elif not (v[2] > alto and v[3] < bajo):                               # sin ticks: vale la vela si solo toca un lado
                    d = 1 if v[2] > alto else -1
                    seg, entrada = v[0], max(alto, v[1]) + v[5] if d > 0 else min(bajo, v[1])
                else:
                    return {**e, "fase": "sin_datos"}
                a = _atr_en(m15, seg, {}) or atr(antes, RN["atr15"])
                stop = _al_tick(entrada - d * RN["stop"] * a, d)
                s = {"dir": d, "seg": seg, "entrada": entrada, "stop0": stop, "stop": stop, "mejor": entrada, "precio": entrada,
                     "tramo": seg // RN["tramo"], "visto": seg, "fin": None, "sale": None}
                break
        if not s:
            return {**e, "fase": "nada" if ns >= hasta else "espera"}
        _OP.clear()
        _OP[clave] = s
    if not s["fin"]:
        fin = min(ns, salida + 600)                         # la hora de salida, en el primer precio desde las 22:59
        ticks = _ticks(mt5, simbolo, s["visto"], fin)
        if ticks:
            _seguir(s, ticks, m15, salida)
            s["visto"] = max(s["visto"], ticks[-1][0] + 1)
        else:
            velas = [v for v in m1 if v[0] >= s["visto"] - s["visto"] % 60 + 60 and v[0] + 60 <= fin]
            _seguir(s, _sin_ticks(velas, s["dir"]), m15, salida)
            if velas:
                s["visto"] = velas[-1][0] + 60
        if not s["fin"] and ns >= salida:
            s.update(fin="hora", sale=salida)
    d, riesgo = s["dir"], abs(s["entrada"] - s["stop0"])
    return {**e, "fase": "roto", "dir": d, "rompe": s["seg"] - desfase, "entrada": round(s["entrada"], 2), "stop0": s["stop0"],
            "stop": s["stop"], "precio": round(s["precio"], 2), "r": round(d * (s["precio"] - s["entrada"]) / riesgo, 2),
            "asegura": round(d * (s["stop"] - s["entrada"]) / riesgo, 2), "fin": s["fin"],
            "sale": s["sale"] - desfase if s["sale"] else None}


def _hora(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%H:%M")   # hora de este ordenador (España)


def texto(e, desfase):
    """Mensaje de Telegram (HTML, formato común de plantilla.py): se ha roto el rango, o a la hora límite sigue sin romperse."""
    import plantilla as T
    n, robot = T.num, "como tu robot Rotura NY 10"
    h = _horas(e["t0"] + desfase - (e["t0"] + desfase) % 86400, desfase)
    ancho = ("📏", f"Rango de {_hora(h['ini'])} a {_hora(h['fin'])}: {n(e['min'])} a {n(e['max'])} ({n(e['max'] - e['min'], 0)} puntos)")
    if e["fase"] == "nada":
        return T.mensaje(T.ROTURA, "US100", "Rotura NY 10: no se rompió ⚪", [
            ("💤", f"A las {_hora(h['hasta'])} seguía dentro del rango: hoy no se opera."), ancho], T.PANEL_ORIGEN, robot)
    sube = e["dir"] > 0
    lineas = [("🔓", f"Rompe el {'máximo' if sube else 'mínimo'} {n(e['max'] if sube else e['min'])}"), ancho,
              ("💵", f"Entrada aprox. {n(e['entrada'])}"),
              ("🛑", f"Stop {n(e['stop0'])} ({n(abs(e['entrada'] - e['stop0']), 0)} puntos)")]
    if e["fin"] == "stop":
        lineas.append(("🏁", f"Ya se ha cerrado en el stop ({n(e['r']).replace('-', '−')} R): hoy no vuelve a entrar"))
    else:
        lineas += [("🛡️", "Sin objetivo: al ganar 1 R, el stop pasa a la entrada y luego sigue al precio"),
                   ("⏰", f"Como tarde, cierra a las {_hora(h['salida'])} (hora de España)")]
    return T.mensaje(T.ROTURA, "US100", f"Rotura NY 10: {T.lado(sube)}", lineas, T.PANEL_ORIGEN, robot, e["rompe"])
