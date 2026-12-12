"""
Puente MT5 -> iTraidingPanel

Lee las velas del US100.cash y del XAUUSD de tu MetaTrader 5 principal (FTMO)
y las publica en la rama "datos-mt5" del repositorio, de donde las lee el panel.

SOLO LEE PRECIOS: no envía órdenes, no lee datos de la cuenta y no toca
tus robots. Lo único que se publica son las velas de estos símbolos.

Para subir a GitHub usa el acceso que este ordenador ya tiene guardado
(el mismo con el que se sube la web). No guarda ninguna clave.

Uso:
    python tools/mt5_puente.py --prueba     lee y muestra un resumen (no publica)
    python tools/mt5_puente.py --publicar   lee y publica una vez
    pythonw tools/mt5_puente.py --bucle     publica cada 5 minutos, sin ventana
"""

import datetime as dt
import hashlib
import json
import os
import shutil
import ctypes
import subprocess
import sys
import threading
import time
from pathlib import Path

import MetaTrader5 as mt5

# Tu MT5 principal (el de los robots). Si ya está abierto, el puente se
# engancha a él; no abre otra sesión ni cambia de cuenta.
TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"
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


def mt5_abierto():
    """¿Está abierto ya tu MT5? (sin abrirlo: si lo cerraste a propósito, se queda cerrado)."""
    k32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    ids = (ctypes.c_ulong * 4096)()
    usados = ctypes.c_ulong()
    psapi.EnumProcesses(ctypes.byref(ids), ctypes.sizeof(ids), ctypes.byref(usados))
    buscado = TERMINAL.lower()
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


def leer_velas(simbolo, desfase):
    """Devuelve {tf: [[t_utc, o, h, l, c], ...]} solo con velas ya cerradas."""
    ahora_servidor = time.time() + desfase
    datos = {}
    for tf, codigo in TEMPORALIDADES.items():
        velas = mt5.copy_rates_from_pos(simbolo, codigo, 0, VELAS + 1)
        if velas is None or len(velas) == 0:
            datos[tf] = []
            continue
        # Quitamos la última vela solo si todavía se está formando
        # (con el mercado cerrado, la última ya está completa y se queda)
        if int(velas[-1]["time"]) + DURACION[tf] > ahora_servidor:
            velas = velas[:-1]
        velas = velas[-VELAS:]
        datos[tf] = [
            [int(v["time"]) - desfase,
             round(float(v["open"]), 2), round(float(v["high"]), 2),
             round(float(v["low"]), 2), round(float(v["close"]), 2)]
            for v in velas
        ]
    return datos


def generar():
    """Devuelve {archivo: datos} con todos los símbolos."""
    conectar()
    try:
        horas = desfase_servidor_horas()
        velas = {s: leer_velas(s, horas * 3600) for s in SIMBOLOS}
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


def publicar(todos, publicaciones=[0]):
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
    return hashlib.sha1(json.dumps([d["velas"] for d in todos.values()]).encode()).hexdigest()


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
    ultima_huella, ultima_pub, fallos = None, 0, 0
    while True:
        guardia = vigilante(180)
        try:
            datos = generar()
            h = huella(datos)
            if h != ultima_huella or time.time() - ultima_pub >= LATIDO:
                publicar(datos)
                ultima_huella, ultima_pub = h, time.time()
                ultimos = ", ".join(f"{d['simbolo']} {d['velas']['5m'][-1][4] if d['velas']['5m'] else '-'}"
                                    for d in datos.values())
                log(f"Publicado (última vela 5M: {ultimos}).")
            if fallos:
                log("Vuelve a funcionar.")
            fallos = 0
        except Exception as e:  # MT5 cerrado, sin internet... se reintenta
            fallos += 1
            if fallos <= 3 or fallos % 12 == 0:
                log(f"Error: {e}")
        finally:
            guardia.cancel()
        # Espera hasta el siguiente múltiplo de 5 min (+20 s para que la vela cierre)
        ahora = time.time()
        time.sleep(CADA - (ahora % CADA) + 20)


def main():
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
