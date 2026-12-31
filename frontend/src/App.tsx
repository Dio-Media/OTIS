import { useEffect, useState } from 'react'
import './App.css'
import TradingChart from './TradingChart'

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
    | 'Valid'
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

type CollectionRecord = {
  collectionId: string
  source: string
  quoteCount: number
  startedAt: string
  latestAt: string
}

type CollectionHistoryResponse = {
  count: number
  collections: CollectionRecord[]
}

type StoredQuote = {
  contractSymbol: string
  timestamp: string
  bid: number | null
  ask: number | null
  lastPrice: number | null
  volume: number | null
  openInterest: number | null
  impliedVolatility: number | null
  quoteQuality: string | null
  source: string
  collectionId: string | null
}

type LatestQuotesResponse = {
  symbol: string
  count: number
  quotes: StoredQuote[]
}

function getQuoteAge(timestamp: string): string {
  const recordedAt = new Date(timestamp).getTime()
  const now = Date.now()

  if (!Number.isFinite(recordedAt)) {
    return 'Unknown'
  }

  const ageSeconds = Math.max(0, Math.floor((now - recordedAt) / 1000))

  if (ageSeconds < 60) {
    return `${ageSeconds}s ago`
  }

  const ageMinutes = Math.floor(ageSeconds / 60)

  if (ageMinutes < 60) {
    return `${ageMinutes}m ago`
  }

  const ageHours = Math.floor(ageMinutes / 60)

  if (ageHours < 24) {
    return `${ageHours}h ago`
  }

  const ageDays = Math.floor(ageHours / 24)

  return `${ageDays}d ago`
}

function formatOptionContract(contractSymbol: string): string {
  const match = contractSymbol.match(
    /^(.+)(\d{2})(\d{2})(\d{2})([CP])(\d{8})$/
  )

  if (!match) return contractSymbol

  const [, ticker, yy, mm, dd, type, strikeRaw] = match

  const expiration = new Date(
    Date.UTC(2000 + Number(yy), Number(mm) - 1, Number(dd))
  )

  const strike = Number(strikeRaw) / 1000

  const date = expiration.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  })

  return `${ticker} $${strike.toLocaleString()} ${
    type === 'C' ? 'Call' : 'Put'
  } · ${date}`
}

function App() {
  const [symbol, setSymbol] = useState('SPY')
  const [chartSymbol, setChartSymbol] = useState('SPY')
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

  const [collections, setCollections] = useState<CollectionRecord[]>([])
  const [collectionsLoading, setCollectionsLoading] = useState(false)
  const [collectionsError, setCollectionsError] = useState('')

  const [storedQuotes, setStoredQuotes] = useState<StoredQuote[]>([])
  const [storedQuotesLoading, setStoredQuotesLoading] = useState(false)
  const [storedQuotesError, setStoredQuotesError] = useState('')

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
      setChartSymbol(market.symbol)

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
        return (
          contract.strike !== null &&
          Math.abs(contract.strike - marketData.price) <= strikeDistance &&
          contract.volume !== null &&
          contract.volume >= minVolume &&
          contract.openInterest !== null &&
          contract.openInterest >= minOpenInterest &&
          (!validQuotesOnly ||
            contract.quality?.quoteQuality === 'Potentially Usable')
        )
      })
      .sort((a, b) => a.strike! - b.strike!)
  : []

  const loadCollections = async () => {
  setCollectionsLoading(true)
  setCollectionsError('')

  try {
    const response = await fetch(
      `${API}/api/history/collections?limit=50`
    )

    if (!response.ok) {
      throw new Error('Unable to retrieve collection history.')
    }

    const data: CollectionHistoryResponse = await response.json()
    setCollections(data.collections)
  } catch (err) {
    setCollectionsError(
      err instanceof Error ? err.message : 'Unexpected error'
    )
  } finally {
    setCollectionsLoading(false)
  }
}

const loadStoredQuotes = async () => {
  const ticker = symbol.trim().toUpperCase()

  if (!/^[A-Z0-9.^=-]{1,20}$/.test(ticker)) {
    setStoredQuotesError('Enter a valid ticker symbol.')
    return
  }

  setStoredQuotesLoading(true)
  setStoredQuotesError('')
  setStoredQuotes([])

  try {
    const response = await fetch(
      `${API}/api/history/options/${encodeURIComponent(ticker)}/latest?limit=50`
    )

    if (!response.ok) {
      throw new Error('Unable to retrieve stored quotes.')
    }

    const data: LatestQuotesResponse = await response.json()
    setStoredQuotes(data.quotes)
  } catch (err) {
    setStoredQuotesError(
      err instanceof Error ? err.message : 'Unexpected error'
    )
  } finally {
    setStoredQuotesLoading(false)
  }
}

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
        
        <TradingChart symbol={chartSymbol} />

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
                          const quality = contract.quality?.quoteQuality ?? 'Missing'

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
        <section className="options-panel">
            <h2>Latest Stored Options Quotes</h2>

            <p>
              Most recently recorded options quotes from PostgreSQL.
              These are historical snapshots, not live prices.
            </p>

            <button
              onClick={loadStoredQuotes}
              disabled={storedQuotesLoading}
            >
              {storedQuotesLoading ? 'Loading...' : 'Load Stored Quotes'}
            </button>

            {storedQuotesError && (
              <p role="alert" style={{ color: '#f87171' }}>
                {storedQuotesError}
              </p>
            )}

            {storedQuotes.length > 0 && (
              <div className="options-table-wrapper">
                <table className="options-table">
                  <thead>
                    <tr>
                      <th>Contract</th>
                      <th>Last</th>
                      <th>Bid</th>
                      <th>Ask</th>
                      <th>Volume</th>
                      <th>Quality</th>
                      <th>Recorded</th>
                      <th>Age</th>
                    </tr>
                  </thead>

                  <tbody>
                    {storedQuotes.map((quote, index) => (
                      <tr key={`${quote.contractSymbol}-${quote.timestamp}-${index}`}>
                        <td>{formatOptionContract(quote.contractSymbol)}</td>
                        <td>{quote.lastPrice == null ? 'N/A' : `$${quote.lastPrice.toFixed(2)}`}</td>
                        <td>{quote.bid == null ? 'N/A' : `$${quote.bid.toFixed(2)}`}</td>
                        <td>{quote.ask == null ? 'N/A' : `$${quote.ask.toFixed(2)}`}</td>
                        <td>{quote.volume?.toLocaleString() ?? 'N/A'}</td>
                        <td>
                          <span
                            className={`quote-quality ${
                              quote.quoteQuality?.toLowerCase().replace(/\s+/g, '-') ?? 'missing'
                            }`}
                          >
                            {quote.quoteQuality ?? 'Unknown'}
                          </span>
                        </td>
                        <td>
                          {new Date(quote.timestamp).toLocaleString()}
                        </td>
                        <td>
                          {getQuoteAge(quote.timestamp)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {!storedQuotesLoading &&
              storedQuotes.length === 0 &&
              !storedQuotesError && (
                <p>No stored quotes loaded yet.</p>
              )}
          </section>
        <section className="options-panel">
          <h2>Market Data History</h2>

          <p>
            Review previously collected market data.
            Historical records are not live market quotes.
          </p>

          <button
            onClick={loadCollections}
            disabled={collectionsLoading}
          >
            {collectionsLoading ? 'Refreshing...' : 'Refresh History'}
          </button>

          {collectionsError && (
            <p role="alert" style={{ color: '#f87171' }}>
              {collectionsError}
            </p>
          )}

          {collections.length > 0 && (
            <div className="options-table-wrapper">
              <table className="options-table">
                <thead>
                  <tr>
                    <th>Data Provider</th>
                    <th>Records</th>
                    <th>Last Updated</th>
                    <th>Status</th>
                  </tr>
                </thead>

                <tbody>
                  {collections.map((collection) => (
                    <tr key={collection.collectionId}>
                      <td>{collection.source}</td>

                      <td>{collection.quoteCount.toLocaleString()}</td>

                      <td>
                        {new Date(collection.latestAt).toLocaleString(
                          undefined,
                          {
                            dateStyle: 'medium',
                            timeStyle: 'short',
                          }
                        )}
                      </td>

                      <td>
                        <span className="history-status">
                          Stored
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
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