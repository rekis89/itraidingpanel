"""
Botones de COMPRA y VENTA de la web, sobre la cuenta ✋ Manual.

Recorrido: en la web eliges activo, lado y lote -> se abre Telegram con la orden preparada -> el bot te la enseña
con el riesgo -> pulsas Confirmar -> tu ordenador la vuelve a revisar y, según el modo:
- MODO PRUEBA (el de fábrica): solo le pregunta a MetaTrader si la aceptaría (order_check). No abre nada.
- MODO REAL: la abre (order_send, en _enviar, y solo ahí). Lo activas y lo quitas tú en Telegram: /operar real y
  /operar prueba. Se guarda en salida/operar_real.json (solo en este ordenador).
Nunca abre nada sin que pulses Confirmar en esa orden, y nunca repite un envío por su cuenta.

- Solo la cuenta «manual» de CUENTAS (mt5_puente.py). Se comprueba la carpeta del MetaTrader antes de cada paso:
  nunca se usa el de los robots.
- La orden va como manual (magic 0) y ya con su stop, calculado con las mismas cuentas que tus gestores (UTBot_Gestor
  en el US100 y Supertrend_XAU_Gestor en el oro). Desde ahí la llevan ellos: break even, trailing, objetivo y cierre.
- No abre en contra de lo que tengan tus robots en su cuenta: FTMO no quiere posiciones opuestas entre cuentas.
- Lote automático: el que arriesga RIESGO_AUTO % del capital inicial, como los botones de tus gestores.
"""
import json
import math
import re
import secrets
import time
from pathlib import Path

import plantilla as T
import posiciones as pos
import senales

RIESGO_AUTO = 0.4              # % del capital inicial con el lote automático (InpMaxRiskPerTradePct de tus gestores)
RIESGO_MAX = 1.0               # % máximo con el lote que elijas tú: por encima, no se deja
GUARDIAN = (4.0, 9.0)          # pérdida diaria y total (%) a las que cortan tus gestores: el stop tiene que caber antes
MARGEN_MAX = 0.5               # parte del margen libre que puede usar una operación (como tus gestores)
CADUCA = 45                    # segundos para confirmar
VIEJA = 60                     # una orden que tardó más que esto en llegar no se atiende
DESVIO = 300                   # deslizamiento máximo, en puntos (InpDeviationPoints)
HECHO = (10008, 10009, 10010)  # respuestas de MetaTrader que dicen que sí (colocada, hecha, hecha en parte)
EN_DUDA = (10011, 10012, 10031)  # error al procesar, sin respuesta a tiempo o sin conexión: pudo abrirse o no

ACTIVOS = {"us100": {"simbolo": "US100.cash", "gestor": "UTBot_Gestor"},
           "gold": {"simbolo": "XAUUSD", "gestor": "Supertrend_XAU_Gestor"}}
# Parámetros del stop inicial de tus dos gestores (los de sus gráficos)
SWING = {"izq": 3, "der": 3, "buffer": 0.1, "min": 0.5, "max": 4.0, "atras": 200}
LINEA = {"buffer": 0.1, "min": 0.5, "max": 5.0}

_pendiente = {}                # la orden que espera tu confirmación (solo una a la vez)


class NoSePuede(Exception):
    """Motivo, en cristiano, por el que no se puede hacer la orden."""


def es_real(P):
    """¿Está activado el modo real? Ante cualquier duda, prueba."""
    try:
        return json.loads((P.SALIDA / "operar_real.json").read_text(encoding="utf-8")).get("real") is True
    except (OSError, ValueError, AttributeError):
        return False


def _poner_modo(P, real):
    ruta = P.SALIDA / "operar_real.json"
    if real:
        ruta.write_text(json.dumps({"real": True, "desde": int(time.time())}), encoding="utf-8")
    else:
        ruta.unlink(missing_ok=True)
    P.log("Operar desde Telegram: " + ("MODO REAL activado." if real else "modo prueba."))


# ---------------------------------------------------------------- stop que pondría el gestor

def _mas_lejos(a, b, d):       # ¿a está más allá que b, por el lado del stop? (UTB_IsBeyond)
    return a < b if d > 0 else a > b


def _redondear(nivel, d, paso, dec):
    n = nivel / paso
    return round((math.floor(n + 1e-7) if d > 0 else math.ceil(n - 1e-7)) * paso, dec)


def stop_swing(d, h, l, c, bid, ask, spread_vela, paso, dec):
    """El de UTBot_Gestor (ManualSwingStop + UTB_ComputeStopLoss con SL_LEG_PIVOT)."""
    p, n = SWING, len(c) - 1
    atr = senales.atr_rma(h, l, c, senales.UT["atr"])[n]
    sig = senales.ut_bot(h, l, c, senales.UT["key"], senales.UT["atr"])
    ext = l if d > 0 else h
    desde = max(0, n - p["atras"] + 1)
    inicio = next((i for i in range(n - 1, desde - 1, -1) if sig[i] == -d), desde)   # última señal contraria

    def pivote(b):
        return (b - p["izq"] >= 0 and b + p["der"] <= n
                and all(_mas_lejos(ext[b], ext[b - k], d) for k in range(1, p["izq"] + 1))
                and not any(_mas_lejos(ext[b + k], ext[b], d) for k in range(1, p["der"] + 1)))

    extremo = min if d > 0 else max
    pivotes = [ext[b] for b in range(inicio, n - p["der"] + 1) if pivote(b)]
    if pivotes:
        cola = [ext[b] for b in range(max(inicio, n - p["der"] + 1), n + 1)]
        swing = extremo(pivotes + cola)
    else:
        swing = extremo(ext[inicio:n + 1])
    buffer = max(spread_vela, p["buffer"] * atr)
    ref, minimo, maximo = c[n], p["min"] * atr, p["max"] * atr
    stop = swing - d * buffer
    if d * (ref - stop) < minimo:                     # demasiado cerca: el siguiente pivote más lejano, o la distancia mínima
        lejos = [ext[b] - d * buffer for b in range(desde, n - p["der"] + 1) if pivote(b) and _mas_lejos(ext[b], swing, d)]
        lejos = [x for x in lejos if d * (ref - x) >= minimo]
        stop = min(lejos, key=lambda x: d * (ref - x)) if lejos else ref - d * minimo
    if d * (ref - stop) > maximo:
        stop = ref - d * maximo
    precio = bid if d > 0 else ask
    if not _mas_lejos(stop, precio - d * max(minimo, (ask - bid) * 2), d):
        stop = precio - d * maximo
    return _redondear(stop, d, paso, dec)


def stop_linea(d, h, l, c, bid, ask, paso, dec):
    """El de Supertrend_XAU_Gestor (ManualSTStop con la línea del Supertrend)."""
    p, x = LINEA, senales.XAU
    atr = senales.atr_rma(h, l, c, x["atr"])[-1]
    _, up, dn = senales.super_trend_bandas(h, l, c, x["atr"], x["mult"])
    precio, spread = (bid if d > 0 else ask), ask - bid
    minimo, maximo = max(p["min"] * atr, spread * 2), p["max"] * atr
    stop = (up if d > 0 else dn)[-1] - d * max(spread, p["buffer"] * atr)
    distancia = min(max(d * (precio - stop), minimo), maximo)
    return _redondear(precio - d * distancia, d, paso, dec)


# ---------------------------------------------------------------- cuentas y comprobaciones

def _bajar(lotes, info):       # al escalón de abajo del símbolo, o 0 si no llega al mínimo
    paso = info.volume_step
    v = round(math.floor(lotes / paso + 1e-9) * paso, 8)
    return 0.0 if v < info.volume_min - 1e-9 else min(v, info.volume_max)


def _cuenta_manual(P):
    c = next((c for c in P.CUENTAS if c["id"] == "manual"), None)
    if not c or c["terminal"].lower() == P.TERMINAL.lower():
        raise NoSePuede("No encuentro tu cuenta manual en la configuración del puente.")
    return c


def _lado_robots(P, s):
    """Lados (1 compra, -1 venta) que tienen abiertos tus robots en ese activo, o None si no se puede mirar. Solo lee."""
    try:
        P.conectar_cuenta(P.TERMINAL)
    except Exception:
        return None
    try:
        abiertas = P.mt5.positions_get(symbol=s)
        return None if abiertas is None else {1 if p.type == P.mt5.POSITION_TYPE_BUY else -1 for p in abiertas}
    finally:
        P.mt5.shutdown()


def _enviar(mt5, peticion):
    """LA ÚNICA LÍNEA QUE ABRE OPERACIONES. Un solo intento; después mira si la posición está de verdad en la cuenta."""
    r = mt5.order_send(peticion)
    codigo, posicion = (r.retcode if r else None), None
    if codigo is None or codigo in HECHO or codigo in EN_DUDA:
        for _ in range(10):                           # antes no había ninguna de este activo: si hay una, es esta
            posicion = next(iter(mt5.positions_get(symbol=peticion["symbol"]) or ()), None)
            if posicion:
                break
            time.sleep(0.5)
        if not posicion:
            return {"estado": "duda"}
        return {"estado": "abierta", "precio": posicion.price_open, "lotes": posicion.volume, "stop": posicion.sl}
    return {"estado": "rechazada", "motivo": f"{r.comment} ({codigo})"}


def preparar(P, activo, d, lotes=None, tope=None, enviar=False):
    """Mira la cuenta manual y devuelve la orden calculada, o lanza NoSePuede con el motivo. Solo con enviar=True
    (y si MetaTrader la acepta) la abre. tope: con el lote automático, no pasar del que ya confirmaste."""
    a, c, mt5 = ACTIVOS[activo], _cuenta_manual(P), P.mt5
    s, nombre = a["simbolo"], T.activo(a["simbolo"])
    if not P.MT5_LOCK.acquire(timeout=20):
        raise NoSePuede("El puente está ocupado. Prueba otra vez en unos segundos.")
    try:
        robots = _lado_robots(P, s)
        if robots and -d in robots:
            raise NoSePuede(f"Tus robots tienen una {'venta' if d > 0 else 'compra'} abierta del {nombre} en su cuenta. "
                            "FTMO no quiere posiciones opuestas entre cuentas.")
        try:
            P.conectar_cuenta(c["terminal"])
        except RuntimeError:
            raise NoSePuede("Tu MetaTrader manual está cerrado o no responde. Ábrelo y prueba otra vez.") from None
        try:
            term, cta = mt5.terminal_info(), mt5.account_info()
            if not term or not cta:
                raise NoSePuede("Tu MetaTrader manual no responde.")
            if Path(term.path) != Path(c["terminal"]).parent:      # nunca el de los robots
                raise NoSePuede("El MetaTrader que ha contestado no es el manual. No sigo.")
            if not term.connected:
                raise NoSePuede("Tu MetaTrader manual no está conectado a FTMO.")
            if not term.trade_allowed or term.tradeapi_disabled or not cta.trade_expert or not cta.trade_allowed:
                raise NoSePuede("Algo Trading está apagado (o no permitido) en tu MetaTrader manual.")
            if not mt5.symbol_select(s, True):
                raise NoSePuede(f"El {nombre} no está disponible en tu MetaTrader manual.")
            if mt5.positions_get(symbol=s):
                raise NoSePuede(f"Ya tienes una operación abierta del {nombre} en la cuenta manual, y tu gestor solo lleva una por activo.")
            info, tick = mt5.symbol_info(s), mt5.symbol_info_tick(s)
            desfase = P.desfase_servidor_horas() * 3600
            if not info or not tick or not tick.ask or info.trade_mode != mt5.SYMBOL_TRADE_MODE_FULL \
                    or time.time() - (tick.time - desfase) > 120:
                raise NoSePuede(f"El mercado del {nombre} está cerrado o no llegan precios.")
            velas = mt5.copy_rates_from_pos(s, mt5.TIMEFRAME_M15, 1, 1000)     # desde 1: sin la vela en curso
            if velas is None or len(velas) < 300:
                raise NoSePuede("Faltan velas de 15M para calcular el stop.")
            h, l, k = ([float(v[x]) for v in velas] for x in ("high", "low", "close"))
            h, l, k = list(h), list(l), list(k)
            if activo == "us100":
                stop = stop_swing(d, h, l, k, tick.bid, tick.ask, float(velas[-1]["spread"]) * info.point, info.trade_tick_size, info.digits)
            else:
                stop = stop_linea(d, h, l, k, tick.bid, tick.ask, info.trade_tick_size, info.digits)
            tipo, entrada = (mt5.ORDER_TYPE_BUY, tick.ask) if d > 0 else (mt5.ORDER_TYPE_SELL, tick.bid)
            por_lote = -(mt5.order_calc_profit(tipo, s, 1.0, entrada, stop) or 0)
            if por_lote <= 0:
                raise NoSePuede("No he podido calcular el riesgo.")
            inicial = float((c.get("ftmo") or {}).get("inicial") or cta.balance)
            auto = lotes is None
            if auto:
                lotes = _bajar(min(inicial * RIESGO_AUTO / 100 / por_lote, tope or math.inf), info)
                if not lotes:
                    raise NoSePuede(f"Ni con el lote mínimo el riesgo cabe en el {T.num(RIESGO_AUTO, 1)} %.")
            elif lotes <= 0 or abs(_bajar(lotes, info) - lotes) > 1e-9:
                raise NoSePuede(f"Ese lote no vale: tiene que ir de {T.num(info.volume_min)} a {T.num(info.volume_max)}, "
                                f"de {T.num(info.volume_step)} en {T.num(info.volume_step)}.")
            riesgo = por_lote * lotes
            maximo = inicial * RIESGO_MAX / 100
            if riesgo > maximo:
                cabe = _bajar(maximo / por_lote, info)
                raise NoSePuede(f"Con {T.num(lotes)} lotes arriesgarías unos {pos.dinero(riesgo, cta.currency, False)}, y el máximo es "
                                f"{pos.dinero(maximo, cta.currency, False)} ({T.num(RIESGO_MAX, 0)} %). "
                                + (f"Ahora mismo caben {T.num(cabe)} lotes." if cabe else "Ahora no cabe ni el lote mínimo."))
            tras = cta.equity - riesgo                # si salta el stop, ¿se queda por encima de los límites del guardián?
            dia = pos.balance_inicio_dia(mt5, desfase, cta.balance)
            if tras <= dia - inicial * GUARDIAN[0] / 100 or tras <= inicial * (1 - GUARDIAN[1] / 100):
                raise NoSePuede("Estás cerca de los límites de FTMO: si saltara el stop, te los comerías.")
            margen = mt5.order_calc_margin(tipo, s, lotes, entrada)
            if margen is None or margen > cta.margin_free * MARGEN_MAX:
                raise NoSePuede("No hay margen libre suficiente para ese lote.")
            relleno = (mt5.ORDER_FILLING_FOK if info.filling_mode & 1 else mt5.ORDER_FILLING_IOC if info.filling_mode & 2
                       else mt5.ORDER_FILLING_RETURN)
            peticion = {"action": mt5.TRADE_ACTION_DEAL, "symbol": s, "volume": float(lotes), "type": tipo, "price": entrada,
                        "sl": float(stop), "deviation": DESVIO, "magic": 0, "comment": "web", "type_time": mt5.ORDER_TIME_GTC, "type_filling": relleno}
            r = mt5.order_check(peticion)             # solo pregunta: no abre nada
            vale = bool(r) and r.retcode == 0
            envio = None
            if enviar and vale:
                try:
                    envio = _enviar(mt5, peticion)
                except Exception as e:                # pudo llegar a abrirse: nunca decir que no
                    P.log(f"Orden real: fallo al enviar o comprobar ({e}).")
                    envio = {"estado": "duda"}
            return {"envio": envio, "robots": robots, "activo": activo, "nombre": nombre, "d": d, "lotes": lotes, "auto": auto, "entrada": entrada, "stop": stop,
                    "riesgo": riesgo, "pct": riesgo / inicial * 100, "divisa": cta.currency, "gestor": a["gestor"], "cuenta": c,
                    "vale": vale, "motivo": (r.comment if r else str(mt5.last_error()))}
        finally:
            mt5.shutdown()                            # solo cierra el enlace con Python; MT5 sigue abierto
    finally:
        P.MT5_LOCK.release()


# ---------------------------------------------------------------- conversación con el bot

MENU = [[("🟢 Comprar US100", "operar us100 c auto"), ("🔴 Vender US100", "operar us100 v auto")],
        [("🟢 Comprar oro", "operar gold c auto"), ("🔴 Vender oro", "operar gold v auto")]]


def leer_enlace(arg):
    """Lo que manda la web en t.me/bot?start=op-us100-c-0p10 -> «us100 c 0.10» (o None si no es una orden)."""
    m = re.fullmatch(r"op-(us100|gold)-([cv])-(auto|\d{1,3}(?:p\d{1,2})?)", arg or "")
    return f"{m.group(1)} {m.group(2)} {m.group(3).replace('p', '.')}" if m else None


def _datos(o):
    puntos = abs(o["entrada"] - o["stop"])
    return [("📦", f"Lote {T.num(o['lotes'])}" + (" · automático" if o["auto"] else "")),
            ("💵", f"Precio {T.num(o['entrada'])}"),
            ("🛑", f"Stop hacia {T.num(o['stop'])} · a {T.num(puntos, 1 if puntos < 100 else 0)} puntos"),
            ("💶", f"Riesgo aproximado {pos.dinero(o['riesgo'], o['divisa'], False)} ({T.num(o['pct'])} %)")]


def _aviso(P, titulo, lineas, sujeto="Operar"):
    return T.mensaje(T.ORDEN, sujeto, titulo, lineas, "✋ Manual", "MODO REAL" if es_real(P) else "modo prueba")


def _pedir_modo(P, real):
    """/operar real pide confirmación; /operar prueba lo quita en el acto."""
    _pendiente.clear()
    if not real:
        _poner_modo(P, False)
        return _aviso(P, "Modo prueba puesto 🧪", ["Aunque confirmes una orden, no se abre nada.",
                                                  "Lo que ya tuvieras abierto sigue igual."]), None
    if es_real(P):
        return _aviso(P, "El modo real ya está puesto", ["Para quitarlo: <code>/operar prueba</code>"]), None
    clave = secrets.token_hex(4)
    _pendiente.update(id=clave, hasta=time.time() + CADUCA, modo=True)
    return (_aviso(P, "¿Activas el modo real? ⚠️", [
                ("🛒", "Cada orden que confirmes <b>se abrirá de verdad</b> en tu cuenta manual."),
                ("🛑", "Irá con su stop, y después la llevará tu gestor si está en su gráfico."),
                ("🧪", "Para volver a la prueba: <code>/operar prueba</code>")]),
            [[("✅ Activar modo real", f"!operar ok {clave}"), ("✖️ Dejarlo en prueba", f"!operar no {clave}")]])


def atender(P, arg):
    """/operar, «us100 c auto», «ok <id>» o «no <id>» -> (texto, botones)."""
    p, real = (arg or "").lower().replace(",", ".").split(), es_real(P)
    if not p:
        return (_aviso(P, "¿Qué quieres hacer?", ["Con el lote automático. Para elegir el lote: <code>/operar us100 compra 0,10</code>.",
                                                 ("⚠️", "<b>Modo real:</b> lo que confirmes se abre. Para quitarlo: <code>/operar prueba</code>") if real else
                                                 ("🧪", "Modo prueba: no se abre nada. Para abrir de verdad: <code>/operar real</code>")]), MENU)
    if p in (["real"], ["prueba"]):
        return _pedir_modo(P, p[0] == "real")
    if p[0] in ("ok", "no") and len(p) == 2:
        return _responder(P, p[0] == "ok", p[1])
    p[0] = {"oro": "gold", "xauusd": "gold", "nasdaq": "us100"}.get(p[0], p[0])
    lado = {"c": 1, "compra": 1, "comprar": 1, "v": -1, "venta": -1, "vender": -1}.get(p[1] if len(p) > 1 else "")
    lote = p[2] if len(p) > 2 else "auto"
    if p[0] not in ACTIVOS or not lado or len(p) > 3 or not (lote == "auto" or re.fullmatch(r"\d{1,3}(\.\d{1,2})?", lote)):
        return _aviso(P, "No entiendo esa orden", ["Prueba así: <code>/operar us100 compra 0,10</code>"]), MENU
    _pendiente.clear()
    try:
        o = preparar(P, p[0], lado, None if lote == "auto" else float(lote))
    except NoSePuede as e:
        return _aviso(P, "No se puede ahora ⚠️", [("💡", T.esc(e))], T.activo(ACTIVOS[p[0]]["simbolo"])), None
    if not o["vale"]:
        return _aviso(P, "MetaTrader no la aceptaría ❌", _datos(o) + [("💡", T.esc(o["motivo"]))], o["nombre"]), None
    clave = secrets.token_hex(4)
    _pendiente.update(id=clave, hasta=time.time() + CADUCA, orden=o, real=real, lotes=None if o["auto"] else o["lotes"])
    return (_aviso(P, f"¿Confirmas la {T.lado(lado > 0)}?", _datos(o)
                   + ([("🤖", "No he podido mirar si tus robots van en contra: su MetaTrader no responde.")] if o["robots"] is None else [])
                   + [("⏳", f"Tienes {CADUCA} segundos"),
                      ("⚠️", "<b>MODO REAL: si confirmas, se abre.</b>") if real else
                      ("🧪", "<b>Modo prueba:</b> aunque confirmes, no se abre nada.")], o["nombre"]),
            [[("✅ Abrir de verdad" if real else "✅ Confirmar", f"!operar ok {clave}"), ("✖️ Cancelar", f"!operar no {clave}")]])


def _responder(P, si, clave):
    if _pendiente.get("id") != clave:                 # ya usada, sustituida por otra, o el puente se reinició
        return _aviso(P, "Esa orden ya no vale", ["Prepara otra desde la web o con /operar."]), None
    pend = dict(_pendiente)
    _pendiente.clear()                                # de un solo uso: pulsar dos veces no la repite
    if pend.get("modo"):                              # era el botón de activar el modo real
        if not si or time.time() > pend["hasta"]:
            return _aviso(P, "Sigue el modo prueba 🧪", ["No se ha cambiado nada."]), None
        _poner_modo(P, True)
        return _aviso(P, "Modo real activado ⚠️", ["Desde ahora, lo que confirmes se abre en tu cuenta manual.",
                                                   "Para quitarlo: <code>/operar prueba</code>"]), MENU
    o, real = pend["orden"], pend["real"]
    if not si:
        return _aviso(P, "Cancelada ✖️", ["No se ha hecho nada."], o["nombre"]), None
    if time.time() > pend["hasta"]:
        return _aviso(P, "Ha caducado ⏳", [f"Pasaron más de {CADUCA} segundos y el precio puede ser otro. Prepara otra."], o["nombre"]), None
    try:
        # se vuelve a mirar todo con el precio de ahora; solo se envía si el modo real estaba puesto al preparar y ahora
        o = preparar(P, o["activo"], o["d"], pend["lotes"], tope=o["lotes"], enviar=real and es_real(P))
    except NoSePuede as e:
        return _aviso(P, "No se puede ahora ⚠️", [("💡", T.esc(e))], o["nombre"]), None
    que = f"({o['nombre']}, {'compra' if o['d'] > 0 else 'venta'}, {o['lotes']:.2f} lotes)"
    if not o["vale"]:
        P.log(f"Orden {que}: MetaTrader no la acepta ({o['motivo']}). No se ha abierto nada.")
        return _aviso(P, "MetaTrader no la acepta ❌", _datos(o) + [("💡", T.esc(o["motivo"])), ("✖️", "No se ha abierto nada.")], o["nombre"]), None
    e = o["envio"]
    if e is None:
        P.log(f"Orden de prueba {que}: MetaTrader la aceptaría. No se ha abierto nada.")
        return _aviso(P, f"Prueba correcta · {T.lado(o['d'] > 0)}", _datos(o) + [
            ("✅", "MetaTrader aceptaría esta orden."), ("🧪", "<b>No se ha abierto nada.</b>")], o["nombre"]), None
    P.log(f"Orden REAL {que}: {e['estado']}" + (f" ({e['motivo']})" if e.get("motivo") else "") + ".")
    if e["estado"] == "rechazada":
        return _aviso(P, "MetaTrader la ha rechazado ❌", [("💡", T.esc(e["motivo"])), ("✖️", "No se ha abierto nada.")], o["nombre"]), None
    if e["estado"] == "duda":
        return _aviso(P, "No sé si se ha abierto ⚠️", [("👀", "<b>Mira tu MetaTrader manual antes de repetirla.</b>"),
                                                       ("💡", "MetaTrader no lo ha confirmado y no veo la operación.")], o["nombre"]), None
    lineas = [("📦", f"Lote {T.num(e['lotes'])}"), ("💵", f"Entrada {T.num(e['precio'])}")]
    if e["stop"]:
        o = {**o, "entrada": e["precio"], "stop": e["stop"]}
        lineas += [("🛑", f"Stop en {T.num(e['stop'])}"), _datos(o)[3], ("🛡️", f"Ahora la lleva {o['gestor']}, si está en su gráfico.")]
    else:
        lineas += [("🚨", "<b>Ha quedado SIN STOP.</b> Mira tu MetaTrader y pónselo ya si tu gestor no lo hace.")]
    return _aviso(P, f"{T.lado(o['d'] > 0)} abierta ✅", lineas, o["nombre"]), None
