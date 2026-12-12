# iTrading Panel

Panel personal de bolsa: resumen del día y señales técnicas (COMPRA / VENTA / NEUTRAL) para Nasdaq 100, oro y Bitcoin.

**Web:** https://rekis89.github.io/itraidingpanel/

## Cómo funciona

- **Datos:** Twelve Data (Nasdaq vía ETF QQQ y oro XAU/USD, necesita clave gratuita) y Binance (Bitcoin, sin clave).
- **Señal:** suma de 6 indicadores sobre velas cerradas: UT Bot v4 (Key 3.5, ATR 12), Supertrend (ATR 10 ×3; oro ATR 16 ×3), RSI 14, MACD 12/26/9, cruce EMA 50/200 y precio frente a EMA 20. Total ≥ +3 = COMPRA, ≤ −3 = VENTA, resto NEUTRAL.
- **Clave de API:** se pega en *Configuración* y se guarda solo en el navegador (localStorage), nunca en este repositorio.

> Señales orientativas calculadas automáticamente. No son asesoramiento financiero.
