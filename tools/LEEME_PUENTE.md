# Puente MT5 → iTraidingPanel

El puente es un pequeño programa que lee las velas del **US100.cash** y del **XAUUSD** de tu MetaTrader 5 (FTMO) y las publica cada 5 minutos en la rama `datos-mt5` del repositorio. Las tarjetas del US100 y del oro de la web las leen de ahí.

- **Solo lee precios.** No envía órdenes, no lee datos de tu cuenta y no toca tus robots.
- Solo funciona mientras el ordenador y MT5 están encendidos. Si se paran, las tarjetas lo indican en amarillo.
- **Nunca abre MetaTrader.** Si cierras MT5 (por ejemplo, para parar los robots), el puente espera sin tocarlo y vuelve a publicar cuando lo abras.
- Si una lectura se quedara colgada más de 3 minutos, el puente se reinicia solo.

## Archivos (carpeta `tools`)

| Archivo | Para qué sirve |
|---|---|
| `arrancar_puente.bat` | Doble clic: arranca el puente sin ventana. Si ya estaba en marcha, no arranca otro. |
| `parar_puente.bat` | Doble clic: para el puente. MetaTrader y tus robots siguen igual. |
| `probar_puente.bat` | Doble clic: lee una vez las velas y enseña un resumen, **sin publicar nada**. Sirve para ver si todo está bien instalado. |
| `mt5_puente.py` | El programa en sí. |
| `salida\puente.log` | Registro: cada publicación y cada error, con la hora. |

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
   python -m pip install MetaTrader5
   ```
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

## Añadir otro símbolo de MT5

En `mt5_puente.py`, añade una línea en `SIMBOLOS` con el nombre exacto del símbolo en MT5 y el archivo que quieres que lea el panel (por ejemplo `"EURUSD": "eurusd.json",`). Después, en `index.html`, cambia o añade el activo con `source: 'mt5'` y ese `file`.

## Si algo no va

- **Mira `salida\puente.log`.** Errores habituales:
  - *MT5 está cerrado*: ábrelo y el puente seguirá solo en el siguiente ciclo (cada 5 min).
  - *No se pudo conectar con MT5*: la ruta `TERMINAL` no es la correcta.
  - *git push*: no hay internet o falta entrar en GitHub. Haz una vez `git push` a mano en la carpeta del proyecto.
- **La tarjeta dice que tu MT5 no recibe velas nuevas:** MetaTrader está abierto pero desconectado de FTMO. Mira la esquina de abajo a la derecha de MT5.
