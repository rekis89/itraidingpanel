"""
Tus posiciones abiertas en FTMO (MT5): las lee el puente, te avisa por Telegram cuando se abre
o se cierra una operación, y las publica CIFRADAS para que el panel web las enseñe.

SOLO LEE: no abre, no cierra y no cambia ninguna operación, ni toca tus robots.

Cifrado: el repositorio es público, así que las posiciones nunca se suben tal cual. Se cifran con
AES-256-GCM y una clave sacada de tu contraseña (PBKDF2-SHA256, 600.000 vueltas). La contraseña la
eliges tú con configurar_posiciones.bat y no se guarda en ningún sitio: en este ordenador queda solo
la clave derivada (tools/posiciones.json, que no se sube a GitHub). El panel te la pide una vez y la
recuerda en ese navegador. Quien abra el archivo en GitHub solo ve letras sin sentido.
"""
import base64
import datetime as dt
import getpass
import hashlib
import json
import re
import os
import time
from pathlib import Path

CLAVE = Path(__file__).resolve().parent / "posiciones.json"   # clave derivada: solo en este ordenador
ARCHIVO = "posiciones.json"                                     # nombre del archivo cifrado en la rama datos-mt5
VUELTAS = 600_000
BLOQUE = 1024           # el texto se rellena hasta un múltiplo de esto: el tamaño no deja adivinar cuántas hay

# Nombre de cada robot según cómo empieza el comentario de sus operaciones
ROBOTS = {"UTB4": "UT Bot", "ST1": "Supertrend", "STX": "Supertrend_XAU", "RN10": "Rotura NY 10",
          "PV5": "Primera vela NY", "RG9": "Rango NY"}   # los dos últimos ya no los usas: siguen aquí por tu historial
HISTORIAL = "historial.json"                                   # operaciones cerradas, cifradas, para las estadísticas del panel
# Por qué se cerró (DEAL_REASON de MT5)
MOTIVO = {0: "a mano", 1: "a mano (móvil)", 2: "a mano (web)", 3: "el robot", 4: "stop loss",
          5: "take profit", 6: "stop out", 7: "fin de sesión"}
MONEDA = {"EUR": "€", "USD": "$", "GBP": "£"}


# ---------------------------------------------------------------- cifrado

def b64(x):
    return base64.b64encode(x).decode()


def derivar(contrasena, sal, vueltas=VUELTAS):
    return hashlib.pbkdf2_hmac("sha256", contrasena.encode("utf-8"), sal, vueltas, 32)


def leer_clave():
    try:
        c = json.loads(CLAVE.read_text(encoding="utf-8"))
        return {"sal": base64.b64decode(c["sal"]), "vueltas": int(c["vueltas"]), "clave": base64.b64decode(c["clave"])}
    except Exception:
        return None


def cifrar(datos, conf):
    """{datos} -> lo que se publica: {"v", "vueltas", "sal", "iv", "datos"} (AES-256-GCM)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM   # solo hace falta si has puesto contraseña
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    texto += b" " * (-len(texto) % BLOQUE)
    iv = os.urandom(12)
    return {"v": 1, "cifrado": "AES-256-GCM", "kdf": "PBKDF2-SHA256", "vueltas": conf["vueltas"],
            "sal": b64(conf["sal"]), "iv": b64(iv), "datos": b64(AESGCM(conf["clave"]).encrypt(iv, texto, None))}


def descifrar(pub, conf):
    """Lo contrario (para las pruebas: el panel lo hace en el navegador con Web Crypto)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    texto = AESGCM(conf["clave"]).decrypt(base64.b64decode(pub["iv"]), base64.b64decode(pub["datos"]), None)
    return json.loads(texto.decode("utf-8"))


def configurar():
    """Elige la contraseña para ver tus posiciones en el panel (con configurar_posiciones.bat)."""
    try:
        import cryptography  # noqa: F401
    except ImportError:
        raise SystemExit("Falta el paquete «cryptography». Ejecuta configurar_posiciones.bat (lo instala solo).")
    print("CONTRASEÑA PARA VER TUS POSICIONES EN EL PANEL\n")
    print("Tus posiciones se suben cifradas: sin esta contraseña nadie puede leerlas.")
    print("El panel te la pedirá una vez en cada navegador (ordenador, móvil...).")
    print("No se guarda en ningún sitio: si la olvidas, vuelve a ejecutar esto y elige otra.")
    print("Usa una que no uses en otras webs. Mínimo 10 caracteres. Al escribirla no se ve nada: es normal.\n")
    if CLAVE.exists():
        print("Ya tenías una puesta: si eliges otra, el panel te pedirá la nueva.\n")
    while True:
        c1 = getpass.getpass("Escribe la contraseña y pulsa Intro: ")
        if len(c1) < 10:
            print("   Es demasiado corta: mínimo 10 caracteres.\n")
            continue
        if getpass.getpass("Escríbela otra vez: ") != c1:
            print("   No coinciden. Vuelve a probar.\n")
            continue
        break
    print("\nPreparando la clave (unos segundos)...")
    sal = os.urandom(16)
    clave = derivar(c1, sal)
    CLAVE.write_text(json.dumps({"sal": b64(sal), "vueltas": VUELTAS, "clave": b64(clave)}), encoding="utf-8")
    print("Lista ✔  Guardada en tools\\posiciones.json (solo una clave sacada de ella, nunca la contraseña; no se sube a GitHub).")
    print("Tus posiciones aparecerán en el panel en 1 minuto como mucho, con el puente encendido.")


# ---------------------------------------------------------------- leer MT5 (con el puente ya conectado)

def robot(comentario, magic):
    if not magic:
        return "a mano"
    pref = (comentario or "").split(" ")[0]
    return ROBOTS.get(pref, pref or f"robot {magic}")


def foto(mt5, desfase):
    """Posiciones abiertas y cuenta ahora mismo, o None si MT5 no responde. desfase: segundos servidor - UTC."""
    pos = mt5.positions_get()
    cuenta = mt5.account_info()
    if pos is None or cuenta is None:
        return None
    lista = []
    for p in pos:
        lista.append({
            "ticket": int(p.ticket), "simbolo": p.symbol, "tipo": "compra" if p.type == 0 else "venta",
            "lotes": round(float(p.volume), 2), "entrada": float(p.price_open), "actual": float(p.price_current),
            "sl": float(p.sl) or None, "tp": float(p.tp) or None,
            "beneficio": round(float(p.profit) + float(p.swap), 2),
            "abierta": int(p.time) - desfase, "robot": robot(p.comment, p.magic),
        })
    lista.sort(key=lambda x: x["abierta"])
    return {"hora": int(time.time()), "divisa": cuenta.currency, "balance": round(float(cuenta.balance), 2),
            "equidad": round(float(cuenta.equity), 2), "flotante": round(sum(x["beneficio"] for x in lista), 2),
            "posiciones": lista}


def cierre(mt5, ticket, desfase):
    """Cómo acabó una posición: resultado total (con comisiones y swap), precio, hora y motivo. None si aún no está."""
    deals = mt5.history_deals_get(position=ticket)
    if not deals:
        return None
    salidas = [d for d in deals if d.entry in (1, 3)]          # DEAL_ENTRY_OUT / OUT_BY
    if not salidas:
        return None
    ultima = max(salidas, key=lambda d: d.time_msc)
    total = sum(float(d.profit) + float(d.swap) + float(d.commission) + float(getattr(d, "fee", 0)) for d in deals)
    return {"resultado": round(total, 2), "salida": float(ultima.price), "hora": int(ultima.time) - desfase,
            "motivo": MOTIVO.get(int(ultima.reason), "otro motivo")}


def historial(mt5, desfase):
    """Todas las operaciones cerradas de la cuenta, para las estadísticas del panel.

    Cada una: [abierta, cerrada (UTC), robot, símbolo, 1 compra / -1 venta, lotes, entrada, salida,
               resultado (con comisiones y swap), riesgo inicial en dinero (None si abrió sin stop), motivo del cierre]
    El riesgo sale del stop que llevaba la orden de apertura (o del «R=» del comentario del robot).
    Devuelve (operaciones, depósitos)."""
    desde, hasta = dt.datetime(2000, 1, 1), dt.datetime.now() + dt.timedelta(days=2)
    deals = mt5.history_deals_get(desde, hasta) or []
    stops = {}
    for o in mt5.history_orders_get(desde, hasta) or []:
        if o.sl and o.position_id not in stops:
            stops[o.position_id] = (o.time_setup_msc, float(o.sl))
        elif o.sl and o.time_setup_msc < stops[o.position_id][0]:
            stops[o.position_id] = (o.time_setup_msc, float(o.sl))
    por_pos, depositos = {}, 0.0
    for d in deals:
        if d.type == 2:                                       # balance: depósitos y retiradas
            depositos += float(d.profit)
        elif d.type in (0, 1):
            por_pos.setdefault(d.position_id, []).append(d)
    ops = []
    for pid, lista in por_pos.items():
        entradas = [d for d in lista if d.entry == 0]
        salidas = [d for d in lista if d.entry in (1, 3)]
        if not entradas or not salidas:
            continue                                          # aún abierta
        lotes = sum(float(d.volume) for d in entradas)
        if any(d.entry == 0 for d in lista if d.time_msc > max(x.time_msc for x in salidas)):
            continue                                          # reabierta tras cerrar: aún abierta
        e0 = min(entradas, key=lambda d: d.time_msc)
        ultima = max(salidas, key=lambda d: d.time_msc)
        lado = 1 if e0.type == 0 else -1
        entrada = sum(float(d.price) * float(d.volume) for d in entradas) / lotes
        vs = sum(float(d.volume) for d in salidas) or 1
        salida = sum(float(d.price) * float(d.volume) for d in salidas) / vs
        total = sum(float(d.profit) + float(d.swap) + float(d.commission) + float(getattr(d, "fee", 0)) for d in lista)
        riesgo = None
        stop = stops.get(pid, (0, 0.0))[1]
        if not stop:
            m = re.search(r"\b[Rr]=([\d.]+)", e0.comment or "")
            if m:
                stop = entrada - lado * float(m.group(1))
        if stop and (stop - entrada) * lado < 0:
            try:
                v = mt5.order_calc_profit(0 if lado > 0 else 1, e0.symbol, lotes, entrada, stop)
                riesgo = round(abs(v), 2) if v else None
            except Exception:
                riesgo = None
        ops.append([int(e0.time) - desfase, int(ultima.time) - desfase, robot(e0.comment, e0.magic), e0.symbol, lado,
                    round(lotes, 2), round(entrada, 5), round(salida, 5), round(total, 2), riesgo,
                    MOTIVO.get(int(ultima.reason), "otro motivo")])
    ops.sort(key=lambda x: x[1])
    return ops, round(depositos, 2)


def cerradas_hoy(mt5, desfase):
    """Resultado de las operaciones cerradas hoy (hora de tu ordenador): (cuántas, ganadas, total)."""
    inicio = dt.datetime.combine(dt.date.today(), dt.time()).timestamp()
    ahora = dt.datetime.now()
    deals = mt5.history_deals_get(ahora - dt.timedelta(days=2), ahora + dt.timedelta(days=1)) or []
    por_pos = {}
    for d in deals:
        if d.type not in (0, 1):                              # solo compras/ventas (no depósitos)
            continue
        por_pos.setdefault(d.position_id, []).append(d)
    n = ganadas = 0
    total = 0.0
    for lista in por_pos.values():
        salidas = [d for d in lista if d.entry in (1, 3)]
        if not salidas or int(max(salidas, key=lambda d: d.time).time) - desfase < inicio:
            continue
        r = sum(float(d.profit) + float(d.swap) + float(d.commission) + float(getattr(d, "fee", 0)) for d in lista)
        n += 1
        ganadas += r > 0
        total += r
    return n, ganadas, round(total, 2)


# ---------------------------------------------------------------- límites de FTMO
# Reglas de FTMO (2-Step y Swing): pérdida diaria máxima 5 % del balance inicial, contada desde el balance
# a las 0:00 de Praga (CE(S)T) e incluyendo lo flotante; pérdida máxima 10 % fija del balance inicial.
# Objetivo de beneficio: 10 % en el Challenge, 5 % en la Verification, ninguno en la cuenta FTMO.
FTMO_DIARIA = 0.05
FTMO_MAXIMA = 0.10
FTMO_FASES = {"challenge": ("Challenge", 0.10), "verification": ("Verification", 0.05), "financiada": ("Cuenta FTMO", None)}


def _ultimo_domingo(anio, mes):
    d = dt.date(anio, mes + 1, 1) - dt.timedelta(days=1) if mes < 12 else dt.date(anio, 12, 31)
    return d - dt.timedelta(days=(d.weekday() + 1) % 7)


def hora_praga(ts):
    """Horas de diferencia de Praga con UTC en ese instante: 2 en verano (del último domingo de marzo al de octubre, a la 1:00 UTC), 1 en invierno."""
    u = dt.datetime.fromtimestamp(ts, dt.timezone.utc)
    ini = dt.datetime.combine(_ultimo_domingo(u.year, 3), dt.time(1), dt.timezone.utc)
    fin = dt.datetime.combine(_ultimo_domingo(u.year, 10), dt.time(1), dt.timezone.utc)
    return 2 if ini <= u < fin else 1


def medianoche_praga(ts):
    """Instante (UTC, en segundos) de las últimas 0:00 de Praga: cuando FTMO reinicia la pérdida diaria."""
    off = hora_praga(ts) * 3600
    m = (int(ts) + off) // 86400 * 86400 - off
    return m if hora_praga(m) * 3600 == off else m + (off - hora_praga(m) * 3600)   # el día del cambio de hora


def balance_inicio_dia(mt5, desfase, balance, ahora=None):
    """Balance a las 0:00 de Praga: el de ahora menos todo lo que ha entrado o salido desde entonces."""
    desde = medianoche_praga(ahora or time.time())
    hoy = dt.datetime.now()
    deals = mt5.history_deals_get(hoy - dt.timedelta(days=2), hoy + dt.timedelta(days=1)) or []
    cambio = sum(float(d.profit) + float(d.swap) + float(d.commission) + float(getattr(d, "fee", 0))
                 for d in deals if int(d.time) - desfase >= desde)
    return round(balance - cambio, 2)


def limites_ftmo(f):
    """Lo que queda hasta cada límite de FTMO con la equidad de ahora, o None si la cuenta no es de FTMO."""
    c = f.get("ftmo")
    if not c:
        return None
    ini, eq = float(c["inicial"]), float(f["equidad"])
    dia_tope, max_tope = FTMO_DIARIA * ini, FTMO_MAXIMA * ini
    suelo_dia = c["balance_dia"] - dia_tope
    suelo_max = ini - max_tope
    nombre, pct = FTMO_FASES.get(c.get("fase"), ("FTMO", None))
    return {"fase": nombre, "inicial": ini,
            "suelo_dia": round(suelo_dia, 2), "queda_dia": round(eq - suelo_dia, 2), "tope_dia": dia_tope,
            "usado_dia": max(0.0, (c["balance_dia"] - eq) / dia_tope),
            "suelo_max": round(suelo_max, 2), "queda_max": round(eq - suelo_max, 2), "tope_max": max_tope,
            "usado_max": max(0.0, (ini - eq) / max_tope),
            "objetivo": round(ini * pct, 2) if pct else None, "ganado": round(eq - ini, 2)}


# ---------------------------------------------------------------- textos

def num(x, dec=2):
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def dinero(x, divisa, signo=True):
    s = num(abs(x))
    m = MONEDA.get(divisa, divisa)
    return f"{'+' if x > 0 and signo else '−' if x < 0 else ''}{s} {m}"


def nombre(simbolo):
    return {"US100.cash": "US100", "XAUUSD": "Oro"}.get(simbolo, simbolo)


def duracion(segundos):
    m = max(0, int(segundos // 60))
    if m < 60:
        return f"{m} min"
    if m < 48 * 60:
        return f"{m // 60} h {m % 60} min"
    return f"{m // 1440} días"


def hora(ts):
    d = dt.datetime.fromtimestamp(ts)
    return f"{d:%H:%M}" if d.date() == dt.date.today() else f"{d:%d/%m %H:%M}"


def quien(p, sep=" · "):
    """«robot: UT Bot» (nada si la abriste tú a mano: eso ya lo dice la cuenta)."""
    return "" if p["robot"] == "a mano" else f"{sep}robot: {p['robot']}"


def _origen(p, etiqueta):
    """Pie de los avisos de operaciones: la cuenta y quién la abrió (el robot o tú a mano)."""
    return etiqueta or "", "a mano" if p["robot"] == "a mano" else p["robot"]


def texto_abierta(p, etiqueta=None):
    import plantilla as T
    compra = p["tipo"] == "compra"
    sl = f"🛑 Stop {num(p['sl'])}" if p["sl"] else "🛑 Sin stop ⚠️"
    tp = f"🎯 Objetivo {num(p['tp'])}" if p["tp"] else "🎯 Sin objetivo"
    return T.mensaje(T.ABIERTA, nombre(p["simbolo"]), f"{T.lado(compra)} abierta", [
        ("💵", f"Entrada {num(p['entrada'])} · 📦 {num(p['lotes'])} lotes"),
        f"{sl} · {tp}"], *_origen(p, etiqueta), p["abierta"])


def texto_cerrada(p, c, divisa, etiqueta=None):
    import plantilla as T
    r = c["resultado"]
    emoji, que = (T.GANADA, "GANADA") if r > 0 else (T.PERDIDA, "PERDIDA") if r < 0 else (T.A_CERO, "A CERO")
    motivo = c["motivo"] if c["motivo"].startswith("a mano") else f"por {c['motivo']}"
    return T.mensaje(emoji, nombre(p["simbolo"]), f"{que} {dinero(r, divisa)}", [
        (T.punto(p["tipo"] == "compra"), f"{p['tipo'].upper()} de {num(p['lotes'])} lotes · {num(p['entrada'])} → {num(c['salida'])}"),
        ("📝", f"Cerrada {T.esc(motivo)} · duró {duracion(c['hora'] - p['abierta'])}")],
        *_origen(p, etiqueta), c["hora"])


def texto_parcial(p, antes, divisa, etiqueta=None):
    import plantilla as T
    return T.mensaje(T.PARCIAL, nombre(p["simbolo"]), f"Cierre parcial de la {T.lado(p['tipo'] == 'compra', p['tipo'].upper())}", [
        ("📦", f"De {num(antes)} a {num(p['lotes'])} lotes"),
        ("💰", f"Lo que queda va {dinero(p['beneficio'], divisa)}")], *_origen(p, etiqueta))


def texto_lista(cuentas):
    """Mensaje de /posiciones. cuentas: fotos de cada cuenta (o {"nombre", "icono", "sin_datos"} si no se pudo leer)."""
    horas = [f["hora"] for f in cuentas if not f.get("sin_datos")]
    lineas = [f"💼 <b>Tus posiciones</b> · {dt.datetime.fromtimestamp(max(horas) if horas else time.time()):%H:%M}"]
    for f in cuentas:
        lineas += ["", f"{f['icono']} <b>Cuenta {f['nombre']}</b>"]
        if f.get("sin_datos"):
            lineas.append("Su MetaTrader está cerrado o no responde: no puedo leerla.")
            continue
        div = f["divisa"]
        if not f["posiciones"]:
            lineas.append("Ninguna operación abierta.")
        for p in f["posiciones"]:
            flecha = "🟢" if p["tipo"] == "compra" else "🔴"
            sl = f"SL {num(p['sl'])}" if p["sl"] else "sin SL"
            tp = f"TP {num(p['tp'])}" if p["tp"] else "sin TP"
            lineas += [f"{flecha} <b>{nombre(p['simbolo'])} {p['tipo'].upper()} {num(p['lotes'])}</b> · <b>{dinero(p['beneficio'], div)}</b>",
                       f"   {num(p['entrada'])} → {num(p['actual'])} · {sl} · {tp}",
                       f"   {quien(p, '')}{' · ' if quien(p, '') else ''}abierta hace {duracion(f['hora'] - p['abierta'])}"]
        lineas.append(f"Flotante <b>{dinero(f['flotante'], div)}</b> · Equidad {dinero(f['equidad'], div, False)}"
                      f" · Balance {dinero(f['balance'], div, False)}")
        hoy = f.get("hoy")
        if hoy and hoy[0]:
            lineas.append(f"Cerradas hoy: {hoy[0]} ({hoy[1]} ganadas) · {dinero(hoy[2], div)}")
        elif hoy:
            lineas.append("Hoy no se ha cerrado ninguna.")
        lim = limites_ftmo(f)
        if lim:
            obj = (f" · objetivo {dinero(lim['ganado'], div)} de {dinero(lim['objetivo'], div, False)}" if lim["objetivo"] else "")
            lineas.append(f"FTMO {lim['fase']}: hoy puedes perder aún <b>{dinero(max(lim['queda_dia'], 0), div, False)}</b>"
                          f" · en total {dinero(max(lim['queda_max'], 0), div, False)}{obj}")
    return "\n".join(lineas)
