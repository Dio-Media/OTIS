import { useEffect, useRef, useState } from 'react'
import {
  createChart,
  CandlestickSeries,
  ColorType,
} from 'lightweight-charts'

const RANGES = {
  '1D': { period: '1d', interval: '5m' },
  '5D': { period: '5d', interval: '15m' },
  '1M': { period: '1mo', interval: '1h' },
  '6M': { period: '6mo', interval: '1d' },
  '1Y': { period: '1y', interval: '1d' },
} as const

type Range = keyof typeof RANGES

function TradingChart({ symbol }: { symbol: string }) {
    const chartContainerRef = useRef<HTMLDivElement>(null)
    const [range, setRange] = useState<Range>('6M')
    const { period, interval } = RANGES[range]
    const intraday = interval !== '1d'

  useEffect(() => {
    const container = chartContainerRef.current

    if (!container) return

    const chart = createChart(container, {
      width: container.clientWidth,
      height: 450,

      layout: {
        background: {
          type: ColorType.Solid,
          color: '#0f172a',
        },
        textColor: '#cbd5e1',
      },

      grid: {
        vertLines: {
          color: '#1e293b',
        },
        horzLines: {
          color: '#1e293b',
        },
      },

      rightPriceScale: {
        borderColor: '#334155',
      },

      timeScale: {
        borderColor: '#334155',
        timeVisible: intraday,
      },
    })

        if (intraday) {
      const toNY = (time: number, options: Intl.DateTimeFormatOptions) =>
        new Date(time * 1000).toLocaleString('en-US', {
          timeZone: 'America/New_York',
          ...options,
        })

      chart.applyOptions({
        localization: {
          timeFormatter: (time) =>
            toNY(time as number, {
              month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
            }),
        },
        timeScale: {
          tickMarkFormatter: (time, type) =>
            toNY(
              time as number,
              type < 3
                ? { month: 'short', day: 'numeric' }
                : { hour: '2-digit', minute: '2-digit' },
            ),
        },
      })
    }

    const candleSeries =chart.addSeries(CandlestickSeries, {
      upColor: '#22c55e',
      downColor: '#ef4444',
      borderVisible: false,
      wickUpColor: '#22c55e',
      wickDownColor: '#ef4444',
    })

        const controller = new AbortController()

        let fitted = false

    const loadCandles = () => {
      fetch(`http://127.0.0.1:8000/api/market/${encodeURIComponent(symbol)}/candles?period=${period}&interval=${interval}`, {
        signal: controller.signal,
      })
        .then((response) => {
          if (!response.ok) {
            throw new Error(`Request failed: ${response.status}`)
          }
          return response.json()
        })
        .then((data) => {
          candleSeries.setData(data.candles)

          // Fit only once, so refreshing doesn't reset your zoom
          if (!fitted) {
            chart.timeScale().fitContent()
            fitted = true
          }
        })
        .catch((error) => {
          if (error.name !== 'AbortError') {
            console.error('Could not load candles:', error)
          }
        })
    }

    loadCandles()
    const refreshTimer = window.setInterval(loadCandles, 30000)

    const resizeObserver = new ResizeObserver(() => {
      chart.applyOptions({
        width: container.clientWidth,
      })
    })

    resizeObserver.observe(container)

    return () => {
        controller.abort()
        resizeObserver.disconnect()
        chart.remove()
        window.clearInterval(refreshTimer)
    }
    }, [symbol, period, interval, intraday])

  return (
    <section className="options-panel">
        <h2>OTIS Trading Chart: {symbol}</h2>
            <div className="option-controls">
                {(Object.keys(RANGES) as Range[]).map((key) => (
                <button
                    key={key}
                    onClick={() => setRange(key)}
                    aria-pressed={range === key}
                >
                    {key}
                </button>
                ))}
            </div>


      <div
        ref={chartContainerRef}
        style={{
          width: '100%',
          height: '450px',
        }}
      />
    </section>
  )
}

export default TradingChart