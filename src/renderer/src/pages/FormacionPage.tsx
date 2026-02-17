import { useState } from 'react'
import {
  BookOpen,
  FileText,
  ChevronDown,
  ChevronRight,
  Shield,
  Radio,
  BookMarked,
  TrendingUp,
  Activity,
  BarChart2,
  Info,
} from 'lucide-react'
import { cn } from '@/lib/utils'

// ─── Strategy Summary (L5: replaced non-existent PDF references) ────

interface StrategySummary {
  title: string
  description: string
  color: string
  icon: React.ReactNode
  keyPoints: string[]
}

const STRATEGY_SUMMARIES: StrategySummary[] = [
  {
    title: 'Sistema PBS-BKS — Pullback Buy System',
    description: 'Compra en retrocesos dentro de tendencia alcista. Busca caídas temporales en acciones fuertes del S&P 500.',
    color: 'text-info border-info/20 bg-info/5',
    icon: <TrendingUp size={18} className="text-info" />,
    keyPoints: [
      'Requiere precio > SMA200 (tendencia alcista)',
      'Pullback del -5% al -15% desde máximos',
      'Stop Loss fijo: -10% | Take Profit: +20%',
      'Patrón de velas alcista como confirmación',
    ],
  },
  {
    title: 'Sistema Momentum Avanzado',
    description: 'Seguimiento cuantitativo de tendencia. Compra las acciones con mejor rendimiento relativo a 6-12 meses.',
    color: 'text-bullish border-bullish/20 bg-bullish/5',
    icon: <Activity size={18} className="text-bullish" />,
    keyPoints: [
      'ROC 252 + ROC 126 combinados para ranking',
      'Filtro ADX > 20 (tendencia activa)',
      'Trailing stop: -15% desde máximo',
      'Rebalanceo mensual recomendado',
    ],
  },
  {
    title: 'Estrategia Asimetría Volatilidad',
    description: 'Rebotes estadísticos en acciones NASDAQ con alta asimetría de volatilidad (rebote > caída).',
    color: 'text-accent border-accent/20 bg-accent/5',
    icon: <BarChart2 size={18} className="text-accent" />,
    keyPoints: [
      'Asimetría de volatilidad > 1.5',
      'Pullback del -19% al -27% (ventana 60 días)',
      'Trailing stop: -23% desde máximo',
      'Limitado a empresas "ELITE" y "CALIENTES"',
    ],
  },
]

// ─── Educational Sections ───────────────────────────────────

interface EducationSection {
  id: string
  icon: string
  title: string
  content: React.ReactNode
}

const EDUCATION_SECTIONS: EducationSection[] = [
  {
    id: 'signals',
    icon: '📡',
    title: 'Entendiendo las Señales del Scanner',
    content: (
      <div className="space-y-4 text-sm text-gray-300 leading-relaxed">
        <p>El scanner analiza el mercado usando 3 estrategias diferentes y genera señales con los siguientes componentes:</p>

        <div className="space-y-3">
          <h4 className="text-white font-medium">Confidence Score (0-100)</h4>
          <div className="grid grid-cols-3 gap-2">
            <div className="p-2 rounded bg-bullish/10 border border-bullish/20">
              <span className="text-bullish font-mono font-bold">80-100</span>
              <p className="text-xs text-gray-400 mt-1">Alta confianza — Señal fuerte con múltiples confirmaciones</p>
            </div>
            <div className="p-2 rounded bg-warning/10 border border-warning/20">
              <span className="text-warning font-mono font-bold">60-79</span>
              <p className="text-xs text-gray-400 mt-1">Media — Señal válida pero con alguna debilidad</p>
            </div>
            <div className="p-2 rounded bg-bearish/10 border border-bearish/20">
              <span className="text-bearish font-mono font-bold">&lt;60</span>
              <p className="text-xs text-gray-400 mt-1">Baja — Precaución, considerar no entrar</p>
            </div>
          </div>
        </div>

        <div className="space-y-2">
          <h4 className="text-white font-medium">Componentes del Score</h4>
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-1.5 text-gray-500">Componente</th>
                <th className="text-left py-1.5 text-gray-500">Descripción</th>
                <th className="text-left py-1.5 text-gray-500">Peso</th>
              </tr>
            </thead>
            <tbody className="text-gray-400">
              <tr className="border-b border-border/50"><td className="py-1.5 font-mono text-info">T</td><td>Tasa histórica de éxito del patrón</td><td>25%</td></tr>
              <tr className="border-b border-border/50"><td className="py-1.5 font-mono text-bullish">G</td><td>Calidad del rebote (avg_rebound)</td><td>20%</td></tr>
              <tr className="border-b border-border/50"><td className="py-1.5 font-mono text-warning">V</td><td>Volumen relativo (RVOL)</td><td>20%</td></tr>
              <tr className="border-b border-border/50"><td className="py-1.5 font-mono text-accent">P</td><td>Profundidad del pullback + ATR</td><td>20%</td></tr>
              <tr><td className="py-1.5 font-mono text-gray-300">S</td><td>Puntuación sectorial</td><td>15%</td></tr>
            </tbody>
          </table>
        </div>

        <div className="space-y-2">
          <h4 className="text-white font-medium">Indicadores Clave</h4>
          <ul className="space-y-1 text-gray-400 text-xs">
            <li><span className="text-white font-mono">RSI &lt;30</span> — Sobreventa (favorable para compra en pullback)</li>
            <li><span className="text-white font-mono">RSI &gt;70</span> — Sobrecompra (precaución en momentum)</li>
            <li><span className="text-white font-mono">ADX &gt;20</span> — Tendencia activa (filtra mercados laterales)</li>
            <li><span className="text-white font-mono">RVOL &gt;1.5</span> — Volumen relativo alto (confirma movimiento)</li>
            <li><span className="text-white font-mono">Asimetría &gt;1.5</span> — Rebote estadísticamente favorable</li>
          </ul>
        </div>
      </div>
    ),
  },
  {
    id: 'risk',
    icon: '🛡️',
    title: 'Stop Loss y Gestión del Riesgo',
    content: (
      <div className="space-y-4 text-sm text-gray-300 leading-relaxed">
        <p>La gestión del riesgo es el pilar fundamental de la supervivencia en trading. Estas son las reglas de cada estrategia:</p>

        <div className="space-y-3">
          <h4 className="text-white font-medium">Stop Loss por Estrategia</h4>
          <div className="grid grid-cols-3 gap-2 text-xs">
            <div className="p-3 rounded border border-info/20 bg-info/5">
              <span className="text-info font-semibold">PBS-BKS</span>
              <ul className="mt-2 space-y-1 text-gray-400">
                <li>Stop Loss fijo: <span className="text-bearish font-mono">-10%</span></li>
                <li>Take Profit: <span className="text-bullish font-mono">+20%</span></li>
                <li>Time stop: 30 días</li>
              </ul>
            </div>
            <div className="p-3 rounded border border-bullish/20 bg-bullish/5">
              <span className="text-bullish font-semibold">Momentum</span>
              <ul className="mt-2 space-y-1 text-gray-400">
                <li>Stop Loss: <span className="text-bearish font-mono">-10%</span> o bajo SMA200</li>
                <li>Trailing stop: <span className="text-warning font-mono">15%</span></li>
                <li>Rebalanceo: mensual</li>
              </ul>
            </div>
            <div className="p-3 rounded border border-accent/20 bg-accent/5">
              <span className="text-accent font-semibold">Volatilidad</span>
              <ul className="mt-2 space-y-1 text-gray-400">
                <li>Stop normal: <span className="text-bearish font-mono">-12%</span></li>
                <li>Stop hot stocks: <span className="text-bearish font-mono">-15%</span></li>
                <li>Trailing stop: <span className="text-warning font-mono">23%</span></li>
                <li>Time stop: 60 días</li>
              </ul>
            </div>
          </div>
        </div>

        <div className="space-y-2">
          <h4 className="text-white font-medium">Las 5 Reglas de Oro del Position Sizing</h4>
          <ol className="space-y-2 text-gray-400 text-xs list-decimal list-inside">
            <li><span className="text-white">Nunca arriesgues más del 2%</span> de tu capital total en una sola operación</li>
            <li><span className="text-white">Máximo 10 posiciones abiertas</span> simultáneamente (diversificación)</li>
            <li><span className="text-white">Máximo 3 posiciones por sector</span> (evitar concentración sectorial)</li>
            <li><span className="text-white">Reduce tamaño en drawdown</span> — si pierdes 5% mensual, reduce al 50%</li>
            <li><span className="text-white">Nunca promedies a la baja</span> — si salta el stop, acepta la pérdida</li>
          </ol>
        </div>
      </div>
    ),
  },
  {
    id: 'glossary',
    icon: '📖',
    title: 'Glosario de Indicadores',
    content: (
      <div className="text-sm text-gray-300">
        <div className="grid grid-cols-2 gap-x-6 gap-y-3 text-xs">
          {[
            { term: 'SMA (Simple Moving Average)', def: 'Media móvil simple. SMA200 = media de los últimos 200 días. Si el precio > SMA200, tendencia alcista.' },
            { term: 'RSI (Relative Strength Index)', def: 'Oscilador 0-100. <30 = sobreventa, >70 = sobrecompra. Período estándar: 14 días.' },
            { term: 'MACD', def: 'Diferencia entre EMA12 y EMA26. Señal: EMA9 del MACD. Cruce al alza = momentum positivo.' },
            { term: 'RVOL (Relative Volume)', def: 'Volumen actual / volumen medio 20 días. >1.5 = volumen significativamente superior al normal.' },
            { term: 'ATR% (Average True Range %)', def: 'Volatilidad: (ATR14 / precio) × 100. Un ATR% alto indica mayor volatilidad diaria.' },
            { term: 'Stochastic RSI', def: 'RSI del RSI. Más sensible que RSI estándar. <20 = sobreventa extrema.' },
            { term: 'ADX (Average Directional Index)', def: 'Fuerza de tendencia. >20 = tendencia activa, >40 = tendencia fuerte, <20 = mercado lateral.' },
            { term: 'ROC (Rate of Change)', def: 'Cambio porcentual del precio en N días. ROC252 = rentabilidad últimos 12 meses.' },
            { term: 'Asimetría de Volatilidad', def: 'Ratio: rebote medio tras caída / caída media. >1.5 = el rebote supera estadísticamente a la caída.' },
            { term: 'Pullback', def: 'Retroceso temporal dentro de una tendencia alcista. Oportunidad de compra si la tendencia principal sigue intacta.' },
            { term: 'Breakout', def: 'Ruptura de un nivel de resistencia con volumen. Confirma continuación de tendencia.' },
            { term: 'Trailing Stop', def: 'Stop dinámico que sube con el precio pero nunca baja. Protege beneficios flotantes.' },
          ].map((item) => (
            <div key={item.term} className="border-b border-border/50 pb-2">
              <span className="text-white font-medium block">{item.term}</span>
              <span className="text-gray-400">{item.def}</span>
            </div>
          ))}
        </div>
      </div>
    ),
  },
]

// ─── Component ──────────────────────────────────────────────

export function FormacionPage() {
  const [expandedSections, setExpandedSections] = useState<Set<string>>(new Set(['signals']))

  const toggleSection = (id: string) => {
    setExpandedSections((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  return (
    <div className="h-full flex flex-col p-3 gap-3 overflow-auto">
      {/* Header */}
      <div className="flex items-center gap-3 shrink-0">
        <h1 className="text-lg font-bold text-white">Formación</h1>
        <span className="text-sm text-gray-500">Documentación y guías de las estrategias</span>
      </div>

      {/* L5: Strategy Summary Cards (replaced non-existent PDF references) */}
      <div className="panel shrink-0">
        <div className="panel-header">
          <span className="flex items-center gap-2">
            <FileText size={14} />
            Resumen de Estrategias
          </span>
        </div>
        <div className="p-4 space-y-3">
          {STRATEGY_SUMMARIES.map((strat) => (
            <div
              key={strat.title}
              className={cn('flex items-start gap-4 p-4 rounded-lg border', strat.color)}
            >
              <div className="w-10 h-10 rounded-lg flex items-center justify-center bg-surface-50 shrink-0">
                {strat.icon}
              </div>
              <div className="flex-1 min-w-0">
                <h3 className="text-sm font-semibold text-white">{strat.title}</h3>
                <p className="text-xs text-gray-500 mt-0.5">{strat.description}</p>
                <ul className="mt-2 space-y-1">
                  {strat.keyPoints.map((point, i) => (
                    <li key={i} className="text-xs text-gray-400 flex items-start gap-1.5">
                      <span className="text-gray-600 mt-0.5">•</span>
                      {point}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Educational Sections — Accordion */}
      <div className="space-y-2">
        {EDUCATION_SECTIONS.map((section) => {
          const isExpanded = expandedSections.has(section.id)
          return (
            <div key={section.id} className="panel">
              <button
                onClick={() => toggleSection(section.id)}
                className="w-full panel-header hover:bg-white/[0.02] transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <span className="text-base">{section.icon}</span>
                  <span className="text-sm text-gray-200">{section.title}</span>
                </span>
                {isExpanded ? (
                  <ChevronDown size={14} className="text-gray-500" />
                ) : (
                  <ChevronRight size={14} className="text-gray-500" />
                )}
              </button>
              {isExpanded && (
                <div className="p-5 border-t border-border animate-fade-in">
                  {section.content}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
