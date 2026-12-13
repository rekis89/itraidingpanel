"""
Análisis del día con Gemini, para mandarlo por Telegram desde el puente MT5.

Usa el mismo prompt que el botón de Gemini del panel (lo lee de index.html, así
solo hay que cambiarlo en un sitio) y le añade los precios reales de tu MT5
(US100 y oro) y del bitcoin (Binance). La clave de Gemini se guarda solo en
este ordenador, en tools/gemini.json (no se sube a GitHub).
"""

import datetime as dt
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
GEMINI = AQUI / "gemini.json"
PUBLICADOS = AQUI / "salida" / "publicar"            # las velas que publica el puente
INDEX_LOCAL = AQUI.parent / "index.html"
INDEX_WEB = "https://raw.githubusercontent.com/rekis89/itraidingpanel/main/index.html"
MODELO = "gemini-flash-latest"                          # el mismo que usa el panel
API = "https://generativelanguage.googleapis.com/v1beta/models"

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


def fecha_es(d):
    return f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"


def clave_gemini():
    if not GEMINI.exists():
        return None
    return json.loads(GEMINI.read_text(encoding="utf-8")).get("clave") or None


def _get(url, espera=20):
    req = urllib.request.Request(url, headers={"User-Agent": "itraidingpanel-puente"})
    with urllib.request.urlopen(req, timeout=espera) as r:
        return r.read().decode("utf-8")


def prompt_del_panel():
    """El DAILY_PROMPT de index.html: primero el publicado en GitHub; si falla, el de este ordenador."""
    for leer in (lambda: _get(f"{INDEX_WEB}?t={dt.datetime.now():%Y%m%d%H}"),
                 lambda: INDEX_LOCAL.read_text(encoding="utf-8")):
        try:
            m = re.search(r"const DAILY_PROMPT = `([\s\S]*?)`;", leer())
            if m:
                return m.group(1)
        except Exception:
            pass
    raise RuntimeError("no encuentro el prompt del análisis en index.html")


def _num(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def datos_mercado():
    """Precios reales: US100 y oro de tu MT5 (lo último que publicó el puente) y bitcoin de Binance."""
    lineas = []
    for archivo, nombre in (("us100.json", "US100 (Nasdaq 100, FTMO)"), ("xauusd.json", "Oro (XAU/USD, FTMO)")):
        try:
            d = json.loads((PUBLICADOS / archivo).read_text(encoding="utf-8"))
            dias, cinco = d["velas"]["1d"], d["velas"]["5m"]
            ayer, antes = dias[-1], dias[-2]
            var = (ayer[4] / antes[4] - 1) * 100
            # las velas van en hora UTC real; el día de la sesión es el de la hora del servidor de FTMO
            fecha = dt.datetime.fromtimestamp(ayer[0] + d.get("desfase_servidor_h", 0) * 3600, dt.timezone.utc).strftime("%d/%m")
            lineas.append(f"- {nombre}: último precio {_num(cinco[-1][4])}; última sesión diaria cerrada ({fecha}): "
                          f"cierre {_num(ayer[4])} ({var:+.2f}%), máximo {_num(ayer[2])}, mínimo {_num(ayer[3])}.")
        except Exception as e:
            lineas.append(f"- {nombre}: sin datos ({e})")
    try:
        b = json.loads(_get("https://api.binance.com/api/v3/ticker/24hr?symbol=BTCUSDT"))
        lineas.append(f"- Bitcoin (BTC/USDT, Binance): precio {_num(float(b['lastPrice']))} "
                      f"({float(b['priceChangePercent']):+.2f}% en 24 h), máximo 24 h {_num(float(b['highPrice']))}, "
                      f"mínimo 24 h {_num(float(b['lowPrice']))}.")
    except Exception as e:
        lineas.append(f"- Bitcoin: sin datos ({e})")
    return "\n".join(lineas)


def montar_prompt(ahora=None):
    ahora = ahora or dt.datetime.now()
    return (f"{prompt_del_panel()}\n\nFecha de hoy: {fecha_es(ahora)} (hora de España).\n\n"
            f"DATOS REALES (obtenidos ahora mismo, a las {ahora:%H:%M}):\n{datos_mercado()}\n\n"
            "Usa estos datos como referencia de precios. Si no puedes consultar noticias o datos macro actuales, "
            "dilo claramente en esas secciones en lugar de inventarlos. Responde en español y en Markdown.")


class ErrorGemini(RuntimeError):
    def __init__(self, msg, estado=0):
        super().__init__(msg)
        self.estado = estado


def llamar_gemini(clave, prompt, buscar, espera=150):
    cuerpo = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
    if buscar:
        cuerpo["tools"] = [{"google_search": {}}]
    req = urllib.request.Request(f"{API}/{MODELO}:generateContent", data=json.dumps(cuerpo).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": clave})
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        if re.search(r"api key not valid|API_KEY_INVALID", msg, re.I):
            raise ErrorGemini("la clave de Gemini no es válida (vuelve a ejecutar configurar_gemini.bat)", e.code) from None
        if e.code == 429:
            raise ErrorGemini("has llegado al límite gratuito de Gemini", 429) from None
        raise ErrorGemini(msg or f"Gemini respondió {e.code}", e.code) from None
    except urllib.error.URLError as e:
        raise ErrorGemini(f"no se pudo contactar con Gemini ({e.reason})") from None
    cand = (d.get("candidates") or [{}])[0]
    texto = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
    if not texto:
        raise ErrorGemini("Gemini no ha devuelto texto" + (f" ({cand['finishReason']})" if cand.get("finishReason") else ""))
    gm = cand.get("groundingMetadata") or {}
    return texto, bool(gm.get("webSearchQueries") or gm.get("groundingChunks"))


def analisis(clave, ahora=None):
    """Devuelve (texto en Markdown, si ha usado noticias de Google). Igual que el panel: con búsqueda y, si falla, sin ella."""
    prompt = montar_prompt(ahora)
    try:
        return llamar_gemini(clave, prompt, True)
    except ErrorGemini as e:
        if "clave" in str(e):
            raise
        return llamar_gemini(clave, prompt, False)


def comprobar_clave(clave):
    """Mira si la clave vale sin gastar consultas (solo pide la ficha del modelo)."""
    req = urllib.request.Request(f"{API}/{MODELO}", headers={"x-goog-api-key": clave})
    try:
        with urllib.request.urlopen(req, timeout=20):
            return True
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403):
            return False
        raise RuntimeError(f"Gemini respondió {e.code}") from None


# ---- Markdown de Gemini -> HTML de Telegram (lo mismo que mdToTelegram en index.html)

def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _en_linea(s):
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", _esc(s))
    return re.sub(r"(^|[\s(])\*(?!\s)([^*]+?)\*(?=[\s).,;:!?]|$)", r"\1<i>\2</i>", s)


def md_a_telegram(md, maximo=3800):
    out, primera = [], True
    for crudo in md.replace("\r", "").split("\n"):
        linea = crudo.rstrip()
        if re.fullmatch(r"\s*\|.*\|\s*", linea):
            if re.match(r"\s*\|?\s*:?-{2,}", linea):
                continue
            celdas = [_en_linea(c.strip()) for c in linea.strip().strip("|").split("|")]
            out.append(f"<b>{' · '.join(celdas)}</b>" if primera else "• " + " · ".join(celdas))
            primera = False
            continue
        primera = True
        m = re.match(r"#{1,4}\s+(.*)", linea)
        if m:
            if out and out[-1] != "":
                out.append("")
            out.append(f"<b>{_en_linea(m.group(1))}</b>")
            continue
        if re.fullmatch(r"\s*(-{3,}|\*{3,}|_{3,})\s*", linea):
            out.append("———")
            continue
        m = re.match(r"(\s*)[-*•]\s+(.*)", linea)
        if m:
            out.append(f"{m.group(1)}• {_en_linea(m.group(2))}")
            continue
        out.append(_en_linea(linea))
    partes, actual = [], ""
    for l in re.sub(r"\n{3,}", "\n\n", "\n".join(out)).split("\n"):
        if actual and len(actual) + len(l) + 1 > maximo:
            partes.append(actual)
            actual = ""
        actual += ("\n" if actual else "") + l
    if actual.strip():
        partes.append(actual)
    return partes


def sin_formato(html):
    return re.sub(r"<[^>]+>", "", html).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
