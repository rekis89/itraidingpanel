"""
Órdenes del bot de Telegram: le escribes al bot y te contesta tu ordenador (el puente MT5).

El puente lo arranca en un hilo aparte (escuchar), que pregunta a Telegram por mensajes nuevos
sin parar (espera larga de 25 s: contesta en 1-2 segundos y apenas gasta). Solo contesta a tu
chat (el de telegram.json): si otra persona encuentra el bot, no le responde nada.

Órdenes: /menu /estado /precio /posiciones /senales /eventos /ajustes /pausa /reanudar /analisis /resumen
/semanal /cierre /operar /panel /chat /ayuda. También valen sin barra y con tildes (p. ej. «señales 1h»).
"""
import datetime as dt
import html
import json
import re
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path

import analisis_diario as ad
import operar
import posiciones as pos
import resumen_semanal as rs
import senales

P = None                       # el módulo del puente; lo pone escuchar()
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
DIAS_C = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
ANTIGUO = 10 * 60              # al encender el ordenador no hace caso de órdenes de hace más de 10 min

# (orden, descripción) en el orden en que salen en el menú «/» de Telegram
COMANDOS = [
    ("menu", "Botones con todas las órdenes"),
    ("estado", "¿Funcionan el puente y MT5?"),
    ("precio", "Precios del US100, el oro y el bitcoin"),
    ("posiciones", "Tus operaciones abiertas (robots y manual)"),
    ("senales", "Cómo están ahora tus indicadores"),
    ("eventos", "Eventos de alto impacto de hoy y mañana"),
    ("ajustes", "Qué avisos tienes activados"),
    ("pausa", "Silenciar los avisos un rato (p. ej. /pausa 1h)"),
    ("reanudar", "Volver a activar los avisos"),
    ("analisis", "Análisis del día con Gemini, ahora"),
    ("resumen", "Resumen rápido con Gemini, ahora"),
    ("semanal", "Resumen semanal de las señales, ahora"),
    ("cierre", "Cierre del día (cuentas, señales y mañana), ahora"),
    ("operar", "Comprar o vender en la cuenta manual"),
    ("panel", "Enlace a tu panel"),
    ("chat", "Tu número de chat"),
    ("ayuda", "Qué puedo hacer"),
]
ALIAS = {"start": "menu", "inicio": "menu", "botones": "menu", "precios": "precio", "cotizacion": "precio",
         "senal": "senales", "indicadores": "senales", "noticias": "eventos", "calendario": "eventos",
         "configuracion": "ajustes", "avisos": "ajustes", "silencio": "pausa", "pausar": "pausa",
         "activar": "reanudar", "seguir": "reanudar", "help": "ayuda", "web": "panel",
         "posicion": "posiciones", "operaciones": "posiciones", "operacion": "posiciones", "abiertas": "posiciones",
         "trades": "posiciones", "cuenta": "posiciones", "cierre_dia": "cierre", "dia": "cierre", "balance": "cierre"}
MENU = [
    [("📊 Estado", "estado"), ("💰 Precios", "precio")],
    [("💼 Posiciones", "posiciones"), ("📈 Señales", "senales")],
    [("📅 Eventos", "eventos"), ("🗓 Semanal", "semanal")],
    [("🌙 Cierre del día", "cierre"), ("🛒 Operar", "operar")],
    [("📰 Análisis", "analisis"), ("⚡ Resumen", "resumen")],
    [("⏸ Pausa", "pausa"), ("▶️ Reanudar", "reanudar")],
    [("⚙️ Ajustes", "ajustes")],
]
_gemini = {}                   # tarea -> proceso de Gemini en marcha (para no lanzar dos a la vez)


# ---------------------------------------------------------------- utilidades

def sin_tildes(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def num(x, dec=2):
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def hace(segundos):
    m = int(segundos // 60)
    if m < 1:
        return "hace un momento"
    if m < 60:
        return f"hace {m} min"
    return f"hace {m // 60} h {m % 60} min" if m < 48 * 60 else f"hace {m // 1440} días"


def cuando(ts, con_dia=None):
    """«12:45», o «vie 12:45» si no es hoy."""
    d = dt.datetime.fromtimestamp(ts)
    if con_dia or (con_dia is None and d.date() != dt.date.today()):
        return f"{DIAS_C[d.weekday()]} {d:%H:%M}"
    return f"{d:%H:%M}"


def botones(filas):
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in fila] for fila in filas]}


def responder(cfg, texto, filas=None, editar=None):
    """Manda (o, con editar = id del mensaje, cambia) un mensaje con formato HTML y botones opcionales."""
    datos = {"chat_id": cfg["chat_id"], "text": texto, "parse_mode": "HTML", "disable_web_page_preview": True}
    if filas:
        datos["reply_markup"] = botones(filas)
    if editar:
        try:
            return P.telegram("editMessageText", cfg["token"], {**datos, "message_id": editar})
        except RuntimeError as e:
            if "not modified" in str(e):
                return None
    return P.telegram("sendMessage", cfg["token"], datos)


def leer_json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def datos_actuales():
    """Las velas que leyó el bucle en su última vuelta; si no hay (MT5 cerrado), las últimas publicadas."""
    datos = P.ESTADO.get("datos")
    if datos:
        return datos, False
    return {a: leer_json(P.PUB / a) for a in P.SIMBOLOS.values() if leer_json(P.PUB / a)}, True


# ---------------------------------------------------------------- órdenes

def o_ayuda(cfg, arg):
    lineas = ["🤖 <b>Esto es lo que puedo hacer</b>", ""]
    lineas += [f"/{c} · {d}" for c, d in COMANDOS]
    lineas += ["", "Ejemplos: <code>/pausa 2h</code> · <code>/pausa hasta 18:30</code> · <code>/pausa mañana</code> · "
               "<code>/senales 1h</code> · <code>/eventos semana</code>",
               "También puedes escribirlas sin barra (por ejemplo «precio») o pulsar /menu."]
    return "\n".join(lineas), MENU


def o_menu(cfg, arg):
    return "☰ <b>¿Qué quieres ver?</b>\nPulsa un botón (o escribe /ayuda para ver todas las órdenes).", MENU


def o_panel(cfg, arg):
    return f"🌐 Tu panel: {P.PANEL}", None


def o_chat(cfg, arg):
    return f"Tu número de chat es <code>{cfg['chat_id']}</code> (es el que va en Ajustes del panel).", None


def texto_estado_tarea(nombre, hora, archivo, cuando_txt):
    if hora is None:
        return f"• {nombre}: no (actívalo en Ajustes del panel)"
    est = leer_json(archivo, {}) or {}
    hoy = f"{dt.date.today():%Y-%m-%d}"
    extra = ""
    if est.get("dia") == hoy or est.get("semana"):
        if est.get("enviado"):
            extra = " · ✅ enviado"
        elif est.get("error"):
            extra = f" · ⚠️ falló: {html.escape(str(est['error'])[:80])}"
    return f"• {nombre}: {cuando_txt} a las {hora}:00{extra}"


def o_estado(cfg, arg):
    E, ahora = P.ESTADO, time.time()
    lineas = [f"🟢 <b>Puente funcionando</b> · desde {cuando(E['inicio'])} ({hace(ahora - E['inicio'])})"]
    datos = E.get("datos") or {}
    if E.get("error"):
        lineas.append(f"MT5: ⚠️ no se puede leer desde las {cuando(E['error_desde'])}: {html.escape(E['error'][:150])}")
    elif datos:
        velas = []
        for d in datos.values():
            cinco = d["velas"].get("5m") or []
            if cinco:
                velas.append(f"{senales.NOMBRE.get(d['simbolo'], d['simbolo'])} {cuando(cinco[-1][0] + 300)}")
        lineas.append(f"MT5: ✅ conectado · última vela de 5M: {', '.join(velas)}")
        if P.sin_velas_nuevas(datos):
            lineas.append("   ⚠️ no llegan velas nuevas con el mercado abierto: ¿está MT5 conectado a FTMO?")
    else:
        lineas.append("MT5: todavía no lo he leído (espera a la próxima vuelta, como mucho 5 min)")
    lineas.append(f"Mercado de EE. UU.: {'abierto 🟢' if P.mercado_abierto() else 'cerrado 🔴'}")
    if E.get("ultima_pub"):
        lineas.append(f"Panel web: datos enviados {hace(ahora - E['ultima_pub'])}")
    # avisos
    pausa = P.pausa_hasta()
    if cfg.get("activo") is False:
        avisos = "en pausa desde Ajustes del panel ⏸"
    elif pausa:
        avisos = f"silenciados hasta {cuando(pausa)} ⏸ (/reanudar)"
    elif P.en_silencio(cfg):
        h = cfg.get("horario") or [0, 0]
        avisos = f"fuera de tu horario (de {h[0]} a {h[1]} h) 🌙"
    else:
        avisos = "activados ✅"
    lineas += ["", f"Avisos: {avisos}", "<b>Envíos programados</b>",
               texto_estado_tarea("Análisis del día", cfg.get("analisis"), P.TAREAS["analisis"]["estado"], "de lunes a viernes"),
               texto_estado_tarea("Resumen rápido", cfg.get("resumen"), P.TAREAS["resumen"]["estado"], "de lunes a viernes"),
               texto_estado_tarea("Resumen semanal", cfg.get("semanal"), P.SEMANAL, "los sábados"),
               texto_estado_tarea("Cierre del día", cfg.get("cierre", P.CIERRE_POR_DEFECTO), P.CIERRE, "todos los días")]
    lineas.append("Clave de Gemini en el ordenador: " + ("✅" if ad.GEMINI.exists() else "❌ falta (configurar_gemini.bat)"))
    lineas.append("Aviso si el puente falla: " + ("✅ (GitHub te avisa si el ordenador se apaga)" if cfg.get("vigilar", True) else "❌"))
    fotos = E.get("posiciones")
    if fotos:
        lineas.append(f"<b>Tus operaciones</b> (avisos {'✅' if cfg.get('posiciones', True) else '❌'})")
        for f in P.lista_cuentas(fotos):
            if f.get("sin_datos"):
                lineas.append(f"• {f['icono']} {f['nombre']}: su MetaTrader está cerrado o no responde")
                continue
            n = len(f["posiciones"])
            abiertas = f"{n} abierta{'s' if n != 1 else ''} ({pos.dinero(f['flotante'], f['divisa'])})" if n else "ninguna abierta"
            lineas.append(f"• {f['icono']} {f['nombre']}: {abiertas}")
    lineas.append("Posiciones en el panel: " + ("✅ (cifradas)" if pos.leer_clave() else "❌ sin contraseña (configurar_posiciones.bat)"))
    return "\n".join(lineas), [[("🔄 Actualizar", "!estado"), ("☰ Menú", "menu")]]


def ticks():
    """Último precio de cada símbolo en MT5 ahora mismo (o None si MT5 no responde)."""
    if not P.MT5_LOCK.acquire(timeout=30):
        return None
    try:
        P.conectar()
        try:
            out = {}
            for s in P.SIMBOLOS:
                t = P.mt5.symbol_info_tick(s)
                if t and t.bid:
                    out[s] = (float(t.bid), int(t.time))
            return out
        finally:
            P.mt5.shutdown()
    except Exception:
        return None
    finally:
        P.MT5_LOCK.release()


def o_precio(cfg, arg):
    datos, publicados = datos_actuales()
    vivos = ticks() or {}
    lineas = [f"💰 <b>Precios</b> · {dt.datetime.now():%H:%M}"]
    for d in datos.values():
        s = d["simbolo"]
        cinco, dia = d["velas"].get("5m") or [], d["velas"].get("1d") or []
        if not cinco:
            continue
        precio = vivos[s][0] if s in vivos else cinco[-1][4]
        # cierre de referencia: el del día anterior al de la última vela de 5 min
        ref = None
        if dia:
            ref = dia[-1][4] if cinco[-1][0] >= dia[-1][0] + 86400 else (dia[-2][4] if len(dia) > 1 else None)
        dia_vela = dt.datetime.fromtimestamp(cinco[-1][0]).date()
        cuando_var = "hoy" if dia_vela == dt.date.today() else f"el {DIAS[dia_vela.weekday()]}"
        var = f" ({(precio / ref - 1) * 100:+.2f}% {cuando_var})".replace(".", ",") if ref else ""
        nota = "" if s in vivos else f" · <i>último dato {cuando(cinco[-1][0] + 300)}</i>"
        lineas.append(f"{'📈' if s.startswith('US100') else '🥇'} {senales.NOMBRE.get(s, s)}: <b>{num(precio)}</b>{var}{nota}")
    try:
        b = json.loads(ad._get("https://api.binance.com/api/v3/ticker/24hr?symbol=BTCUSDT", espera=10))
        cambio = f"{float(b['priceChangePercent']):+.2f}".replace(".", ",")
        lineas.append(f"₿ Bitcoin: <b>{num(float(b['lastPrice']))} $</b> ({cambio}% en 24 h)")
    except Exception:
        lineas.append("₿ Bitcoin: sin datos de Binance ahora mismo")
    lineas.append("<i>US100 y oro de tu MT5 (FTMO) · bitcoin de Binance</i>"
                  + ("" if vivos else "\n<i>MT5 no responde: son los últimos precios que leí.</i>"))
    return "\n".join(lineas), [[("🔄 Actualizar", "!precio"), ("☰ Menú", "menu")]]


def o_posiciones(cfg, arg):
    fotos, viejo = P.leer_posiciones(), ""
    if not fotos or all(f is None for f in fotos.values()):
        fotos = P.ESTADO.get("posiciones")
        if not fotos:
            return "⚠️ No puedo leer tus MetaTrader ahora mismo (¿están abiertos?).", [[("🔄 Reintentar", "!posiciones"), ("☰ Menú", "menu")]]
        hora = max(f["hora"] for f in fotos.values() if f)
        viejo = f"\n\n<i>MT5 no responde: es lo último que leí, a las {cuando(hora)}.</i>"
    cerrar = [] if viejo else operar.botones_cerrar(fotos)      # ❌ por cada operación de la cuenta manual
    return pos.texto_lista(P.lista_cuentas(fotos)) + viejo, cerrar + [[("🔄 Actualizar", "!posiciones"), ("☰ Menú", "menu")]]


def estado_indicadores(d, tf):
    """Líneas con cómo están ahora los indicadores de un símbolo en una temporalidad."""
    s = d["simbolo"]
    velas = (d["velas"].get(tf) or [])[-senales.VENTANA:]
    if len(velas) < 210:
        return [f"• {senales.NOMBRE.get(s, s)}: sin velas suficientes en {senales.NOMBRE_TF[tf]}"]
    t, h, l, c = senales._columnas(velas)
    dur = senales.DURACION[tf]
    cab = f"<b>{senales.NOMBRE.get(s, s)}</b> · {num(c[-1])}"
    flecha = lambda x: "🟢" if x > 0 else "🔴"
    def desde(tend):
        i = len(tend) - 1
        while i > 0 and tend[i - 1] == tend[-1]:
            i -= 1
        return i
    if senales.SISTEMA.get(s) == "xau":
        tend = senales.super_trend(h, l, c, senales.XAU["atr"], senales.XAU["mult"])
        i = desde(tend)
        cambio = senales.senales_ultima_vela(s, tf, d["velas"][tf][:len(d["velas"][tf]) - (len(velas) - 1 - i)],
                                             d["velas"].get("4h"), d.get("desfase_servidor_h", 2))
        opera = ""
        if "ok" in cambio:
            opera = " · el robot la opera ✅"
        elif "no" in cambio:
            opera = " · el robot no la opera (" + ("fuera de hora" if cambio["no"][1] == "hora" else "contra el H4") + ")"
        h4 = senales._filtro_h4(t, dur, (d["velas"].get("4h") or [])[-senales.VENTANA:])[-1]
        mov = (c[-1] - c[i]) * tend[-1]
        return [cab,
                f"• Supertrend_XAU: {flecha(tend[-1])} {'alcista' if tend[-1] > 0 else 'bajista'} desde {cuando(t[i] + dur)} "
                f"({'+' if mov >= 0 else '−'}{num(abs(mov))} $){opera}",
                f"• Filtro H4: {flecha(h4) if h4 else '⚪'} {'alcista' if h4 > 0 else 'bajista' if h4 < 0 else 'sin datos'}"]
    ut = senales.ut_bot(h, l, c, senales.UT["key"], senales.UT["atr"])
    tend = senales.super_trend(h, l, c, senales.ST["atr"], senales.ST["mult"])
    k = next((j for j in range(len(ut) - 1, -1, -1) if ut[j]), None)
    if k is None:
        linea_ut = "• UT Bot: sin señales en las últimas 300 velas"
    else:
        mov = (c[-1] - c[k]) * ut[k]
        linea_ut = (f"• UT Bot: última señal {flecha(ut[k])} {'COMPRA' if ut[k] > 0 else 'VENTA'} {cuando(t[k] + dur)} "
                    f"a {num(c[k])} ({'+' if mov >= 0 else '−'}{num(abs(mov))} puntos)")
    i = desde(tend)
    return [cab, linea_ut,
            f"• Supertrend: {flecha(tend[-1])} {'alcista' if tend[-1] > 0 else 'bajista'} desde {cuando(t[i] + dur)}"]


def o_senales(cfg, arg):
    arg = arg.lower().replace(" ", "")
    tf = {"5": "5m", "5m": "5m", "15": "15m", "15m": "15m", "1h": "1h", "h1": "1h", "60": "1h", "4h": "4h", "h4": "4h",
          "d": "1d", "1d": "1d", "diario": "1d"}.get(arg) or P.temporalidades_semanal(cfg)[0]
    datos, publicados = datos_actuales()
    vela = None
    lineas = []
    for d in datos.values():
        lineas += estado_indicadores(d, tf) + [""]
        v = d["velas"].get(tf) or []
        if v:
            vela = v[-1][0] + senales.DURACION[tf]
    cab = f"📈 <b>Tus indicadores · {senales.NOMBRE_TF[tf]}</b>" + (f" · vela cerrada {cuando(vela)}" if vela else "")
    pie = "<i>Revisa el gráfico antes de operar.</i>" + ("\n<i>MT5 no responde: son las últimas velas que leí.</i>" if publicados else "")
    filas = [[(("· " if t == tf else "") + senales.NOMBRE_TF[t], f"!senales {t}") for t in ("5m", "15m", "1h", "4h", "1d")],
             [("☰ Menú", "menu")]]
    return "\n".join([cab, ""] + lineas + [pie]), filas


def o_eventos(cfg, arg):
    conf = cfg.get("noticias") or P.NOTICIAS_POR_DEFECTO
    divisas = conf.get("divisas", ["USD"])
    hoy = dt.date.today()
    semana = "semana" in sin_tildes(arg.lower())
    eventos = []
    for e in P.calendario():
        if e.get("impact") != "High" or e.get("country") not in divisas:
            continue
        try:
            t = dt.datetime.fromisoformat(e["date"]).astimezone().replace(tzinfo=None)
        except (KeyError, ValueError):
            continue
        if t.date() >= hoy:
            eventos.append((t, e))
    eventos.sort(key=lambda x: x[0])
    aviso = ""
    if not semana:
        cerca = [x for x in eventos if x[0].date() <= hoy + dt.timedelta(days=1)]
        if not cerca and eventos:
            aviso = "\nHoy y mañana no hay ninguno. Los próximos:"
        eventos = cerca or [x for x in eventos if x[0].date() == eventos[0][0].date()] if eventos else []
    cab = f"📅 <b>Eventos de alto impacto</b> ({', '.join(divisas)})" + (" · esta semana" if semana else "") + aviso
    if not eventos:
        return cab + "\n\nNo quedan eventos de alto impacto esta semana.", [[("☰ Menú", "menu")]]
    lineas, dia = [cab], None
    v = lambda x: html.escape(x.replace(".", ",")) if x else "—"
    for t, e in eventos:
        if t.date() != dia:
            dia = t.date()
            pre = "Hoy, " if dia == hoy else "Mañana, " if dia == hoy + dt.timedelta(days=1) else ""
            lineas += ["", f"<b>{(pre + DIAS[dia.weekday()]).capitalize()} {dia.day}</b>"]
        es = P.en_espanol(e["title"])
        pasado = " ✔️" if t < dt.datetime.now() else ""
        lineas.append(f"• {t:%H:%M} {P.PAIS.get(e['country'], e['country']).split(' ')[0]} {html.escape(es)}{pasado}\n"
                      f"   Previsión {v(e.get('forecast'))} · Anterior {v(e.get('previous'))}")
    lineas += ["", "<i>Horas de España · ✔️ = ya ha salido</i>"]
    filas = [[("📅 Toda la semana", "eventos semana") if not semana else ("📅 Hoy y mañana", "eventos"), ("☰ Menú", "menu")]]
    return "\n".join(lineas), filas


def o_ajustes(cfg, arg):
    tfs = lambda v: ", ".join(senales.NOMBRE_TF[t] for t in v.get("temporalidades", []))
    nombres = {"ut": "UT Bot", "st": "Supertrend", "ok": "las que opera el robot", "no": "las que descarta"}
    avisos = cfg.get("avisos") if cfg.get("avisos") is not None else P.AVISOS_POR_DEFECTO
    pausa = P.pausa_hasta()
    estado = ("en pausa desde el panel ⏸" if cfg.get("activo") is False else
              f"silenciados hasta {cuando(pausa)} ⏸" if pausa else "activados ✅")
    lineas = ["⚙️ <b>Tus avisos por Telegram</b>", f"Estado: {estado}", ""]
    for simbolo, nombre in (("US100.cash", "US100"), ("XAUUSD", "oro")):
        v = avisos.get(simbolo)
        lineas.append(f"• Señales del {nombre}: " + (f"{' y '.join(nombres[t] for t in v['tipos'])} en {tfs(v)}" if v else "no"))
    n = cfg.get("noticias", P.NOTICIAS_POR_DEFECTO)
    lineas.append("• Eventos económicos: " + (f"{n['minutos']} min antes ({', '.join(n.get('divisas', []))})" if n else "no"))
    h = cfg.get("horario")
    lineas.append("• Horario de los avisos: " + (f"de {h[0]} a {h[1]} h" if h else "siempre"))
    lineas.append("• Aviso si el puente falla: " + ("sí" if cfg.get("vigilar", True) else "no"))
    lineas.append("• Aviso al abrir y cerrar tus operaciones: " + ("sí" if cfg.get("posiciones", True) else "no"))
    lineas.append("• Decisión de la primera vela NY: " + ("sí" if cfg.get("primera_vela", True) else "no"))
    lineas.append("• Rotura del rango NY: " + ("sí" if cfg.get("rango_ny", True) else "no"))
    lineas.append("• Límites de FTMO (70 % y 90 %) y objetivo: " + ("sí, a cualquier hora" if cfg.get("ftmo", True) else "no"))
    pun = cfg.get("puntuacion", P.PUN_POR_DEFECTO)
    lineas.append("• Al pasar a compra o venta: " + (
        f"{', '.join(P.semaforo.ACTIVOS[x]['nombre'] for x in pun['activos'])} en "
        f"{', '.join(senales.NOMBRE_TF[t] for t in pun['temporalidades'])} con {', '.join(f'{x:+d}'.replace('-', '−') for x in pun['puntos'])}"
        if pun else "no"))
    al = cfg.get("alineacion")
    lineas.append("• Alineación del semáforo: " + (
        f"{', '.join(P.semaforo.ACTIVOS[x]['nombre'] for x in al['activos']) or 'ningún activo'} en "
        f"{', '.join(senales.NOMBRE_TF[t] for t in al['temporalidades'])}" if al else "no"))
    g = P.grupos_mt5(cfg)
    lineas.append("• Avisos de tus MT5 al móvil: " + (", ".join(P.avisos_mt5.GRUPOS[x][0] for x in g) if g else "no"))
    for clave, nombre, dias in (("analisis", "Análisis del día", "de lunes a viernes"), ("resumen", "Resumen rápido", "de lunes a viernes"),
                                ("semanal", "Resumen semanal", "los sábados")):
        lineas.append(f"• {nombre}: " + (f"{dias} a las {cfg[clave]}:00" if cfg.get(clave) is not None else "no"))
    cie = cfg.get("cierre", P.CIERRE_POR_DEFECTO)
    lineas.append("• Cierre del día: " + (f"todos los días a las {cie}:00" if cie is not None else "no"))
    lineas += ["", f"Se cambian en ☰ Ajustes del panel: {P.PANEL}"]
    return "\n".join(lineas), [[("☰ Menú", "menu")]]


def calcular_pausa(arg, ahora=None):
    """Hasta cuándo silenciar (timestamp) según lo escrito, o None si no se entiende."""
    ahora = ahora or dt.datetime.now()
    a = sin_tildes(arg.lower()).strip().replace(",", ".")
    if not a:
        return None
    if a in ("hoy", "todo el dia", "resto del dia"):
        return dt.datetime.combine(ahora.date() + dt.timedelta(days=1), dt.time()).timestamp()
    if a in ("manana", "hasta manana"):
        return dt.datetime.combine(ahora.date() + dt.timedelta(days=1), dt.time(8)).timestamp()
    m = re.fullmatch(r"(?:hasta\s+)?(?:las\s+)?(\d{1,2})(?::|\.|h)(\d{2})|hasta\s+(?:las\s+)?(\d{1,2})(?:\s*h)?", a)
    if m:
        hh, mm = int(m.group(1) or m.group(3)), int(m.group(2) or 0)
        if hh > 23 or mm > 59:
            return None
        t = dt.datetime.combine(ahora.date(), dt.time(hh, mm))
        return (t if t > ahora else t + dt.timedelta(days=1)).timestamp()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(m|min|mins|minuto|minutos|h|hora|horas|d|dia|dias)?", a)
    if not m:
        return None
    n, u = float(m.group(1)), (m.group(2) or "")
    minutos = n * 60 if u.startswith("h") or (not u and n <= 24) else n * 1440 if u.startswith("d") else n
    if not 1 <= minutos <= 7 * 1440:
        return None
    return (ahora + dt.timedelta(minutes=minutos)).timestamp()


PAUSAS = [[("30 min", "pausa 30m"), ("1 h", "pausa 1h"), ("2 h", "pausa 2h"), ("4 h", "pausa 4h")],
          [("Resto del día", "pausa hoy"), ("Hasta mañana a las 8", "pausa manana")]]


def o_pausa(cfg, arg):
    if not arg.strip():
        return "⏸ <b>¿Cuánto tiempo silencio los avisos?</b>\nTambién puedes escribir, por ejemplo, <code>/pausa 45m</code> o <code>/pausa hasta 18:30</code>.", PAUSAS
    hasta = calcular_pausa(arg)
    if not hasta:
        return (f"No entiendo «{html.escape(arg)}». Prueba con <code>/pausa 30m</code>, <code>/pausa 2h</code>, "
                "<code>/pausa hasta 18:30</code>, <code>/pausa hoy</code> o <code>/pausa mañana</code>."), PAUSAS
    P.PAUSA.write_text(json.dumps({"hasta": hasta}), encoding="utf-8")
    P.log(f"Avisos silenciados desde Telegram hasta {cuando(hasta, True)}.")
    return (f"⏸ <b>Avisos silenciados hasta {cuando(hasta)}</b>\n"
            "No te llegarán señales, eventos, avisos de tus operaciones ni del puente. El análisis y los resúmenes programados sí.\n"
            "Te aviso cuando se acabe. Para quitarla antes: /reanudar"), [[("▶️ Reanudar ya", "reanudar")]]


def o_reanudar(cfg, arg):
    estaba = P.pausa_hasta()
    P.PAUSA.unlink(missing_ok=True)
    texto = "▶️ <b>Avisos activados de nuevo.</b>" if estaba else "Los avisos no estaban silenciados desde Telegram."
    if cfg.get("activo") is False:
        texto += "\n⚠️ Ojo: en Ajustes del panel están en pausa. Actívalos allí y pulsa «Guardar en Telegram»."
    elif P.en_silencio(cfg):
        h = cfg.get("horario") or [0, 0]
        texto += f"\nAhora estás fuera de tu horario de avisos (de {h[0]} a {h[1]} h)."
    if estaba:
        P.log("Avisos reanudados desde Telegram.")
    return texto, None


def gemini(cfg, tarea):
    nombre = P.TAREAS[tarea]["nombre"]
    if not ad.GEMINI.exists():
        return "❌ Falta tu clave de Gemini en el ordenador: ejecuta una vez <b>tools\\configurar_gemini.bat</b>.", None
    proc = _gemini.get(tarea)
    if proc and proc.poll() is None:
        return f"⏳ Ya estoy pidiendo el {nombre} a Gemini; llegará en un momento.", None
    _gemini[tarea] = subprocess.Popen([sys.executable, str(Path(P.__file__).resolve()), f"--pedido-{tarea}"],
                                      cwd=str(Path(P.__file__).resolve().parent), creationflags=P.SIN_VENTANA,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    P.log(f"Pidiendo a Gemini el {nombre} (orden de Telegram)...")
    return f"⏳ Pidiendo el {nombre} a Gemini. Tarda alrededor de un minuto (gasta 1 consulta de tu plan gratuito).", None


def o_analisis(cfg, arg):
    return gemini(cfg, "analisis")


def o_resumen(cfg, arg):
    return gemini(cfg, "resumen")


def o_semanal(cfg, arg):
    responder(cfg, "⏳ Preparando el resumen semanal de las señales…")
    P.resumen_semanal(prueba=True)
    return None, None


def o_cierre(cfg, arg):
    responder(cfg, "⏳ Preparando el cierre del día…")
    P.cierre_del_dia(prueba=True)
    return None, None


def o_operar(cfg, arg):
    return operar.atender(P, arg)      # solo abre o cierra con el modo real puesto y tras confirmar (ver operar.py)


ORDENES = {c: globals()[f"o_{c}"] for c, _ in COMANDOS}


# ---------------------------------------------------------------- escuchar

def entender(texto):
    """'/Señales@mibot 1h' -> ('senales', '1h'). Sin barra también vale si es una orden conocida."""
    t = (texto or "").strip()
    m = re.match(r"/?(\S+)\s*(.*)", t, re.S)
    if not m:
        return None, ""
    orden = sin_tildes(m.group(1).split("@")[0].lower())
    enlace = operar.leer_enlace(m.group(2).strip()) if orden == "start" else None
    if enlace:                                             # viene de los botones de compra y venta de la web
        return "operar", enlace
    orden = ALIAS.get(orden, orden)
    if orden in ORDENES and (t.startswith("/") or not m.group(2) or orden in ("pausa", "senales", "eventos", "operar")):
        return orden, m.group(2).strip()
    return (None, t) if t.startswith("/") else (None, "")


def atender(cfg, u):
    """Contesta a un mensaje o a un botón pulsado."""
    editar, edad = None, 0
    if "callback_query" in u:
        q = u["callback_query"]
        try:
            P.telegram("answerCallbackQuery", cfg["token"], {"callback_query_id": q["id"]})
        except Exception:
            pass
        chat = ((q.get("message") or {}).get("chat") or {}).get("id")
        texto = q.get("data", "")
        if texto.startswith("!"):                         # 🔄 Actualizar: cambia el mismo mensaje
            texto, editar = texto[1:], (q.get("message") or {}).get("message_id")
    else:
        m = u.get("message") or {}
        chat, texto = (m.get("chat") or {}).get("id"), m.get("text", "")
        edad = time.time() - m.get("date", time.time())
        if edad > ANTIGUO:
            return                                         # orden vieja (el ordenador estaba apagado)
    if str(chat) != str(cfg["chat_id"]):
        P.log(f"Mensaje al bot de otro chat ({chat}): no se contesta.")
        return
    orden, arg = entender(texto)
    if not orden:
        if not texto.strip():
            return
        responder(cfg, f"No entiendo «{html.escape(texto[:50])}». Pulsa un botón o escribe /ayuda.", MENU)
        return
    if orden == "operar" and arg and edad > operar.VIEJA:
        responder(cfg, "⏳ Esa orden ha tardado demasiado en llegar y no la atiendo. Prepara otra desde la web o con /operar.")
        return
    try:
        respuesta, filas = ORDENES[orden](cfg, arg)
    except Exception as e:
        P.log(f"Orden de Telegram /{orden}: {e}")
        respuesta, filas = f"⚠️ No he podido hacer /{orden}: {html.escape(str(e)[:200])}", None
    if respuesta:
        responder(cfg, respuesta, filas, editar)


def fin_de_pausa(cfg):
    p = leer_json(P.PAUSA)
    if p and p.get("hasta", 0) <= time.time():
        P.PAUSA.unlink(missing_ok=True)
        P.log("Se acabó la pausa de los avisos.")
        import plantilla as T
        responder(cfg, T.mensaje(T.PAUSA, "Avisos", "Se acabó la pausa ✅", [
            ("🔔", "Vuelven los avisos de señales, eventos, operaciones y del puente.")], T.PUENTE_ORIGEN, "bot"))


def escuchar(puente):
    """Bucle del hilo del bot: pregunta a Telegram por mensajes nuevos y los contesta."""
    global P
    P = puente
    ruta = P.SALIDA / "telegram_ordenes.json"
    offset = (leer_json(ruta, {}) or {}).get("offset")
    menu_puesto, fallos = False, 0
    while True:
        try:
            cfg = P.config_telegram()
            if not cfg:
                time.sleep(60)
                continue
            if not menu_puesto:
                P.telegram("setMyCommands", cfg["token"], {"commands": [{"command": c, "description": d} for c, d in COMANDOS]})
                menu_puesto = True
            fin_de_pausa(cfg)
            datos = {"timeout": 25, "allowed_updates": ["message", "callback_query"]}
            if offset:
                datos["offset"] = offset
            for u in P.telegram("getUpdates", cfg["token"], datos, espera=40):
                offset = u["update_id"] + 1
                ruta.write_text(json.dumps({"offset": offset}), encoding="utf-8")
                try:
                    atender(cfg, u)
                except Exception as e:
                    P.log(f"Órdenes de Telegram: {e}")
            if fallos >= 3:
                P.log("Órdenes de Telegram: vuelve a funcionar.")
            fallos = 0
        except Exception as e:
            # Telegram corta a veces la conexión que queda esperando órdenes y se reconecta sola:
            # solo se apunta si falla 3 veces seguidas (más o menos un minuto sin poder hablar con él)
            fallos += 1
            if fallos == 3 or fallos % 60 == 0:
                P.log(f"Órdenes de Telegram: {e}" + (" (¿otro programa está leyendo los mensajes del bot?)" if "409" in str(e) else ""))
            time.sleep(min(60, 5 * fallos))


def arrancar(puente):
    hilo = threading.Thread(target=escuchar, args=(puente,), name="bot-telegram", daemon=True)
    hilo.start()
    return hilo
