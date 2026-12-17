"""
Zonas clave de soporte y resistencia, calculadas en tu ordenador (para el aviso por Telegram al llegar a una).

Misma cuenta que keyZones() y keyLevels() de index.html, con las velas cerradas de tu MT5:
  1) giros (máximos y mínimos donde el precio se dio la vuelta) en D, 4H, 1H y 15M;
  2) los giros a menos de un cuarto del ATR de 4H se juntan en una zona;
  3) cada zona puntúa por sus giros (más en temporalidades altas y si son recientes), por coincidir con el máximo
     o mínimo de ayer o de la semana pasada o con un número redondo, y por cómo la ha respetado el precio en 1H;
  4) la clave de cada lado combina esa fuerza con lo cerca que está del precio.
Solo usa la biblioteca estándar de Python.
"""
import datetime as dt
import math
import time

# temporalidad, peso, velas a cada lado del giro, velas que mira, nombre (como ZN_TF en el panel)
ZN_TF = [("1d", 4, 3, 250, "D"), ("4h", 3, 3, 400, "4H"), ("1h", 2, 4, 600, "1H"), ("15m", 1, 5, 600, "15M")]
LV_NAME = {"pdh": "máx. de ayer", "pdl": "mín. de ayer", "pwh": "máx. semana pasada", "pwl": "mín. semana pasada"}


def miles(x, decimales=0):
    """26979.24 -> '26.979', 3650 -> '3650' (como el panel: en español no se separan los miles de 4 cifras)."""
    txt = f"{x:,.{decimales}f}" if abs(x) >= 10000 else f"{x:.{decimales}f}"
    return txt.replace(",", "X").replace(".", ",").replace("X", ".")


def _cols(velas):
    return ([v[0] for v in velas], [v[2] for v in velas], [v[3] for v in velas], [v[4] for v in velas])


def atr_rma(h, l, c, n):
    tr = [h[0] - l[0] if i == 0 else max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(len(h))]
    out, prev = [None] * len(tr), None
    for i in range(n - 1, len(tr)):
        prev = sum(tr[:n]) / n if i == n - 1 else (prev * (n - 1) + tr[i]) / n
        out[i] = prev
    return out


def _ultimo(arr):
    for v in reversed(arr):
        if v is not None:
            return v
    return None


def _local(t):
    """Hora universal -> desplazada a la hora local de este ordenador (como hace el panel con las velas)."""
    return t + (time.localtime(t).tm_gmtoff or 0)


def niveles(diarias, ahora=None):
    """Máximo y mínimo de ayer y de la semana pasada (keyLevels del panel). diarias: [[t, o, h, l, c], ...] cerradas."""
    if not diarias or len(diarias) < 2:
        return None
    diarias = diarias[-300:]

    def semana(t):     # lunes de la semana, con la hora ya desplazada a la local
        d = dt.datetime.fromtimestamp(t, dt.timezone.utc)
        return (d - dt.timedelta(days=d.weekday())).date().isoformat()

    esta = semana(_local(ahora or time.time()))
    semanas = {}
    for v in diarias:
        k = semana(_local(v[0]))
        if k >= esta:
            continue
        w = semanas.setdefault(k, [-math.inf, math.inf])
        w[0], w[1] = max(w[0], v[2]), min(w[1], v[3])
    ult = semanas[max(semanas)] if semanas else None
    return {"pdh": diarias[-1][2], "pdl": diarias[-1][3], "pwh": ult and ult[0], "pwl": ult and ult[1]}


def calcular(velas, precio=None, lv=None):
    """velas: {tf: [[t, o, h, l, c], ...]} cerradas. precio: con qué precio se mira (por defecto, el cierre de la última de 15M).
    Devuelve {'precio','atrD','tol','res','sup','dentro','arriba','abajo'} o None. Cada zona es un dict con
    lo, hi, mid, score, estrellas, tfs, tags, respeta, rompe."""
    S = {tf: _cols(velas[tf]) if velas.get(tf) else None for tf, *_ in ZN_TF}
    ref, h4 = S["15m"] or S["1h"], S["4h"]
    if not ref or not h4 or len(h4[3]) < 30:
        return None
    precio = ref[3][-1] if precio is None else precio
    ahora = ref[0][-1]
    atr4 = _ultimo(atr_rma(h4[1], h4[2], h4[3], 14))
    d1 = S["1d"]
    atrD = _ultimo(atr_rma(d1[1], d1[2], d1[3], 14)) if d1 and len(d1[3]) > 20 else (atr4 or 0) * 2.5
    if not atr4 or not atrD:
        return None
    tol, lejos = atr4 * 0.25, atrD * 6
    # 1) giros
    giros = []
    for tf, peso, k, mira, nombre in ZN_TF:
        cd = S[tf]
        if not cd:
            continue
        t, h, l, _ = cd
        n = len(h)
        for i in range(max(k, n - mira), n - k):
            alto = bajo = True
            for j in range(i - k, i + k + 1):
                if j == i:
                    continue
                if h[j] > h[i] or (j < i and h[j] == h[i]):
                    alto = False
                if l[j] < l[i] or (j < i and l[j] == l[i]):
                    bajo = False
                if not alto and not bajo:
                    break
            rec = 1 / (1 + max(0, (ahora - t[i]) / 86400) / 20)
            if alto and abs(h[i] - precio) < lejos:
                giros.append((h[i], peso * rec, nombre))
            if bajo and abs(l[i] - precio) < lejos:
                giros.append((l[i], peso * rec, nombre))
    if not giros:
        return None
    # 2) zonas (sort estable por precio, como el panel)
    giros.sort(key=lambda g: g[0])
    zonas = []
    for p, w, nombre in giros:
        z = zonas[-1] if zonas else None
        if z and p - z["mid"] <= tol and p - z["lo"] <= tol * 1.2:
            z["ps"].append((p, w, nombre))
            z["lo"], z["hi"] = min(z["lo"], p), max(z["hi"], p)
            z["sw"] += w
            z["mid"] = sum(q[0] * q[1] for q in z["ps"]) / z["sw"]
        else:
            zonas.append({"ps": [(p, w, nombre)], "lo": p, "hi": p, "mid": p, "sw": w})
    # 3) puntuación
    paso = 10 ** (math.floor(math.log10(precio)) - 2)
    grande = paso * 5
    h1 = S["1h"] or ref
    _, hh, ll, cc = h1
    n1 = len(cc)
    for z in zonas:
        if z["hi"] - z["lo"] < tol * 0.5:
            m = (z["hi"] + z["lo"]) / 2
            z["lo"], z["hi"] = min(z["lo"], m - tol * 0.25), max(z["hi"], m + tol * 0.25)
        z["tfs"] = [nm for *_, nm in ZN_TF if any(q[2] == nm for q in z["ps"])]
        z["score"], z["tags"] = z["sw"], []
        for k, nm in LV_NAME.items():
            v = (lv or {}).get(k)
            if v is not None and math.isfinite(v) and z["lo"] - tol * 0.3 <= v <= z["hi"] + tol * 0.3:
                z["score"] += 1.5
                z["tags"].append(nm)
        rb, rs = math.ceil(z["lo"] / grande) * grande, math.ceil(z["lo"] / paso) * paso
        if rb <= z["hi"]:
            z["score"] += 1
            z["tags"].append(f"número redondo {miles(rb)}")
        elif rs <= z["hi"]:
            z["score"] += 0.4
        lado = toque = respeta = rompe = 0
        lejos_z = tol * 0.5
        for i in range(max(1, n1 - 600), n1):
            dentro = hh[i] >= z["lo"] and ll[i] <= z["hi"]
            if not toque and lado and dentro:
                toque = lado
            cs = 1 if cc[i] > z["hi"] else -1 if cc[i] < z["lo"] else 0
            if toque and cs:
                if cs == toque:
                    respeta += 1
                else:
                    rompe += 1
                toque = lado = 0
            if cc[i] > z["hi"] + lejos_z:
                lado = 1
            elif cc[i] < z["lo"] - lejos_z:
                lado = -1
        z["respeta"], z["rompe"] = respeta, rompe
        z["score"] += 0.5 * min(respeta, 8) - 0.3 * min(rompe, 8)
    cerca = [z for z in zonas if abs(z["mid"] - precio) <= atrD * 4 and z["score"] > 0]
    if not cerca:
        return None
    top = max(z["score"] for z in cerca)
    for z in cerca:
        z["estrellas"] = 3 if z["score"] >= top * 0.6 else 2 if z["score"] >= top * 0.35 else 1
    # 4) la clave de cada lado y las siguientes
    arriba = sorted([z for z in cerca if z["lo"] > precio], key=lambda z: z["lo"])
    abajo = sorted([z for z in cerca if z["hi"] < precio], key=lambda z: -z["hi"])
    dentro = next((z for z in cerca if z["lo"] <= precio <= z["hi"]), None)

    def elegir(lista, borde):
        mejor, r_mejor = None, None
        for z in lista:
            r = z["score"] / (1 + abs(borde(z) - precio) / atrD)
            if mejor is None or r > r_mejor:
                mejor, r_mejor = z, r
        return mejor

    kr, ks = elegir(arriba, lambda z: z["lo"]), elegir(abajo, lambda z: z["hi"])

    def mostrar(lista, clave):
        o = [z for z in lista if z is clave or z["estrellas"] >= 2][:3]
        if clave is not None and not any(z is clave for z in o):
            o.append(clave)
        return o

    return {"precio": precio, "atrD": atrD, "tol": tol, "res": kr, "sup": ks, "dentro": dentro,
            "arriba": mostrar(arriba, kr), "abajo": mostrar(abajo, ks)}


def por_que(z):
    """El mismo «por qué» que muestra el panel debajo de cada zona."""
    partes = [f"giros en {', '.join(z['tfs'])}", *z["tags"]]
    if z["respeta"] + z["rompe"]:
        partes.append(f"respetada {z['respeta']} de {z['respeta'] + z['rompe']} veces en 1H")
    return " · ".join(partes)
