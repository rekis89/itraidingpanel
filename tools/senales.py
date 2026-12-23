"""
Señales de tus indicadores, calculadas igual que en el panel (index.html).

- US100: UT Bot v4 (KeyValue 3.5, ATR 12) y Supertrend (ATR 10, mult. 3).
- Oro:   tu Supertrend_XAU (ATR 16, mult. 3) con el filtro del robot
         (Supertrend H4 10/3) y sin entradas de 13 a 16 h del servidor (en 15 min).

Trabaja con las mismas velas que el panel: las últimas 300 velas cerradas que
publica el puente. Solo usa la biblioteca estándar de Python.
"""

UT = {"key": 3.5, "atr": 12}
ST = {"atr": 10, "mult": 3.0}
XAU = {"atr": 16, "mult": 3.0, "htf_atr": 10, "htf_mult": 3.0, "warmup": 50, "excl_desde": 13, "excl_hasta": 16}
VENTANA = 300                  # velas que usa el panel para el análisis
DURACION = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400, "1w": 604800}
NOMBRE_TF = {"5m": "5M", "15m": "15M", "1h": "1H", "4h": "4H", "1d": "D", "1w": "S"}

# Qué indicadores tiene cada símbolo (como en el panel)
SISTEMA = {"US100.cash": "clasico", "XAUUSD": "xau"}
NOMBRE = {"US100.cash": "US100", "XAUUSD": "Oro"}


def _suma(valores):            # suma en orden, igual que el panel (sum() de Python redondea distinto)
    s = 0.0
    for v in valores:
        s += v
    return s


def atr_rma(h, l, c, n):
    tr = [h[0] - l[0] if i == 0 else max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
          for i in range(len(h))]
    out = [None] * len(tr)
    prev = None
    for i in range(n - 1, len(tr)):
        prev = _suma(tr[:n]) / n if i == n - 1 else (prev * (n - 1) + tr[i]) / n
        out[i] = prev
    return out


def ut_bot(h, l, c, key, n):
    """Señales del UT Bot: +1 compra, -1 venta, 0 nada (por vela)."""
    atr = atr_rma(h, l, c, n)
    trail = [None] * len(c)
    sig = [0] * len(c)
    for i in range(1, len(c)):
        if atr[i] is None:
            continue
        loss = key * atr[i]
        prev = trail[i - 1] if trail[i - 1] is not None else 0
        s, s1 = c[i], c[i - 1]
        if s > prev and s1 > prev:
            t = max(prev, s - loss)
        elif s < prev and s1 < prev:
            t = min(prev, s + loss)
        else:
            t = s - loss if s > prev else s + loss
        trail[i] = t
        if trail[i - 1] is not None:
            if s > t and s1 <= trail[i - 1]:
                sig[i] = 1
            elif s < t and s1 >= trail[i - 1]:
                sig[i] = -1
    return sig


def super_trend(h, l, c, n, mult):
    """Tendencia del Supertrend por vela: +1 alcista, -1 bajista, 0 sin datos."""
    return super_trend_bandas(h, l, c, n, mult)[0]


def super_trend_bandas(h, l, c, n, mult):
    """(tendencia, banda de abajo, banda de arriba) por vela."""
    atr = atr_rma(h, l, c, n)
    up = dn = None
    trend = 1
    tendencia, bajas, altas = [0] * len(c), [None] * len(c), [None] * len(c)
    for i in range(len(c)):
        if atr[i] is None:
            continue
        src = (h[i] + l[i]) / 2
        u = src - mult * atr[i]
        d = src + mult * atr[i]
        up1 = up if up is not None else u
        dn1 = dn if dn is not None else d
        if i > 0 and c[i - 1] > up1:
            u = max(u, up1)
        if i > 0 and c[i - 1] < dn1:
            d = min(d, dn1)
        if trend == -1 and c[i] > dn1:
            trend = 1
        elif trend == 1 and c[i] < up1:
            trend = -1
        up, dn = u, d
        tendencia[i], bajas[i], altas[i] = trend, u, d
    return tendencia, bajas, altas


def _columnas(velas):
    t = [v[0] for v in velas]
    return t, [v[2] for v in velas], [v[3] for v in velas], [v[4] for v in velas]


def _duracion(t):              # la menor separación entre dos velas seguidas
    m = None
    for i in range(max(1, len(t) - 60), len(t)):
        d = t[i] - t[i - 1]
        if d > 0 and (m is None or d < m):
            m = d
    return m or 0


def _filtro_h4(t, dur, velas_h4):
    """Tendencia del Supertrend H4 en la última vela H4 ya cerrada al cerrar cada vela."""
    arr = [0] * len(t)
    if not velas_h4 or len(velas_h4) < 30:
        return arr
    th, hh, lh, ch = _columnas(velas_h4)
    tend = super_trend(hh, lh, ch, XAU["htf_atr"], XAU["htf_mult"])
    j = -1
    for i in range(len(t)):
        while j + 1 < len(th) and th[j + 1] + DURACION["4h"] <= t[i] + dur:
            j += 1
        arr[i] = tend[j] if j >= 0 else 0
    return arr


def senales_ultima_vela(simbolo, tf, velas, velas_h4=None, desfase_h=2):
    """Señales de la ÚLTIMA vela cerrada: {tipo: (+1/-1, motivo)}.

    Tipos: 'ut' y 'st' en el US100; 'ok' (la opera el robot) y 'no' (la descarta) en el oro.
    """
    velas = velas[-VENTANA:]
    if len(velas) < 210:       # el panel tampoco analiza con menos
        return {}
    t, h, l, c = _columnas(velas)
    n = len(c) - 1
    out = {}
    if SISTEMA.get(simbolo) == "xau":
        tend = super_trend(h, l, c, XAU["atr"], XAU["mult"])
        primera = max(1, XAU["atr"] - 1 + XAU["warmup"])
        d, p = tend[n], tend[n - 1]
        if n >= primera and d and p and d != p:
            dur = _duracion(t)
            h4 = _filtro_h4(t, dur, (velas_h4 or [])[-VENTANA:])
            hora_entrada = ((t[n] + dur) // 3600 + desfase_h) % 24     # hora del servidor de FTMO
            if dur == DURACION["15m"] and XAU["excl_desde"] <= hora_entrada < XAU["excl_hasta"]:
                motivo = "hora"
            elif h4[n] and h4[n] != d:
                motivo = "H4"
            else:
                motivo = ""
            out["no" if motivo else "ok"] = (d, motivo)
    else:
        ut = ut_bot(h, l, c, UT["key"], UT["atr"])
        if ut[n]:
            out["ut"] = (ut[n], "")
        tend = super_trend(h, l, c, ST["atr"], ST["mult"])
        if tend[n - 1] and tend[n] != tend[n - 1]:
            out["st"] = (tend[n], "")
    return out


def texto_aviso(simbolo, tipo, direccion, motivo, tf):
    nombre = NOMBRE.get(simbolo, simbolo)
    compra = direccion > 0
    if tipo in ("ut", "st"):
        ind = "UT Bot" if tipo == "ut" else "Supertrend"
        return f"{'🟢' if compra else '🔴'} {nombre}: {'COMPRA' if compra else 'VENTA'} del {ind} ({NOMBRE_TF[tf]})"
    if tipo == "ok":
        return f"{'🟢' if compra else '🔴'} {nombre}: {'COMPRA' if compra else 'VENTA'} del Supertrend_XAU ({NOMBRE_TF[tf]})"
    por = "de 13 a 16 h del servidor" if motivo == "hora" else "contra el H4"
    return f"⚪ {nombre}: {'compra' if compra else 'venta'} del Supertrend_XAU que el robot no opera ({por}) ({NOMBRE_TF[tf]})"


def mensaje_aviso(simbolo, tipo, direccion, motivo, tf, cierre, precio_txt, panel):
    """El aviso de Telegram (HTML, con el formato común de plantilla.py) de una señal del panel."""
    import plantilla as P
    compra = direccion > 0
    ind = {"ut": "UT Bot", "st": "Supertrend"}.get(tipo, "Supertrend_XAU")
    vela = ("📍", f"{ind} · vela de {NOMBRE_TF[tf]} cerrada a las {P.hora(cierre)}")
    if tipo == "no":
        por = "es de 13 a 16 h del servidor" if motivo == "hora" else "va contra la tendencia de 4H"
        return P.mensaje(P.NO_OPERADA, NOMBRE.get(simbolo, simbolo), f"{P.lado(compra)} que el robot no opera",
                         [vela, ("💵", f"Precio {precio_txt}"), ("💡", f"Tu robot no la opera porque {por}.")],
                         P.PANEL_ORIGEN, ind, cierre)
    return P.mensaje(P.SENAL, NOMBRE.get(simbolo, simbolo), f"Señal de {P.lado(compra)}",
                     [vela, ("💵", f"Precio {precio_txt}")], P.PANEL_ORIGEN, ind, cierre, enlace=panel)
