"""Primera vela de Nueva York: la decisión del día de tu robot PrimeraVelaNY_EA (US100.cash, M5).

Copia de los cálculos de PrimeraVelaNY_EA.mq5 / PrimeraVelaNY_Indicator.mq5 (v1.11), los mismos que hace la web
(función pvState de index.html): si cambias uno, cambia también el otro.

  · Vela de 5 min de las 16:30 hora del servidor de FTMO (= 9:30 en Nueva York). Cierre por encima de la EMA 12
    de M5 -> COMPRA; por debajo -> VENTA.
  · Solo se opera si es FUERTE: |cierre - EMA| >= 1,36 x ATR 14 de M5 (ATR de Wilder).
  · Stop: 2 x ATR 14 de M15 (velas de 15 min cerradas antes de las 16:30) desde el cierre de la vela.
  · Entra a la apertura de la vela de las 16:35 y cierra a las 22:59 del servidor (sin break even, como el robot).

Las velas son las que publica el puente: hora UTC y 'desfase_servidor_h' para pasar a la hora del servidor.
Solo lee: no toca tu MT5 ni tu robot.
"""
import datetime as dt
import math

PV = {"h": 16, "m": 30, "ema": 12, "fuerza": 1.36, "atr5": 14, "stop": 2.0, "atr15": 14, "salida_h": 22, "salida_m": 59}


def ema(velas, n):
    """EMA clásica (alfa 2/(n+1)) de los cierres, empezando en la primera vela (como EMAAt del robot)."""
    a, e = 2.0 / (n + 1.0), velas[0][4]
    for v in velas[1:]:
        e += a * (v[4] - e)
    return e


def atr(velas, n):
    """ATR de Wilder (alfa 1/n), como ATRAt del robot."""
    a, x = 1.0 / n, velas[1][2] - velas[1][3]
    for i in range(1, len(velas)):
        h, l, c0 = velas[i][2], velas[i][3], velas[i - 1][4]
        tr = max(h - l, abs(h - c0), abs(l - c0))
        x = tr if i == 1 else x + a * (tr - x)
    return x


def _laborable_siguiente(dia):
    dia += 86400
    while dt.datetime.fromtimestamp(dia, dt.timezone.utc).weekday() >= 5:
        dia += 86400
    return dia


def estado(d, ahora):
    """Estado de la señal del día para los datos del US100 'd' (como us100.json) en el instante 'ahora' (s UTC).

    fase: 'espera' (aún no ha cerrado la vela), 'pendiente' (ya debería estar, pero no ha llegado),
          'sin_vela' (festivo o hueco), 'corta' (falta historial) o 'hecha' (decisión tomada).
    """
    off = int(d.get("desfase_servidor_h") or 0) * 3600
    ns = int(ahora) + off                                   # ahora en hora del servidor
    dia = ns - ns % 86400
    if dt.datetime.fromtimestamp(dia, dt.timezone.utc).weekday() >= 5:   # sábado o domingo: la del lunes
        dia = _laborable_siguiente(dia)
    a_utc = lambda h, m: dia + h * 3600 + m * 60 - off
    t0 = a_utc(PV["h"], PV["m"])
    base = {"t0": t0, "decision": t0 + 300, "salida": a_utc(PV["salida_h"], PV["salida_m"])}
    if ahora < t0 + 300:
        return {**base, "fase": "espera"}
    v5, v15 = d["velas"].get("5m") or [], d["velas"].get("15m") or []
    i = next((k for k in range(len(v5) - 1, -1, -1) if v5[k][0] == t0), -1)
    if i < 0:
        ultima = v5[-1][0] if v5 else 0
        return {**base, "fase": "sin_vela" if ultima > t0 or ahora > t0 + 300 + 45 * 60 else "pendiente"}
    m5 = [v for v in v5[: i + 1] if v[0] >= t0 - 5 * 86400]          # CopyRates(t0 - 5 días, t0 + 4 min)
    m15 = [v for v in v15 if t0 - 12 * 86400 <= v[0] <= t0 - 60]      # M15 cerradas antes de las 16:30
    if len(m5) < 300 or len(m15) < 300:
        return {**base, "fase": "corta"}
    c = m5[-1][4]
    e, a5, a15 = ema(m5, PV["ema"]), atr(m5, PV["atr5"]), atr(m15, PV["atr15"])
    direccion = 1 if c > e else -1 if c < e else 0
    fuerza = abs(c - e) / a5 if a5 > 0 else 0.0
    fuerte = direccion != 0 and fuerza >= PV["fuerza"]
    stop = c - direccion * PV["stop"] * a15
    stop = (math.floor(stop * 100 + 1e-9) if direccion > 0 else math.ceil(stop * 100 - 1e-9)) / 100   # como el robot: hacia fuera, al tick
    return {**base, "fase": "hecha", "dir": direccion, "fuerte": fuerte, "fuerza": fuerza,
            "cierre": c, "ema": e, "atr15": a15, "stop": stop, "puntos_stop": abs(c - stop)}


def _precio(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _hora(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%H:%M")   # hora de este ordenador (España)


def texto(e):
    """Mensaje de Telegram (HTML, formato común de plantilla.py) con la decisión del día."""
    import plantilla as T
    pie = (T.PANEL_ORIGEN, "como tu robot PrimeraVelaNY", e.get("decision"))
    if e["fase"] == "sin_vela":
        return T.mensaje(T.PRIMERA_VELA, "US100", "Primera vela: hoy no hay ⚪", [
            ("💤", "Festivo en EE. UU. o mercado sin datos: el robot no opera.")], *pie)
    lado = "COMPRA" if e["dir"] > 0 else "VENTA"
    minimo = f"{PV['fuerza']:.2f}".replace(".", ",")
    fuerza = f"{e['fuerza']:.2f}".replace(".", ",")
    if e["dir"] == 0:
        return T.mensaje(T.PRIMERA_VELA, "US100", "Primera vela: sin dirección ⚪", [
            ("💤", "La vela cerró justo en la EMA 12: hoy no se opera.")], *pie)
    velas = ("🕯️", f"Cierre de la vela {_precio(e['cierre'])} · EMA 12 {_precio(e['ema'])}")
    if not e["fuerte"]:
        return T.mensaje(T.PRIMERA_VELA, "US100", f"Primera vela: {lado.lower()} floja ⚪", [
            ("💤", f"Hoy no se opera: fuerza {fuerza} ATR y necesita {minimo}"), velas], *pie)
    return T.mensaje(T.PRIMERA_VELA, "US100", f"Primera vela: {T.lado(e['dir'] > 0, lado + ' fuerte')}", [
        ("💪", f"Señal fuerte: el robot entra ahora · fuerza {fuerza} ATR (mínimo {minimo})"), velas,
        ("🛑", f"Stop {_precio(e['stop'])} ({e['puntos_stop']:.0f} puntos desde el cierre)"),
        ("⏰", f"Cierra la operación a las {_hora(e['salida'])} (hora de España)")], *pie)
