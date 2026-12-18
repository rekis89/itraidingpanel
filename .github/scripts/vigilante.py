# Vigilante del puente MT5: si el puente deja de publicar (ordenador apagado, sin internet, puente
# parado...), avisa por Telegram, y otra vez cuando vuelve. Lo lanza .github/workflows/vigilante.yml
# cada 15 min. Respeta lo que elijas en Ajustes del panel (mensaje fijado del chat): la pausa, el
# horario y el interruptor «Avisarme si el puente deja de funcionar».
# Uso: python vigilante.py <estado del puente: estado.json o us100.json> <archivo donde recuerda si ya avisó>
# Necesita los secretos TELEGRAM_TOKEN y TELEGRAM_CHAT_ID. Solo usa la biblioteca estándar de Python.
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LIMITE_MIN = 45        # el puente publica al menos cada 30 min (y cada 5 con el mercado abierto)
ES = ZoneInfo('Europe/Madrid')
PANEL = 'https://rekis89.github.io/itraidingpanel/'


def telegram(metodo, datos):
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/{metodo}"
    with urllib.request.urlopen(url, urllib.parse.urlencode(datos).encode(), timeout=30) as r:
        return json.load(r)['result']


def ajustes(chat):
    """(quiere avisos, en silencio ahora) según el mensaje fijado; sin mensaje fijado: sí y no."""
    texto = (telegram('getChat', {'chat_id': chat}).get('pinned_message') or {}).get('text', '')
    m = re.search(r'cfg:(\S+)', texto)
    if not m:
        return True, False
    activo, *partes = m.group(1).split('|')
    kv = dict(p.split('=', 1) for p in partes if '=' in p)
    silencio = activo != '1'
    hor = re.fullmatch(r'(\d+)-(\d+)', kv.get('hor', ''))
    if hor:
        desde, hasta, h = int(hor.group(1)), int(hor.group(2)), datetime.now(ES).hour
        silencio = silencio or not (desde <= h < hasta if desde < hasta else h >= desde or h < hasta)
    return kv.get('vig') != '0', silencio


def main(archivo_puente, archivo_memoria):
    chat = os.environ.get('TELEGRAM_CHAT_ID')
    if not os.environ.get('TELEGRAM_TOKEN') or not chat:
        print('Faltan los secretos TELEGRAM_TOKEN y TELEGRAM_CHAT_ID: no se vigila.')
        return
    d = json.load(open(archivo_puente, encoding='utf-8'))
    vivo = d.get('vivo') or d.get('actualizado')
    try:
        memoria = json.load(open(archivo_memoria, encoding='utf-8'))
    except Exception:
        memoria = {}
    ahora = datetime.now(timezone.utc)
    minutos = (ahora.timestamp() - vivo) / 60
    print(f'Último dato del puente hace {minutos:.0f} min.')
    hora = datetime.fromtimestamp(vivo, ES)
    cuando = f"{hora:%H:%M}" if hora.date() == ahora.astimezone(ES).date() else f"{hora:%d/%m %H:%M}"
    quiere, silencio = ajustes(chat)
    if minutos > LIMITE_MIN:
        # A cualquier hora, también el fin de semana: el puente publica al menos cada 30 min aunque el mercado esté cerrado
        if not memoria.get('avisado') and quiere and not silencio:
            # Mismo formato que el resto de avisos (tools/plantilla.py): emoji · asunto · qué pasa, datos y pie
            telegram('sendMessage', {'chat_id': chat, 'disable_web_page_preview': 'true', 'parse_mode': 'HTML', 'text':
                '🔌 <b>Puente · No envía datos 🔴</b>\n'
                f'🕒 Desde las {cuando} (hora de España)\n'
                '💡 ¿Está el ordenador encendido y con internet? Mientras tanto no te llegan señales ni avisos, '
                f'y <a href="{PANEL}">el panel</a> no se actualiza.\n'
                f'<i>☁️ Vigilancia en la nube · GitHub · {ahora.astimezone(ES):%H:%M}</i>'})
            memoria = {'avisado': True, 'desde': vivo}
            print('Aviso enviado.')
    elif memoria.get('avisado'):
        if quiere and not silencio:
            caido = round((vivo - memoria.get('desde', vivo)) / 60)
            telegram('sendMessage', {'chat_id': chat, 'parse_mode': 'HTML', 'text':
                '🔌 <b>Puente · Vuelve a enviar datos ✅</b>\n'
                f'⏱️ Estuvo parado unas {caido // 60} h {caido % 60} min\n'
                f'<i>☁️ Vigilancia en la nube · GitHub · {ahora.astimezone(ES):%H:%M}</i>'})
            print('Aviso de vuelta enviado.')
        memoria = {}
    json.dump(memoria, open(archivo_memoria, 'w', encoding='utf-8'))


if __name__ == '__main__':
    main(*sys.argv[1:3])
