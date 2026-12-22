import { useEffect, useState } from 'react'
import './App.css'

const API = 'http://127.0.0.1:8000'

type MarketData = {
  symbol: string
  price: number
  open: number
  high: number
  low: number
  volume: number
  date: string
  currency: string
  source: string
  interval: string
}

type OptionContract = {
  contractSymbol: string
  strike: number | null
  lastPrice: number | null
  bid: number | null
  ask: number | null
  volume: number | null
  openInterest: number | null
  impliedVolatility: number | null
  inTheMoney: boolean | null

  quality: {
  contractSymbol: string
  quoteQuality:
    | 'Missing'
    | 'Invalid'
    | 'Wide Spread'
    | 'Potentially Usable'
    spreadPercent: number | null
    quoteReason: string
    warnings: string[]
    eligibleForStrategy: boolean
  }
}

type OptionChain = {
  symbol: string
  expiration: string
  calls: OptionContract[]
  puts: OptionContract[]
  source: string
}

type QuoteQuality =
  | 'Missing'
  | 'Invalid'
  | 'Wide Spread'
  | 'Potentially Usable'

function classifyQuote(contract: OptionContract): QuoteQuality {
  const { bid, ask } = contract

  // Missing or zero prices cannot establish a usable two-sided quote.
  if (
    bid === null ||
    ask === null ||
    !Number.isFinite(bid) ||
    !Number.isFinite(ask) ||
    bid === 0 ||
    ask === 0
  ) {
    return 'Missing'
  }

  // Reject negative or crossed quotes.
  if (bid < 0 || ask < 0 || ask < bid) {
    return 'Invalid'
  }

  // Calculate relative bid/ask spread.
  const midpoint = (bid + ask) / 2
  const spreadPercent = ((ask - bid) / midpoint) * 100

  // Initial screening threshold: 10%.
  if (spreadPercent > 10) {
    return 'Wide Spread'
  }

  return 'Potentially Usable'
}

function App() {
  const [symbol, setSymbol] = useState('SPY')
  const [backendStatus, setBackendStatus] = useState('Checking...')
  const [marketData, setMarketData] = useState<MarketData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [expirations, setExpirations] = useState<string[]>([])
  const [expiration, setExpiration] = useState('')
  const [optionType, setOptionType] = useState<'calls' | 'puts'>('calls')
  const [chain, setChain] = useState<OptionChain | null>(null)
  const [optionsLoading, setOptionsLoading] = useState(false)
  const [optionsError, setOptionsError] = useState('')
  const [strikeDistance, setStrikeDistance] = useState(10)
  const [minVolume, setMinVolume] = useState(0)
  const [minOpenInterest, setMinOpenInterest] = useState(0)
  const [validQuotesOnly, setValidQuotesOnly] = useState(false)




  useEffect(() => {
    const checkBackend = async () => {
      try {
        const response = await fetch(`${API}/api/health`)
        if (!response.ok) throw new Error('Backend unavailable')
        const data = await response.json()
        setBackendStatus(data.status === 'healthy' ? 'Online' : 'Unhealthy')
      } catch {
        setBackendStatus('Offline')
      }
    }

    checkBackend()
    const interval = setInterval(checkBackend, 10000)
    return () => clearInterval(interval)
  }, [])

  const analyzeSymbol = async () => {
    const ticker = symbol.trim().toUpperCase()

    if (!/^[A-Z0-9.^=-]{1,20}$/.test(ticker)) {
      setError('Enter a valid ticker symbol.')
      return
    }

    setLoading(true)
    setError('')
    setMarketData(null)
    setExpirations([])
    setExpiration('')
    setChain(null)
    setOptionsError('')

    try {
      const [marketResponse, expirationResponse] = await Promise.all([
        fetch(`${API}/api/market/${encodeURIComponent(ticker)}`),
        fetch(`${API}/api/options/${encodeURIComponent(ticker)}/expirations`)
      ])

      if (!marketResponse.ok) {
        throw new Error('Unable to retrieve market data.')
      }

      const market: MarketData = await marketResponse.json()
      setMarketData(market)

      if (expirationResponse.ok) {
        const expirationData = await expirationResponse.json()
        const dates: string[] = expirationData.expirations
        setExpirations(dates)
        setExpiration(dates[0] ?? '')
      } else {
        setOptionsError('No option expirations available for this ticker.')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unexpected error')
    } finally {
      setLoading(false)
    }
  }

  const loadOptionsChain = async () => {
    if (!expiration || !marketData) return

    setOptionsLoading(true)
    setOptionsError('')
    setChain(null)

    try {
      const response = await fetch(
        `${API}/api/options/${encodeURIComponent(marketData.symbol)}/chain?expiration=${encodeURIComponent(expiration)}`
      )

      if (!response.ok) {
        throw new Error('Unable to retrieve options chain.')
      }

      const data: OptionChain = await response.json()
      setChain(data)
    } catch (err) {
      setOptionsError(
        err instanceof Error ? err.message : 'Unexpected error'
      )
    } finally {
      setOptionsLoading(false)
    }
  }

  const contracts = chain ? chain[optionType] : []

const nearMoneyContracts = marketData
  ? [...contracts]
      .filter((contract) => {
        const quality = classifyQuote(contract)

        return (
          contract.strike !== null &&
          Math.abs(contract.strike - marketData.price) <= strikeDistance &&
          contract.volume !== null &&
          contract.volume >= minVolume &&
          contract.openInterest !== null &&
          contract.openInterest >= minOpenInterest &&
          (!validQuotesOnly || quality === 'Potentially Usable')
        )
      })
      .sort((a, b) => a.strike! - b.strike!)
  : []

  return (
    <div className="dashboard">
      <header>
        <h1>OTIS Trading Terminal</h1>
        <p>Options Trading Intelligence System</p>
      </header>

      <main>
        <section>
          <h2>Market Scanner</h2>

          <label htmlFor="symbol">Ticker Symbol</label>
          <input
            id="symbol"
            value={symbol}
            onChange={(e) => setSymbol(e.target.value.toUpperCase())}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !loading) analyzeSymbol()
            }}
          />

          <button onClick={analyzeSymbol} disabled={loading}>
            {loading ? 'Loading...' : 'Analyze'}
          </button>

          {error && <p role="alert" style={{ color: '#f87171' }}>{error}</p>}

          {marketData && (
            <div className="market-results">
              <h3>{marketData.symbol} Market Data</h3>
              <p>Close: ${marketData.price.toFixed(2)}</p>
              <p>Open: ${marketData.open.toFixed(2)}</p>
              <p>High: ${marketData.high.toFixed(2)}</p>
              <p>Low: ${marketData.low.toFixed(2)}</p>
              <p>Volume: {marketData.volume.toLocaleString()}</p>
              <p>Trading Date: {marketData.date.slice(0, 10)}</p>
              <p>Currency: {marketData.currency}</p>
              <p>Source: {marketData.source}</p>
            </div>
          )}
        </section>

        <section>
          <h2>Trading Modules</h2>
          <ul>
            <li>Market Data</li>
            <li>Options Chain</li>
            <li>Strategy Builder</li>
            <li>Backtesting Engine</li>
            <li>AI Analysis</li>
          </ul>
        </section>

        <section className="options-panel">
          <h2>Options Chain</h2>

          {!marketData && <p>Analyze a ticker to load expirations.</p>}

          {marketData && (
            <>
              <label htmlFor="expiration">Expiration Date</label>
              <select
                id="expiration"
                value={expiration}
                onChange={(e) => {
                  setExpiration(e.target.value)
                  setChain(null)
                }}
              >
                {expirations.map((date) => (
                  <option key={date} value={date}>{date}</option>
                ))}
              </select>
              <div className="strike-filter">
                  <label htmlFor="strikeDistance">
                    Strike Distance: ±${strikeDistance}
                  </label>

                  <input
                    id="strikeDistance"
                    type="range"
                    min="1"
                    max="100"
                    step="1"
                    value={strikeDistance}
                    onChange={(e) =>
                      setStrikeDistance(Number(e.target.value))
                    }
                  />
              </div>
              <div className="volume-filter">
                <label htmlFor="minVolume">
                  Minimum Trading Volume
                </label>

                <input
                  id="minVolume"
                  type="number"
                  min="0"
                  step="100"
                  value={minVolume}
                  onChange={(e) => {
                    const value = Number(e.target.value)

                    if (Number.isFinite(value)) {
                      setMinVolume(Math.max(0, Math.floor(value)))
                    }
                  }}
                />
              </div>
              <div className="oi-filter">
                <label htmlFor="minOpenInterest">
                  Minimum Open Interest
                </label>

                <input
                  id="minOpenInterest"
                  type="number"
                  min="0"
                  step="100"
                  value={minOpenInterest}
                  onChange={(e) => {
                    const value = Number(e.target.value)

                    if (Number.isFinite(value)) {
                      setMinOpenInterest(Math.max(0, Math.floor(value)))
                    }
                  }}
                />
              </div>
              <div className="quote-filter">
                <label htmlFor="validQuotesOnly">
                  <input
                    id="validQuotesOnly"
                    type="checkbox"
                    checked={validQuotesOnly}
                    onChange={(e) => setValidQuotesOnly(e.target.checked)}
                  />
                  Valid Quotes Only
                </label>
              </div>
              <div className="option-controls">
                <button
                  onClick={() => setOptionType('calls')}
                  aria-pressed={optionType === 'calls'}
                >
                  Calls
                </button>
                <button
                  onClick={() => setOptionType('puts')}
                  aria-pressed={optionType === 'puts'}
                >
                  Puts
                </button>
                <button
                  onClick={loadOptionsChain}
                  disabled={optionsLoading || !expiration}
                >
                  {optionsLoading ? 'Loading...' : 'Load Chain'}
                </button>
              </div>
              {optionsError && (
                <p role="alert" style={{ color: '#f87171' }}>
                  {optionsError}
                </p>
              )}

              {chain && (
                <>
                  <p>
                    {chain.symbol} | {chain.expiration} |
                    {' '}{optionType.toUpperCase()}
                  </p>
                  <p>
                    Showing strikes within ±${strikeDistance} of the last daily close
                    (${marketData.price.toFixed(2)}).
                  </p>

                  <div className="options-table-wrapper">
                    <table className="options-table">
                      <thead>
                        <tr>
                          <th>Strike</th>
                          <th>Last</th>
                          <th>Bid</th>
                          <th>Ask</th>
                          <th>Volume</th>
                          <th>OI</th>
                          <th>IV</th>
                          <th>Quote</th>
                        </tr>
                      </thead>
                      {nearMoneyContracts.length === 0 && (
                      <tbody>
                        <tr>
                          <td colSpan={8} style={{ textAlign: 'center', padding: '25px' }}>
                            No contracts match the selected filters.
                          </td>
                        </tr>
                      </tbody>
                    )}
                        {nearMoneyContracts.length > 0 && <tbody>
                        {nearMoneyContracts.map((contract) => {
                          const quality = classifyQuote(contract)

                          const money = (value: number | null) =>
                            value === null ? 'N/A' : `$${value.toFixed(2)}`

                          const count = (value: number | null) =>
                            value === null ? 'N/A' : value.toLocaleString()

                          return (
                            <tr key={contract.contractSymbol}>
                              <td>{money(contract.strike)}</td>
                              <td>{money(contract.lastPrice)}</td>
                              <td>{money(contract.bid)}</td>
                              <td>{money(contract.ask)}</td>
                              <td>{count(contract.volume)}</td>
                              <td>{count(contract.openInterest)}</td>
                              <td>
                                {contract.impliedVolatility === null
                                  ? 'N/A'
                                  : `${(contract.impliedVolatility * 100).toFixed(2)}%`}
                              </td>
                              <td>
                                <span
                                  className={`quote-quality ${quality
                                    .toLowerCase()
                                    .replace(/\s+/g, '-')}`}
                                >
                                  {quality}
                                </span>
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>}
                    </table>
                  </div>
                </>
              )}
            </>
          )}
        </section>

        <section>
          <h2>System Status</h2>
          <p>Frontend: Online</p>
          <p>Backend: {backendStatus}</p>
          <p>Market Data: {marketData ? 'Loaded' : 'Not Loaded'}</p>
        </section>
      </main>
    </div>
  )
}

export default App