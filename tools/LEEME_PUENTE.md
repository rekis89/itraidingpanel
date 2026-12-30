# Puente MT5 → iTraidingPanel

El puente es un pequeño programa que lee las velas del **US100.cash** y del **XAUUSD** de tu MetaTrader 5 (FTMO) y las publica cada 5 minutos en la rama `datos-mt5` del repositorio. Las tarjetas del US100 y del oro de la web las leen de ahí.

- **Solo lee.** No cierra ni cambia nada y no toca tus robots. Única excepción: abrir o cerrar en la cuenta manual lo que confirmes tú en Telegram con el modo real puesto (ver [Comprar y vender desde la web](#comprar-y-vender-desde-la-web)). A la vista solo publica precios; tus posiciones, si lo activas, van **cifradas** (ver [Tus posiciones](#tus-posiciones-de-ftmo)).
- Solo funciona mientras el ordenador y MT5 están encendidos. Si se paran, las tarjetas lo indican en amarillo.
- **Nunca abre MetaTrader.** Si cierras MT5 (por ejemplo, para parar los robots), el puente espera sin tocarlo y vuelve a publicar cuando lo abras.
- Si una lectura se quedara colgada más de 3 minutos, el puente se reinicia solo.
- **Avisos por Telegram (opcional):** te manda al móvil las señales nuevas del US100 y del oro, aunque el panel esté cerrado, y te avisa 30 minutos antes de cada noticia de alto impacto de EE. UU. Ver [Avisos por Telegram](#avisos-por-telegram).

## Archivos (carpeta `tools`)

| Archivo | Para qué sirve |
|---|---|
| `arrancar_puente.bat` | Doble clic: arranca el puente sin ventana. Si ya estaba en marcha, no arranca otro. |
| `parar_puente.bat` | Doble clic: para el puente. MetaTrader y tus robots siguen igual. |
| `probar_puente.bat` | Doble clic: lee una vez las velas y enseña un resumen, **sin publicar nada**. Sirve para ver si todo está bien instalado. |
| `configurar_telegram.bat` | Doble clic: conecta tu bot de Telegram (una sola vez). |
| `probar_telegram.bat` | Doble clic: te manda un mensaje de prueba por Telegram. |
| `configurar_gemini.bat` | Doble clic: guarda tu clave de Gemini para el análisis diario por Telegram (una sola vez). |
| `probar_analisis.bat` | Doble clic: pide ya el análisis del día a Gemini y te lo manda por Telegram (gasta 1 consulta). |
| `probar_semanal.bat` | Doble clic: te manda ya el resumen semanal de las señales por Telegram. |
| `bot_telegram.py` | Las órdenes del bot (/estado, /precio, /pausa...): el puente las contesta desde otro hilo. |
| `operar.py` | Los botones de comprar y vender de la web, sobre la cuenta manual. De fábrica en modo prueba: no abre nada. |
| `resumen_semanal.py` | Calcula las señales de la semana y cómo habrían salido. |
| `configurar_posiciones.bat` | Doble clic: elige la contraseña para ver tus posiciones en el panel (cifradas). Instala el paquete de cifrado si falta. Repítelo para cambiarla. |
| `avisos_mt5.py` | Lee los avisos que tus MT5 mandan al móvil (Squeeze, lector de velas, robots...) para reenviarlos a Telegram, ordenados con el formato común. |
| `plantilla.py` | El formato común de todos los avisos de Telegram (emoji del tipo, activo, qué pasa, datos y pie) y la lista de emojis. |
| `primera_vela.py` | Calcula la decisión del día de tu robot PrimeraVelaNY (primera vela de Nueva York en el US100), igual que el robot y el panel. |
| `rango_ny.py` | Sigue el rango NY del día de tu robot RangoNY (US100) con velas de 1 minuto y ticks: lo enseña el panel y lo avisa Telegram. |
| `cierre_dia.py` | Da forma al cierre del día por Telegram (cuentas, operaciones de hoy, límites de FTMO, señales, alineaciones, primera vela NY y eventos de mañana). |
| `semaforo.py` | Calcula el semáforo del panel (la puntuación de −6 a +6 de cada temporalidad) para los avisos de paso a compra o venta y de alineación por Telegram. |
| `zonas.py` | Calcula las zonas clave de soporte y resistencia (las mismas que «Zonas clave ahora» del panel) para el aviso por Telegram. |
| `posiciones.py` | Lee tus posiciones de MT5, prepara los avisos al abrir y cerrar, y las cifra para el panel. |
| `probar_resumen.bat` | Doble clic: pide ya el resumen rápido a Gemini y te lo manda por Telegram (gasta 1 consulta). |
| `mt5_puente.py` | El programa en sí. |
| `senales.py` | Calcula las señales del UT Bot, el Supertrend y el Supertrend_XAU, igual que el panel. |
| `analisis_diario.py` | Pide a Gemini el análisis del día y el resumen rápido (con los mismos prompts que el panel) y los prepara para Telegram. |
| `telegram.json` | Lo crea `configurar_telegram.bat`: la clave de tu bot. **Solo en este ordenador**, nunca se sube a GitHub. |
| `gemini.json` | Lo crea `configurar_gemini.bat`: tu clave de Gemini. **Solo en este ordenador**, nunca se sube a GitHub. |
| `posiciones.json` | Lo crea `configurar_posiciones.bat`: la clave sacada de tu contraseña (nunca la contraseña). **Solo en este ordenador**, nunca se sube a GitHub. |
| `salida\puente.log` | Registro: cada publicación, cada aviso de Telegram y cada error, con la hora. |

## Usarlo a mano

1. Ten MetaTrader 5 abierto y conectado a FTMO.
2. Doble clic en `arrancar_puente.bat`.
3. Al cabo de un minuto, abre `salida\puente.log`: debe poner `Publicado`.
4. En la web, la tarjeta del US100 dirá *"Datos de tu MT5 (FTMO) · recibidos hace X min"*. GitHub guarda una copia unos minutos, así que pueden tardar hasta unos 10 minutos en aparecer.

## En un ordenador nuevo

Lo que hace falta, en este orden:

1. **MetaTrader 5** con tu cuenta de FTMO, abierto. Abre una vez los gráficos del US100.cash y del XAUUSD para que descargue el histórico.
2. **Python** desde [python.org](https://www.python.org/downloads/). En el instalador, marca la casilla **"Add python.exe to PATH"**.
3. **El paquete de MetaTrader para Python.** Abre PowerShell y escribe:
   ```
   python -m pip install MetaTrader5 cryptography
   ```
   (`cryptography` solo hace falta para ver tus posiciones en el panel; `configurar_posiciones.bat` también lo instala).
4. **Git** desde [git-scm.com](https://git-scm.com/download/win), con las opciones por defecto.
5. **Tu proyecto.** En PowerShell:
   ```
   mkdir C:\Users\$env:USERNAME\Proyectos
   cd C:\Users\$env:USERNAME\Proyectos
   git clone https://github.com/rekis89/itraidingpanel.git
   ```
   La primera vez que el puente publique, Windows te pedirá entrar en GitHub con tu cuenta. Se queda guardado y no lo vuelve a pedir.
6. **Si MetaTrader está instalado en otra carpeta**, abre `mt5_puente.py` con el Bloc de notas y cambia esta línea por la ruta de tu `terminal64.exe`:
   ```
   TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"
   ```
7. Doble clic en `probar_puente.bat`. Debe salir, para cada símbolo, una lista con 5m, 15m, 1h, 4h, 1d y 1w y sus velas.
8. Doble clic en `arrancar_puente.bat`, o crea la tarea programada (siguiente apartado).

## Crear tú mismo la tarea programada

Así el puente arranca solo cada vez que inicias sesión en Windows.

1. Pulsa la tecla **Windows**, escribe **Programador de tareas** y ábrelo.
2. A la derecha, pulsa **Crear tarea…** (no «Crear tarea básica»).
3. Pestaña **General**:
   - Nombre: `iTraidingPanel puente MT5`
   - Deja marcado **«Ejecutar solo cuando el usuario haya iniciado sesión»**. Así funciona con tu usuario y sin pedir contraseña.
4. Pestaña **Desencadenadores** → **Nuevo…**:
   - Iniciar la tarea: **Al iniciar la sesión**.
   - Elige **Usuario específico** (el tuyo).
   - Marca **Retrasar la tarea durante: 1 minuto**, para dar tiempo a que se abra MetaTrader.
   - Aceptar.
5. Pestaña **Acciones** → **Nueva…**:
   - Acción: **Iniciar un programa**.
   - Programa o script: `pythonw.exe`. Si no lo encuentra, pon la ruta completa. En PowerShell, `(Get-Command pythonw).Source` te la dice.
   - Agregar argumentos: `"C:\Users\TU_USUARIO\Proyectos\itraidingpanel\tools\mt5_puente.py" --bucle`. Cambia `TU_USUARIO` por el tuyo y deja las comillas.
   - Iniciar en: `C:\Users\TU_USUARIO\Proyectos\itraidingpanel\tools`
   - Aceptar.
6. Pestaña **Condiciones**: desmarca **«Iniciar la tarea solo si el equipo está conectado a la corriente alterna»**. Así funciona también en un portátil con batería.
7. Pestaña **Configuración**:
   - Desmarca **«Detener la tarea si se ejecuta durante más de…»**, porque el puente está pensado para estar siempre en marcha.
   - Marca **«Si la tarea no se ejecuta correctamente, reiniciar cada: 1 minuto»**.
8. **Aceptar.** Para probarla sin reiniciar, haz clic derecho en la tarea → **Ejecutar**.

**Para quitarla:** en el Programador de tareas, clic derecho en `iTraidingPanel puente MT5` → **Eliminar**. Después, `parar_puente.bat` si sigue en marcha.

## Avisos por Telegram

El puente revisa las velas cada 5 minutos. Si en la vela que acaba de cerrar sale una señal, te la manda por Telegram, aunque no tengas el panel abierto. Usa los mismos cálculos que el panel, así que las señales coinciden.

**Configurarlo (una vez, unos 3 minutos):**

1. En Telegram, busca **@BotFather**, escribe `/newbot` y sigue los pasos (te pide un nombre y un usuario acabado en `bot`). Al final te da un **token**, algo como `123456789:AAH…`. Es la clave de tu bot: no la compartas.
2. Doble clic en `configurar_telegram.bat`. Pega el token cuando te lo pida y pulsa Intro.
3. Abre el chat con tu bot en Telegram y pulsa **Iniciar** (o escríbele «hola»).
4. Te llegará un mensaje de prueba. Listo: el puente lo usa desde su siguiente vuelta, sin reiniciar nada.

**Qué te avisa** (lo mismo que viene marcado en el panel):

| Activo | Señales | Temporalidad |
|---|---|---|
| US100 | UT Bot y Supertrend (`ut`, `st`) | 15M |
| Oro | Supertrend_XAU, solo las que opera el robot (`ok`) | 15M |

**Noticias de alto impacto:** unos 30 minutos antes de cada noticia de alto impacto de EE. UU. (IPC, empleo, Fed…) te llega un aviso con la hora, la previsión y el dato anterior. Si hay varias a la misma hora, van en un solo mensaje. Sale del mismo calendario de Forex Factory que usa el panel: un robot de GitHub lo copia cada 3 horas a `data/calendario.json` y el puente lo descarga de ahí cada 30 minutos. Este aviso llega aunque MT5 esté cerrado (pero no con el ordenador apagado). Para ver qué avisos te tocarían esta semana, sin mandar nada: `python mt5_puente.py --ver-noticias`.

En `telegram.json`, la parte `"noticias"` dice cuántos minutos antes y de qué divisas: por ejemplo `"noticias": {"minutos": 30, "divisas": ["USD", "EUR"]}` añade también las de la eurozona; `"noticias": false` los quita.

**Elegir los avisos desde el panel (lo más fácil):** en ⚙️ Ajustes → *Avisos por Telegram del puente MT5* puedes pausarlos todos, elegir qué señales y temporalidades, cuántos minutos antes de las noticias y un horario (por ejemplo, solo de 8 a 22 h). Al pulsar *Guardar en Telegram*, la web deja un mensaje **fijado** en tu chat con el bot; el puente lo lee cada 4–5 minutos y manda eso por encima de `telegram.json`. No borres ni desfijes ese mensaje (si lo haces, el puente vuelve a usar `telegram.json`). Las señales que salen en pausa o fuera de horario no se mandan después: se dan por vistas. La última línea del mensaje (`cfg:1|us=…`) es lo que lee el puente: si cambias su formato en `index.html`, cámbialo también en `mt5_puente.py` (`leer_ajustes_web`).

Sin usar el panel, abre `telegram.json` con el Bloc de notas y edita la parte `"avisos"`: en `tipos`, `ut`/`st` para el US100 y `ok`/`no` para el oro (`no` = las que el robot descarta); en `temporalidades`, `"15m"`, `"1h"`, `"4h"` o `"1d"`. Se aplica en la siguiente vuelta.

- Solo avisa de señales recién salidas, una vez por señal. Si enciendes el ordenador horas después, no te llegan las antiguas.
- Si falla el envío (por ejemplo, sin internet), lo reintenta en la vuelta siguiente; el panel se sigue actualizando igual.
- **Para dejar de recibir avisos:** borra `telegram.json`.
- En un ordenador nuevo, repite estos pasos (puedes usar el mismo bot y el mismo token).

## Cómo se leen los avisos

Todos los avisos (del puente, de tus robots e indicadores y de GitHub) tienen la misma forma (`plantilla.py`):

```
⚡ US100 · Señal de COMPRA 🟢          ← emoji del tipo de aviso · activo · qué pasa
📍 IK Bot · vela de 15M recién cerrada  ← los datos, uno por línea, cada uno con su emoji
💵 Precio 27.228,23
🛑 Stop 27.008,88 · swing
🤖 Robots · IK Bot · 12:45              ← de qué cuenta o programa viene, quién lo dice y a qué hora
```

- **El primer emoji dice qué tipo de aviso es:** ⚡ señal · ⏸️ señal que el robot no opera · 🚦 semáforo alineado · 🧱 zona clave · 🌀 Squeeze · 🟣 VWAP · 🕯️ lector de velas · 🗽 primera vela NY · 📥 operación abierta · ✅ ❌ ⚖️ operación cerrada (ganada, perdida, a cero) · ✂️ cierre parcial · 🛡️ gestión (break even, stop puesto) · 🚀 trailing · 🚨 límites de FTMO y guardián · 🏆 objetivo de FTMO · 📰 noticia · 👁️ Vigilante · 🔌 puente o MT5 parados · 🧠 Gemini · 🔔 prueba · 📲 otros avisos de MT5.
- **🟢 / 🔴 al final del título:** compra o venta (al alza o a la baja). ⚪: sin dirección o no se opera.
- **El pie:** 🤖 Robots o ✋ Manual (la cuenta de MT5), 📊 Panel (lo calcula el puente como la web), 🖥️ Puente o ☁️ GitHub.
- `probar_telegram.bat` te manda un mensaje de prueba con esta misma lista.
- Los avisos de tus MT5 se reordenan al reenviarlos: tus robots e indicadores no se tocan y al móvil (app de MetaTrader) les siguen llegando igual.

## Análisis del día y resumen rápido por Telegram

De lunes a viernes, a las horas que elijas (por defecto, el análisis completo a las 7:00 y el resumen rápido a las 15:00), el puente pide a Gemini lo mismo que los botones ✨ y ⚡ del panel y te lo manda por Telegram (el análisis, en varios mensajes si es largo).

1. Doble clic en `configurar_gemini.bat` y pega tu clave de Gemini (la misma que en Ajustes del panel; si no la tienes, en [aistudio.google.com/apikey](https://aistudio.google.com/apikey)). Comprueba que vale sin gastar consultas y, si quieres, te manda un análisis de prueba.
2. En el panel: ☰ Ajustes → *Avisos por Telegram del puente MT5* → en *Gemini por Telegram* marca *Análisis del día* y/o *Resumen rápido*, elige las horas y pulsa *Guardar en Telegram*.

Cómo funciona:
- Usa los prompts de `index.html` (`DAILY_PROMPT` y `QUICK_PROMPT`; los publicados en GitHub y, si no hay internet para leerlos, los de este ordenador), así que si cambias un prompt en el panel, cambia también aquí. Les añade los precios de tu MT5 (US100 y oro) y del bitcoin (Binance); al resumen, también la tendencia de tus indicadores en cada temporalidad, los eventos de alto impacto de hoy y los últimos titulares.
- Primero con búsqueda de Google (noticias de hoy); si el plan gratuito no la deja, sin ella, y el mensaje lo indica.
- Si el ordenador está apagado a esa hora, lo manda al encenderlo, hasta 3 horas después. Si Gemini falla, lo reintenta cada 15 minutos, hasta 3 veces; si aun así no puede, te avisa por Telegram.
- Con los avisos en pausa no se manda. El horario de los avisos no le afecta.
- Gasta 1 consulta de Gemini por envío (2 si tiene que repetir sin búsqueda).
- Se apunta en `salida\analisis_diario.json` y `salida\resumen_rapido.json` si el de hoy ya se mandó, y en `salida\puente.log` cada intento.

## Órdenes del bot de Telegram

Con el puente encendido, le escribes al bot y te contesta tu ordenador en 1 o 2 segundos. Escribe **/menu** y te salen botones con todo, o pulsa «/» en Telegram para ver la lista.

| Orden | Qué hace |
|---|---|
| `/posiciones` | Tus operaciones abiertas en las dos cuentas (🤖 Robots y ✋ Manual), cada una por separado: compra o venta, lotes, entrada, precio actual, stop, objetivo, qué robot la abrió y lo que vas ganando o perdiendo. Además el flotante, la equidad, el balance y lo cerrado hoy. |
| `/estado` | Si funcionan el puente y MT5, la última vela, si el mercado está abierto y qué envíos tienes programados (y si ya se mandaron hoy). |
| `/precio` | US100 y oro de tu MT5 en ese momento, y el bitcoin de Binance. |
| `/senales` | Cómo están ahora tus indicadores (última señal del UT Bot, dirección del Supertrend, Supertrend_XAU y su filtro H4). `/senales 1h` para otra temporalidad, o con los botones. |
| `/eventos` | Eventos de alto impacto de hoy y mañana; `/eventos semana` para toda la semana. |
| `/ajustes` | Qué avisos tienes activados. |
| `/pausa` | Silencia los avisos de señales, eventos, tus operaciones y del puente: `/pausa 30m`, `/pausa 2h`, `/pausa hasta 18:30`, `/pausa hoy`, `/pausa mañana` (o con los botones). Te avisa cuando se acaba. El análisis y los resúmenes programados siguen llegando. |
| `/reanudar` | Quita la pausa antes de tiempo. |
| `/analisis`, `/resumen` | Los pide ya a Gemini (1 consulta cada uno). |
| `/semanal` | El resumen semanal de las señales, ya. |
| `/operar` | Compra o vende en la cuenta manual: `/operar us100 compra 0,10`, o con los botones (lote automático). `/operar real` y `/operar prueba` cambian de modo. |
| `/panel`, `/chat`, `/ayuda` | Enlace al panel, tu número de chat y la lista de órdenes. |

- Solo contesta a tu chat (el de `telegram.json`); si otra persona encuentra el bot, no le responde.
- Si el ordenador estaba apagado, no hace caso de las órdenes de hace más de 10 minutos.
- La pausa se guarda en `salida\pausa.json`. Los botones 🔄 actualizan el mismo mensaje.
- Mientras el puente escucha al bot, «Buscar mi chat» del panel y `configurar_telegram.bat` no pueden leer los mensajes del bot (Telegram solo deja a uno): para saber tu número, escribe `/chat`.

## Comprar y vender desde la web

La tarjeta **🛒 Operar · ✋ Cuenta Manual** del panel solo aparece en los navegadores donde has puesto tu bot (☰ Ajustes → Telegram). Eliges US100 u oro y el lote, pulsas COMPRAR o VENDER, se abre Telegram y pulsas *Iniciar*. El bot te enseña precio, stop y riesgo, y tienes 45 segundos para confirmar.

- **Modo prueba (el de fábrica):** al confirmar, tu ordenador le pregunta a MetaTrader si aceptaría la orden (`order_check`) y te lo dice. No abre nada.
- **Modo real:** al confirmar, la abre. Se activa con `/operar real` (pide confirmación) y se quita con `/operar prueba`. Queda guardado en `salida\operar_real.json`, solo en este ordenador. Cada mensaje del bot dice en qué modo estás.
- **Cerrar con la ❌:** `/posiciones` trae un botón ❌ por cada operación de la cuenta manual, y también lo llevan el mensaje que sale al abrir una y, en la web, cada operación de la cuenta manual en *Mis posiciones* (abre Telegram y pulsas *Iniciar*). Te enseña cómo va y pide confirmar; la cierra entera. Sigue el mismo modo: en modo prueba no cierra nada. Las de los robots no se pueden cerrar desde aquí.
- **Un solo intento.** Si MetaTrader no contesta claro, el bot dice «No sé si se ha abierto»: mira MetaTrader antes de repetir.
- **No abre en contra de tus robots:** si tienen abierta una operación contraria del mismo activo en su cuenta, no te deja. Las normas de FTMO prohíben posiciones opuestas entre cuentas para manipular. Al revés no se puede evitar: un robot podría abrir después en contra de la tuya.
- **Solo la cuenta ✋ Manual.** Antes de cada paso se comprueba qué MetaTrader contesta; si no es el manual, se para.
- **El stop** va dentro de la orden, calculado con las mismas reglas que tus gestores. Después la llevan ellos (break even, trailing, objetivo y cierre), si están en su gráfico y con Algo Trading en verde. Si cambias los ajustes de los gestores, hay que cambiarlos también en `operar.py`.
- **Lote automático:** arriesga como mucho el 0,4 % del capital inicial. **Lote a mano:** no deja pasar del 1 % (`RIESGO_MAX` en `operar.py`).
- **No deja seguir** si ya hay una operación del mismo activo en la cuenta manual, si Algo Trading está apagado, si el mercado está cerrado, si falta margen o si el stop te acercaría a los límites de FTMO.
- **Indicadores a favor o en contra:** cada botón dice si el semáforo de 15M va con él y cuántas veces de cada 100 se acertó en casos parecidos (ganar lo mismo que se arriesga antes de tocar el stop). Medido el 23/12/2026 con 20 meses de velas: a favor 51 (US100) y 52 (oro); mixtos 49; en contra 46 y 45. No es una predicción: a favor es casi cara o cruz. No cuenta comisiones ni la gestión posterior. Los números están fijos en `OP_ACIERTO` (`index.html`).
- Cada confirmación vale una sola vez, y una orden que llega con más de 1 minuto de retraso no se atiende.

## Resumen semanal de las señales

Los sábados, a la hora que elijas (por defecto a las 7:00), el puente te manda por Telegram todas las señales de la semana (de lunes a viernes) en las temporalidades de tus avisos, y cómo habrían salido. Lo activas en ☰ Ajustes → *Resumen semanal de las señales* → *Guardar en Telegram*.

- Repasa la semana vela a vela con las mismas cuentas que los avisos (`senales.py`), así salen las mismas señales que te habrían llegado. Las velas las lee de tu MT5 (si está cerrado, usa las últimas que publicó).
- El resultado es orientativo: entra al cierre de la vela de cada señal y sale en la siguiente señal contraria del mismo indicador, sin stop, objetivo, comisiones ni spread. US100 en puntos y oro en dólares por onza.
- En el oro separa las que opera el robot de las que descarta, y te dice cuánto te ahorró (o te hizo perder) el filtro.
- No gasta consultas de Gemini. Si el ordenador está apagado el sábado, llega al encenderlo (hasta el domingo). Se apunta en `salida\resumen_semanal.json`.
- Para verlo sin mandarlo: `python tools\mt5_puente.py --ver-semanal`.

## Squeeze de tu indicador en la web

En la web, el Squeeze + ADX del **US100 y del oro de FTMO a 15M** sale de tu indicador `SQZ_ADX_TTM_Avisos` (versión 1.07 o más), no de un cálculo aparte. Con su opción *Guardar los valores de la última vela cerrada para el puente* (activada de serie), el indicador escribe en `%APPDATA%\MetaQuotes\Terminal\Common\Files\itraidingpanel\sqz_<símbolo>_M15.json` el valor, el color, el ADX, la compresión, la última señal y sus parámetros. El puente lo lee y lo publica con las velas (`squeeze` en `us100.json` y `xauusd.json`). Si quitas el indicador del gráfico, la web lo dice en esa fila. El QQQ, que no está en tu MT5, lo sigue calculando la web.

**Comprimido o liberado (los círculos, versión 1.09 o más).** Al pulsar *Analizar*, cada activo tiene, debajo de *Precio vs VWAP* (y del recuadro *Squeeze + ADX* donde tienes el indicador), un recuadro *Squeeze: compresión* con el estado en 15M, desde hace cuántas velas y los círculos de las últimas 24 (negro = comprimido, claro = liberado). En el US100 y el oro de FTMO el estado es el de tu indicador (`compresion` y `velas_estado`); en los demás activos la web hace la misma cuenta con sus velas: Bandas de Bollinger dentro de los canales de Keltner, 20 velas y factor 1,5.

## Cierre del día

Todos los días a las **21:00** (o a la hora que elijas en ☰ Ajustes → *Cierre del día*; en el mensaje fijado es `cie=21`, vacío = no, y si no está, a las 21) el puente te manda un resumen del día:

- **Cada cuenta:** resultado del día como lo cuenta FTMO (equidad de ahora contra el balance a las 0:00, o sea cerradas + flotante), cada operación cerrada hoy con su robot, el resultado en € y en R y por qué se cerró, lo que queda abierto, y cómo vas con los límites de FTMO y la barra del objetivo.
- **El mercado:** las señales de hoy de tus avisos (las mismas que te habrán llegado), las alineaciones del semáforo y la decisión de la primera vela NY.
- **Mañana:** los eventos de alto impacto, en horas de España.

Se manda una vez al día; con el ordenador apagado a esa hora, llega al encenderlo si no han pasado 3 horas. Respeta el interruptor general, no el horario de los avisos (es un envío programado, como el análisis del día). Con **/cierre** te lo manda al momento; `python tools/mt5_puente.py --ver-cierre` lo enseña sin mandarlo. Qué día se mandó queda en `salida\cierre.json` y las alineaciones de cada día en `salida\alineaciones_dia.json`.

## Aviso si el puente deja de funcionar

A cualquier hora, también el fin de semana, te llega un aviso por Telegram si el puente deja de funcionar, y otro (✅) cuando vuelve. Lo activas o desactivas en ☰ Ajustes → *Funcionamiento del puente*; respeta la pausa y el horario de los avisos.

- **MT5 cerrado o sin conexión** (el ordenador sigue encendido): avisa tu propio ordenador. Si no puede leer MT5 durante 15 min (MT5 cerrado), o MT5 no recibe velas nuevas en 25 min con el mercado abierto (con el mercado cerrado no llegan velas y es normal). Se apunta en `salida\vigilancia.json`.
- **Ordenador apagado, sin internet o puente parado**: tu ordenador no puede avisar, así que avisa **GitHub**. Cada 15 min, `.github/workflows/vigilante.yml` mira cuándo publicó el puente por última vez (`estado.json` en la rama `datos-mt5`, que el puente actualiza al menos cada 30 min) y, si hace más de 45 min, te avisa. Recuerda si ya avisó en la rama `vigilante`.

Para que GitHub pueda escribirte, guarda una vez el token del bot y tu número de chat como secretos del repositorio. En github.com, en el repositorio: **Settings → Secrets and variables → Actions → New repository secret**, y crea dos:

| Nombre | Valor |
|---|---|
| `TELEGRAM_TOKEN` | el token de tu bot (el mismo que en Ajustes del panel) |
| `TELEGRAM_CHAT_ID` | tu número de chat (el mismo que en Ajustes del panel) |

Los secretos no los ve nadie (ni siquiera tú, una vez guardados). Para probarlo: pestaña **Actions → Vigilar el puente MT5 → Run workflow**; si el puente funciona, no manda nada.

## Tus posiciones de FTMO

El puente mira tus posiciones abiertas cada 30 segundos en **tus dos cuentas** (tarda centésimas de segundo: no molesta a los robots). **Solo lee**: no abre, no cierra ni cambia nada.

| Cuenta | MetaTrader | Para qué |
|---|---|---|
| 🤖 Robots | `C:\Program Files\MetaTrader 5` (el principal, del que salen también las velas) | La operan tus robots |
| ✋ Manual | `C:\Program Files\MetaTrader 5 iTradingLab` | La operas tú a mano |

Están en la lista `CUENTAS` de `mt5_puente.py` (para añadir otra, copia una línea con su nombre, icono y ruta del `terminal64.exe`). Igual que con el principal, **nunca abre un MetaTrader que esté cerrado**: esa cuenta sale como «cerrado o no responde» y, al volver a abrirlo, te avisa de lo que se cerró mientras tanto.

**Avisos por Telegram.** Cada aviso dice de qué cuenta es (🤖 Robots o ✋ Manual). Cuando se abre una operación te dice qué robot la abrió (por el comentario: `UTB4` = UT Bot, `ST1` = Supertrend, `STX` = Supertrend_XAU; si es otro, sale tal cual; sin robot = «a mano»), compra o venta, lotes, precio, stop y objetivo. Al cerrarla, el resultado total (con comisiones y swap), el precio de salida, por qué se cerró (stop loss, take profit, el robot, a mano...) y cuánto duró. También avisa de los cierres parciales. Se activa o desactiva en ☰ Ajustes → *Tus operaciones en FTMO* (si no lo has guardado nunca, está activado) y respeta la pausa y el horario. Al encender el ordenador no avisa de lo que se abrió o cerró hace más de 12 horas. Lo que vio la última vez se apunta en `salida\posiciones_vistas.json`, por cuenta. Con `/posiciones` las ves cuando quieras.

**En el panel, cifradas.** El repositorio es público, así que las posiciones nunca se publican tal cual:

1. Doble clic en `configurar_posiciones.bat` y elige una contraseña (mínimo 10 caracteres, que no uses en otras webs). No se guarda en ningún sitio: en el ordenador queda solo la clave sacada de ella (`tools\posiciones.json`).
2. El puente publica `posiciones.json` en la rama `datos-mt5` cifrado con **AES-256-GCM** (clave PBKDF2-SHA256 de tu contraseña, 600.000 vueltas). Quien lo abra solo ve letras sin sentido; el texto se rellena para que ni el tamaño diga cuántas hay. Se publica al abrir o cerrar una operación, cada 5 min mientras haya alguna abierta, y cada 30 min si no hay ninguna.
3. En el panel sale la tarjeta **💼 Mis posiciones**, con un bloque por cuenta (flotante, equidad, balance, cerradas hoy y cada operación). La primera vez, en cada navegador (ordenador, móvil...), te pide la contraseña; se descifra en el propio navegador y guarda la clave (nunca la contraseña). **🔒 Bloquear** la borra de ese navegador.

**📊 Estadísticas de tus operaciones.** Con la misma contraseña, debajo de *Mis posiciones* sale una tarjeta con lo que han dado de verdad tus operaciones cerradas, por cuenta (🤖 Robots / ✋ Manual) y para los últimos 7 días, 30 días o todo: resultado neto (y % sobre lo depositado), acierto, profit factor, mayor caída, peor racha, la curva del resultado acumulado, una tabla por robot (quién la abrió, por el comentario; con el resultado medio en R cuando la operación se abrió con stop) y el resultado por día de la semana. El puente lee el historial de MT5 cada 5 minutos y al cerrarse una operación, y lo publica **cifrado** igual que las posiciones (`historial.json` en la rama `datos-mt5`), solo cuando cambia.

Si olvidas la contraseña, vuelve a ejecutar `configurar_posiciones.bat` con otra: el panel te pedirá la nueva. Para verlas en la consola: `python tools\mt5_puente.py --ver-posiciones`.

## Límites de FTMO

Tus dos cuentas son FTMO Swing de 10.000 € en fase **Verification**. Las reglas (2-Step / Swing) son:

- **Pérdida diaria máxima: 5 % (500 €).** Se cuenta desde el balance a las **0:00 de Praga** (la misma hora que en España) e incluye lo flotante: la equidad no puede bajar de *balance a las 0:00 − 500 €*.
- **Pérdida máxima: 10 % fija (1.000 €).** La equidad nunca puede bajar de 9.000 €.
- **Objetivo:** +10 % en el Challenge, **+5 % (500 €) en la Verification**, ninguno en la cuenta FTMO. Además FTMO pide un mínimo de días de trading: míralo en tu panel de FTMO.

El puente calcula el balance a las 0:00 de Praga con las operaciones de MT5 y lo publica (cifrado) con tus posiciones. En el panel, cada cuenta de *Mis posiciones* tiene tres barras: lo que queda de la pérdida diaria, de la pérdida máxima y lo que llevas del objetivo (en ámbar desde el 70 % gastado y en rojo desde el 90 %). Con su botón *Ocultar* se pliega en una línea con lo que te queda hoy y en total (se recuerda en cada navegador). `/posiciones` también lo dice.

Por Telegram te avisa al gastar el **70 % y el 90 %** de cada límite (la diaria, una vez por día; la máxima, otra vez si te recuperas y vuelves a caer) y una vez al llegar al objetivo. Estos avisos **no respetan el horario ni /pausa**, porque son para proteger la cuenta: se apagan en ☰ Ajustes → *Límites de FTMO* (en el mensaje fijado, `ftm=0`) o con el interruptor general. Lo ya avisado queda en `salida\ftmo_avisos.json`.

Cuando pases de fase (o a una cuenta real), cambia `"fase"` (`challenge`, `verification` o `financiada`) y `"inicial"` de cada cuenta en `CUENTAS`, al principio de `mt5_puente.py`, y reinicia el puente. Si una cuenta deja de ser de FTMO, quítale el `"ftmo"`.

## Los avisos de tus MetaTrader, también por Telegram

Tus indicadores y robots (el **Squeeze SQZ+ADX**, los lectores de velas, los robots, el Gestor, el Vigilante...) te mandan avisos al móvil con las notificaciones de MetaTrader. El puente te los reenvía también por Telegram, de las dos cuentas.

- **Cómo:** MetaTrader apunta en su registro (`Logs\AAAAMMDD.log` de su carpeta de datos) cada aviso que manda al móvil. El puente lo lee cada 10 segundos. **Solo lee**: no toca indicadores ni robots, y al móvil te siguen llegando igual (si solo los quieres en Telegram, quita «Enviar notificación al móvil» en cada indicador o robot).
- **Llegan un minuto después** que al móvil, más o menos: MetaTrader escribe su registro con unos 50 segundos de retraso.
- **Tú eliges cuáles**, en ☰ Ajustes del panel → *Avisos de tus MetaTrader al móvil*:

| Tipo | Ejemplos | Por defecto |
|---|---|---|
| Squeeze | «SQ US100.cash M15 · Squeeze cruza a POSITIVO» (el nombre del principio se elige en el parámetro *Nombre al principio de cada aviso* del indicador; el puente lo reconoce lo llames como lo llames) | ✅ |
| Squeeze comprimido | «SQ US100.cash M15 · Squeeze COMPRIMIDO: empieza la compresión» (círculos de tu indicador, 1.09 o más; tiene su propio apartado en Ajustes) | ✅ |
| Squeeze liberado | «SQ XAUUSD M15 · Squeeze LIBERADO tras 15 velas comprimido» (igual) | ✅ |
| Lector de velas | «🕯 Oro Lector · Peonza (bajista)» | ✅ |
| Señales de los robots | «🟢 SEÑAL DE COMPRA», «Supertrend BUY», «⏸ SEÑAL NO OPERADA» | ✅ |
| Gestión | «🛡 BREAK EVEN», «🚀 TRAILING activado», «🛡 STOP COLOCADO», «🛡 GUARDIÁN FTMO» | ✅ |
| Entradas y resultados | «🟢 COMPRA US100 · IK Bot», «✅ GANADA», «❌ PERDIDA» | ❌ (ya te llegan con *Tus operaciones*) |
| Vigilante | «VIGILANTE OK», «VIGILANTE AVISO» | ✅ |
| Otros | Mensajes de prueba, fin de una optimización... | ✅ |

- Si el Squeeze se comprime o se libera **y cambia de color en la misma vela**, tu indicador manda un solo aviso: llega si tienes activado ese estado o el tipo *Squeeze*.
- Respetan la pausa y el horario de los avisos. Lo que se apuntó hace más de 20 minutos (por ejemplo, con el ordenador apagado) no se manda.
- Si un MetaTrader está cerrado, no hay nada que leer; el puente no lo abre.

## Primera vela de Nueva York (tu robot PrimeraVelaNY)

En cuanto cierra la vela de 5 minutos de las **9:30 de Nueva York** (16:30 del servidor de FTMO, normalmente las 15:30 en España: la decisión sale a las 15:35), el puente calcula con las velas del US100 lo mismo que tu robot `PrimeraVelaNY_EA`:

- **Dirección:** cierre de la vela por encima de la EMA 12 de 5 min → COMPRA; por debajo → VENTA.
- **Fuerza:** distancia del cierre a la EMA medida en ATR 14 de 5 min. Solo se opera si es **1,36 o más** (fuerte); si no, es floja y ese día no se opera.
- **Stop:** 2 × ATR 14 de 15 min desde el cierre. El robot entra a la apertura de la vela siguiente y cierra a las 22:59 del servidor (sin break even, como lo tienes configurado).

Y te lo manda por Telegram una vez al día. Se activa o desactiva en ☰ Ajustes → *Primera vela NY (US100)* (si no lo has guardado nunca, está activado; en el mensaje fijado es `pv=1`/`pv=0`) y respeta la pausa y el horario. Con el ordenador apagado a esa hora, lo manda al encenderlo si no han pasado 3 horas. Qué día se miró por última vez queda en `salida\primera_vela.json`. En los festivos de EE. UU. (sin vela de las 9:30) te avisa de que ese día no hay señal.

Los avisos que tu indicador `PrimeraVelaNY_Indicator` y tu robot mandan al móvil con la decisión del día (fuerte, floja, o por qué no se opera) tienen su propia casilla en *Avisos de tus MetaTrader al móvil*: **Primera vela NY (indicador y robot)**, activada por defecto. Se reconocen por lo que dicen, no por el nombre que les pongas (`NY Ind`, `NY Bot`…). Si solo quieres el aviso del puente, quítala. Las entradas, cierres y problemas del robot siguen en *Señales de los robots* / *Otros*.

En el panel, las tarjetas del **US100** y del **Nasdaq 100** tienen un recuadro con la cuenta atrás hasta la decisión, la decisión (con la barra de fuerza contra el mínimo de 1,36), la entrada, el stop y cómo va la operación en R hasta las 22:59. La del Nasdaq 100 usa también el US100 de tu MT5 (es la señal real del robot, no la del QQQ). Con el panel abierto también te avisa (☰ Ajustes → *Primera vela NY (US100)*).

## Rango de Nueva York (tu robot RangoNY)

El puente sigue con las reglas de `RangoNY_EA` (v1.01), con velas de 1 minuto y ticks del US100:

- **Rango:** máximo y mínimo de 16:00 a 16:30 del servidor (normalmente de 15:00 a 15:30 en España).
- **Rotura:** hasta las 19:00 del servidor (18:00), en cuanto el precio pasa del máximo → COMPRA; si baja del mínimo → VENTA. Una vez al día.
- **Stop:** 3 × ATR 14 de 15 min desde la entrada. Cierra a las 22:59 del servidor.

Mientras puede romperse lo mira cada 15 segundos. Al romperse, publica en el momento y te avisa por Telegram con la entrada aproximada y el stop; si a la hora límite sigue dentro, también te lo dice. Se activa o desactiva en ☰ Ajustes → *Rango NY (US100)* (si no lo has guardado nunca, está activado; en el mensaje fijado es `rg=1`/`rg=0`) y respeta la pausa y el horario. El día ya avisado queda en `salida\rango_ny.json`. Enseña lo que toca según las reglas; no sabe si el robot ha entrado de verdad.

Lo que manda el propio robot (entrada, cierre y por qué no opera) tiene su casilla en *Avisos de tus MetaTrader al móvil*: **Rango NY (robot)**, activada por defecto. En el panel sale en una línea al pie del recuadro de la primera vela, y con el panel abierto también avisa.

## Aviso cuando un activo pasa a COMPRA o VENTA

Te avisa cuando la puntuación de un activo en el semáforo llega a una de las que elijas: de +3 a +6 es COMPRA y de −3 a −6 es VENTA. Por Telegram lo calcula el puente (funciona con la web cerrada, con el ordenador y MT5 encendidos); la web tiene su propio aviso, con el panel abierto.

- **Cuándo avisa:** al cierre de la vela, una vez al pasar a compra o a venta. No se repite mientras siga del mismo lado. Si solo eliges puntuaciones altas (por ejemplo ±5), avisa al llegar a ellas. Si varias temporalidades cambian a la vez, llegan en un solo mensaje.
- **Cuántos son:** en 15M, unos 4 o 5 al día por activo; en 1H, uno; en 4H, uno cada 2 o 3 días (medido con tus velas de diciembre de 2026). El ±6 casi nunca sale.
- **No avisa** con velas viejas (por ejemplo al encender el ordenador horas después) ni con el mercado de los CFD cerrado, salvo bitcoin. Respeta la pausa y el horario.
- **Dónde se elige:** ☰ Ajustes → *Cuando un activo pasa a COMPRA o VENTA* (puntuaciones, temporalidades y activos). En el mensaje fijado es `pun=3,4,5,6,-3,-4,-5,-6|put=15m|pua=us100,gold,btc` (`pun` vacío = no; si no está, sale así por defecto). La última puntuación vista queda en `salida\puntuacion.json`.

## Alineación del semáforo por Telegram

Los avisos de alineación de la web (cuando un activo se pone del mismo color en las temporalidades que elijas) solo funcionan con el panel abierto. Con este aviso **los calcula el puente**, así que te llegan aunque el panel esté cerrado (con el ordenador y MT5 encendidos).

- **Misma cuenta que el semáforo:** `semaforo.py` hace lo mismo que el panel (UT Bot y Supertrend, o tu Supertrend_XAU con su filtro H4 en el oro; RSI, MACD, medias 50/200 y precio contra la EMA 20), con las mismas 300 velas cerradas. Se comprobó que da exactamente la misma puntuación que la web en 1.200 velas.
- **Activos:** US100 y oro de tu MT5, y bitcoin (USDT y EUR) de Binance, que es gratis y sin clave. El Nasdaq (QQQ) y el oro de Twelve Data no, porque necesitan tu clave, que solo está en el navegador.
- **Cuándo avisa:** una vez cuando todas las temporalidades elegidas dan COMPRA o todas VENTA; otra vez si se rompe y vuelve, si cambias las temporalidades o si no lo veía alineado desde hace 12 h. Con el mercado de los CFD cerrado no mira el US100 ni el oro (sus velas no cambian). Respeta la pausa y el horario.
- **Dónde se elige:** ☰ Ajustes → *Alineación del semáforo* (temporalidades y activos). En el mensaje fijado es `ali=15m,1h,4h,1d|alc=us100,gold,btc,btceur` (`ali` vacío = no). Cómo estaba cada activo la última vez queda en `salida\alineacion.json`.

## Aviso al llegar a una zona clave

Cuando una vela de 5 minutos del US100 o del oro llega a una zona clave de soporte o resistencia, te llega un aviso por Telegram. Lo calcula el puente, así que funciona con la web cerrada (con el ordenador y MT5 encendidos).

- **Mismas zonas que la web:** `zonas.py` hace la misma cuenta que «Zonas clave ahora» del panel, con las mismas velas cerradas de tu MT5: giros en D, 4H, 1H y 15M, máximos y mínimos de ayer y de la semana pasada, números redondos y cuántas veces se ha respetado cada zona en 1H. Se comprobó que da las mismas zonas y estrellas que la web.
- **Cuándo avisa:** calcula las zonas con el precio de antes de la vela, y avisa si la vela llega a la resistencia clave, al soporte clave o a una zona de 3 estrellas de las que enseña la web. Si cruza varias, avisa de la más lejana. La misma zona no se repite hasta 4 horas después. Con el mercado cerrado no mira nada. Respeta la pausa y el horario.
- **Qué dice:** la zona, hasta dónde llegó la vela, por qué es importante, la señal del panel en 15M y 1H y la última lectura de tu Lector de velas (si es de las últimas 8 velas).
- **Dónde se elige:** ☰ Ajustes → *Zonas clave de soporte y resistencia* (US100 y oro). En el mensaje fijado es `zon=us100,gold` (vacío = no; si no está, los dos). Las zonas ya avisadas quedan en `salida\zonas_avisadas.json`.

## Añadir otro símbolo de MT5

En `mt5_puente.py`, añade una línea en `SIMBOLOS` con el nombre exacto del símbolo en MT5 y el archivo que quieres que lea el panel (por ejemplo `"EURUSD": "eurusd.json",`). Después, en `index.html`, cambia o añade el activo con `source: 'mt5'` y ese `file`.

## Si algo no va

- **Mira `salida\puente.log`.** Errores habituales:
  - *MT5 está cerrado*: ábrelo y el puente seguirá solo en el siguiente ciclo (cada 5 min).
  - *No se pudo conectar con MT5*: la ruta `TERMINAL` no es la correcta.
  - *git push*: no hay internet o falta entrar en GitHub. Haz una vez `git push` a mano en la carpeta del proyecto.
- **No llegan los avisos de Telegram:** haz doble clic en `probar_telegram.bat`. Si da error, vuelve a ejecutar `configurar_telegram.bat`. En `salida\puente.log` verás cada aviso enviado (*Aviso enviado por Telegram*) o el error (*Telegram: …*).
- **La tarjeta dice que tu MT5 no recibe velas nuevas:** MetaTrader está abierto pero desconectado de FTMO. Mira la esquina de abajo a la derecha de MT5.

## Lector de velas en la web

Tu indicador `LectorVelas` (2.02 o más) guarda, cada vez que cierra una vela, su última lectura en
`%APPDATA%\MetaQuotes\Terminal\Common\Files\itraidingpanel\lector_<símbolo>_M15.json`: el patrón, su veredicto
(sin ventaja / prometedor / validado), si la vela siguiente lo confirmó, la estadística real del estudio, los niveles,
el contexto y las 5 lecturas anteriores. El puente lo publica con las velas (`lector` en `us100.json` y `xauusd.json`) y
la web lo enseña en la caja del US100 y del oro de FTMO, después de «Precio vs EMA 20», sin recalcular nada.
Se apaga con el parámetro *Guardar la última lectura para el puente* del indicador. Copia de la 2.01 en `copias\indicadores`.
