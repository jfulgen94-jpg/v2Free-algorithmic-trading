# 🚀 INFORME DE MIGRACIÓN: v2Free 2.0 → Electron + React

> **Proyecto**: v2Free Trading Scanner — Professional Edition  
> **Fecha**: 15 de Febrero 2026  
> **Estado**: Planificación → Setup Inicial  
> **Base futura**: Extensible a Crypto Trading API

---

## 📋 ÍNDICE

1. [Resumen Ejecutivo](#1-resumen-ejecutivo)
2. [Stack Tecnológico](#2-stack-tecnológico)
3. [Modus Operandi — Forma de Trabajo](#3-modus-operandi)
4. [Arquitectura del Proyecto](#4-arquitectura)
5. [Roadmap por Fases](#5-roadmap)
6. [Costes de Herramientas](#6-costes)
7. [App Móvil — Viabilidad](#7-app-móvil)
8. [Preparación Crypto Trading API](#8-crypto-api)

---

## 1. RESUMEN EJECUTIVO

### Qué tenemos (v2Free 1.x — CustomTkinter)
- Scanner funcional con 5 estrategias (PBS, Momentum x3, Volatilidad)
- Portfolio hipotético, Scheduler, Chat, Formación
- Compilado como .exe con PyInstaller (~52 MB)
- **Limitaciones**: Sin charts, sin real-time, sin animaciones, techo visual

### Qué vamos a construir (v2Free 2.0 — Electron + React)
- **App de escritorio nativa** con tecnología web (HTML/CSS/JS)
- **Charts profesionales** tipo TradingView (candlesticks, indicadores)
- **Real-time data** via WebSocket
- **UI tipo Bloomberg Terminal** — paneles redimensionables, dark mode
- **Base extensible** para Crypto Trading API
- **Multiplataforma**: Windows, Mac, Linux desde el mismo código
- **Extensible a móvil** (React Native / Capacitor)

---

## 2. STACK TECNOLÓGICO

### Core
| Tecnología | Versión | Función | Coste |
|---|---|---|---|
| **Electron** | 33.x | Runtime desktop (Chrome + Node.js) | GRATIS |
| **React 19** | 19.x | Framework UI | GRATIS |
| **TypeScript** | 5.x | Lenguaje tipado (mejor que JS puro) | GRATIS |
| **Vite** | 6.x | Bundler ultrarrápido (reemplaza Webpack) | GRATIS |
| **TailwindCSS 4** | 4.x | Estilos utility-first (dark mode nativo) | GRATIS |

### UI Components
| Librería | Función | Coste |
|---|---|---|
| **Lightweight Charts** | Charts TradingView (candlesticks, líneas) | GRATIS (Apache 2.0) |
| **@tanstack/react-table** | Tablas con virtual scrolling, sorting, filters | GRATIS |
| **react-grid-layout** | Paneles redimensionables drag-and-drop | GRATIS |
| **sonner** | Toast notifications modernas | GRATIS |
| **lucide-react** | Iconos profesionales | GRATIS |
| **zustand** | State management (simple, rápido) | GRATIS |

### Backend (Python Bridge)
| Tecnología | Función | Coste |
|---|---|---|
| **Python 3.14** | Motor de scanning (reutilizamos core_scanner.py) | GRATIS |
| **FastAPI** | API local para comunicar Electron ↔ Python | GRATIS |
| **uvicorn** | Servidor ASGI para FastAPI | GRATIS |
| **yfinance** | Datos de mercado | GRATIS |
| **ccxt** | Datos crypto (para fase futura) | GRATIS |

### Build & Distribution
| Herramienta | Función | Coste |
|---|---|---|
| **electron-builder** | Genera .exe/.dmg/.AppImage | GRATIS |
| **electron-updater** | Auto-updates OTA | GRATIS |
| **GitHub Releases** | Hosting de updates | GRATIS |

---

## 3. MODUS OPERANDI — FORMA DE TRABAJO

### 🔧 Entorno de Desarrollo

```
CARPETA PRINCIPAL: c:\Users\jfulg\Desktop\v2free-electron\
├── src/                    # Código fuente React + Electron
├── python/                 # Scripts Python (scanner, backtester)
├── public/                 # Assets estáticos (iconos, PDFs)
└── ...configs
```

### 📖 Workflow de Desarrollo

```
1. TÚ describes qué quieres ("quiero un panel con charts")
2. YO implemento el código en esta carpeta
3. Lanzamos con: npm run dev
4. Electron abre la app → ves los cambios EN VIVO (hot reload)
5. Iteramos: ajustes → recarga automática → listo
6. Cuando esté OK: npm run build → genera .exe
```

### 🛠 Herramientas de Trabajo

| Herramienta | Para qué la usamos | Setup |
|---|---|---|
| **VS Code** | Editor principal (ya lo tienes) | ✅ Listo |
| **Terminal integrada** | npm run dev, builds | ✅ Listo |
| **Copilot (yo)** | Escribo todo el código | ✅ Listo |
| **Git + GitHub** | Versionado y backup | ✅ Listo |
| **Chrome DevTools** | Debug (F12 en la app) | Viene con Electron |
| **React DevTools** | Debug componentes | Extensión gratis |

### 💬 Comunicación y Flujo

```
SESIÓN TIPO:
━━━━━━━━━━━━━━━━━━━━━━━━━━━
Tú: "Quiero el panel de scanner con tabla y charts"
Yo: [creo componentes, estilos, lógica]
Yo: "Lanza npm run dev"
Tú: [ves la app, me dices qué cambiar]
Yo: [ajusto — hot reload — ves cambios al instante]
Tú: "Perfecto, ahora el panel de portfolio"
... repite ...
━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

### 📂 Gestión del Código

- **Rama main**: código estable
- **Ramas feature/xxx**: desarrollo de funcionalidades
- **Commits frecuentes** con mensajes descriptivos
- **Push a GitHub** después de cada feature completa
- **Nuevo repo GitHub**: `v2free-electron` (separado del actual)

---

## 4. ARQUITECTURA

```
┌─────────────────────────────────────────────────────┐
│                    ELECTRON APP                      │
│                                                      │
│  ┌──────────────┐    ┌─────────────────────────┐    │
│  │  Main Process │    │    Renderer Process      │    │
│  │  (Node.js)    │    │    (Chrome/React)         │    │
│  │               │    │                           │    │
│  │  - File I/O   │◄──►│  - UI Components         │    │
│  │  - System     │IPC │  - Charts (TradingView)  │    │
│  │  - Python     │    │  - Tables (@tanstack)    │    │
│  │    Bridge     │    │  - Grid Layout           │    │
│  │  - Tray icon  │    │  - Notifications         │    │
│  └──────┬───────┘    └─────────────────────────┘    │
│         │                                            │
└─────────┼────────────────────────────────────────────┘
          │ HTTP/WebSocket (localhost)
          ▼
┌─────────────────────┐
│   PYTHON BACKEND    │
│   (FastAPI server)  │
│                     │
│  - core_scanner.py  │
│  - scheduler.py     │
│  - telegram_notifier│
│  - yfinance data    │
│  - ccxt (crypto)    │
└─────────────────────┘
```

### Comunicación Electron ↔ Python

```
Electron Main Process
    │
    ├── Spawn: python -m uvicorn api:app --port 8888
    │
    └── HTTP requests a http://localhost:8888/api/...
         ├── GET  /api/scan/{strategy}     → Ejecutar scan
         ├── GET  /api/scan/all            → Scan completo
         ├── GET  /api/portfolio           → Portfolio
         ├── POST /api/portfolio/add       → Añadir posición
         ├── GET  /api/market/quote/{ticker} → Precio real-time
         ├── WS   /ws/prices               → WebSocket precios live
         └── GET  /api/crypto/scan         → (Futuro) Crypto scanner
```

---

## 5. ROADMAP POR FASES

### FASE 0: Setup (Hoy)
- [x] Crear carpeta del proyecto
- [ ] Instalar Node.js (requerido)
- [ ] Inicializar proyecto Electron + React + Vite + TypeScript
- [ ] Configurar TailwindCSS 4
- [ ] Estructura de carpetas
- [ ] Primer "Hello World" Electron

### FASE 1: Esqueleto UI (Semana 1-2)
- [ ] Layout principal (sidebar + content area)
- [ ] Dark theme profesional
- [ ] Sistema de navegación (sidebar icons)
- [ ] Sistema de notificaciones (toasts)
- [ ] Tipografía y design tokens

### FASE 2: Scanner Core (Semana 3-4)
- [ ] Python Bridge (FastAPI server)
- [ ] Copiar y adaptar core_scanner.py
- [ ] Panel Scanner con tabla profesional
- [ ] Progress bar + estado de scan
- [ ] Exportar CSV desde UI
- [ ] Conexión Telegram

### FASE 3: Charts & Data (Semana 5-6)
- [ ] TradingView Lightweight Charts integrados
- [ ] Candlestick chart por ticker seleccionado
- [ ] Indicadores técnicos (RSI, SMA, MACD)
- [ ] Mini-charts en tabla de señales
- [ ] Crosshair + tooltips

### FASE 4: Portfolio & Dashboard (Semana 7-8)
- [ ] Dashboard con KPIs en tiempo real
- [ ] Portfolio con P&L live
- [ ] Grid layout redimensionable
- [ ] Watchlist personalizable
- [ ] Heatmap sectorial

### FASE 5: Real-time & WebSocket (Semana 9-10)
- [ ] WebSocket para precios live
- [ ] Pulse effect en datos que cambian
- [ ] Auto-refresh de portfolio
- [ ] Alertas de precio

### FASE 6: Scheduler & Chat (Semana 11)
- [ ] Scheduler con cron visual
- [ ] Chat comunitario (migrar del actual)
- [ ] Formación (viewer de PDFs integrado)

### FASE 7: Build & Distribución (Semana 12)
- [ ] Generar .exe (Windows)
- [ ] Auto-updater
- [ ] Instalador profesional
- [ ] GitHub Releases

### FASE 8: Crypto Extension (Semana 13+)
- [ ] Integrar ccxt para exchanges
- [ ] Scanner de criptomonedas
- [ ] Charts crypto con WebSocket
- [ ] Paper trading crypto

---

## 6. COSTES DE HERRAMIENTAS

### 💚 GRATIS (Todo lo que necesitamos)

| Herramienta | Licencia | Notas |
|---|---|---|
| Node.js + npm | MIT | Runtime JavaScript |
| Electron | MIT | Framework desktop |
| React | MIT | Framework UI |
| TypeScript | Apache 2.0 | Lenguaje tipado |
| Vite | MIT | Bundler |
| TailwindCSS | MIT | Estilos |
| Lightweight Charts | Apache 2.0 | Charts TradingView |
| FastAPI | MIT | API Python |
| electron-builder | MIT | Genera instaladores |
| VS Code | MIT | Editor |
| Git + GitHub | Gratis | Hasta 500MB por repo |
| GitHub Actions | Gratis | 2000 min/mes CI/CD |
| **TOTAL** | | **$0** |

### 💛 OPCIONALES (Mejoran calidad pero no son necesarios)

| Herramienta | Coste | Para qué |
|---|---|---|
| Code Signing Certificate (Windows) | ~$70-200/año | Evitar alerta "editor desconocido" al instalar |
| Apple Developer Program | $99/año | Firmar .dmg para Mac |
| Dominio web (para updates) | ~$12/año | URL bonita para auto-updater |
| Sentry (error tracking) | Gratis hasta 5K events/mes | Reportes de bugs automáticos |
| **TOTAL OPCIONAL** | **~$180-310/año** | Solo si distribuyes a muchos usuarios |

### 🔴 NO NECESITAMOS PAGAR

| Lo que otros pagan | Nosotros usamos | Ahorro |
|---|---|---|
| TradingView Pro ($15-60/mes) | Lightweight Charts (gratis) | $180-720/año |
| AWS/Azure hosting | Electron = local | $500+/año |
| DataFeed premium | yfinance + ccxt (gratis) | $200+/año |
| UI Kit premium | TailwindCSS + componentes propios | $200-500 |

### 💰 RESUMEN DE COSTES

```
DESARROLLO COMPLETO:
━━━━━━━━━━━━━━━━━━━━━
Software:              $0  (todo open-source)
Hosting código:        $0  (GitHub gratis)
Herramientas dev:      $0  (VS Code + Copilot)
━━━━━━━━━━━━━━━━━━━━━
TOTAL DESARROLLO:      $0

DISTRIBUCIÓN (OPCIONAL):
━━━━━━━━━━━━━━━━━━━━━
Code signing Windows:  ~$70-200/año
Dominio:               ~$12/año
━━━━━━━━━━━━━━━━━━━━━
TOTAL DISTRIBUCIÓN:    ~$82-212/año
```

---

## 7. APP MÓVIL — ¿ES POSIBLE?

### ✅ SÍ, y con el MISMO código base

Al usar **React**, tenemos 3 opciones para móvil:

#### Opción A: React Native (RECOMENDADA)
```
Código React (Electron) → Adaptar a React Native → App iOS + Android
```
- **Reutilización**: ~60-70% del código (lógica, state, API calls)
- **UI**: Hay que adaptar componentes (React Native tiene sus propios)
- **Charts**: `react-native-wagmi-charts` o `victory-native`
- **Coste**: $0 desarrollo + $99/año Apple Developer + $25 Google Play (una vez)
- **Tiempo extra**: ~4-6 semanas después de tener la app desktop lista

#### Opción B: Capacitor (MÁS FÁCIL)
```
Código React (Electron) → Wrap con Capacitor → App iOS + Android
```
- **Reutilización**: ~90% del código (literalmente la misma web en wrapper nativo)
- **UI**: Se ve igual que el desktop (responsive)
- **Coste**: $0 + stores
- **Tiempo extra**: ~1-2 semanas
- **Desventaja**: Rendimiento ligeramente menor que React Native

#### Opción C: PWA (Progressive Web App — MÁS RÁPIDA)
```
Código React → Desplegar como web → Instalar en móvil como "app"
```
- **Reutilización**: 100% del código
- **Coste**: $0 (ni stores)
- **Tiempo extra**: ~2-3 días
- **Desventaja**: No acceso a todas las APIs nativas, necesita servidor web

### 📱 Plan recomendado

```
FASE 1 (ahora):     Electron desktop (Windows/Mac/Linux)
FASE 2 (semana 13): Capacitor mobile (iOS + Android) — reusa 90% código
FASE 3 (opcional):  React Native si necesitamos más rendimiento nativo
```

### Costes tiendas de apps

| Plataforma | Coste | Tipo |
|---|---|---|
| Google Play Store | $25 | Una vez (de por vida) |
| Apple App Store | $99/año | Suscripción anual |

---

## 8. PREPARACIÓN CRYPTO TRADING API

### La arquitectura Electron + FastAPI está DISEÑADA para esto

```
v2Free 2.0 (Acciones)          →    v3 Crypto Edition
━━━━━━━━━━━━━━━━━━━━━             ━━━━━━━━━━━━━━━━━━━━━
yfinance (datos)                →   ccxt (50+ exchanges)
SP500/NASDAQ/EUROSTOXX          →   BTC, ETH, SOL, etc.
Scan diario                     →   Scan 24/7 real-time
core_scanner.py                 →   crypto_scanner.py
Portfolio hipotético             →   Paper trading + live
Sin ejecución                    →   Ejecución real (API keys)
```

### Exchanges soportados por ccxt (gratis)

Binance, Coinbase, Kraken, Bybit, OKX, KuCoin, Gate.io, Bitget, MEXC,
Huobi, Bitfinex, Bitstamp, Gemini, Phemex... **100+ exchanges**

### Lo que construiremos en la base

1. **Scanner de criptos** — misma metodología PBS/Momentum adaptada a crypto
2. **Charts crypto** — TradingView Lightweight Charts con datos WebSocket
3. **Paper trading** — simulación de operaciones sin dinero real
4. **Backtester crypto** — Monte Carlo y backtest en datos históricos crypto
5. **Alertas configurables** — precio, volumen, RSI, etc.
6. (Futuro) **Bot de ejecución real** — conectar con exchange via API keys

---

## 9. PRIMER PASO: INSTALAR NODE.JS

Antes de crear el proyecto, necesitas Node.js instalado:

```
1. Descarga: https://nodejs.org/en/download/
2. Versión: LTS (22.x) — la estable
3. Instala con opciones por defecto
4. Reinicia VS Code
5. Verifica: node --version && npm --version
```

Una vez instalado, crearemos el proyecto completo en la carpeta:
```
c:\Users\jfulg\Desktop\v2free-electron\
```

Y abriremos una **nueva ventana de VS Code** para trabajar en ella.

---

## 10. RESUMEN FINAL

```
┌─────────────────────────────────────────────────────────┐
│                    v2Free 2.0 ELECTRON                  │
│                                                          │
│  COSTE:        $0 (desarrollo completo)                  │
│  TIEMPO:       12 semanas (roadmap completo)             │
│  PLATAFORMAS:  Windows + Mac + Linux + Móvil             │
│  TECNOLOGÍA:   Electron + React + TypeScript + Python    │
│  EXTENSIBLE:   Crypto Trading API en el mismo framework  │
│  APP MÓVIL:    SÍ — Capacitor (90% código reutilizado)   │
│                                                          │
│  WORKFLOW:                                               │
│  Tú describes → Yo implemento → npm run dev → Ves live   │
│  Iteramos → Commit → Push GitHub → Siguiente feature     │
│                                                          │
│  HERRAMIENTAS: VS Code + Terminal + Copilot + GitHub     │
│                Todo lo que ya tienes + Node.js            │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

---

*Informe generado por GitHub Copilot — 15/02/2026*
*Proyecto: v2Free Trading Scanner — Electron Migration*
