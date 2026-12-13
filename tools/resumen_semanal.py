"""
Resumen semanal de las señales, para mandarlo por Telegram desde el puente MT5 (los sábados).

Repasa vela a vela la semana con las mismas cuentas que los avisos (senales.py, últimas 300
velas cerradas en cada momento), así salen exactamente las señales que te habrían llegado.
Para ver cómo habrían salido, cuenta que entras al cierre de la vela de la señal y sales en la
siguiente señal contraria del mismo indicador (si no hay, queda abierta al último precio).
Es una cuenta orientativa: sin stop, sin objetivo, sin comisiones ni spread.
"""
import datetime as dt

import senales

DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
SEMANA = 8 * 86400              # de domingo a sábado, con margen
UNIDAD = {"US100.cash": "puntos", "XAUUSD": "$"}
# Grupos: cada uno se cierra con la siguiente señal contraria de su indicador
GRUPOS = {
    "clasico": [("ut", ("ut",), "UT Bot"), ("st", ("st",), "Supertrend")],
    "xau": [("xau", ("ok", "no"), "Supertrend_XAU")],
}


def num(x, dec=2):
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def con_signo(x):
    return ("+" if x > 0 else "−" if x < 0 else "") + num(abs(x))


def velas_necesarias(tf):
    """Velas que hay que leer de MT5 para repasar una semana con 300 velas de margen."""
    return SEMANA // senales.DURACION[tf] + senales.VENTANA + 20


def senales_de_la_semana(simbolo, tf, velas, velas_h4, desfase_h, desde):
    """[(cierre, tipo, dirección, motivo, precio)] de las velas que cerraron después de «desde»."""
    dur = senales.DURACION[tf]
    out = []
    j = 0
    for i, v in enumerate(velas):
        if v[0] + dur <= desde:
            continue
        ventana = velas[max(0, i + 1 - senales.VENTANA): i + 1]
        while j < len(velas_h4 or []) and velas_h4[j][0] <= v[0]:
            j += 1
        h4 = (velas_h4 or [])[max(0, j - senales.VENTANA): j]
        for tipo, (direccion, motivo) in senales.senales_ultima_vela(simbolo, tf, ventana, h4, desfase_h).items():
            out.append((v[0] + dur, tipo, direccion, motivo, v[4]))
    return out


def resultados(lista, tipos, ultimo_precio):
    """Para un indicador: cada señal con su salida (la siguiente señal contraria) y lo ganado o perdido."""
    propias = [s for s in lista if s[1] in tipos]
    out = []
    for k, (cierre, tipo, d, motivo, entrada) in enumerate(propias):
        salida = next((s for s in propias[k + 1:] if s[2] != d), None)
        precio_salida = salida[4] if salida else ultimo_precio
        out.append({"cierre": cierre, "tipo": tipo, "dir": d, "motivo": motivo, "entrada": entrada,
                    "salida": precio_salida, "abierta": salida is None, "res": (precio_salida - entrada) * d})
    return out


def linea_resumen(nombre, ops, unidad):
    if not ops:
        return f"{nombre}: sin señales."
    ganadas = sum(1 for o in ops if o["res"] > 0)
    total = sum(o["res"] for o in ops)
    u = f" {unidad}" if unidad else ""
    return (f"{nombre}: {len(ops)} {'señal' if len(ops) == 1 else 'señales'} · {ganadas} ganadoras "
            f"({round(100 * ganadas / len(ops))}%) · <b>{con_signo(total)}{u}</b>")


def linea_operacion(o, unidad):
    cuando = dt.datetime.fromtimestamp(o["cierre"])
    flecha = "🟢 compra" if o["dir"] > 0 else "🔴 venta"
    final = "abierta" if o["abierta"] else ""
    return (f"  {DIAS[cuando.weekday()]} {cuando:%H:%M} {flecha} {num(o['entrada'])} → {num(o['salida'])}"
            f" ({con_signo(o['res'])}{' ' + unidad if unidad else ''}{', ' + final if final else ''})")


def semana_cerrada(ahora=None):
    """(lunes, viernes) de la última semana de mercado ya terminada (la de ayer si hoy es sábado)."""
    hoy = (ahora or dt.datetime.now()).date()
    viernes = hoy - dt.timedelta(days=(hoy.weekday() - 4) % 7 or (7 if hoy.weekday() == 4 else 0))
    return viernes - dt.timedelta(days=4), viernes


def informe(datos, temporalidades, ahora=None):
    """datos: {símbolo: {"velas": {tf: [...]}, "desfase_servidor_h": n}}. Devuelve (título, [partes en HTML])."""
    lunes, viernes = semana_cerrada(ahora)
    # Del domingo a las 0:00 (el mercado abre el domingo por la noche) al sábado a las 0:00, hora de España
    desde = dt.datetime.combine(lunes - dt.timedelta(days=1), dt.time()).timestamp()
    hasta = dt.datetime.combine(viernes + dt.timedelta(days=1), dt.time()).timestamp()
    bloques = []
    for simbolo, d in datos.items():
        sistema = senales.SISTEMA.get(simbolo, "clasico")
        unidad = UNIDAD.get(simbolo, "")
        for tf in temporalidades:
            velas = [v for v in d["velas"].get(tf) or [] if v[0] + senales.DURACION[tf] <= hasta]
            if len(velas) < 210:
                continue
            todas = senales_de_la_semana(simbolo, tf, velas, d["velas"].get("4h"), d["desfase_servidor_h"], desde)
            primera = velas[0][0]
            cab = f"<b>{senales.NOMBRE.get(simbolo, simbolo)} · {senales.NOMBRE_TF[tf]}</b>"
            if primera + senales.VENTANA * senales.DURACION[tf] > desde:
                cab += " <i>(sin velas suficientes para toda la semana)</i>"
            lineas = [cab]
            for _, tipos, nombre in GRUPOS[sistema]:
                ops = resultados(todas, tipos, velas[-1][4])
                if sistema == "xau":
                    hechas = [o for o in ops if o["tipo"] == "ok"]
                    descartadas = [o for o in ops if o["tipo"] == "no"]
                    lineas.append(linea_resumen("Las que opera el robot", hechas, unidad))
                    lineas += [linea_operacion(o, unidad) for o in hechas]
                    lineas.append(linea_resumen("Las que descarta", descartadas, unidad))
                    lineas += [linea_operacion(o, unidad) + (" · fuera de hora" if o["motivo"] == "hora" else " · contra el H4")
                               for o in descartadas]
                    if descartadas:
                        filtro = -sum(o["res"] for o in descartadas)
                        lineas.append(f"  → El filtro {'te ahorró' if filtro >= 0 else 'te hizo perder'} "
                                      f"{num(abs(filtro))} {unidad} esta semana.")
                else:
                    lineas.append(linea_resumen(nombre, ops, unidad))
                    lineas += [linea_operacion(o, unidad) for o in ops]
            bloques.append("\n".join(lineas))
    mes = f" de {MESES[lunes.month - 1]}" if lunes.month != viernes.month else ""
    titulo = (f"📊 <b>Resumen semanal de señales</b> · del lunes {lunes.day}{mes} "
              f"al viernes {viernes.day} de {MESES[viernes.month - 1]}")
    nota = ("<i>Cuenta orientativa: entrando al cierre de la vela de cada señal y saliendo en la siguiente señal "
            "contraria del mismo indicador. Sin stop, objetivo, comisiones ni spread. Horas de España.</i>")
    texto = "\n\n".join([nota] + (bloques or ["No hay velas suficientes para el resumen."]))
    return titulo, partir(texto)


def partir(texto, maximo=3500):
    """Parte un texto largo por líneas (Telegram admite 4096 caracteres por mensaje)."""
    partes, actual = [], ""
    for linea in texto.split("\n"):
        if actual and len(actual) + len(linea) + 1 > maximo:
            partes.append(actual.rstrip("\n"))
            actual = ""
        actual += linea + "\n"
    if actual.strip():
        partes.append(actual.rstrip("\n"))
    return partes
