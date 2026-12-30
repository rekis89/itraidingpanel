"""
Puente MT5 -> iTraidingPanel

Lee las velas del US100.cash y del XAUUSD de tu MetaTrader 5 principal (FTMO)
y las publica en la rama "datos-mt5" del repositorio, de donde las lee el panel.

SOLO LEE: no cierra ni cambia nada y no toca tus robots. La única excepción es operar.py: abre o cierra
en la cuenta manual lo que tú confirmes en Telegram, y solo si has puesto el modo real (/operar real).
Lo que se publica a la vista son las velas de estos símbolos.

Tus posiciones (opcional, ver posiciones.py): cada 30 s mira, en tus dos cuentas
(CUENTAS: la de los robots y la manual), si se abre o se cierra alguna operación
y te avisa por Telegram. Si pones una contraseña con
configurar_posiciones.bat, también las publica CIFRADAS para el panel web
(sin la contraseña nadie puede leerlas, aunque el repositorio sea público).

Para subir a GitHub usa el acceso que este ordenador ya tiene guardado
(el mismo con el que se sube la web). No guarda ninguna clave.

Avisos por Telegram (opcional): si existe tools/telegram.json, el puente te
manda al móvil las señales nuevas del US100 (UT Bot y Supertrend) y del oro
(Supertrend_XAU), calculadas igual que en el panel (ver senales.py), y un aviso
30 minutos antes de cada noticia de alto impacto de EE. UU. (del mismo
calendario de Forex Factory que usa el panel). Ese archivo guarda la clave de
tu bot solo en este ordenador (no se sube a GitHub).

Análisis del día y resumen rápido (opcional): si los activas en Ajustes del
panel y guardas tu clave con configurar_gemini.bat (tools/gemini.json, tampoco
se sube), de lunes a viernes a las horas elegidas (por defecto 7:00 y 15:00) el
puente pide a Gemini lo mismo que los botones del panel y te lo manda por Telegram.

Uso:
    python tools/mt5_puente.py --prueba                lee y muestra un resumen (no publica)
    python tools/mt5_puente.py --publicar              lee y publica una vez
    pythonw tools/mt5_puente.py --bucle                publica cada 5 minutos, sin ventana
    python tools/mt5_puente.py --configurar-telegram   conecta tu bot de Telegram (una vez)
    python tools/mt5_puente.py --probar-telegram       manda un mensaje de prueba
    python tools/mt5_puente.py --ver-noticias          lista los avisos de noticias de esta semana (no manda nada)
    python tools/mt5_puente.py --configurar-gemini     guarda tu clave de Gemini para el análisis diario
    python tools/mt5_puente.py --probar-analisis       pide ya el análisis del día y te lo manda (gasta 1 consulta)
    python tools/mt5_puente.py --probar-resumen        pide ya el resumen rápido y te lo manda (gasta 1 consulta)
    python tools/mt5_puente.py --ver-semanal           muestra el resumen semanal de señales (sin mandarlo)
    python tools/mt5_puente.py --probar-semanal        te manda ya el resumen semanal de señales
    python tools/mt5_puente.py --ver-cierre            muestra el cierre del día (sin mandarlo)
    python tools/mt5_puente.py --probar-cierre         te manda ya el cierre del día
    python tools/mt5_puente.py --configurar-posiciones elige la contraseña para ver tus posiciones en el panel
    python tools/mt5_puente.py --ver-posiciones        muestra tus posiciones abiertas (no manda ni publica nada)
"""

import datetime as dt
import hashlib
import json
import re
import os
import shutil
import ctypes
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import MetaTrader5 as mt5

sys.path.insert(0, str(Path(__file__).resolve().parent))   # para encontrar senales.py
import senales  # noqa: E402
import analisis_diario as ad  # noqa: E402
import resumen_semanal as rs  # noqa: E402
import bot_telegram as bot  # noqa: E402
import posiciones as pos  # noqa: E402
import avisos_mt5  # noqa: E402
import primera_vela  # noqa: E402
import rango_ny  # noqa: E402
import semaforo  # noqa: E402
import cierre_dia  # noqa: E402
import zonas  # noqa: E402
import plantilla  # noqa: E402

# Tu MT5 principal (el de los robots). Si ya está abierto, el puente se
# engancha a él; no abre otra sesión ni cambia de cuenta.
TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"
# Tus cuentas: de todas se leen las posiciones (las velas, solo de la principal). Si una está cerrada,
# se espera sin abrirla. Para añadir otra, copia una línea con su id, nombre, icono y terminal64.exe.
# «ftmo»: balance inicial y fase de la cuenta de FTMO (challenge, verification o financiada) para el medidor
# de límites; quítalo si una cuenta no es de FTMO.
CUENTAS = [
    {"id": "robots", "nombre": "Robots", "icono": "🤖", "terminal": TERMINAL,
     "ftmo": {"inicial": 10000, "fase": "verification"}},
    {"id": "manual", "nombre": "Manual", "icono": "✋", "terminal": r"C:\Program Files\MetaTrader 5 iTradingLab\terminal64.exe",
     "ftmo": {"inicial": 10000, "fase": "verification"}},
]
# Símbolo de MT5 -> archivo que lee el panel
SIMBOLOS = {
    "US100.cash": "us100.json",
    "XAUUSD": "xauusd.json",
}
VELAS = 1000          # por temporalidad (el panel necesita ~1000 para la fiabilidad)
CADA = 5 * 60         # segundos entre lecturas
LATIDO = 30 * 60      # aunque no cambie nada (mercado cerrado), publica cada 30 min

RAMA = "datos-mt5"

TEMPORALIDADES = {
    "5m": mt5.TIMEFRAME_M5,
    "15m": mt5.TIMEFRAME_M15,
    "1h": mt5.TIMEFRAME_H1,
    "4h": mt5.TIMEFRAME_H4,
    "1d": mt5.TIMEFRAME_D1,
    "1w": mt5.TIMEFRAME_W1,
}
DURACION = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400,
            "1d": 86400, "1w": 604800}

PROYECTO = Path(__file__).resolve().parent.parent
SALIDA = Path(__file__).resolve().parent / "salida"
PUB = SALIDA / "publicar"          # pequeño repositorio local solo para la rama de datos
REGISTRO = SALIDA / "puente.log"
CERROJO = SALIDA / "puente.lock"
TELEGRAM = Path(__file__).resolve().parent / "telegram.json"   # clave del bot: solo en este ordenador
AVISADOS = SALIDA / "telegram_avisados.json"                     # señales ya avisadas (para no repetir)
# Lo que se pide a Gemini y se manda por Telegram a una hora fija (la hora sale de Ajustes del panel: ana= y res=)
TAREAS = {
    "analisis": {"nombre": "análisis del día", "estado": SALIDA / "analisis_diario.json", "orden": "--analisis-diario"},
    "resumen": {"nombre": "resumen rápido", "estado": SALIDA / "resumen_rapido.json", "orden": "--resumen-rapido"},
}
ANALISIS_INTENTOS = 3              # si Gemini falla, lo reintenta cada 15 min, hasta 3 veces
# Vigilancia: aviso por Telegram si MT5 falla (a cualquier hora) o no recibe velas con el mercado abierto (y otro cuando se arregla)
VIGILANCIA = SALIDA / "vigilancia.json"
SEMANAL = SALIDA / "resumen_semanal.json"   # si el resumen semanal de esta semana ya se mandó
PAUSA = SALIDA / "pausa.json"               # avisos silenciados desde Telegram (/pausa) hasta esta hora
MT5_LOCK = threading.Lock()                 # el bucle y las órdenes del bot no leen MT5 a la vez
# Cómo va el bucle (lo cuenta la orden /estado del bot)
ESTADO = {"inicio": time.time(), "datos": None, "error": None, "error_desde": None, "ultima_pub": None, "posiciones": None}
PUB_LOCK = threading.Lock()                 # el bucle y el hilo de las posiciones no publican a la vez
POS_VISTAS = SALIDA / "posiciones_vistas.json"   # las posiciones que vio la última vez (para saber cuáles se abren o cierran)
RG_AVISADO = SALIDA / "rango_ny.json"       # día (t0) cuyo rango NY ya se resolvió (roto, o sin romper a la hora límite)
PV_AVISADA = SALIDA / "primera_vela.json"   # día (t0) cuya decisión de la primera vela NY ya se miró
CIERRE = SALIDA / "cierre.json"             # si el cierre del día de hoy ya se mandó
CIERRE_POR_DEFECTO = 21                      # hora del cierre del día si no se ha elegido otra en el panel
CIERRE_MARGEN_H = 3                          # con el ordenador apagado a esa hora, lo manda al encenderlo (hasta 3 h después, el mismo día)
ALI_DIA = SALIDA / "alineaciones_dia.json"  # alineaciones vistas cada día (para el cierre del día)
FTMO_AVISOS = SALIDA / "ftmo_avisos.json"   # qué avisos de los límites de FTMO ya se mandaron (por cuenta y día)
FTMO_NIVELES = (0.7, 0.9)          # avisa al gastar el 70 % y el 90 % de lo que se puede perder
ALINEACION = SALIDA / "alineacion.json"   # cómo estaba cada activo en el semáforo la última vez (para avisar solo al alinearse)
ALI_REPETIR_H = 12                 # si sigue alineado, no lo repite salvo que no lo viera desde hace 12 h (como la web)
PUNTUACION = SALIDA / "puntuacion.json"   # última puntuación vista de cada activo y temporalidad (para avisar solo al cambiar)
# Aviso al pasar a COMPRA o VENTA, si el panel no dice otra cosa (lo mismo que TGA_DEF en index.html)
PUN_PUNTOS = [3, 4, 5, 6, -3, -4, -5, -6]
PUN_POR_DEFECTO = {"puntos": PUN_PUNTOS, "temporalidades": ["15m"], "activos": ["us100", "gold", "btc"]}
PV_MARGEN_H = 3                    # con el ordenador apagado a esa hora, la manda al encenderlo (hasta 3 h después)
ZONAS_AVISADAS = SALIDA / "zonas_avisadas.json"   # zonas clave ya avisadas (para no repetir)
ZON_REPETIR_H = 4                  # la misma zona no se vuelve a avisar hasta 4 h después
ZON_ACTIVOS = {"US100.cash": ("us100", "US100", "clasico"), "XAUUSD": ("gold", "Oro", "xau")}   # como ACTIVOS en semaforo.py
HIST_CADA = 5 * 60                 # cada cuánto lee el historial de operaciones cerradas (y al cerrarse una)
RG_CADA = 15                       # segundos entre cada mirada al rango NY mientras puede romperse (15:30 a 18:00)
POS_CADA = 30                      # segundos entre cada mirada a tus posiciones
POS_PUB_CADA = 5 * 60              # con posiciones abiertas, las publica (cifradas) cada 5 min; al abrir o cerrar, en el momento
POS_VIEJA_H = 12                   # al encender el ordenador, no avisa de lo que se abrió o cerró hace más de 12 h
VIG_MT5_MIN = 15                   # minutos seguidos sin poder leer MT5 antes de avisar
VIG_VELAS_MIN = 25                 # minutos sin vela de 5 min nueva, con el mercado abierto, antes de avisar
ANALISIS_MARGEN_H = 3              # con el ordenador apagado a esa hora, lo manda al encenderlo (hasta 3 h después)
PANEL = "https://rekis89.github.io/itraidingpanel/"
# Qué avisos manda, si telegram.json no dice otra cosa (lo mismo que viene marcado en el panel)
AVISOS_POR_DEFECTO = {
    "US100.cash": {"tipos": ["ut", "st"], "temporalidades": ["15m"]},   # ut = UT Bot, st = Supertrend
    "XAUUSD": {"tipos": ["ok"], "temporalidades": ["15m"]},             # ok = las que opera el robot, no = las que descarta
}
# Aviso antes de las noticias de alto impacto (si telegram.json no dice otra cosa)
NOTICIAS_POR_DEFECTO = {"minutos": 30, "divisas": ["USD"]}
# El calendario de Forex Factory que un robot de GitHub copia cada 3 h al repositorio (el mismo que usa el panel)
CALENDARIO = "https://raw.githubusercontent.com/rekis89/itraidingpanel/main/data/calendario.json"

SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------------------------------------------------------------- registro

def log(msg):
    linea = f"{dt.datetime.now():%d/%m %H:%M:%S}  {msg}"
    if sys.stdout:
        try:
            print(linea, flush=True)
        except Exception:
            pass
    SALIDA.mkdir(parents=True, exist_ok=True)
    if REGISTRO.exists() and REGISTRO.stat().st_size > 512 * 1024:
        REGISTRO.replace(REGISTRO.with_suffix(".log.old"))
    with REGISTRO.open("a", encoding="utf-8") as f:
        f.write(linea + "\n")


# ---------------------------------------------------------------- lectura MT5

def verano_eeuu(d):
    """Horario de verano de EE. UU.: 2.º domingo de marzo a 1.er domingo de noviembre."""
    def domingo(anyo, mes, n):
        primero = dt.datetime(anyo, mes, 1, tzinfo=dt.timezone.utc)
        dias = (6 - primero.weekday()) % 7
        return primero + dt.timedelta(days=dias + 7 * (n - 1))
    inicio = domingo(d.year, 3, 2) + dt.timedelta(hours=7)
    fin = domingo(d.year, 11, 1) + dt.timedelta(hours=6)
    return inicio <= d < fin


def desfase_servidor_horas():
    """Horas que adelanta la hora del servidor de FTMO respecto a UTC.

    MT5 da las velas en hora del servidor. Si el mercado está abierto se
    calcula con el último tick; si no, se usa la regla habitual de FTMO:
    UTC+3 con horario de verano de EE. UU. y UTC+2 el resto del año.
    """
    ahora = time.time()
    for simbolo in SIMBOLOS:
        tick = mt5.symbol_info_tick(simbolo)
        if tick and tick.time:
            dif = tick.time - ahora
            horas = round(dif / 3600)
            if abs(dif - horas * 3600) < 600 and 0 <= horas <= 4:
                return horas
    return 3 if verano_eeuu(dt.datetime.now(dt.timezone.utc)) else 2


def mt5_abierto(ruta=None):
    """¿Está abierto ya tu MT5 (el principal, o el de esa ruta)? Sin abrirlo: si lo cerraste a propósito, se queda cerrado."""
    k32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    ids = (ctypes.c_ulong * 4096)()
    usados = ctypes.c_ulong()
    psapi.EnumProcesses(ctypes.byref(ids), ctypes.sizeof(ids), ctypes.byref(usados))
    buscado = (ruta or TERMINAL).lower()
    for pid in ids[: usados.value // ctypes.sizeof(ctypes.c_ulong)]:
        h = k32.OpenProcess(0x1000, False, pid)  # solo consultar el nombre
        if not h:
            continue
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = ctypes.c_ulong(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) and buf.value.lower() == buscado:
                return True
        finally:
            k32.CloseHandle(h)
    return False


def conectar():
    # Ojo: initialize() abre MT5 si está cerrado. No queremos eso: si lo has
    # cerrado (por ejemplo, para parar los robots), el puente espera sin tocarlo.
    if not mt5_abierto():
        raise RuntimeError("MT5 está cerrado; se espera a que lo abras (el puente no lo abre).")
    if not mt5.initialize(path=TERMINAL, timeout=60000):
        raise RuntimeError(f"No se pudo conectar con MT5: {mt5.last_error()}")
    for simbolo in SIMBOLOS:
        if not mt5.symbol_select(simbolo, True):
            mt5.shutdown()
            raise RuntimeError(f"El símbolo {simbolo} no está disponible en este MT5.")


def leer_velas(simbolo, desfase, cuantas=None):
    """Devuelve {tf: [[t_utc, o, h, l, c, volumen], ...]} solo con velas ya cerradas (volumen de ticks: para el VWAP del panel).
    cuantas: {tf: número de velas} para leer solo esas temporalidades (si no, todas, VELAS de cada una)."""
    ahora_servidor = time.time() + desfase
    datos = {}
    for tf, codigo in TEMPORALIDADES.items():
        if cuantas and tf not in cuantas:
            continue
        n = (cuantas or {}).get(tf, VELAS)
        velas = mt5.copy_rates_from_pos(simbolo, codigo, 0, n + 1)
        if velas is None or len(velas) == 0:
            datos[tf] = []
            continue
        # Quitamos la última vela solo si todavía se está formando
        # (con el mercado cerrado, la última ya está completa y se queda)
        if int(velas[-1]["time"]) + DURACION[tf] > ahora_servidor:
            velas = velas[:-1]
        velas = velas[-n:]
        datos[tf] = [
            [int(v["time"]) - desfase,
             round(float(v["open"]), 2), round(float(v["high"]), 2),
             round(float(v["low"]), 2), round(float(v["close"]), 2), int(v["tick_volume"])]
            for v in velas
        ]
    return datos


SQZ_CARPETA = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files" / "itraidingpanel"
SQZ_TF = {"15m": "M15"}      # temporalidades en las que tienes el indicador del Squeeze


def leer_squeeze(simbolo, desfase_h):
    """{tf: valores} que tu indicador SQZ_ADX_TTM_Avisos (1.07 o más) deja para la última vela cerrada.
    Solo lee el archivo que escribe el indicador; las horas se pasan de la hora del servidor a la universal."""
    out = {}
    for tf, nombre_tf in SQZ_TF.items():
        ruta = SQZ_CARPETA / f"sqz_{simbolo}_{nombre_tf}.json"
        try:
            d = json.loads(ruta.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        off = int(desfase_h) * 3600
        for k in ("escrito", "vela"):
            if d.get(k):
                d[k] = int(d[k]) - off
        if d.get("ultima") and d["ultima"].get("vela"):
            d["ultima"]["vela"] = int(d["ultima"]["vela"]) - off
        d["leido"] = int(ruta.stat().st_mtime)
        out[tf] = d
    return out


LECTOR_TF = {"15m": "M15"}   # temporalidades en las que tienes tu Lector de Velas


def leer_lector(simbolo, desfase_h):
    """{tf: lectura} que tu indicador LectorVelas (2.02 o más) deja tras cada vela cerrada: su última lectura
    con la estadística real del estudio y las anteriores. Solo lee el archivo; horas del servidor a la universal."""
    out = {}
    for tf, nombre_tf in LECTOR_TF.items():
        ruta = SQZ_CARPETA / f"lector_{simbolo}_{nombre_tf}.json"
        try:
            d = json.loads(ruta.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        off = int(desfase_h) * 3600
        for k in ("escrito", "vela"):
            if d.get(k):
                d[k] = int(d[k]) - off
        for p in [d.get("ultima")] + list(d.get("recientes") or []):
            if p and p.get("vela"):
                p["vela"] = int(p["vela"]) - off
        d["leido"] = int(ruta.stat().st_mtime)
        out[tf] = d
    return out


def leer_rango(simbolo, desfase):
    """Lo que hace hoy tu robot RangoNY (solo el US100). Si falla, el resto del panel se publica igual."""
    if SIMBOLOS.get(simbolo) != "us100.json":
        return None
    try:
        return rango_ny.leer(mt5, simbolo, desfase, time.time())
    except Exception as e:
        log(f"Rango NY: {e}")
        return None


def generar():
    """Devuelve {archivo: datos} con todos los símbolos."""
    with MT5_LOCK:
        conectar()
        try:
            horas = desfase_servidor_horas()
            velas = {s: leer_velas(s, horas * 3600) for s in SIMBOLOS}
            rango = {s: leer_rango(s, horas * 3600) for s in SIMBOLOS}
        finally:
            mt5.shutdown()  # solo cierra el enlace con Python; MT5 sigue abierto
    ahora = int(time.time())
    return {
        archivo: {
            "simbolo": simbolo,
            "fuente": "MT5 FTMO",
            "actualizado": ahora,
            "desfase_servidor_h": horas,
            "velas": velas[simbolo],
            "squeeze": leer_squeeze(simbolo, horas),     # de tu indicador en MT5 (vacío si no lo tienes puesto)
            "lector": leer_lector(simbolo, horas),       # de tu Lector de Velas en MT5 (igual)
            **({"rango": rango[simbolo]} if rango[simbolo] else {}),   # el rango de hoy de tu robot RangoNY
        }
        for simbolo, archivo in SIMBOLOS.items()
    }


# ---------------------------------------------------------------- publicación

def git(*args, cwd=PUB):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                       creationflags=SIN_VENTANA, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"git {args[0]}: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def preparar_repo():
    if (PUB / ".git").exists():
        return
    PUB.mkdir(parents=True, exist_ok=True)
    remoto = git("remote", "get-url", "origin", cwd=PROYECTO)
    nombre = git("config", "user.name", cwd=PROYECTO)
    correo = git("config", "user.email", cwd=PROYECTO)
    git("init", "-q")
    git("remote", "add", "origin", remoto)
    git("config", "user.name", nombre)
    git("config", "user.email", correo)


def publicar(todos):
    with PUB_LOCK:
        _publicar(todos)


def _publicar(todos, publicaciones=[0]):
    """Sube los archivos a la rama datos-mt5 como un único commit sin historial."""
    preparar_repo()
    for archivo, datos in todos.items():
        (PUB / archivo).write_text(json.dumps(datos, separators=(",", ":")), encoding="utf-8")
        git("add", archivo)
    arbol = git("write-tree")
    hora = dt.datetime.fromtimestamp(time.time(), dt.timezone.utc)
    commit = git("commit-tree", arbol, "-m", f"Datos MT5 {hora:%Y-%m-%d %H:%M} UTC")
    git("push", "-q", "-f", "origin", f"{commit}:refs/heads/{RAMA}")
    # Cada cierto tiempo, borra del disco las versiones antiguas
    publicaciones[0] += 1
    if publicaciones[0] % 48 == 0:
        git("gc", "-q", "--prune=now")


def huella(todos):
    return hashlib.sha1(json.dumps([[d["velas"], d.get("squeeze"), d.get("lector")] for d in todos.values()]).encode()).hexdigest()


# ---------------------------------------------------------------- avisos por Telegram

def telegram(metodo, token, datos=None, espera=15):
    """Llama a la API de Telegram. Los errores nunca muestran la clave."""
    url = f"https://api.telegram.org/bot{token}/{metodo}"
    cuerpo = json.dumps(datos).encode() if datos is not None else None
    req = urllib.request.Request(url, data=cuerpo, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            motivo = json.loads(e.read()).get("description", "")
        except Exception:
            motivo = ""
        raise RuntimeError(f"Telegram respondió {e.code} {motivo}".strip()) from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"No se pudo contactar con Telegram ({e.reason})") from None
    if not res.get("ok"):
        raise RuntimeError(f"Telegram: {res.get('description', 'error')}")
    return res["result"]


def config_telegram():
    """telegram.json + lo que hayas elegido en Ajustes del panel (si lo guardaste allí, manda eso)."""
    if not TELEGRAM.exists():
        return None
    cfg = json.loads(TELEGRAM.read_text(encoding="utf-8"))
    if not (cfg.get("token") and cfg.get("chat_id")):
        return None
    return {**cfg, **(ajustes_web(cfg) or {})}


# Los ajustes del panel: la web los guarda en un mensaje fijado del chat con el bot, cuya última línea es
#   cfg:1|us=ut,st|xau=ok|tf=15m|not=30|hor=8-22
#   ...|ana=7|res=15  (horas del análisis del día y del resumen rápido por Telegram; vacío = no)
#   ...|vig=1  (avisar si el puente o MT5 dejan de funcionar; si no está, sí)
#   ...|sem=7  (hora del resumen semanal de señales del sábado; vacío o si no está = no)
#   ...|pos=1  (avisar cuando se abre o se cierra una operación de tu cuenta; si no está, sí)
#   ...|pv=1  (mandar la decisión del día de la primera vela NY de tu robot PrimeraVelaNY; si no está, sí)
#   ...|rg=1  (avisar cuando se rompe el rango NY de tu robot RangoNY, o si a las 18:00 no se ha roto; si no está, sí)
#   ...|ali=15m,1h,4h,1d|alc=us100,gold,btc,btceur  (avisos de alineación del semáforo: temporalidades que deben
#        coincidir y activos; ali vacío o si no está = no; alc si no está = todos)
#   ...|pun=3,4,5,6,-3,-4,-5,-6|put=15m|pua=us100,gold,btc  (aviso cuando un activo pasa a COMPRA o VENTA: puntuaciones,
#        temporalidades y activos; pun vacío = no; si no está, todas en 15M)
#   ...|cie=21  (hora del cierre del día por Telegram, todos los días; vacío = no; si no está, a las 21)
#   ...|ftm=1  (avisar al acercarte a los límites de pérdida de FTMO y al llegar al objetivo; si no está, sí)
#   ...|mt5=sqz,sqc,sql,pvn,rgn,vel,sen,ges,vig,otr  (qué avisos de tus MT5 al móvil reenviar, ver avisos_mt5.py; si no está, los de por defecto)
#   ...|zon=us100,gold  (aviso al llegar el precio a una zona clave de soporte o resistencia; vacío = no; si no está, los dos)
# (1/0 = activados o en pausa · señales del US100 y del oro · temporalidades · minutos antes de las noticias (0 = no) · horario)
_web = {"en": 0, "ajustes": None}


def leer_ajustes_web(texto, cfg):
    m = re.search(r"cfg:(\S+)", texto or "")
    if not m:
        return None
    activo, *partes = m.group(1).split("|")
    kv = dict(p.split("=", 1) for p in partes if "=" in p)
    lista = lambda clave: [x for x in kv.get(clave, "").split(",") if x]
    tfs = [t for t in lista("tf") if t in senales.DURACION]
    avisos = {}
    for simbolo, clave in (("US100.cash", "us"), ("XAUUSD", "xau")):
        if lista(clave) and tfs:
            avisos[simbolo] = {"tipos": lista(clave), "temporalidades": tfs}
    minutos = int(kv.get("not") or 0)
    divisas = (cfg.get("noticias") or NOTICIAS_POR_DEFECTO).get("divisas", ["USD"])
    hor = re.fullmatch(r"(\d+)-(\d+)", kv.get("hor", ""))
    hora = lambda clave: int(kv[clave]) if kv.get(clave, "").isdigit() and int(kv[clave]) < 24 else None
    puntos = [int(x) for x in lista("pun") if x.lstrip("-").isdigit() and int(x) in PUN_PUNTOS]
    return {"activo": activo == "1", "avisos": avisos,
            "puntuacion": {"puntos": puntos,
                           "temporalidades": [t for t in semaforo.TFS if t in lista("put")] or PUN_POR_DEFECTO["temporalidades"],
                           "activos": [x for x in semaforo.ACTIVOS if x in lista("pua")] or PUN_POR_DEFECTO["activos"]}
                          if puntos else None if "pun" in kv else PUN_POR_DEFECTO,
            "noticias": {"minutos": minutos, "divisas": divisas} if minutos else False,
            "horario": [int(hor.group(1)), int(hor.group(2))] if hor else None,
            "analisis": hora("ana"), "resumen": hora("res"), "vigilar": kv.get("vig") != "0",
            "semanal": hora("sem"), "posiciones": kv.get("pos") != "0", "primera_vela": kv.get("pv") != "0",
            "rango_ny": kv.get("rg") != "0",
            "ftmo": kv.get("ftm") != "0",
            "zonas": [x for x in ("us100", "gold") if x in lista("zon")] if "zon" in kv else None,
            "cierre": hora("cie") if "cie" in kv else CIERRE_POR_DEFECTO,
            # mt5v=2: la lista ya trae «Primera vela NY»; en las guardadas antes, esos avisos se siguen mandando como hasta ahora
            # mt5v=3: ya trae el Squeeze comprimido (sqc) y liberado (sql); en las guardadas antes, van con el Squeeze
            # mt5v=4: ya trae el Rango NY (rgn); en las guardadas antes, sale marcado
            "avisos_mt5": ([g for g in lista("mt5") if g in avisos_mt5.GRUPOS] + ([] if "mt5v" in kv else ["pvn"])
                           + ([] if kv.get("mt5v", "") >= "4" else ["rgn"])
                           + (["sqc", "sql"] if "sqz" in lista("mt5") and kv.get("mt5v", "") < "3" else [])) if "mt5" in kv else None,
            "alineacion": {"temporalidades": [t for t in semaforo.TFS if t in lista("ali")],
                           "activos": [x for x in semaforo.ACTIVOS if x in lista("alc")] if "alc" in kv else list(semaforo.ACTIVOS)}
                          if lista("ali") else None}


def ajustes_web(cfg):
    """Lee el mensaje fijado (como mucho cada 4 min). Si falla, sigue con los últimos que leyó."""
    if time.time() - _web["en"] > 4 * 60:
        _web["en"] = time.time()
        try:
            chat = telegram("getChat", cfg["token"], {"chat_id": cfg["chat_id"]})
            fijado = (chat.get("pinned_message") or {}).get("text")
            nuevos = leer_ajustes_web(fijado, cfg)
            if nuevos != _web["ajustes"]:
                log("Avisos de Telegram: " + (describir(nuevos) if nuevos else "sin ajustes en el panel, uso telegram.json"))
            _web["ajustes"] = nuevos
        except Exception as e:
            log(f"Telegram (leer ajustes del panel): {e}")
    return _web["ajustes"]


def describir(a):
    if not a["activo"]:
        return "en pausa"
    partes = [f"{s} {'+'.join(v['tipos'])} en {'+'.join(v['temporalidades'])}" for s, v in a["avisos"].items()]
    partes.append(f"noticias {a['noticias']['minutos']} min antes" if a["noticias"] else "sin noticias")
    if a["horario"]:
        partes.append(f"de {a['horario'][0]} a {a['horario'][1]} h")
    partes.append(f"análisis del día a las {a['analisis']}:00" if a.get("analisis") is not None else "sin análisis del día")
    partes.append(f"resumen rápido a las {a['resumen']}:00" if a.get("resumen") is not None else "sin resumen rápido")
    partes.append("con aviso si el puente falla" if a.get("vigilar", True) else "sin aviso si el puente falla")
    partes.append(f"resumen semanal el sábado a las {a['semanal']}:00" if a.get("semanal") is not None else "sin resumen semanal")
    partes.append("con avisos de tus operaciones" if a.get("posiciones", True) else "sin avisos de tus operaciones")
    partes.append("con la primera vela NY" if a.get("primera_vela", True) else "sin la primera vela NY")
    partes.append("con el rango NY" if a.get("rango_ny", True) else "sin el rango NY")
    cie = a.get("cierre", CIERRE_POR_DEFECTO)
    partes.append(f"cierre del día a las {cie}:00" if cie is not None else "sin cierre del día")
    partes.append("con avisos de los límites de FTMO" if a.get("ftmo", True) else "sin avisos de los límites de FTMO")
    zon = zonas_elegidas(a)
    partes.append(f"aviso en zonas clave de {'+'.join(zon)}" if zon else "sin aviso en zonas clave")
    pun = a.get("puntuacion", PUN_POR_DEFECTO)
    partes.append(f"paso a compra o venta de {'+'.join(pun['activos'])} en {'+'.join(pun['temporalidades'])} con {','.join(map(str, pun['puntos']))}"
                  if pun else "sin aviso al pasar a compra o venta")
    al = a.get("alineacion")
    partes.append(f"alineación de {'+'.join(al['activos']) or 'ningún activo'} en {'+'.join(al['temporalidades'])}"
                  if al else "sin avisos de alineación")
    g = grupos_mt5(a)
    partes.append(f"avisos de tus MT5: {'+'.join(g)}" if g else "sin avisos de tus MT5")
    return ", ".join(partes)


def pausa_hasta():
    """Hasta cuándo están silenciados los avisos desde Telegram (/pausa), o None."""
    try:
        hasta = json.loads(PAUSA.read_text(encoding="utf-8"))["hasta"]
        return hasta if hasta > time.time() else None
    except Exception:
        return None


def en_silencio(cfg):
    """True si los avisos están en pausa (en el panel o con /pausa) o fuera del horario elegido en el panel."""
    if cfg.get("activo") is False or pausa_hasta():
        return True
    hor = cfg.get("horario")
    if not hor:
        return False
    desde, hasta, h = hor[0], hor[1], dt.datetime.now().hour
    return not (desde <= h < hasta if desde < hasta else h >= desde or h < hasta)   # p. ej. de 22 a 7 cruza la medianoche


def enviar(cfg, texto, html=False):
    datos = {"chat_id": cfg["chat_id"], "text": texto, "disable_web_page_preview": True}
    if html:
        datos["parse_mode"] = "HTML"
    telegram("sendMessage", cfg["token"], datos)


def precio(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def avisar(todos):
    """Manda por Telegram las señales que acaban de salir en la última vela cerrada."""
    cfg = config_telegram()
    if not cfg:
        return
    avisos = cfg.get("avisos")
    if avisos is None:                       # {} = el panel dice que ninguna señal
        avisos = AVISOS_POR_DEFECTO
    hechos = json.loads(AVISADOS.read_text(encoding="utf-8")) if AVISADOS.exists() else {}
    ahora = time.time()
    for datos in todos.values():
        simbolo = datos["simbolo"]
        quiero = avisos.get(simbolo)
        if not quiero:
            continue
        for tf in quiero.get("temporalidades", []):
            velas = datos["velas"].get(tf) or []
            if not velas:
                continue
            dur = senales.DURACION[tf]
            ultima = velas[-1]
            cierre = ultima[0] + dur
            if ahora - cierre > 2 * dur + 15 * 60:   # señal vieja (p. ej. al encender el ordenador horas después)
                continue
            encontradas = senales.senales_ultima_vela(simbolo, tf, velas, datos["velas"].get("4h"),
                                                      datos["desfase_servidor_h"])
            for tipo in quiero.get("tipos", []):
                if tipo not in encontradas:
                    continue
                clave = f"{simbolo}|{tipo}|{tf}"
                if hechos.get(clave) == ultima[0]:
                    continue                          # ya avisada
                direccion, motivo = encontradas[tipo]
                if en_silencio(cfg):                   # en pausa o fuera de horario: se apunta como vista, sin mandarla
                    hechos[clave] = ultima[0]
                    AVISADOS.write_text(json.dumps(hechos), encoding="utf-8")
                    log(f"Aviso sin mandar (en pausa o fuera de horario): {senales.texto_aviso(simbolo, tipo, direccion, motivo, tf)}")
                    continue
                texto = senales.mensaje_aviso(simbolo, tipo, direccion, motivo, tf, cierre, precio(ultima[4]), PANEL)
                enviar(cfg, texto, html=True)          # si falla, se reintenta en la próxima vuelta
                hechos[clave] = ultima[0]
                AVISADOS.write_text(json.dumps(hechos), encoding="utf-8")
                log(f"Aviso enviado por Telegram: {senales.texto_aviso(simbolo, tipo, direccion, motivo, tf)}")


# ---- noticias de alto impacto

PAIS = {"USD": "🇺🇸 EE. UU.", "EUR": "🇪🇺 Eurozona", "GBP": "🇬🇧 Reino Unido", "JPY": "🇯🇵 Japón", "AUD": "🇦🇺 Australia",
        "NZD": "🇳🇿 Nueva Zelanda", "CAD": "🇨🇦 Canadá", "CHF": "🇨🇭 Suiza", "CNY": "🇨🇳 China"}
# Traducción de los nombres más habituales (la misma que el panel)
EN_ES = [
    (r"FOMC Statement", "Comunicado de la Fed"), (r"FOMC Press Conference", "Rueda de prensa de la Fed"),
    (r"FOMC Economic Projections", "Previsiones económicas de la Fed"), (r"FOMC Meeting Minutes", "Actas de la Fed"),
    (r"Federal Funds Rate", "Tipos de interés de la Fed"), (r"Fed Chair(?:man)? (.+) Speaks", r"Habla \1, presidente de la Fed"),
    (r"Non-Farm Employment Change", "Nóminas no agrícolas (NFP)"), (r"Unemployment Claims", "Peticiones de subsidio por desempleo"),
    (r"Unemployment Rate", "Tasa de paro"), (r"Average Hourly Earnings", "Salario medio por hora"),
    (r"JOLTS Job Openings", "Ofertas de empleo JOLTS"), (r"ADP Non-Farm Employment Change", "Empleo privado ADP"),
    (r"Core PCE Price Index", "Inflación PCE subyacente"), (r"PCE Price Index", "Inflación PCE"),
    (r"Core CPI", "IPC subyacente"), (r"\bCPI\b", "IPC"), (r"Core PPI", "IPP subyacente"), (r"\bPPI\b", "IPP"),
    (r"Core Retail Sales", "Ventas minoristas subyacentes"), (r"Retail Sales", "Ventas minoristas"),
    (r"(?:Advance |Prelim |Final )?GDP", "PIB"), (r"ISM Manufacturing PMI", "PMI manufacturero ISM"), (r"ISM Services PMI", "PMI de servicios ISM"),
    (r"CB Consumer Confidence", "Confianza del consumidor"), (r"(?:Prelim )?UoM Consumer Sentiment", "Confianza del consumidor (Michigan)"),
    (r"Main Refinancing Rate", "Tipos de interés del BCE"), (r"Monetary Policy Statement|Monetary Policy Assessment", "Comunicado de política monetaria"),
    (r"Rate Statement", "Comunicado de tipos"), (r"Press Conference", "Rueda de prensa"),
    (r"Official Cash Rate|Cash Rate|Overnight Rate|Policy Rate|Official Bank Rate", "Tipos de interés"),
    (r" m/m$", " mensual"), (r" y/y$", " anual"), (r" q/q$", " trimestral"),
]


def en_espanol(titulo):
    for patron, es in EN_ES:
        titulo = re.sub(patron, es, titulo)
    return titulo


_calendario = {"en": 0, "eventos": []}


def calendario():
    """Eventos de la semana (se vuelven a descargar cada 30 min; si falla, se usan los últimos)."""
    if time.time() - _calendario["en"] > 30 * 60:
        req = urllib.request.Request(f"{CALENDARIO}?t={int(time.time() // 60)}", headers={"User-Agent": "itraidingpanel-puente"})
        with urllib.request.urlopen(req, timeout=20) as r:
            _calendario["eventos"] = json.loads(r.read()).get("events", [])
        _calendario["en"] = time.time()
    return _calendario["eventos"]


def noticias_proximas(conf, ahora, eventos):
    """Noticias de alto impacto de las divisas elegidas que empiezan dentro de los próximos `minutos`."""
    out = []
    for e in eventos:
        if e.get("impact") != "High" or e.get("country") not in conf.get("divisas", []):
            continue
        try:
            cuando = int(dt.datetime.fromisoformat(e["date"]).timestamp()) // 60 * 60   # al minuto: agrupa las de la misma hora
        except (KeyError, ValueError):
            continue
        falta = (cuando - ahora) / 60
        if 0 < falta <= conf.get("minutos", 30):
            out.append((cuando, e))
    return out


def texto_noticias(grupo, ahora):
    """Aviso (HTML) de las noticias de alto impacto que salen a la misma hora."""
    cuando = grupo[0][0]
    falta = max(1, round((cuando - ahora) / 60))
    num = lambda v: plantilla.esc(v.replace(".", ",")) if v else "—"
    paises = []
    for _, e in grupo:
        p = PAIS.get(e["country"], e["country"]).split(" ", 1)[-1]
        if p not in paises:
            paises.append(p)
    lineas = [("🕒", f"Sale a las {dt.datetime.fromtimestamp(cuando):%H:%M}")]
    for _, e in grupo:
        nombre = en_espanol(e["title"])
        orig = f" <i>({plantilla.esc(e['title'])})</i>" if nombre != e["title"] else ""
        bandera = PAIS.get(e["country"], e["country"]).split(" ", 1)[0]
        lineas += [(bandera, f"<b>{plantilla.esc(nombre)}</b>{orig}"),
                   f"      Previsión {num(e.get('forecast'))} · Anterior {num(e.get('previous'))}"]
    lineas.append(("💡", "Suele mover mucho el US100 y el oro: cuidado con las operaciones abiertas."))
    titulo = f"{'Noticias' if len(grupo) > 1 else 'Noticia'} fuerte{'s' if len(grupo) > 1 else ''} en {falta} min"
    return plantilla.mensaje(plantilla.NOTICIA, " y ".join(paises), titulo, lineas, "📅 Calendario económico", "", ahora)


def avisar_noticias():
    cfg = config_telegram()
    conf = (cfg or {}).get("noticias", NOTICIAS_POR_DEFECTO)
    if not cfg or not conf:              # "noticias": false en telegram.json -> sin avisos de noticias
        return
    ahora = time.time()
    proximas = noticias_proximas(conf, ahora, calendario())
    if not proximas:
        return
    hechos = json.loads(AVISADOS.read_text(encoding="utf-8")) if AVISADOS.exists() else {}
    nuevas = [(t, e) for t, e in proximas if f"noticia|{e['date']}|{e['country']}|{e['title']}" not in hechos]
    for cuando in sorted({t for t, _ in nuevas}):          # un mensaje por cada hora (p. ej. IPC e IPC subyacente juntos)
        grupo = [(t, e) for t, e in nuevas if t == cuando]
        silencio = en_silencio(cfg)
        if not silencio:
            enviar(cfg, texto_noticias(grupo, ahora), html=True)
        for _, e in grupo:
            hechos[f"noticia|{e['date']}|{e['country']}|{e['title']}"] = int(cuando)
        log(f"Aviso de noticia {'sin mandar (en pausa o fuera de horario)' if silencio else 'enviado por Telegram'}: "
            f"{', '.join(e['title'] for _, e in grupo)}")
    # olvida las noticias de hace más de 2 días
    hechos = {k: v for k, v in hechos.items() if not (k.startswith("noticia|") and v < ahora - 2 * 86400)}
    AVISADOS.write_text(json.dumps(hechos), encoding="utf-8")


def ver_noticias():
    """Lista qué noticias de esta semana te avisaría (sin mandar nada)."""
    cfg = config_telegram() or {}
    conf = cfg.get("noticias", NOTICIAS_POR_DEFECTO) or {}
    print(f"Aviso {conf.get('minutos', 30)} min antes · divisas: {', '.join(conf.get('divisas', []))}\n")
    ahora = time.time()
    futuras = noticias_proximas({**conf, "minutos": 10 ** 9}, ahora, calendario())
    for cuando in sorted({t for t, _ in futuras}):
        grupo = [(t, e) for t, e in futuras if t == cuando]
        aviso = dt.datetime.fromtimestamp(cuando - conf.get("minutos", 30) * 60)
        print(f"Aviso el {['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'][aviso.weekday()]} {aviso:%d/%m} a las {aviso:%H:%M}:")
        print("   " + re.sub(r"<[^>]+>", "", texto_noticias(grupo, cuando - conf.get("minutos", 30) * 60)).replace("\n", "\n   ") + "\n")
    if not futuras:
        print("No quedan noticias de alto impacto de esas divisas esta semana.")


# ---- vigilancia: ¿funcionan el puente y MT5?

def mercado_abierto(d=None):
    """Horario de los CFD de índices de EE. UU. (como en el panel): de domingo 18:00 a viernes 17:00 de Nueva York,
    con una pausa diaria de 17:00 a 18:00."""
    d = d or dt.datetime.now(dt.timezone.utc)
    ny = d - dt.timedelta(hours=4 if verano_eeuu(d) else 5)
    dia, h = ny.weekday(), ny.hour            # 0 = lunes ... 6 = domingo
    return (dia <= 3 and h != 17) or (dia == 4 and h < 17) or (dia == 6 and h >= 18)


def sin_velas_nuevas(datos, ahora=None):
    """True si, con el mercado abierto desde hace rato, ningún símbolo tiene vela de 5 min nueva."""
    ahora = ahora or time.time()
    utc = dt.datetime.fromtimestamp(ahora, dt.timezone.utc)
    if not (mercado_abierto(utc) and mercado_abierto(utc - dt.timedelta(minutes=VIG_VELAS_MIN))):
        return False
    edades = [(ahora - (d["velas"]["5m"][-1][0] + 300)) / 60 if d["velas"].get("5m") else 1e9 for d in datos.values()]
    return min(edades) > VIG_VELAS_MIN


def vigilar(problema, detalle=""):
    """problema: None (todo bien), "mt5" (no se puede leer MT5) o "velas" (MT5 no recibe velas).
    Avisa una vez por Telegram cuando empieza y otra cuando se arregla."""
    cfg = config_telegram()
    if not cfg:
        return
    try:
        est = json.loads(VIGILANCIA.read_text(encoding="utf-8"))
    except Exception:
        est = {}
    ahora, quiero = time.time(), cfg.get("vigilar", True)
    if problema:
        if est.get("problema") != problema:
            est = {"problema": problema, "desde": ahora, "avisado": False}
        espera = VIG_MT5_MIN * 60 if problema == "mt5" else 0
        if not est["avisado"] and quiero and not en_silencio(cfg) and ahora - est["desde"] >= espera:
            if problema == "mt5":
                texto = plantilla.mensaje(plantilla.PUENTE, "MT5", "El puente no puede leerlo 🔴", [
                    ("🕒", f"Desde las {plantilla.hora(est['desde'])}"),
                    ("⚠️", plantilla.esc(detalle)),
                    ("💡", "Mientras tanto no hay señales ni datos nuevos en el panel. ¿Está MetaTrader 5 abierto?")],
                    plantilla.PUENTE_ORIGEN, "", ahora)
            else:
                texto = plantilla.mensaje(plantilla.PUENTE, "MT5", "No le llegan velas nuevas 🔴", [
                    ("🕒", f"Más de {VIG_VELAS_MIN} min sin velas con el mercado abierto"),
                    ("💡", "¿Está conectado a FTMO? Mientras tanto no hay señales nuevas.")],
                    plantilla.PUENTE_ORIGEN, "", ahora)
            enviar(cfg, texto, html=True)
            est["avisado"] = True
            log(f"Aviso de vigilancia enviado por Telegram: {problema}")
    else:
        if est.get("avisado") and quiero and not en_silencio(cfg):
            minutos = round((ahora - est["desde"]) / 60)
            enviar(cfg, plantilla.mensaje(plantilla.PUENTE, "MT5", "Vuelve a funcionar ✅", [
                ("⏱️", f"Estuvo {minutos // 60} h {minutos % 60} min sin funcionar"),
                ("💡", "El puente vuelve a mandar datos: señales y panel al día.")],
                plantilla.PUENTE_ORIGEN, "", ahora), html=True)
            log("Aviso de vigilancia enviado por Telegram: vuelve a funcionar")
        est = {}
    VIGILANCIA.write_text(json.dumps(est), encoding="utf-8")


# ---- tus posiciones (avisos al abrir y cerrar, y publicación cifrada para el panel)

def conectar_cuenta(ruta):
    """Se engancha a uno de tus MT5 solo para leer posiciones. Nunca lo abre si está cerrado."""
    if not mt5_abierto(ruta):
        raise RuntimeError("cerrado")
    if not mt5.initialize(path=ruta, timeout=30000):
        raise RuntimeError(f"no conecta: {mt5.last_error()}")


def leer_posiciones(conocidas=None):
    """{id de cuenta: foto} de cada una de tus cuentas: posiciones, cuenta, cómo acabaron las de «conocidas»
    ({id: tickets}) que ya no están, y lo cerrado hoy. La que no se pueda leer (MT5 cerrado...) va como None."""
    conocidas = conocidas or {}
    if not MT5_LOCK.acquire(timeout=60):
        return None
    try:
        fotos = {}
        for c in CUENTAS:
            fotos[c["id"]] = None
            try:
                conectar_cuenta(c["terminal"])
            except Exception:
                continue
            try:
                desfase = desfase_servidor_horas() * 3600
                f = pos.foto(mt5, desfase)
                if f is not None:
                    abiertas = {str(p["ticket"]) for p in f["posiciones"]}
                    f["cierres"] = {t: pos.cierre(mt5, int(t), desfase) for t in conocidas.get(c["id"], ()) if t not in abiertas}
                    f["hoy"] = list(pos.cerradas_hoy(mt5, desfase))
                    if c.get("ftmo"):
                        f["ftmo"] = {**c["ftmo"], "balance_dia": pos.balance_inicio_dia(mt5, desfase, f["balance"])}
                    f.update(id=c["id"], nombre=c["nombre"], icono=c["icono"])
                fotos[c["id"]] = f
            except Exception:
                pass
            finally:
                mt5.shutdown()
        return fotos
    finally:
        MT5_LOCK.release()


def leer_historial():
    """{id de cuenta: {divisa, depositos, ops}} con las operaciones cerradas de cada cuenta (None si no se puede leer)."""
    if not MT5_LOCK.acquire(timeout=60):
        return None
    try:
        res = {}
        for c in CUENTAS:
            res[c["id"]] = None
            try:
                conectar_cuenta(c["terminal"])
            except Exception:
                continue
            try:
                cuenta = mt5.account_info()
                ops, depositos = pos.historial(mt5, desfase_servidor_horas() * 3600)
                res[c["id"]] = {"id": c["id"], "nombre": c["nombre"], "icono": c["icono"],
                                "divisa": cuenta.currency if cuenta else "EUR", "depositos": depositos, "ops": ops}
            except Exception as e:
                log(f"Historial ({c['nombre']}): {e}")
            finally:
                mt5.shutdown()
        return res
    finally:
        MT5_LOCK.release()


def revisar_historial(estado, clave, ahora):
    """Publica (cifrado) el historial para las estadísticas del panel si ha cambiado. Lo que no se pudo leer guarda lo de antes."""
    hist = leer_historial()
    if not hist:
        return
    previo = estado.get("hist_datos") or {}
    for cid, h in hist.items():
        if h is None and cid in previo:
            hist[cid] = previo[cid]
    cuentas = [hist.get(c["id"]) or {"id": c["id"], "nombre": c["nombre"], "icono": c["icono"], "sin_datos": True} for c in CUENTAS]
    h = hashlib.sha1(json.dumps(cuentas, sort_keys=True).encode()).hexdigest()
    if h != estado.get("hist_huella") or ahora - estado.get("hist_pub", 0) >= 6 * 3600:
        publicar({pos.HISTORIAL: pos.cifrar({"hora": int(ahora), "cuentas": cuentas}, clave)})
        estado.update(hist_huella=h, hist_pub=ahora)
        n = sum(len(c.get("ops", [])) for c in cuentas)
        if h != estado.get("hist_log"):
            log(f"Historial publicado (cifrado): {n} operaciones cerradas.")
            estado["hist_log"] = h
    estado["hist_datos"] = {c["id"]: c for c in cuentas if not c.get("sin_datos")}


def lista_cuentas(fotos):
    """Las cuentas en orden, para enseñarlas: la que no se pudo leer va con «sin_datos»."""
    return [fotos.get(c["id"]) or {"id": c["id"], "nombre": c["nombre"], "icono": c["icono"], "sin_datos": True}
            for c in CUENTAS]


def huella_posiciones(fotos):
    return [(cid, None if f is None else sorted((p["ticket"], p["lotes"], p["sl"], p["tp"]) for p in f["posiciones"]))
            for cid, f in sorted(fotos.items())]


def cambios_cuenta(f, vistas, ahora):
    """Avisos de una cuenta comparando con lo que vio la última vez, y lo que hay que recordar ahora."""
    div, etiqueta = f["divisa"], f"{f['icono']} {f['nombre']}"
    actuales = {str(p["ticket"]): p for p in f["posiciones"]}
    avisos, recordar = [], dict(actuales)
    if vistas is None:                                       # primera vez con esta cuenta: se apunta, sin avisar
        return avisos, recordar
    for t, p in actuales.items():
        if t not in vistas:
            if ahora - p["abierta"] < POS_VIEJA_H * 3600:
                avisos.append(pos.texto_abierta(p, etiqueta))
        elif p["lotes"] < vistas[t]["lotes"] - 1e-9:
            avisos.append(pos.texto_parcial(p, vistas[t]["lotes"], div, etiqueta))
    for t, p in vistas.items():
        if t in actuales:
            continue
        c = f["cierres"].get(t)
        if c is None:                                       # el historial aún no lo tiene: se vuelve a mirar
            p["_intentos"] = p.get("_intentos", 0) + 1
            if p["_intentos"] < 20:
                recordar[t] = p
            else:
                log(f"Posición {t} ({f['nombre']}) cerrada, pero no encuentro su resultado en el historial.")
        elif ahora - c["hora"] < POS_VIEJA_H * 3600:
            avisos.append(pos.texto_cerrada(p, c, div, etiqueta))
    return avisos, recordar


def avisos_ftmo(fotos, cfg, ahora=None):
    """Textos de aviso de los límites de FTMO que tocan ahora (cada nivel, una vez al día; el objetivo, una vez).
    No respetan el horario ni /pausa: son para proteger la cuenta. Solo se apagan con su casilla o el interruptor general."""
    if not cfg or cfg.get("activo") is False or not cfg.get("ftmo", True):
        return []
    ahora = ahora or time.time()
    dia = pos.medianoche_praga(ahora)
    try:
        hechos = json.loads(FTMO_AVISOS.read_text(encoding="utf-8"))
    except Exception:
        hechos = {}
    textos = []
    for cid, f in fotos.items():
        lim = f and pos.limites_ftmo(f)
        if not lim:
            continue
        h = hechos.get(cid) or {}
        if h.get("dia") != dia:                         # nuevo día de FTMO: la pérdida diaria empieza de cero
            h = {"dia": dia, "nivel_dia": 0, "nivel_max": h.get("nivel_max", 0), "objetivo": h.get("objetivo", False)}
        div = pos.MONEDA.get(f["divisa"], f["divisa"])
        sujeto, origen, fuente = f"Cuenta {f.get('nombre', cid)}", plantilla.cuenta(f), f"FTMO {lim['fase']}"
        for clave, usado, queda, suelo, tope, que in (
                ("nivel_dia", lim["usado_dia"], lim["queda_dia"], lim["suelo_dia"], lim["tope_dia"], "pérdida diaria"),
                ("nivel_max", lim["usado_max"], lim["queda_max"], lim["suelo_max"], lim["tope_max"], "pérdida máxima")):
            nivel = max([n for n in FTMO_NIVELES if usado >= n], default=0)
            if nivel > h.get(clave, 0):
                extra = "Se reinicia a las 0:00 (hora de España y de Praga)." if clave == "nivel_dia" else \
                        "Es el límite total de la cuenta: si la equidad baja de ahí, FTMO cierra todo y la cuenta se pierde."
                textos.append(plantilla.mensaje(plantilla.FTMO, sujeto,
                    f"Gastado el {usado * 100:.0f} % de la {que} {'🔴' if nivel >= 0.9 else '🟠'}", [
                        ("💸", f"Te quedan <b>{pos.num(max(queda, 0))} {div}</b> de {pos.num(tope)} {div}"),
                        ("📉", f"La equidad no puede bajar de {pos.num(suelo)} {div} (ahora {pos.num(f['equidad'])} {div})"),
                        ("💡", extra)], origen, fuente, ahora))
            if nivel > h.get(clave, 0) or (clave == "nivel_max" and usado < FTMO_NIVELES[0]):
                h[clave] = nivel                        # la máxima vuelve a avisar si se recupera y vuelve a caer
        if lim["objetivo"] and lim["ganado"] >= lim["objetivo"] and not h.get("objetivo"):
            textos.append(plantilla.mensaje(plantilla.OBJETIVO, sujeto, f"¡Objetivo de la {lim['fase']} alcanzado! 🎉", [
                ("💰", f"Ganas <b>+{pos.num(lim['ganado'])} {div}</b> (+{pos.num(lim['ganado'] / lim['inicial'] * 100, 1)} %)"),
                ("🎯", f"El objetivo era {pos.num(lim['objetivo'])} {div}"),
                ("💡", "Revisa en tu panel de FTMO que también cumples los días mínimos de trading.")], origen, fuente, ahora))
            h["objetivo"] = True
        hechos[cid] = h
    FTMO_AVISOS.write_text(json.dumps(hechos), encoding="utf-8")
    return textos


def revisar_posiciones(estado):
    """Una mirada: avisa de lo que se ha abierto, cerrado o cerrado en parte, y publica cifrado si toca."""
    cfg = config_telegram()
    clave = pos.leer_clave()
    if not cfg and not clave:
        return
    try:
        vistas = json.loads(POS_VISTAS.read_text(encoding="utf-8"))
        if vistas and not any(k in vistas for k in (c["id"] for c in CUENTAS)):
            vistas = {CUENTAS[0]["id"]: vistas}            # archivo de antes, con solo la cuenta principal
    except Exception:
        vistas = None                                       # primera vez: se apunta lo que hay, sin avisar
    fotos = leer_posiciones({cid: set(v) for cid, v in (vistas or {}).items()})
    if not fotos or all(f is None for f in fotos.values()):
        return
    ESTADO["posiciones"] = fotos
    ahora, avisos, nuevas = time.time(), [], dict(vistas or {})
    for cid, f in fotos.items():
        if f is None:                                       # ese MT5 está cerrado: se recuerda lo de antes
            continue
        a, nuevas[cid] = cambios_cuenta(f, (vistas or {}).get(cid), ahora)
        avisos += a
    POS_VISTAS.write_text(json.dumps(nuevas), encoding="utf-8")
    try:
        for texto in avisos_ftmo(fotos, cfg):          # van aparte: no respetan el horario ni /pausa
            enviar(cfg, texto, html=True)
            log("Aviso de FTMO enviado: " + plantilla.plano(texto))
    except Exception as e:
        log(f"Límites de FTMO: {e}")
    if avisos and cfg:
        if not cfg.get("posiciones", True):
            pass
        elif en_silencio(cfg):
            log(f"{len(avisos)} aviso(s) de tus operaciones sin mandar (en pausa o fuera de horario).")
        else:
            for texto in avisos:
                try:
                    enviar(cfg, texto, html=True)
                    log("Aviso de operación enviado: " + plantilla.plano(texto))
                except Exception as e:
                    log(f"Telegram (operaciones): {e}")
    if clave:
        h = huella_posiciones(fotos)
        hay = any(f and f["posiciones"] for f in fotos.values())
        if h != estado.get("huella") or ahora - estado.get("pub", 0) >= (POS_PUB_CADA if hay else LATIDO):
            try:
                cuentas = [{k: v for k, v in f.items() if k != "cierres"} for f in lista_cuentas(fotos)]
                publicar({pos.ARCHIVO: pos.cifrar({"hora": int(ahora), "cuentas": cuentas}, clave)})
                estado.update(huella=h, pub=ahora)
            except ImportError:
                if not estado.get("sin_cifrado"):
                    log("Posiciones: falta el paquete «cryptography»; ejecuta configurar_posiciones.bat.")
                    estado["sin_cifrado"] = True
            except Exception as e:
                log(f"Posiciones (publicar): {e}")
        cerro = any(c for f in fotos.values() if f for c in f.get("cierres", {}).values())
        if cerro or ahora - estado.get("hist", 0) >= HIST_CADA:
            estado["hist"] = ahora
            try:
                revisar_historial(estado, clave, ahora)
            except ImportError:
                pass
            except Exception as e:
                log(f"Historial: {e}")


# ---- avisos que tus MT5 mandan al móvil (Squeeze, lector de velas, robots...), también a Telegram
AVISOS_MT5 = SALIDA / "avisos_mt5.json"


def avisar_primera_vela(datos, ahora=None):
    """Manda por Telegram la decisión del día de tu robot PrimeraVelaNY (una vez al día, en cuanto cierra la vela de las 9:30 NY)."""
    d = datos.get("us100.json")
    if not d:
        return
    ahora = ahora or time.time()
    e = primera_vela.estado(d, ahora)
    if e["fase"] not in ("hecha", "sin_vela") or ahora - e["decision"] > PV_MARGEN_H * 3600:
        return
    try:
        if json.loads(PV_AVISADA.read_text(encoding="utf-8")).get("t0") == e["t0"]:
            return
    except Exception:
        pass
    cfg = config_telegram()
    if not cfg:
        return
    PV_AVISADA.write_text(json.dumps({"t0": e["t0"]}), encoding="utf-8")    # se mira una vez al día, se mande o no
    resumen_pv = "sin vela (festivo)" if e["fase"] == "sin_vela" else \
        f"{'compra' if e['dir'] > 0 else 'venta' if e['dir'] < 0 else 'nada'} {'FUERTE' if e.get('fuerte') else 'floja'} ({e['fuerza']:.2f} ATR)"
    if not cfg.get("primera_vela", True):
        log(f"Primera vela NY: {resumen_pv}, sin mandar (desactivada en Ajustes).")
        return
    if en_silencio(cfg):
        log(f"Primera vela NY: {resumen_pv}, sin mandar (en pausa o fuera de horario).")
        return
    enviar(cfg, primera_vela.texto(e), html=True)
    log(f"Primera vela NY enviada: {resumen_pv}.")


def avisar_rango(e, desfase, ahora=None):
    """Manda por Telegram (una vez al día) que se ha roto el rango NY, o que a la hora límite no se ha roto."""
    ahora = ahora or time.time()
    RG_AVISADO.write_text(json.dumps({"t0": e["t0"]}), encoding="utf-8")    # se resuelve una vez al día, se mande o no
    que = "sin romper" if e["fase"] == "nada" else f"{'COMPRA' if e['dir'] > 0 else 'VENTA'} a las {rango_ny._hora(e['rompe'])}"
    cfg = config_telegram()
    if not cfg:
        return
    motivo = ("desactivado en Ajustes" if not cfg.get("rango_ny", True) else "en pausa o fuera de horario" if en_silencio(cfg) else
              "ya hace rato" if ahora - e.get("rompe", ahora) > PV_MARGEN_H * 3600 else None)
    if motivo:
        log(f"Rango NY: {que}, sin mandar ({motivo}).")
        return
    enviar(cfg, rango_ny.texto(e, desfase), html=True)
    log(f"Rango NY enviado: {que}.")


def revisar_rango(ahora=None):
    """Una mirada al rango NY. Devuelve los segundos que faltan para la siguiente.
    Al romperse, publica en el momento (la web no espera a la siguiente vela) y avisa por Telegram."""
    datos = ESTADO.get("datos") or {}
    d = datos.get("us100.json")
    if not d:
        return 30
    ahora = ahora or time.time()
    desfase = int(d["desfase_servidor_h"]) * 3600
    h = rango_ny.horas(desfase, ahora)
    if not h or ahora > h["hasta"] + 3600:
        return 300
    if ahora < h["fin"]:
        return min(300, max(1, h["fin"] + 2 - ahora))
    try:
        if json.loads(RG_AVISADO.read_text(encoding="utf-8")).get("t0") == h["fin"]:
            return 300
    except Exception:
        pass
    with MT5_LOCK:
        conectar()
        try:
            e = rango_ny.leer(mt5, d["simbolo"], desfase, ahora)
        finally:
            mt5.shutdown()
    if not e or e["fase"] not in ("roto", "nada"):
        return RG_CADA
    try:
        avisar_rango(e, desfase, ahora)
    finally:
        d = (ESTADO.get("datos") or datos)["us100.json"]     # las velas más recientes, con el rango de ahora
        d["rango"] = e
        publicar({"us100.json": d})
    return 300


def vigilar_rango():
    """Hilo aparte: tu robot entra en cuanto se rompe el rango, así que aquí se mira cada pocos segundos."""
    ultimo = None
    while True:
        try:
            espera, ultimo = revisar_rango(), None
        except Exception as e:
            espera = 30
            if str(e) != ultimo:                             # el mismo error seguido (MT5 cerrado...) se apunta una vez
                ultimo = str(e)
                log(f"Rango NY: {e}")
        time.sleep(espera)


_ali_fallos = {}


def apuntar_alineacion(ts, nombre, v):
    """Guarda la alineación en la lista del día (la usa el cierre del día). Solo se quedan los últimos 3 días."""
    try:
        dias = json.loads(ALI_DIA.read_text(encoding="utf-8"))
    except Exception:
        dias = {}
    dia = dt.date.fromtimestamp(ts).isoformat()
    dias.setdefault(dia, []).append([int(ts), nombre, v])
    ALI_DIA.write_text(json.dumps({k: dias[k] for k in sorted(dias)[-3:]}), encoding="utf-8")


def alineaciones_de_hoy(ahora=None):
    try:
        dia = dt.date.fromtimestamp(ahora or time.time()).isoformat()
        return [tuple(x) for x in json.loads(ALI_DIA.read_text(encoding="utf-8")).get(dia, [])]
    except Exception:
        return []


def avisar_alineacion(datos, ahora=None):
    """Avisa por Telegram cuando un activo se alinea en el semáforo (todas las temporalidades elegidas en COMPRA o en VENTA).
    Mismas reglas que los avisos de la web: una vez al alinearse; otra vez si se rompe y vuelve, o si no lo veía desde hace 12 h."""
    cfg = config_telegram()
    al = (cfg or {}).get("alineacion")
    if not al or not al["temporalidades"] or not al["activos"]:
        return
    ahora = ahora or time.time()
    tfs, firma = al["temporalidades"], ",".join(al["temporalidades"])
    try:
        memoria = json.loads(ALINEACION.read_text(encoding="utf-8"))
    except Exception:
        memoria = {}
    abierto = mercado_abierto(dt.datetime.fromtimestamp(ahora, dt.timezone.utc))
    # con el mercado cerrado las velas de MT5 no cambian (y no avisa con datos viejos)
    claves = [c for c in al["activos"] if abierto or semaforo.ACTIVOS[c]["fuente"] != "mt5"]
    todas = semaforo.velas_varios(claves, datos, tfs, ahora)      # las de Binance, todas a la vez
    for clave in al["activos"]:
        a = semaforo.ACTIVOS[clave]
        if clave not in todas:
            if clave in memoria:
                memoria[clave]["t"] = ahora     # sigue igual: el lunes no lo repite por haber pasado el fin de semana
            continue
        try:
            velas = todas[clave]
            if isinstance(velas, Exception):
                raise velas
        except Exception as e:                  # p. ej. Binance no contesta: lo dice como mucho una vez cada hora
            if ahora - _ali_fallos.get(clave, 0) > 3600:
                _ali_fallos[clave] = ahora
                log(f"Alineación ({a['nombre']}): no se han podido leer las velas: {e}")
            continue
        e = semaforo.estado(clave, velas, tfs) if velas else None
        if not e:
            continue
        previo = memoria.get(clave)
        if not e["v"]:
            memoria.pop(clave, None)
            continue
        nuevo = not previo or previo.get("v") != e["v"] or previo.get("cfg") != firma or ahora - previo.get("t", 0) > ALI_REPETIR_H * 3600
        memoria[clave] = {"v": e["v"], "t": ahora, "cfg": firma}
        if not nuevo:
            continue
        apuntar_alineacion(ahora, a["nombre"], e["v"])
        ultima = velas[tfs[0]][-1]
        txt = semaforo.texto(clave, e, tfs, precio(ultima[4]), PANEL)
        primera_linea = plantilla.plano(txt)
        if en_silencio(cfg):
            log(f"Alineación sin mandar (en pausa o fuera de horario): {primera_linea}")
            continue
        try:
            enviar(cfg, txt, html=True)
            log(f"Alineación enviada por Telegram: {primera_linea}")
        except Exception as ex:                 # se intentará en la próxima vuelta
            memoria.pop(clave, None)
            log(f"Telegram (alineación): {ex}")
    ALINEACION.write_text(json.dumps(memoria), encoding="utf-8")


_pun_fallos = {}


def avisar_puntuacion(datos, ahora=None):
    """Avisa por Telegram cuando la puntuación de un activo pasa a COMPRA o a VENTA (entra en una de las elegidas), al cierre
    de la vela. Mismas reglas que checkScore() de la web: no se repite mientras siga del mismo lado."""
    cfg = config_telegram()
    pun = (cfg or {}).get("puntuacion", PUN_POR_DEFECTO) if cfg else None
    if not pun:
        return
    ahora = ahora or time.time()
    tfs = pun["temporalidades"]
    try:
        memoria = json.loads(PUNTUACION.read_text(encoding="utf-8"))
    except Exception:
        memoria = {}
    abierto = mercado_abierto(dt.datetime.fromtimestamp(ahora, dt.timezone.utc))
    claves = [c for c in pun["activos"] if abierto or semaforo.ACTIVOS[c]["fuente"] != "mt5"]
    for clave, velas in semaforo.velas_varios(claves, datos, tfs, ahora).items():
        a = semaforo.ACTIVOS[clave]
        if isinstance(velas, Exception):        # p. ej. Binance no contesta: lo dice como mucho una vez cada hora
            if ahora - _pun_fallos.get(clave, 0) > 3600:
                _pun_fallos[clave] = ahora
                log(f"Compra o venta ({a['nombre']}): no se han podido leer las velas: {velas}")
            continue
        cambios, vistas = {1: [], -1: []}, {1: {}, -1: {}}
        for tf in tfs:
            v = (velas or {}).get(tf) or []
            p = semaforo.puntuacion(v, a["sistema"], velas.get("4h")) if v else None
            if not p:
                continue
            t, dur, k = v[-1][0], senales.DURACION[tf], f"{clave}|{tf}"
            visto = memoria.get(k)
            if visto and visto["t"] == t:       # esta vela ya se miró
                continue
            nueva, lado = {"t": t, "s": p[0]}, 0
            if ahora - (t + dur) <= 2 * dur + 15 * 60:      # no con velas viejas (p. ej. al encender el ordenador horas después)
                # se compara con lo último que vio, o con la vela anterior si hace mucho que no miraba
                if visto and 0 < t - visto["t"] <= 4 * dur:
                    antes = visto["s"]
                else:
                    q = semaforo.puntuacion(v[:-1], a["sistema"], velas.get("4h"))
                    antes = q[0] if q else None
                lado = semaforo.cambio(p[0], antes, pun["puntos"]) if antes is not None else 0
            if lado:
                cambios[lado].append((tf, p[0], antes, v[-1][4], t + dur))
                vistas[lado][k] = nueva         # se apunta al mandarlo: si falla, se reintenta en la próxima vuelta
            else:
                memoria[k] = nueva
        for lado, lista in cambios.items():     # un solo mensaje por activo aunque cambien varias temporalidades a la vez
            if not lista:
                continue
            ultimo = lista[0]
            txt = semaforo.texto_cambio(clave, lado > 0, [c[:3] for c in lista], precio(ultimo[3]), ultimo[4], PANEL)
            resumen = f"{plantilla.plano(txt)} ({', '.join(f'{senales.NOMBRE_TF[c[0]]} {c[1]:+d}' for c in lista)})"
            if en_silencio(cfg):
                memoria.update(vistas[lado])
                log(f"Compra o venta sin mandar (en pausa o fuera de horario): {resumen}")
                continue
            try:
                enviar(cfg, txt, html=True)
                memoria.update(vistas[lado])
                log(f"Compra o venta enviada por Telegram: {resumen}")
            except Exception as ex:
                log(f"Telegram (compra o venta): {ex}")
    PUNTUACION.write_text(json.dumps(memoria), encoding="utf-8")


def zonas_elegidas(cfg):
    """Activos con aviso al llegar a una zona clave (si el panel no dice nada: los dos)."""
    z = (cfg or {}).get("zonas")
    return ["us100", "gold"] if z is None else z


LV_ESTADO = ["pendiente de confirmar", "confirmado", "anulado", "sin definir"]   # como LV_STATE en el panel


def texto_zona(nombre, z, Z, lado, vela, velas, sistema, lector):
    """El aviso de Telegram (HTML) de una zona clave alcanzada."""
    res = lado == "r"
    clave = z is (Z["res"] if res else Z["sup"])
    dg = 0 if Z["precio"] > 1000 else 2
    rango = f"{zonas.miles(z['lo'], dg)} – {zonas.miles(z['hi'], dg)}"
    cierre = vela[0] + 300
    extremo = f"subió hasta {precio(vela[2])}" if res else f"bajó hasta {precio(vela[3])}"
    que = ("a la resistencia clave" if clave else "a una resistencia") if res else ("al soporte clave" if clave else "a un soporte")
    lineas = [("📏", f"Zona {rango} · {'⭐' * z['estrellas']}"),
              ("🕯️", f"La vela de 5M de las {plantilla.hora(vela[0])} {extremo}"),
              ("💡", f"Por qué es importante: {plantilla.esc(zonas.por_que(z))}")]
    marcos = []
    for tf in ("15m", "1h"):
        p = semaforo.puntuacion(velas.get(tf) or [], sistema, velas.get("4h"))
        if p:
            marcos.append(f"{senales.NOMBRE_TF[tf]} {plantilla.lado(p[1] == 'buy') if p[1] in ('buy', 'sell') else 'NEUTRAL ⚪'} {p[0]:+d}")
    if marcos:
        lineas.append(("📊", "Señal del panel: " + " · ".join(marcos)))
    u = ((lector or {}).get("15m") or {}).get("ultima")
    v15 = velas.get("15m") or []
    if u and u.get("vela") and v15:
        hace = round((v15[-1][0] - u["vela"]) / 900)
        if 0 <= hace <= 8:
            estado = LV_ESTADO[u["estado"]] if isinstance(u.get("estado"), int) and 0 <= u["estado"] < 4 else ""
            lineas.append(("🔎", f"Tu lector (15M): {plantilla.esc(u.get('nombre', '?'))}{' · ' + estado if estado else ''}"
                                f" · {'en la última vela' if hace == 0 else f'hace {hace} vela' + ('s' if hace > 1 else '')}"))
    lineas.append(("🧭", "Es donde más probable es que el precio reaccione, no un muro."))
    titulo = f"Llega {que} {'⬆️' if res else '⬇️'}"
    return plantilla.mensaje(plantilla.ZONA, nombre, titulo, lineas, plantilla.PANEL_ORIGEN, "Zonas clave", cierre, enlace=PANEL)


def avisar_zonas(datos, ahora=None):
    """Avisa por Telegram cuando una vela de 5 min llega a una zona clave de soporte o resistencia (las mismas que el panel):
    la clave de cada lado o una de 3 estrellas de las que enseña. Las zonas se calculan con el precio de antes de esa vela.
    La misma zona no se repite hasta 4 h después."""
    cfg = config_telegram()
    elegidos = zonas_elegidas(cfg)
    if not cfg or not elegidos:
        return
    ahora = ahora or time.time()
    if not mercado_abierto(dt.datetime.fromtimestamp(ahora, dt.timezone.utc)):
        return
    try:
        memoria = json.loads(ZONAS_AVISADAS.read_text(encoding="utf-8"))
    except Exception:
        memoria = {}
    for d in datos.values():
        info = ZON_ACTIVOS.get(d.get("simbolo"))
        if not info or info[0] not in elegidos:
            continue
        clave_activo, nombre, sistema = info
        mem = memoria.setdefault(clave_activo, {"t5": 0, "zonas": []})
        mem["zonas"] = [x for x in mem["zonas"] if ahora - x["t"] < 24 * 3600]
        velas = d["velas"]
        v5 = velas.get("5m") or []
        if len(v5) < 2 or v5[-1][0] <= mem["t5"]:
            continue                                  # sin vela de 5 min nueva
        vela, antes = v5[-1], v5[-2][4]
        mem["t5"] = vela[0]
        if ahora - (vela[0] + 300) > 20 * 60:         # vela vieja (p. ej. al encender el ordenador)
            continue
        Z = zonas.calcular(velas, precio=antes, lv=zonas.niveles(velas.get("1d")))
        if not Z:
            continue
        candidatas = [("r", z) for z in Z["arriba"] if vela[2] >= z["lo"] and (z is Z["res"] or z["estrellas"] == 3)]
        candidatas += [("s", z) for z in Z["abajo"] if vela[3] <= z["hi"] and (z is Z["sup"] or z["estrellas"] == 3)]
        if not candidatas:
            continue
        # si la vela cruzó varias, la más lejana a la que llegó
        lado, z = max(candidatas, key=lambda c: abs(c[1]["mid"] - antes))
        if any(x["lado"] == lado and abs(x["mid"] - z["mid"]) <= Z["tol"] and ahora - x["t"] < ZON_REPETIR_H * 3600
               for x in mem["zonas"]):
            continue                                  # ya avisada hace poco
        mem["zonas"].append({"lado": lado, "mid": z["mid"], "t": ahora})
        txt = texto_zona(nombre, z, Z, lado, vela, velas, sistema, d.get("lector"))
        primera = plantilla.plano(txt)
        if en_silencio(cfg):
            log(f"Zona clave sin mandar (en pausa o fuera de horario): {primera}")
            continue
        try:
            enviar(cfg, txt, html=True)
            log(f"Zona clave enviada por Telegram: {primera}")
        except Exception as e:                        # se intentará con la próxima vela que llegue
            mem["zonas"].pop()
            log(f"Telegram (zona clave): {e}")
    ZONAS_AVISADAS.write_text(json.dumps(memoria), encoding="utf-8")


def grupos_mt5(cfg):
    g = cfg.get("avisos_mt5")
    return avisos_mt5.POR_DEFECTO if g is None else g


def revisar_avisos_mt5(carpetas):
    """Una mirada a los registros de tus MT5: reenvía a Telegram los avisos nuevos de los tipos que elegiste."""
    try:
        estado = json.loads(AVISOS_MT5.read_text(encoding="utf-8"))
    except Exception:
        estado = {}
    nuevos = []
    for c in CUENTAS:
        if c["id"] not in carpetas:
            carpetas[c["id"]] = avisos_mt5.carpeta_datos(c["terminal"])
        if carpetas[c["id"]]:
            nuevos += [(c, *a) for a in avisos_mt5.nuevos(estado, c, carpetas[c["id"]])]
    AVISOS_MT5.write_text(json.dumps(estado), encoding="utf-8")
    if not nuevos:
        return
    cfg = config_telegram()
    if not cfg:
        return
    elegidos = grupos_mt5(cfg)
    nuevos = [n for n in nuevos if avisos_mt5.se_manda(n[1], n[2], elegidos)]
    if not nuevos:
        return
    if en_silencio(cfg):
        log(f"{len(nuevos)} aviso(s) de tus MT5 sin mandar (en pausa o fuera de horario).")
        return
    for c, g, texto, hora in nuevos:
        try:
            enviar(cfg, avisos_mt5.formato(texto, c, hora, g), html=True)
            log(f"Aviso de MT5 reenviado ({c['nombre']}): {texto[:70]}")
        except Exception as e:
            log(f"Telegram (avisos de MT5): {e}")


def vigilar_avisos_mt5():
    carpetas = {}
    while True:
        try:
            revisar_avisos_mt5(carpetas)
        except Exception as e:
            log(f"Avisos de MT5: {e}")
        time.sleep(10)


def vigilar_posiciones():
    """Hilo aparte: mira tus posiciones cada 30 s."""
    estado = {}
    while True:
        try:
            revisar_posiciones(estado)
        except Exception as e:
            log(f"Posiciones: {e}")
        time.sleep(POS_CADA)


def ver_posiciones():
    fotos = leer_posiciones()
    if not fotos or all(f is None for f in fotos.values()):
        raise SystemExit("No puedo leer ningún MT5 ahora mismo (¿están abiertos?).")
    print(re.sub(r"<[^>]+>", "", pos.texto_lista(lista_cuentas(fotos))))
    print()
    print("Contraseña para el panel:", "puesta ✔" if pos.leer_clave() else "sin poner (configurar_posiciones.bat)")


# ---- resumen semanal de las señales

def velas_semana(temporalidades):
    """Velas de toda la semana (más 300 de margen) de MT5. Si MT5 no está, las que publicó el puente la última vez."""
    cuantas = {tf: rs.velas_necesarias(tf) for tf in set(temporalidades) | {"4h"}}
    try:
        with MT5_LOCK:
            conectar()
            try:
                horas = desfase_servidor_horas()
                return {s: {"velas": leer_velas(s, horas * 3600, cuantas), "desfase_servidor_h": horas} for s in SIMBOLOS}
            finally:
                mt5.shutdown()
    except Exception as e:
        log(f"Resumen semanal: sin MT5 ({e}); uso las últimas velas publicadas.")
        return {s: json.loads((PUB / archivo).read_text(encoding="utf-8")) for s, archivo in SIMBOLOS.items()}


def temporalidades_semanal(cfg):
    """Las temporalidades de tus avisos de señales (si no tienes ninguna, 15M)."""
    avisos = cfg.get("avisos")
    if avisos is None:
        avisos = AVISOS_POR_DEFECTO
    tfs = {tf for v in avisos.values() for tf in v.get("temporalidades", [])}
    return [tf for tf in senales.DURACION if tf in tfs] or ["15m"]


def resumen_semanal(prueba=False, ver=False):
    cfg = config_telegram() or {}
    tfs = temporalidades_semanal(cfg)
    titulo, partes = rs.informe(velas_semana(tfs), tfs)
    if ver:
        print(ad.sin_formato(titulo + "\n\n" + "\n".join(partes)))
        return
    if not cfg:
        raise SystemExit("Telegram aún no está configurado: ejecuta configurar_telegram.bat.")
    mandar_partes(cfg, titulo, partes)
    log("Resumen semanal enviado por Telegram" + (" (prueba)" if prueba else "") + ".")


def quizas_semanal():
    """Los sábados desde la hora elegida (o el domingo, si el ordenador estaba apagado), una vez por semana."""
    cfg = config_telegram()
    if not cfg or cfg.get("activo") is False or cfg.get("semanal") is None:
        return
    ahora = dt.datetime.now()
    if not ((ahora.weekday() == 5 and ahora.hour >= cfg["semanal"]) or ahora.weekday() == 6):
        return
    semana = rs.semana_cerrada(ahora)[1].isoformat()
    try:
        estado = json.loads(SEMANAL.read_text(encoding="utf-8"))
    except Exception:
        estado = {}
    if estado.get("semana") != semana:
        estado = {"semana": semana, "intentos": 0, "ultimo": 0, "enviado": False}
    if estado["enviado"] or estado["intentos"] >= ANALISIS_INTENTOS or time.time() - estado["ultimo"] < 15 * 60:
        return
    estado.update(intentos=estado["intentos"] + 1, ultimo=time.time())
    SEMANAL.write_text(json.dumps(estado), encoding="utf-8")
    resumen_semanal()
    estado["enviado"] = True
    SEMANAL.write_text(json.dumps(estado), encoding="utf-8")


# ---- cierre del día

def cierre_del_dia(prueba=False, ver=False):
    """Arma y manda el cierre del día: tus cuentas, las señales y alineaciones de hoy y los eventos de mañana."""
    cfg = config_telegram() or {}
    fotos = leer_posiciones() or {}
    historial = leer_historial()
    datos = ESTADO.get("datos")
    if not datos:                                    # p. ej. desde /cierre justo al arrancar: lo último publicado
        try:
            datos = {a: json.loads((PUB / a).read_text(encoding="utf-8")) for a in SIMBOLOS.values()}
        except Exception:
            datos = None
    avisos = cfg.get("avisos")
    if avisos is None:
        avisos = AVISOS_POR_DEFECTO
    try:
        pv = primera_vela.estado(datos["us100.json"], time.time()) if datos and dt.date.today().weekday() < 5 else None
    except Exception:
        pv = None
    try:
        eventos = calendario()
    except Exception:
        eventos = _calendario.get("eventos") or []
    texto = cierre_dia.informe(lista_cuentas(fotos), historial, datos, avisos, alineaciones_de_hoy(), pv,
                               eventos, PAIS, en_espanol, PANEL)
    if ver:
        print(ad.sin_formato(texto))
        return texto
    if not cfg:
        raise SystemExit("Telegram aún no está configurado: ejecuta configurar_telegram.bat.")
    enviar(cfg, texto, html=True)
    log("Cierre del día enviado por Telegram" + (" (prueba)" if prueba else "") + ".")
    return texto


def quizas_cierre():
    """Todos los días a la hora elegida (21:00 si no has elegido otra), una vez al día."""
    cfg = config_telegram()
    if not cfg or cfg.get("activo") is False:
        return
    hora = cfg.get("cierre", CIERRE_POR_DEFECTO)
    ahora = dt.datetime.now()
    if hora is None or not (hora <= ahora.hour < hora + CIERRE_MARGEN_H):
        return
    try:
        estado = json.loads(CIERRE.read_text(encoding="utf-8"))
    except Exception:
        estado = {}
    if estado.get("dia") != f"{ahora:%Y-%m-%d}":
        estado = {"dia": f"{ahora:%Y-%m-%d}", "intentos": 0, "ultimo": 0, "enviado": False}
    if estado["enviado"] or estado["intentos"] >= ANALISIS_INTENTOS or time.time() - estado["ultimo"] < 15 * 60:
        return
    estado.update(intentos=estado["intentos"] + 1, ultimo=time.time())
    CIERRE.write_text(json.dumps(estado), encoding="utf-8")
    cierre_del_dia()
    estado["enviado"] = True
    CIERRE.write_text(json.dumps(estado), encoding="utf-8")


# ---- análisis del día con Gemini

def mandar_partes(cfg, titulo, partes):
    """Manda un texto largo en varios mensajes (Telegram admite 4096 caracteres por mensaje)."""
    n = len(partes)
    for i, parte in enumerate(partes):
        cabeza = (titulo + (f" (1/{n})" if n > 1 else "") + "\n\n") if i == 0 else f"({i + 1}/{n})\n"
        datos = {"chat_id": cfg["chat_id"], "text": cabeza + parte, "parse_mode": "HTML", "disable_web_page_preview": True}
        try:
            telegram("sendMessage", cfg["token"], datos)
        except RuntimeError as e:          # si Telegram no entiende el formato, va como texto normal
            if not re.search(r"parse|entit", str(e), re.I):
                raise
            telegram("sendMessage", cfg["token"], {"chat_id": cfg["chat_id"], "text": ad.sin_formato(cabeza + parte),
                                                   "disable_web_page_preview": True})


def leer_estado(tarea):
    try:
        return json.loads(TAREAS[tarea]["estado"].read_text(encoding="utf-8"))
    except Exception:
        return {}


def eventos_de_hoy():
    """Eventos de alto impacto de hoy, como los da el panel al resumen rápido."""
    hoy, out = dt.date.today(), []
    for e in calendario():
        try:
            cuando = dt.datetime.fromisoformat(e["date"]).astimezone()
        except (KeyError, ValueError):
            continue
        if e.get("impact") == "High" and cuando.date() == hoy:
            out.append((cuando, f"- {cuando:%H:%M} {e.get('country', '')}: {en_espanol(e['title'])}"))
    return "\n".join(t for _, t in sorted(out)) or "- Ninguno hoy."


def analisis_diario(prueba=False, tarea="analisis"):
    """Pide a Gemini el análisis del día o el resumen rápido y lo manda por Telegram.
    El bucle lo lanza en otro proceso, para no frenarse mientras Gemini escribe."""
    cfg = config_telegram()
    if not cfg:
        raise SystemExit("Telegram aún no está configurado: ejecuta configurar_telegram.bat.")
    clave = ad.clave_gemini()
    if not clave:
        raise SystemExit("Falta tu clave de Gemini: ejecuta configurar_gemini.bat.")
    ahora = dt.datetime.now()
    nombre, archivo = TAREAS[tarea]["nombre"], TAREAS[tarea]["estado"]
    estado = leer_estado(tarea)
    try:
        prompt = ad.montar_resumen(eventos_de_hoy(), ahora) if tarea == "resumen" else None
        texto, con_noticias = ad.analisis(clave, ahora, prompt)
    except (ad.ErrorGemini, RuntimeError) as e:
        log(f"{nombre.capitalize()}: {e}")
        if prueba:
            raise SystemExit(f"No se ha podido: {e}.")
        if "clave" in str(e):
            estado["intentos"] = ANALISIS_INTENTOS          # con la clave mal no sirve reintentar
        if estado.get("intentos", 0) >= ANALISIS_INTENTOS:
            enviar(cfg, plantilla.mensaje(plantilla.GEMINI, "Gemini", f"No he podido hacer el {nombre} 🔴", [
                ("⚠️", plantilla.esc(str(e))),
                ("💡", f'Puedes pedirlo desde <a href="{PANEL}">el panel</a> o con el bot.')],
                plantilla.PUENTE_ORIGEN, "Gemini"), html=True)
        estado["error"] = str(e)
        archivo.write_text(json.dumps(estado), encoding="utf-8")
        return
    if tarea == "resumen":
        titulo = f"⚡ <b>Resumen rápido</b> · {ad.DIAS[ahora.weekday()]} {ahora.day} de {ad.MESES[ahora.month - 1]} · {ahora:%H:%M}"
    else:
        titulo = (f"📰 <b>Análisis del día</b> · {ad.fecha_es(ahora)} · {ahora:%H:%M}"
                  + ("" if con_noticias else " · <i>sin noticias en tiempo real</i>"))
    mandar_partes(cfg, titulo, ad.md_a_telegram(texto))
    if not prueba:
        estado.update(enviado=True, error=None)
        archivo.write_text(json.dumps(estado), encoding="utf-8")
    log(f"{nombre.capitalize()} enviado por Telegram" + (" (prueba)" if prueba else "") + ".")


def quizas_analisis(procesos={}):
    """En cada vuelta: si toca, lanza el análisis del día o el resumen rápido en otro proceso (Gemini puede tardar)."""
    cfg = config_telegram()
    if not cfg or cfg.get("activo") is False or not ad.GEMINI.exists():
        return
    ahora = dt.datetime.now()
    if ahora.weekday() >= 5:                                    # de lunes a viernes
        return
    for tarea, t in TAREAS.items():
        hora = cfg.get(tarea)
        if hora is None or not (hora <= ahora.hour < hora + ANALISIS_MARGEN_H):
            continue
        estado = leer_estado(tarea)
        if estado.get("dia") != f"{ahora:%Y-%m-%d}":
            estado = {"dia": f"{ahora:%Y-%m-%d}", "intentos": 0, "ultimo": 0, "enviado": False}
        if (estado["enviado"] or estado["intentos"] >= ANALISIS_INTENTOS or time.time() - estado["ultimo"] < 15 * 60
                or (procesos.get(tarea) and procesos[tarea].poll() is None)):
            continue
        estado.update(intentos=estado["intentos"] + 1, ultimo=time.time())
        t["estado"].write_text(json.dumps(estado), encoding="utf-8")
        log(f"Pidiendo a Gemini el {t['nombre']}...")
        procesos[tarea] = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), t["orden"]],
                                           cwd=str(Path(__file__).resolve().parent), creationflags=SIN_VENTANA,
                                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def configurar_gemini():
    """Guarda tu clave de Gemini en este ordenador (se ejecuta una vez, con configurar_gemini.bat)."""
    print("CLAVE DE GEMINI PARA EL ANÁLISIS DIARIO POR TELEGRAM\n")
    print("Es la misma clave gratuita que pusiste en Ajustes del panel.")
    print("Si no la tienes a mano, sácala en https://aistudio.google.com/apikey\n")
    clave = input("Pega aquí tu clave de Gemini y pulsa Intro: ").strip()
    if not clave:
        raise SystemExit("No has pegado ninguna clave.")
    if not ad.comprobar_clave(clave):
        raise SystemExit("Google dice que esa clave no es válida. Revísala y vuelve a probar.")
    ad.GEMINI.write_text(json.dumps({"clave": clave}), encoding="utf-8")
    print("\nClave correcta ✔  Guardada en tools\\gemini.json (solo en este ordenador, no se sube a GitHub).")
    print("Recuerda activar el análisis del día y el resumen rápido en Ajustes del panel y pulsar «Guardar en Telegram».")
    if input("\n¿Quieres recibir ahora en Telegram un análisis de prueba? Gasta 1 consulta de Gemini (s/n): ").strip().lower().startswith("s"):
        print("Pidiendo el análisis a Gemini (puede tardar un minuto)...")
        analisis_diario(prueba=True)
        print("Enviado ✔  Míralo en Telegram.")


def configurar_telegram():
    """Asistente para conectar tu bot (se ejecuta una vez, con configurar_telegram.bat)."""
    print("CONFIGURAR LOS AVISOS POR TELEGRAM\n")
    print("1) En Telegram, habla con @BotFather, escribe /newbot y sigue los pasos.")
    print("   Al final te da un token, algo como 123456789:AAH...\n")
    token = input("2) Pega aquí ese token y pulsa Intro: ").strip()
    if not token:
        raise SystemExit("No has pegado ningún token.")
    bot = telegram("getMe", token)
    print(f"\n   Bot encontrado: @{bot['username']} ✔\n")
    print(f"3) Ahora abre en Telegram el chat con @{bot['username']}, pulsa INICIAR (o escríbele «hola»).")
    print("   Esperando tu mensaje (hasta 3 minutos)...")
    telegram("deleteWebhook", token)
    chat, fin, desde = None, time.time() + 180, 0
    while not chat and time.time() < fin:
        try:
            nuevos = telegram("getUpdates", token, {"offset": desde, "timeout": 20}, espera=30)
        except RuntimeError as e:
            if "409" in str(e):
                raise SystemExit("El puente está atendiendo al bot ahora mismo. Si solo quieres saber tu número de chat, "
                                 "escríbele /chat al bot. Si es un bot nuevo, para el puente y vuelve a probar.")
            raise
        for u in nuevos:
            desde = u["update_id"] + 1
            m = u.get("message") or {}
            if m.get("chat", {}).get("type") == "private":
                chat = m["chat"]["id"]
                quien = m["chat"].get("first_name", "")
    if not chat:
        raise SystemExit("No ha llegado ningún mensaje. Vuelve a ejecutar configurar_telegram.bat.")
    cfg = {"token": token, "chat_id": chat, "avisos": AVISOS_POR_DEFECTO, "noticias": NOTICIAS_POR_DEFECTO}
    TELEGRAM.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n   Mensaje recibido de {quien} ✔  Guardado en tools\\telegram.json (solo en este ordenador).")
    enviar(cfg, "✅ iTraidingPanel conectado. A partir de ahora te llegarán aquí las señales del US100 "
                "(UT Bot y Supertrend, 15M) y del oro (Supertrend_XAU, las que opera el robot, 15M).")
    print("\n4) Te acabo de mandar un mensaje de prueba. ¡Listo!")
    print("   El puente empieza a usarlo en su próxima vuelta (como mucho, en 5 minutos).")


def probar_telegram():
    cfg = config_telegram()
    if not cfg:
        raise SystemExit("Aún no está configurado: ejecuta configurar_telegram.bat.")
    enviar(cfg, plantilla.mensaje(plantilla.PRUEBA, "Telegram", "Los avisos llegan bien ✅", [
        ("💡", "Así te llegarán los avisos: el emoji del principio dice qué tipo de aviso es; "
               "🟢 / 🔴, si es de compra o de venta; y el pie, de qué cuenta o programa viene y a qué hora."),
        " ", "<b>Qué significa cada emoji</b>"] + [f"{e} {t}" for e, t in plantilla.LEYENDA],
        plantilla.PUENTE_ORIGEN, "prueba"), html=True)
    print("Mensaje de prueba enviado ✔")


# ---------------------------------------------------------------- modos

def resumen(todos):
    for datos in todos.values():
        resumen_simbolo(datos)


def resumen_simbolo(datos):
    print(f"Símbolo: {datos['simbolo']}  (servidor = UTC+{datos['desfase_servidor_h']})")
    for tf, lista in datos["velas"].items():
        if not lista:
            print(f"  {tf:>3}: sin datos")
            continue
        ult = lista[-1]
        hora = dt.datetime.fromtimestamp(ult[0], dt.timezone.utc).strftime("%d/%m %H:%M UTC")
        print(f"  {tf:>3}: {len(lista):4d} velas, última cerrada {hora}  cierre {ult[4]}")


def un_solo_puente():
    """Evita que haya dos bucles a la vez (por ejemplo, al reiniciar sesión)."""
    import msvcrt
    SALIDA.mkdir(parents=True, exist_ok=True)
    f = open(CERROJO, "w")
    intentos = 20 if "--reinicio" in sys.argv else 1   # al reiniciar, espera a que se cierre el anterior
    for i in range(intentos):
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            return f
        except OSError:
            if i < intentos - 1:
                time.sleep(1)
    log("Ya hay un puente funcionando; este se cierra.")
    sys.exit(0)  # hay que mantenerlo abierto mientras dure el bucle


def vigilante(segundos):
    """Si una lectura se queda colgada, arranca un puente nuevo y cierra este."""
    def cortar():
        log(f"Una lectura lleva más de {segundos // 60} min colgada; el puente se reinicia.")
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--bucle", "--reinicio"],
                         cwd=str(Path(__file__).resolve().parent),
                         creationflags=SIN_VENTANA | getattr(subprocess, "DETACHED_PROCESS", 0))
        os._exit(3)
    t = threading.Timer(segundos, cortar)
    t.daemon = True
    t.start()
    return t


def bucle():
    cerrojo = un_solo_puente()  # noqa: F841
    log("Puente MT5 iniciado.")
    bot.arrancar(sys.modules[__name__])   # órdenes del bot de Telegram (/estado, /precio...), en otro hilo
    threading.Thread(target=vigilar_posiciones, name="posiciones", daemon=True).start()
    threading.Thread(target=vigilar_avisos_mt5, name="avisos_mt5", daemon=True).start()
    threading.Thread(target=vigilar_rango, name="rango_ny", daemon=True).start()
    ultima_huella, ultima_pub, fallos = None, 0, 0
    while True:
        guardia = vigilante(180)
        try:
            avisar_noticias()          # va antes que MT5: avisa aunque MT5 esté cerrado
        except Exception as e:
            log(f"Telegram (noticias): {e}")
        try:
            quizas_analisis()          # el análisis del día va en otro proceso: no frena el bucle
        except Exception as e:
            log(f"Análisis del día: {e}")
        try:
            quizas_semanal()           # el sábado: resumen de las señales de la semana (unos segundos)
        except Exception as e:
            log(f"Resumen semanal: {e}")
        try:
            datos = generar()
            ESTADO.update(datos=datos, error=None, error_desde=None)
            h = huella(datos)
            try:
                avisar(datos)          # Telegram va aparte: si falla, el panel se sigue actualizando
            except Exception as e:
                log(f"Telegram: {e}")
            try:
                vigilar("velas" if sin_velas_nuevas(datos) else None)
            except Exception as e:
                log(f"Vigilancia: {e}")
            if h != ultima_huella or time.time() - ultima_pub >= LATIDO:
                # estado.json: el vigilante de GitHub lo mira para saber que el puente sigue vivo
                publicar({**datos, "estado.json": {"vivo": int(time.time()), "mt5": "ok"}})
                ultima_huella, ultima_pub = h, time.time()
                ESTADO["ultima_pub"] = ultima_pub
                ultimos = ", ".join(f"{d['simbolo']} {d['velas']['5m'][-1][4] if d['velas']['5m'] else '-'}"
                                    for d in datos.values())
                log(f"Publicado (última vela 5M: {ultimos}).")
            try:
                avisar_alineacion(datos)   # después de publicar (descarga velas de Binance): no retrasa la web
            except Exception as e:
                log(f"Telegram (alineación): {e}")
            try:
                avisar_puntuacion(datos)     # un activo pasa a COMPRA o VENTA en el semáforo
            except Exception as e:
                log(f"Telegram (compra o venta): {e}")
            try:
                avisar_zonas(datos)          # el precio llega a una zona clave de soporte o resistencia
            except Exception as e:
                log(f"Telegram (zona clave): {e}")
            try:
                avisar_primera_vela(datos)   # después de publicar: la web ya tiene la vela cuando llega el aviso
            except Exception as e:
                log(f"Telegram (primera vela NY): {e}")
            try:
                quizas_cierre()              # el cierre del día, a su hora (con las velas recién leídas)
            except Exception as e:
                log(f"Cierre del día: {e}")
            if fallos:
                log("Vuelve a funcionar.")
            fallos = 0
        except Exception as e:  # MT5 cerrado, sin internet... se reintenta
            fallos += 1
            ESTADO.update(error=str(e), error_desde=ESTADO["error_desde"] or time.time())
            if fallos <= 3 or fallos % 12 == 0:
                log(f"Error: {e}")
            try:
                vigilar("mt5", str(e))
            except Exception as e2:
                log(f"Vigilancia: {e2}")
            try:                      # aunque MT5 falle, el puente dice que sigue vivo (cada 30 min)
                if time.time() - ultima_pub >= LATIDO:
                    publicar({"estado.json": {"vivo": int(time.time()), "mt5": "error", "detalle": str(e)[:200]}})
                    ultima_pub = ESTADO["ultima_pub"] = time.time()
            except Exception:
                pass
        finally:
            guardia.cancel()
        # Espera hasta el siguiente múltiplo de 5 min (+20 s para que la vela cierre)
        ahora = time.time()
        time.sleep(CADA - (ahora % CADA) + 20)


def main():
    if "--configurar-telegram" in sys.argv:
        configurar_telegram()
        return
    if "--probar-telegram" in sys.argv:
        probar_telegram()
        return
    if "--ver-noticias" in sys.argv:
        ver_noticias()
        return
    if "--configurar-gemini" in sys.argv:
        configurar_gemini()
        return
    if "--analisis-diario" in sys.argv or "--probar-analisis" in sys.argv:
        analisis_diario(prueba="--probar-analisis" in sys.argv)
        if "--probar-analisis" in sys.argv:
            print("Análisis enviado ✔  Míralo en Telegram.")
        return
    for tarea in TAREAS:                     # lo pide una orden del bot (/analisis, /resumen): los errores, por Telegram
        if f"--pedido-{tarea}" in sys.argv:
            try:
                analisis_diario(prueba=True, tarea=tarea)
            except SystemExit as e:
                cfg = config_telegram()
                if cfg and str(e):
                    enviar(cfg, plantilla.mensaje(plantilla.GEMINI, "Gemini", f"No he podido hacer el {TAREAS[tarea]['nombre']} 🔴",
                                                  [("⚠️", plantilla.esc(str(e)))], plantilla.PUENTE_ORIGEN, "Gemini"), html=True)
            return
    if "--ver-cierre" in sys.argv or "--probar-cierre" in sys.argv:
        cierre_del_dia(prueba=True, ver="--ver-cierre" in sys.argv)
        return
    if "--ver-semanal" in sys.argv or "--probar-semanal" in sys.argv:
        resumen_semanal(prueba=True, ver="--ver-semanal" in sys.argv)
        if "--probar-semanal" in sys.argv:
            print("Resumen semanal enviado ✔  Míralo en Telegram.")
        return
    if "--resumen-rapido" in sys.argv or "--probar-resumen" in sys.argv:
        analisis_diario(prueba="--probar-resumen" in sys.argv, tarea="resumen")
        if "--probar-resumen" in sys.argv:
            print("Resumen enviado ✔  Míralo en Telegram.")
        return
    if "--configurar-posiciones" in sys.argv:
        pos.configurar()
        return
    if "--ver-posiciones" in sys.argv:
        ver_posiciones()
        return
    if "--bucle" in sys.argv:
        bucle()
        return
    datos = generar()
    resumen(datos)
    if "--publicar" in sys.argv:
        publicar(datos)
        print(f"Publicado en la rama {RAMA}.")


if __name__ == "__main__":
    if not shutil.which("git"):
        raise SystemExit("No se encuentra git en este ordenador.")
    main()
