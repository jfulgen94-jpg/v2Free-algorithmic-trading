# v2Free 2.0 — Electron + React Trading Scanner

> Professional trading signal scanner built with Electron, React, TypeScript, and Python.

## Quick Start

```bash
# 1. Install dependencies
npm install

# 2. Start development
npm run dev

# 3. Build for production
npm run build
```

## Architecture

```
Electron (Desktop Runtime)
├── React + TypeScript (UI)
│   ├── TradingView Lightweight Charts
│   ├── TanStack Table (virtual scrolling)
│   ├── React Grid Layout (resizable panels)
│   └── TailwindCSS 4 (styling)
└── Python Backend (FastAPI)
    ├── core_scanner.py (PBS, Momentum, Volatility)
    ├── scheduler.py (automated scans)
    ├── telegram_notifier.py (alerts)
    └── crypto_scanner.py (future)
```

## Project Structure

```
v2free-electron/
├── src/
│   ├── main/           # Electron main process
│   ├── renderer/       # React app
│   │   ├── components/ # UI components
│   │   ├── pages/      # App pages
│   │   ├── hooks/      # Custom hooks
│   │   ├── store/      # Zustand state
│   │   ├── lib/        # Utilities
│   │   └── styles/     # Global styles
│   └── preload/        # Electron preload scripts
├── python/             # Python backend
│   ├── api.py          # FastAPI server
│   ├── core_scanner.py # Signal scanner
│   ├── scheduler.py    # Task scheduler
│   └── requirements.txt
├── public/             # Static assets
│   ├── icons/          # App icons
│   └── pdfs/           # Education PDFs
├── electron.vite.config.ts
├── tailwind.config.ts
├── tsconfig.json
├── package.json
└── README.md
```

## License

Private — All rights reserved.
