
import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent
} from 'react'
import axios from 'axios'
import {
  Activity,
  ArrowUpRight,
  Bell,
  BrainCircuit,
  BriefcaseBusiness,
  Building2,
  ChevronDown,
  CircleHelp,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Target,
  Wallet,
  X,
  RefreshCw,
  LockKeyhole,
  Eye,
  EyeOff
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from 'recharts'
import { motion } from 'framer-motion'

const FeaturePages = lazy(() => import('./FeaturePages'))

type Item = Record<string, any>

const api = axios.create({ baseURL: '' })

api.interceptors.request.use(config => {
  const token = sessionStorage.getItem('dealmind_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

function rows(value: any): Item[] {
  if (Array.isArray(value)) return value
  if (Array.isArray(value?.items)) return value.items
  if (Array.isArray(value?.results)) return value.results
  if (Array.isArray(value?.data)) return value.data
  if (Array.isArray(value?.data?.items)) return value.data.items
  return []
}

function money(value: any, currency = 'USD') {
  const amount = Number(value || 0)

  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      maximumFractionDigits: 0,
      notation: amount >= 1000000 ? 'compact' : 'standard'
    }).format(amount)
  } catch {
    return `${currency} ${amount.toLocaleString()}`
  }
}

function titleCase(value: any) {
  return String(value || 'Unknown')
    .replace(/[_-]/g, ' ')
    .replace(/\b\w/g, c => c.toUpperCase())
}

function shortDate(value: any) {
  if (!value) return '—'

  const date = new Date(value)

  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric'
    })
}

const stages = [
  'lead',
  'qualification',
  'discovery',
  'proposal',
  'negotiation',
  'won',
  'lost'
]

const chartColors = [
  '#6475e8',
  '#8a78e8',
  '#43a6a0',
  '#e6a44e',
  '#df788b',
  '#5b9d75',
  '#a0a8b8'
]

const navigation = [
  { name: 'Overview', icon: LayoutDashboard },
  { name: 'Pipeline', icon: Target },
  { name: 'Accounts', icon: Building2 },
  { name: 'Intelligence', icon: BrainCircuit },
  { name: 'Conversations', icon: MessageSquare },
  { name: 'Memory', icon: Sparkles },
  { name: 'Analytics', icon: Activity },
  { name: 'Outcomes', icon: BriefcaseBusiness }
]

export default function App() {
  const [token, setToken] = useState(
    sessionStorage.getItem('dealmind_token') || ''
  )

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [tenantId, setTenantId] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loginError, setLoginError] = useState('')
  const [loggingIn, setLoggingIn] = useState(false)

  const [user, setUser] = useState<Item | null>(null)
  const [accounts, setAccounts] = useState<Item[]>([])
  const [opportunities, setOpportunities] = useState<Item[]>([])
  const [contacts, setContacts] = useState<Item[]>([])
  const [interactions, setInteractions] = useState<Item[]>([])

  const [page, setPage] = useState('Overview')
  const [loading, setLoading] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [search, setSearch] = useState('')
  const [mobileOpen, setMobileOpen] = useState(false)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)

  const logout = useCallback(() => {
    sessionStorage.removeItem('dealmind_token')
    setToken('')
    setUser(null)
    setAccounts([])
    setOpportunities([])
    setContacts([])
    setInteractions([])
  }, [])

  const loadWorkspace = useCallback(async () => {
    if (!sessionStorage.getItem('dealmind_token')) return

    setLoading(true)
    setLoadError('')

    try {
      const [me, a, o, c, i] = await Promise.all([
        api.get('/api/v1/auth/me'),
        api.get('/api/v1/accounts'),
        api.get('/api/v1/opportunities'),
        api.get('/api/v1/contacts').catch(() => ({ data: [] })),
        api.get('/api/v1/interactions').catch(() => ({ data: [] }))
      ])

      setUser(me.data?.user || me.data)
      setAccounts(rows(a.data))
      setOpportunities(rows(o.data))
      setContacts(rows(c.data))
      setInteractions(rows(i.data))
      setLastUpdated(new Date())
    } catch (error: any) {
      if (error?.response?.status === 401) {
        logout()
        setLoginError('Your session expired. Please sign in again.')
      } else {
        setLoadError(
          error?.response?.data?.detail ||
          'Unable to load workspace data. Check that the backend is running.'
        )
      }
    } finally {
      setLoading(false)
    }
  }, [logout])

  useEffect(() => {
    if (token) loadWorkspace()
  }, [token, loadWorkspace])

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoggingIn(true)
    setLoginError('')

    try {
      const response = await api.post('/api/v1/auth/login', {
        email,
        password,
        tenant_id: tenantId
      })

      const accessToken = response.data?.access_token

      if (!accessToken) {
        throw new Error('The server did not return an access token.')
      }

      sessionStorage.setItem('dealmind_token', accessToken)
      setPassword('')
      setToken(accessToken)
    } catch (error: any) {
      setLoginError(
        error?.response?.data?.detail ||
        error.message ||
        'Sign-in failed. Verify your credentials and tenant ID.'
      )
    } finally {
      setLoggingIn(false)
    }
  }

  const totalPipeline = opportunities
    .filter(o =>
      !['won', 'lost', 'closed_won', 'closed_lost'].includes(
        String(o.stage || '').toLowerCase()
      )
    )
    .reduce((sum, o) => sum + (Number(o.amount) || 0), 0)

  const openDeals = opportunities.filter(o =>
    !['won', 'lost', 'closed_won', 'closed_lost'].includes(
      String(o.stage || '').toLowerCase()
    )
  )

  const wonDeals = opportunities.filter(o =>
    ['won', 'closed_won'].includes(
      String(o.stage || '').toLowerCase()
    )
  ).length

  const lostDeals = opportunities.filter(o =>
    ['lost', 'closed_lost'].includes(
      String(o.stage || '').toLowerCase()
    )
  ).length

  const decided = wonDeals + lostDeals

  const winRate = decided
    ? Math.round(wonDeals / decided * 100)
    : null

  const pipelineData = useMemo(
    () =>
      stages
        .map(stage => ({
          stage: titleCase(stage),
          deals: opportunities.filter(
            o => String(o.stage || '').toLowerCase() === stage
          ).length,
          value: opportunities
            .filter(o => String(o.stage || '').toLowerCase() === stage)
            .reduce(
              (sum, o) => sum + (Number(o.amount) || 0),
              0
            )
        }))
        .filter(x => x.deals > 0),
    [opportunities]
  )

  const stageMix = useMemo(
    () =>
      pipelineData.map((x, index) => ({
        name: x.stage,
        value: x.value || x.deals,
        color: chartColors[index % chartColors.length]
      })),
    [pipelineData]
  )

  const filteredDeals = useMemo(() => {
    const q = search.toLowerCase().trim()

    return opportunities.filter(o => {
      const account = accounts.find(a => a.id === o.account_id)

      return (
        !q ||
        [o.name, o.stage, account?.name, o.amount].some(
          v => String(v || '').toLowerCase().includes(q)
        )
      )
    })
  }, [opportunities, accounts, search])

  const accountName = (id: any) =>
    accounts.find(a => a.id === id)?.name || 'Unlinked account'

  const displayName =
    user?.full_name ||
    user?.name ||
    user?.email ||
    email ||
    'Workspace user'

  if (!token) {
    return (
      <div className="login-shell">
        <div className="login-decoration decoration-one" />
        <div className="login-decoration decoration-two" />

        <div className="login-brand">
          <div className="brand-mark">
            <BrainCircuit size={25} />
          </div>
          <span>
            DealMind<span className="brand-ai"> AI</span>
          </span>
        </div>

        <motion.div
          className="login-card"
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
        >
          <div className="login-icon">
            <LockKeyhole size={22} />
          </div>

          <div className="eyebrow">
            YOUR SALES INTELLIGENCE WORKSPACE
          </div>

          <h1>Welcome back.</h1>

          <p className="login-subtitle">
            Sign in to turn every customer conversation into actionable intelligence.
          </p>

          <form onSubmit={login} className="login-form">
            <label>Email address</label>

            <input
              type="email"
              value={email}
              onChange={e => setEmail(e.target.value)}
              placeholder="you@company.com"
              required
            />

            <label>Password</label>

            <div className="password-wrap">
              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="Enter your password"
                required
              />

              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPassword(!showPassword)}
                aria-label="Toggle password visibility"
              >
                {showPassword
                  ? <EyeOff size={17} />
                  : <Eye size={17} />}
              </button>
            </div>

            <label>Tenant ID</label>

            <input
              value={tenantId}
              onChange={e => setTenantId(e.target.value)}
              placeholder="Your workspace tenant UUID"
              required
            />

            {loginError && (
              <div className="login-error">{loginError}</div>
            )}

            <button
              className="login-submit"
              type="submit"
              disabled={loggingIn}
            >
              {loggingIn
                ? 'Authenticating…'
                : 'Sign in to workspace'}
              <span>→</span>
            </button>
          </form>

          <div className="login-security">
            <ShieldCheck size={15} />
            Protected with authenticated, tenant-scoped access
          </div>
        </motion.div>

        <div className="login-footer">
          DEALMIND AI <span>·</span> SALES INTELLIGENCE PLATFORM
        </div>
      </div>
    )
  }

  return (
    <div className="app-shell">
      {mobileOpen && (
        <div
          className="mobile-scrim"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
        <div className="sidebar-brand">
          <div className="brand-mark">
            <BrainCircuit size={22} />
          </div>

          <div className="brand-name">
            DealMind<span> AI</span>
            <small>INTELLIGENCE PLATFORM</small>
          </div>

          <button
            className="mobile-close"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X size={19} />
          </button>
        </div>

        <div className="workspace-switch">
          <div className="workspace-avatar">D</div>
          <div>
            <strong>DealMind Workspace</strong>
            <small>Enterprise edition</small>
          </div>
          <ChevronDown size={15} />
        </div>

        <div className="nav-caption">WORKSPACE</div>

        <nav className="side-nav">
          {navigation.map(item => {
            const Icon = item.icon

            return (
              <button
                key={item.name}
                className={`nav-item ${page === item.name ? 'active' : ''}`}
                onClick={() => {
                  setPage(item.name)
                  setMobileOpen(false)
                }}
              >
                <Icon size={18} strokeWidth={1.8} />
                <span>{item.name}</span>
                {item.name === 'Memory' && (
                  <span className="nav-live-dot" />
                )}
              </button>
            )
          })}
        </nav>

        <div className="sidebar-bottom">
          <button
            className="nav-item"
            onClick={() => setPage('Settings')}
          >
            <Settings size={18} />
            <span>Settings</span>
          </button>

          <button
            className="nav-item"
            onClick={() => setPage('Help & support')}
          >
            <CircleHelp size={18} />
            <span>Help & support</span>
          </button>

          <div className="sidebar-user">
            <div className="user-avatar">
              {String(displayName).slice(0, 1).toUpperCase()}
            </div>

            <div className="user-info">
              <strong>{displayName}</strong>
              <small>{user?.role || 'Workspace member'}</small>
            </div>

            <button
              className="logout-btn"
              title="Sign out"
              onClick={logout}
            >
              <LogOut size={17} />
            </button>
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="mobile-menu"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={21} />
            </button>

            <div className="breadcrumb">
              Workspace <span>/</span> <strong>{page}</strong>
            </div>
          </div>

          <div className="topbar-actions">
            <div className="search-box">
              <Search size={16} />

              <input
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Search deals, accounts..."
              />

              <kbd>⌘ K</kbd>
            </div>

            <div className="topbar-divider" />

            <div className="connection-pill">
              <span />
              API connected
            </div>

            <button
              className="icon-button"
              title="Notifications"
            >
              <Bell size={18} />
              <i />
            </button>

            <div className="top-avatar">
              {String(displayName).slice(0, 1).toUpperCase()}
            </div>
          </div>
        </header>

        <div className="content-wrap">
          {loadError && (
            <div className="alert-error">
              <span>{loadError}</span>
              <button onClick={loadWorkspace}>Retry</button>
            </div>
          )}

          <div className="page-heading">
            <div>
              <div className="eyebrow">
                <span className="eyebrow-dot" />
                SALES INTELLIGENCE OVERVIEW
              </div>

              <h1>
                {page === 'Overview'
                  ? 'Sales intelligence, in motion.'
                  : page}
              </h1>

              <p>
                {page === 'Overview'
                  ? 'A clear view of your pipeline, customer relationships, and business momentum.'
                  : `Explore your ${page.toLowerCase()} workspace and connected business data.`}
              </p>
            </div>

            <div className="heading-actions">
              <span className="updated-label">
                {lastUpdated
                  ? `Updated ${lastUpdated.toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit'
                  })}`
                  : 'Live workspace'}
              </span>

              <button
                className="refresh-btn"
                onClick={loadWorkspace}
                disabled={loading}
              >
                <RefreshCw
                  size={15}
                  className={loading ? 'spin' : ''}
                />
                Refresh
              </button>
            </div>
          </div>

          <section className="metric-grid">
            {[
              {
                label: 'Open pipeline',
                value: money(
                  totalPipeline,
                  opportunities[0]?.currency || 'USD'
                ),
                note: `${openDeals.length} active opportunities`,
                icon: Wallet,
                color: 'violet'
              },
              {
                label: 'Active opportunities',
                value: String(openDeals.length),
                note: `${opportunities.length} total records`,
                icon: Target,
                color: 'blue'
              },
              {
                label: 'Customer accounts',
                value: String(accounts.length),
                note: `${contacts.length} connected contacts`,
                icon: Building2,
                color: 'teal'
              },
              {
                label: 'Win rate',
                value: winRate === null ? '—' : `${winRate}%`,
                note: decided
                  ? `${wonDeals} won · ${lostDeals} lost`
                  : 'No decided deals recorded',
                icon: ArrowUpRight,
                color: 'amber'
              }
            ].map((metric, index) => {
              const Icon = metric.icon

              return (
                <motion.div
                  className="metric-card"
                  key={metric.label}
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: index * 0.06 }}
                >
                  <div className="metric-top">
                    <span>{metric.label}</span>

                    <div className={`metric-icon ${metric.color}`}>
                      <Icon size={18} />
                    </div>
                  </div>

                  <div className="metric-value">
                    {loading ? '···' : metric.value}
                  </div>

                  <div className="metric-note">
                    {metric.note}
                  </div>
                </motion.div>
              )
            })}
          </section>

          {page === 'Overview' || page === 'Analytics' ? (
            <>
              <section className="dashboard-grid">
                <div className="panel pipeline-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Pipeline overview</h2>
                      <p>
                        Opportunity distribution across sales stages
                      </p>
                    </div>
                    <span className="panel-tag">LIVE DATA</span>
                  </div>

                  {pipelineData.length ? (
                    <div className="chart-area">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={pipelineData}
                          margin={{
                            top: 10,
                            right: 8,
                            left: -20,
                            bottom: 0
                          }}
                        >
                          <CartesianGrid
                            stroke="#edf0f5"
                            vertical={false}
                          />

                          <XAxis
                            dataKey="stage"
                            axisLine={false}
                            tickLine={false}
                            tick={{
                              fill: '#8992a5',
                              fontSize: 11
                            }}
                          />

                          <YAxis
                            allowDecimals={false}
                            axisLine={false}
                            tickLine={false}
                            tick={{
                              fill: '#8992a5',
                              fontSize: 11
                            }}
                          />

                          <Tooltip
                            cursor={{ fill: '#f5f6fb' }}
                            contentStyle={{
                              border: '1px solid #e9ecf2',
                              borderRadius: 10,
                              boxShadow: '0 8px 30px #202a4512'
                            }}
                          />

                          <Bar
                            dataKey="deals"
                            name="Opportunities"
                            radius={[5, 5, 0, 0]}
                            barSize={35}
                          >
                            {pipelineData.map((entry, index) => (
                              <Cell
                                key={entry.stage}
                                fill={
                                  chartColors[
                                  index % chartColors.length
                                  ]
                                }
                              />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <div className="empty-chart">
                      <Target size={25} />
                      <strong>No pipeline data yet</strong>
                      <span>
                        Create opportunities to see your sales-stage distribution.
                      </span>
                    </div>
                  )}

                  <div className="panel-foot">
                    <span>
                      <i className="foot-dot" />
                      {opportunities.length} opportunities synced
                    </span>
                    <span>Source: CRM API</span>
                  </div>
                </div>

                <div className="panel stage-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Pipeline composition</h2>
                      <p>Value by opportunity stage</p>
                    </div>

                    <button
                      className="more-button"
                      onClick={() => setPage('Pipeline')}
                    >
                      View all ↗
                    </button>
                  </div>

                  {stageMix.length ? (
                    <>
                      <div className="donut-wrap">
                        <ResponsiveContainer width="100%" height="100%">
                          <PieChart>
                            <Pie
                              data={stageMix}
                              dataKey="value"
                              nameKey="name"
                              innerRadius={65}
                              outerRadius={91}
                              paddingAngle={3}
                              stroke="none"
                            >
                              {stageMix.map(entry => (
                                <Cell
                                  key={entry.name}
                                  fill={entry.color}
                                />
                              ))}
                            </Pie>

                            <Tooltip
                              formatter={(value: any) => [
                                typeof value === 'number'
                                  ? value.toLocaleString()
                                  : value,
                                'Value / count'
                              ]}
                            />
                          </PieChart>
                        </ResponsiveContainer>

                        <div className="donut-center">
                          <strong>{opportunities.length}</strong>
                          <span>DEALS</span>
                        </div>
                      </div>

                      <div className="stage-legend">
                        {stageMix.slice(0, 5).map(item => (
                          <div key={item.name}>
                            <span>
                              <i style={{ background: item.color }} />
                              {item.name}
                            </span>
                            <strong>
                              {item.value.toLocaleString()}
                            </strong>
                          </div>
                        ))}
                      </div>
                    </>
                  ) : (
                    <div className="empty-chart">
                      <Activity size={25} />
                      <strong>Waiting for pipeline activity</strong>
                      <span>
                        Stage composition appears when opportunities are available.
                      </span>
                    </div>
                  )}
                </div>
              </section>

              <section className="lower-grid">
                <div className="panel deals-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Recent opportunities</h2>
                      <p>Your latest active deal records</p>
                    </div>

                    <button
                      className="more-button"
                      onClick={() => setPage('Pipeline')}
                    >
                      All opportunities ↗
                    </button>
                  </div>

                  {filteredDeals.length ? (
                    <div className="table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>OPPORTUNITY</th>
                            <th>ACCOUNT</th>
                            <th>STAGE</th>
                            <th>DEAL VALUE</th>
                            <th>UPDATED</th>
                          </tr>
                        </thead>

                        <tbody>
                          {filteredDeals.slice(0, 7).map((deal, index) => (
                            <tr key={deal.id || index}>
                              <td>
                                <div className="deal-name">
                                  <span className="deal-symbol">
                                    {String(
                                      deal.name || 'D'
                                    ).slice(0, 1).toUpperCase()}
                                  </span>
                                  <strong>
                                    {deal.name || 'Untitled opportunity'}
                                  </strong>
                                </div>
                              </td>

                              <td>
                                {accountName(deal.account_id)}
                              </td>

                              <td>
                                <span
                                  className={`stage-badge stage-${String(
                                    deal.stage || 'unknown'
                                  ).toLowerCase().replace(/[^a-z]/g, '')}`}
                                >
                                  {titleCase(deal.stage)}
                                </span>
                              </td>

                              <td className="amount-cell">
                                {money(
                                  deal.amount,
                                  deal.currency || 'USD'
                                )}
                              </td>

                              <td className="date-cell">
                                {shortDate(
                                  deal.updated_at || deal.created_at
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="empty-table">
                      <BriefcaseBusiness size={25} />
                      <strong>
                        {search
                          ? 'No matching opportunities'
                          : 'No opportunities found'}
                      </strong>
                      <span>
                        {search
                          ? 'Try another search term.'
                          : 'Your connected opportunities will appear here once available.'}
                      </span>
                    </div>
                  )}
                </div>

                <div className="panel intelligence-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Intelligence engine</h2>
                      <p>Connected platform capabilities</p>
                    </div>

                    <div className="ai-status">
                      <span />
                      ACTIVE
                    </div>
                  </div>

                  <div className="intelligence-hero">
                    <div className="intelligence-symbol">
                      <BrainCircuit size={24} />
                    </div>

                    <div>
                      <strong>Context that compounds.</strong>
                      <p>
                        DealMind connects customer evidence with historical deal knowledge.
                      </p>
                    </div>
                  </div>

                  <div className="capability-list">
                    <div>
                      <span className="cap-icon">
                        <FileText size={16} />
                      </span>

                      <div>
                        <strong>Conversation evidence</strong>
                        <small>
                          {interactions.length} interactions available
                        </small>
                      </div>

                      <span className="cap-check">Connected</span>
                    </div>

                    <div>
                      <span className="cap-icon">
                        <Sparkles size={16} />
                      </span>

                      <div>
                        <strong>Historical memory</strong>
                        <small>Hindsight integration</small>
                      </div>

                      <span className="cap-check">Connected</span>
                    </div>

                    <div>
                      <span className="cap-icon">
                        <ShieldCheck size={16} />
                      </span>

                      <div>
                        <strong>Tenant security</strong>
                        <small>Authenticated workspace</small>
                      </div>

                      <span className="cap-check">Protected</span>
                    </div>
                  </div>

                  <button
                    className="intelligence-link"
                    onClick={() => setPage('Memory')}
                  >
                    Explore memory intelligence
                    <span>→</span>
                  </button>
                </div>
              </section>
            </>
          ) : page === 'Pipeline' ||
            page === 'Accounts' ||
            page === 'Conversations' ? (
            <section className="panel full-panel">
              <div className="panel-heading">
                <div>
                  <h2>
                    {page === 'Pipeline'
                      ? 'Opportunity pipeline'
                      : page === 'Accounts'
                        ? 'Customer accounts'
                        : 'Conversation activity'}
                  </h2>

                  <p>
                    Live records retrieved from your DealMind API
                  </p>
                </div>

                <span className="panel-tag">LIVE DATA</span>
              </div>

              {page === 'Pipeline' ? (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>OPPORTUNITY</th>
                        <th>ACCOUNT</th>
                        <th>STAGE</th>
                        <th>VALUE</th>
                        <th>CREATED</th>
                      </tr>
                    </thead>

                    <tbody>
                      {filteredDeals.map((d, i) => (
                        <tr key={d.id || i}>
                          <td>
                            <strong>{d.name || 'Untitled'}</strong>
                          </td>
                          <td>{accountName(d.account_id)}</td>
                          <td>
                            <span className="stage-badge">
                              {titleCase(d.stage)}
                            </span>
                          </td>
                          <td className="amount-cell">
                            {money(d.amount, d.currency)}
                          </td>
                          <td>{shortDate(d.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : page === 'Accounts' ? (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>ACCOUNT</th>
                        <th>INDUSTRY</th>
                        <th>WEBSITE</th>
                        <th>CREATED</th>
                      </tr>
                    </thead>

                    <tbody>
                      {accounts.map((a, i) => (
                        <tr key={a.id || i}>
                          <td>
                            <strong>{a.name || 'Unnamed account'}</strong>
                          </td>
                          <td>{a.industry || '—'}</td>
                          <td>{a.website || '—'}</td>
                          <td>{shortDate(a.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>INTERACTION</th>
                        <th>TYPE</th>
                        <th>ACCOUNT / DEAL</th>
                        <th>DATE</th>
                      </tr>
                    </thead>

                    <tbody>
                      {interactions.map((i, index) => (
                        <tr key={i.id || index}>
                          <td>
                            <strong>
                              {i.title ||
                                i.subject ||
                                i.source_reference ||
                                'Customer interaction'}
                            </strong>
                          </td>
                          <td>
                            {titleCase(
                              i.interaction_type || i.type
                            )}
                          </td>
                          <td>{accountName(i.account_id)}</td>
                          <td>{shortDate(i.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {(
                (page === 'Pipeline' && !filteredDeals.length) ||
                (page === 'Accounts' && !accounts.length) ||
                (page === 'Conversations' && !interactions.length)
              ) && (
                  <div className="empty-table">
                    <Search size={25} />
                    <strong>No records available</strong>
                    <span>
                      There are currently no matching records returned by the API.
                    </span>
                  </div>
                )}
            </section>
          ) : (
            <Suspense
              fallback={
                <div className="panel full-panel">
                  <div className="empty-table">
                    <RefreshCw size={22} className="spin" />
                    <strong>Loading DealMind workspace...</strong>
                    <span>Preparing the selected feature.</span>
                  </div>
                </div>
              }
            >
              <FeaturePages
                page={page}
                opportunities={opportunities}
                accounts={accounts}
                user={user}
                onLogout={logout}
              />
            </Suspense>
          )}

          <footer className="page-footer">
            <span>
              © 2026 DealMind AI <i>·</i> Intelligent revenue operations
            </span>

            <span>
              <span className="footer-status" />
              All systems operational
            </span>
          </footer>
        </div>
      </main>
    </div>
  )
}
