
import { useEffect, useMemo, useState } from 'react'
import {
  Activity, BrainCircuit, CircleHelp, Database,
  FileSearch, Lightbulb, LockKeyhole, ShieldCheck,
  Sparkles, Target, TrendingUp, AlertCircle, Clock3,
  ChevronDown, CalendarDays, FileText,
} from 'lucide-react'
import axios from 'axios'

type Item = Record<string, any>
type Availability = 'available' | 'empty' | 'unknown'

const api = axios.create({ baseURL: '' })

api.interceptors.request.use(config => {
  const token = sessionStorage.getItem('dealmind_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

function getRows(value: any): Item[] {
  if (Array.isArray(value)) return value
  if (Array.isArray(value?.items)) return value.items
  if (Array.isArray(value?.results)) return value.results
  if (Array.isArray(value?.data)) return value.data
  if (Array.isArray(value?.data?.items)) return value.data.items
  return []
}

function pretty(value: any) {
  return String(value ?? 'Not available').replace(/[_-]/g, ' ')
}

function humanizeKey(key: string) {
  return key
    .replace(/([A-Z])/g, ' $1')
    .replace(/[_-]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\b\w/g, char => char.toUpperCase())
}

function isRecord(value: any): value is Item {
  return value !== null &&
    typeof value === 'object' &&
    !Array.isArray(value)
}

function isTechnicalKey(key: string) {
  return /^(id|uuid|tenant_id|user_id|opportunity_id|interaction_id|created_at|updated_at|timestamp|trace|trace_id|debug|raw_response|raw_output|metadata|internal_metadata|document_id|chunk_id|source_fact_ids|thoughts_tokens|cached_tokens|input_tokens|output_tokens|total_tokens)$/i.test(key)
}

function isMetricKey(key: string) {
  return /(count|total|retained|submitted|matched|retrieved|eligible|confidence|score|percentage|duration|latency)/i.test(key)
}

function formatMetricLabel(key: string) {
  return humanizeKey(key)
}

function Button({ children, onClick, disabled = false }: any) {
  return (
    <button onClick={onClick} disabled={disabled} style={{
      border: 0, borderRadius: 9, padding: '11px 15px',
      background: disabled ? '#aeb5c5' : '#6259d9',
      color: 'white', fontWeight: 650,
      cursor: disabled ? 'not-allowed' : 'pointer',
      display: 'inline-flex', alignItems: 'center', gap: 8
    }}>{children}</button>
  )
}

function Panel({ children, style = {} }: any) {
  return (
    <div style={{
      background: '#fff', border: '1px solid #e9ecf3',
      borderRadius: 15, padding: 22, minWidth: 0, ...style
    }}>{children}</div>
  )
}

function Field({ label, children }: any) {
  return (
    <label style={{
      display: 'grid', gap: 7, color: '#596276',
      fontSize: 13, fontWeight: 650
    }}>
      {label}{children}
    </label>
  )
}

const inputStyle: React.CSSProperties = {
  width: '100%', boxSizing: 'border-box',
  border: '1px solid #dfe3ec', borderRadius: 9,
  padding: '11px 12px', background: '#fff',
  color: '#20283a', outlineColor: '#766be5', font: 'inherit'
}

function Select({ value, onChange, children }: any) {
  return (
    <select value={value} onChange={e => onChange(e.target.value)}
      style={inputStyle}>
      {children}
    </select>
  )
}

/* ------------------------------------------------------------------
   Generic API result renderer - retained for non-Memory pages
   ------------------------------------------------------------------ */

function ResultText({ value }: { value: any }) {
  if (value === null || value === undefined || value === '') {
    return <span style={{ color: '#98a2b3' }}>Not available</span>
  }

  if (typeof value === 'boolean') {
    return (
      <span style={{
        color: value ? '#18794e' : '#667085',
        fontWeight: 650
      }}>
        {value ? 'Yes' : 'No'}
      </span>
    )
  }

  if (typeof value === 'number') {
    return <span>{value.toLocaleString()}</span>
  }

  if (typeof value === 'string') {
    return (
      <span style={{
        whiteSpace: 'pre-wrap',
        overflowWrap: 'anywhere',
        lineHeight: 1.7
      }}>
        {value}
      </span>
    )
  }

  return <span>{String(value)}</span>
}

function ResultMetric({ label, value }: {
  label: string
  value: any
}) {
  if (value === null || value === undefined) return null

  return (
    <div style={{
      background: '#f8f9fd',
      border: '1px solid #edf0f6',
      borderRadius: 11,
      padding: '13px 15px',
      minWidth: 0
    }}>
      <div style={{
        color: '#8992a5',
        fontSize: 10,
        fontWeight: 750,
        textTransform: 'uppercase',
        letterSpacing: '.07em',
        marginBottom: 7
      }}>
        {formatMetricLabel(label)}
      </div>
      <div style={{
        color: '#273247',
        fontSize: 21,
        fontWeight: 750,
        overflowWrap: 'anywhere'
      }}>
        {typeof value === 'number'
          ? value.toLocaleString()
          : String(value)}
      </div>
    </div>
  )
}

function ResultObjectCard({
  item,
  index
}: {
  item: Item
  index: number
}) {
  const entries = Object.entries(item).filter(
    ([key, value]) =>
      !isTechnicalKey(key) &&
      value !== null &&
      value !== undefined &&
      value !== ''
  )

  const titleKey = [
    'title', 'name', 'category', 'type', 'subject',
    'topic', 'label', 'fact', 'memory'
  ].find(key => item[key] !== undefined && item[key] !== null)

  const title = titleKey ? String(item[titleKey]) : `Finding ${index + 1}`

  const descriptionKey = [
    'content', 'text', 'description', 'summary',
    'observation', 'statement', 'quote', 'reason'
  ].find(key => item[key] !== undefined && item[key] !== null)

  const description = descriptionKey ? item[descriptionKey] : null
  const hiddenKeys = new Set([titleKey, descriptionKey])
  const remaining = entries.filter(([key]) => !hiddenKeys.has(key))

  return (
    <div style={{
      border: '1px solid #e8ebf2',
      background: '#fff',
      borderRadius: 12,
      padding: 16,
      display: 'grid',
      gap: 12,
      minWidth: 0
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'flex-start',
        gap: 10
      }}>
        <div style={{
          width: 29,
          height: 29,
          borderRadius: 9,
          display: 'grid',
          placeItems: 'center',
          background: '#eeedff',
          color: '#6259d9',
          flexShrink: 0,
          fontSize: 12,
          fontWeight: 750
        }}>
          {index + 1}
        </div>

        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{
            fontSize: 13,
            fontWeight: 750,
            color: '#30394c',
            overflowWrap: 'anywhere'
          }}>
            {title}
          </div>

          {description !== null && (
            <div style={{
              marginTop: 7,
              fontSize: 13,
              color: '#566176',
              lineHeight: 1.7
            }}>
              <ResultText value={description} />
            </div>
          )}
        </div>
      </div>

      {remaining.length > 0 && (
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit,minmax(130px,1fr))',
          gap: 11,
          paddingTop: 11,
          borderTop: '1px solid #f0f1f5'
        }}>
          {remaining.map(([key, value]) => (
            <div key={key} style={{ minWidth: 0 }}>
              <div style={{
                fontSize: 10,
                color: '#8992a5',
                fontWeight: 750,
                textTransform: 'uppercase',
                marginBottom: 4
              }}>
                {humanizeKey(key)}
              </div>
              <div style={{
                fontSize: 12,
                color: '#485267',
                overflowWrap: 'anywhere'
              }}>
                <ResultText value={value} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function ResultContent({ value }: { value: any }) {
  if (value === null || value === undefined) {
    return (
      <div style={{ color: '#8992a5', fontSize: 13 }}>
        No information was supplied by the service.
      </div>
    )
  }

  if (typeof value === 'string' ||
    typeof value === 'number' ||
    typeof value === 'boolean') {
    return (
      <div style={{
        fontSize: 13,
        color: '#485267',
        lineHeight: 1.75,
        overflowWrap: 'anywhere'
      }}>
        <ResultText value={value} />
      </div>
    )
  }

  if (Array.isArray(value)) {
    if (!value.length) {
      return (
        <div style={{
          border: '1px dashed #dfe3ec',
          borderRadius: 10,
          padding: 16,
          color: '#8992a5',
          fontSize: 13
        }}>
          No matching records were returned.
        </div>
      )
    }

    return (
      <div style={{ display: 'grid', gap: 10 }}>
        {value.map((item, index) => (
          isRecord(item)
            ? <ResultObjectCard key={item.id || index} item={item} index={index} />
            : (
              <div key={index} style={{
                border: '1px solid #e8ebf2',
                borderRadius: 10,
                padding: 13,
                fontSize: 13,
                color: '#485267',
                background: '#fff'
              }}>
                <ResultText value={item} />
              </div>
            )
        ))}
      </div>
    )
  }

  if (isRecord(value)) {
    const entries = Object.entries(value).filter(
      ([key]) => !isTechnicalKey(key)
    )

    const metricEntries = entries.filter(
      ([key, item]) =>
        isMetricKey(key) &&
        (typeof item === 'number' || typeof item === 'string')
    )

    const textEntries = entries.filter(
      ([key, item]) =>
        typeof item === 'string' &&
        !isMetricKey(key) &&
        item.trim().length > 80
    )

    const arrayEntries = entries.filter(
      ([, item]) => Array.isArray(item)
    )

    const objectEntries = entries.filter(
      ([, item]) => isRecord(item)
    )

    const otherEntries = entries.filter(
      ([key]) =>
        !isMetricKey(key) &&
        !textEntries.some(([k]) => k === key) &&
        !arrayEntries.some(([k]) => k === key) &&
        !objectEntries.some(([k]) => k === key)
    )

    return (
      <div style={{ display: 'grid', gap: 17 }}>
        {metricEntries.length > 0 && (
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit,minmax(135px,1fr))',
            gap: 10
          }}>
            {metricEntries.map(([key, item]) => (
              <ResultMetric key={key} label={key} value={item} />
            ))}
          </div>
        )}

        {textEntries.map(([key, item]) => (
          <div key={key} style={{
            background: '#f8f9fd',
            border: '1px solid #edf0f6',
            borderRadius: 11,
            padding: 16
          }}>
            <div style={{
              color: '#7569d9',
              fontSize: 10,
              fontWeight: 800,
              textTransform: 'uppercase',
              letterSpacing: '.07em',
              marginBottom: 8
            }}>
              {humanizeKey(key)}
            </div>
            <div style={{
              fontSize: 13,
              color: '#3f4a5f',
              lineHeight: 1.8,
              whiteSpace: 'pre-wrap',
              overflowWrap: 'anywhere'
            }}>
              {item}
            </div>
          </div>
        ))}

        {arrayEntries.map(([key, item]) => (
          <div key={key}>
            <h4 style={{
              color: '#30394c',
              fontSize: 13,
              margin: '0 0 10px'
            }}>
              {humanizeKey(key)}
              <span style={{
                color: '#98a2b3',
                fontWeight: 500,
                marginLeft: 7
              }}>
                {item.length}
              </span>
            </h4>
            <ResultContent value={item} />
          </div>
        ))}

        {objectEntries.map(([key, item]) => (
          <div key={key}>
            <h4 style={{
              color: '#30394c',
              fontSize: 13,
              margin: '0 0 10px'
            }}>
              {humanizeKey(key)}
            </h4>
            <div style={{
              border: '1px solid #edf0f5',
              borderRadius: 10,
              padding: 14
            }}>
              <ResultContent value={item} />
            </div>
          </div>
        ))}

        {otherEntries.length > 0 && (
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))',
            gap: 12
          }}>
            {otherEntries.map(([key, item]) => (
              <div key={key} style={{
                border: '1px solid #edf0f5',
                borderRadius: 10,
                padding: 12,
                minWidth: 0
              }}>
                <div style={{
                  color: '#8992a5',
                  fontSize: 10,
                  fontWeight: 750,
                  textTransform: 'uppercase',
                  marginBottom: 6
                }}>
                  {humanizeKey(key)}
                </div>
                <div style={{
                  color: '#485267',
                  fontSize: 12,
                  overflowWrap: 'anywhere'
                }}>
                  <ResultText value={item} />
                </div>
              </div>
            ))}
          </div>
        )}

        {entries.length === 0 && (
          <div style={{ color: '#8992a5', fontSize: 13 }}>
            No displayable information was returned.
          </div>
        )}
      </div>
    )
  }

  return <ResultText value={String(value)} />
}

function Result({ value, title = 'AI analysis', subtitle }: {
  value: any
  title?: string
  subtitle?: string
}) {
  if (value === null || value === undefined) return null

  return (
    <div style={{
      border: '1px solid #e5e8f0',
      borderRadius: 13,
      overflow: 'hidden',
      background: '#fff',
      minWidth: 0
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: 10,
        padding: '14px 16px',
        background: '#fafaff',
        borderBottom: '1px solid #edf0f5'
      }}>
        <div style={{
          width: 32,
          height: 32,
          borderRadius: 10,
          display: 'grid',
          placeItems: 'center',
          color: '#6259d9',
          background: '#eeedff'
        }}>
          <Sparkles size={17} />
        </div>
        <div style={{ minWidth: 0 }}>
          <div style={{
            color: '#30394c',
            fontWeight: 750,
            fontSize: 13
          }}>
            {title}
          </div>
          {subtitle && (
            <div style={{
              color: '#8992a5',
              fontSize: 11,
              marginTop: 3
            }}>
              {subtitle}
            </div>
          )}
        </div>
      </div>

      <div style={{ padding: 16 }}>
        <ResultContent value={value} />
      </div>

      {isRecord(value) && (
        <details style={{
          borderTop: '1px solid #edf0f5',
          padding: '11px 16px',
          background: '#fafbfc'
        }}>
          <summary style={{
            cursor: 'pointer',
            fontSize: 11,
            fontWeight: 650,
            color: '#7b8497'
          }}>
            <ChevronDown size={14} style={{
              display: 'inline',
              verticalAlign: 'middle',
              marginRight: 5
            }} />
            Technical response details
          </summary>
          <pre style={{
            marginTop: 12,
            padding: 12,
            borderRadius: 8,
            background: '#f1f3f7',
            fontSize: 10,
            whiteSpace: 'pre-wrap',
            overflowWrap: 'anywhere',
            color: '#475467'
          }}>
            {JSON.stringify(value, null, 2)}
          </pre>
        </details>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------
   Professional Memory Intelligence components
   ------------------------------------------------------------------ */

function memoryObject(value: any): Item {
  return isRecord(value) ? value : {}
}

function memoryArray(value: any): any[] {
  return Array.isArray(value) ? value : []
}

function memoryFirst(item: Item, keys: string[], fallback = ''): string {
  for (const key of keys) {
    const value = item[key]
    if (typeof value === 'string' && value.trim()) return value
    if (typeof value === 'number') return String(value)
  }
  return fallback
}

function memoryNormalize(value: string) {
  return value
    .toLowerCase()
    .replace(/^unverified hindsight context:\s*/i, '')
    .replace(/^the customer stated that\s*/i, 'customer ')
    .replace(/^the customer stated:\s*/i, '')
    .replace(/[“”"]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function memoryUnique(items: any[], getText: (item: any) => string) {
  const seen = new Set<string>()

  return items.filter(item => {
    const text = getText(item)
    const key = memoryNormalize(text)
    if (!key || seen.has(key)) return false
    seen.add(key)
    return true
  })
}

function MemoryBadge({
  children,
  tone = 'neutral'
}: {
  children: React.ReactNode
  tone?: 'success' | 'warning' | 'info' | 'neutral'
}) {
  const tones = {
    success: { color: '#18794e', bg: '#eaf8f0' },
    warning: { color: '#946200', bg: '#fff5df' },
    info: { color: '#5145cd', bg: '#eeedff' },
    neutral: { color: '#667085', bg: '#f0f2f6' }
  }
  const style = tones[tone]

  return (
    <span style={{
      display: 'inline-flex',
      alignItems: 'center',
      borderRadius: 20,
      padding: '5px 9px',
      background: style.bg,
      color: style.color,
      fontSize: 10,
      fontWeight: 750,
      lineHeight: 1.3
    }}>
      {children}
    </span>
  )
}

function MemorySection({
  title,
  description,
  icon: Icon,
  children,
  count
}: {
  title: string
  description?: string
  icon: any
  children: React.ReactNode
  count?: number
}) {
  return (
    <section style={{
      border: '1px solid #e8ebf2',
      borderRadius: 13,
      padding: 17,
      background: '#fff',
      minWidth: 0
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 12,
        marginBottom: 13
      }}>
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: 9,
          minWidth: 0
        }}>
          <div style={{
            width: 32,
            height: 32,
            borderRadius: 9,
            display: 'grid',
            placeItems: 'center',
            background: '#f0efff',
            color: '#6259d9',
            flexShrink: 0
          }}>
            <Icon size={17} />
          </div>
          <div style={{ minWidth: 0 }}>
            <h4 style={{
              margin: 0,
              color: '#273247',
              fontSize: 14,
              fontWeight: 750
            }}>{title}</h4>
            {description && (
              <div style={{
                color: '#8992a5',
                fontSize: 11,
                marginTop: 3
              }}>{description}</div>
            )}
          </div>
        </div>

        {count !== undefined && (
          <span style={{
            borderRadius: 20,
            padding: '4px 8px',
            background: '#f3f4f8',
            color: '#667085',
            fontSize: 11,
            fontWeight: 750
          }}>{count}</span>
        )}
      </div>
      {children}
    </section>
  )
}

function MemoryFinding({
  item,
  index,
  type
}: {
  item: Item
  index: number
  type: 'verified' | 'inference' | 'recommendation'
}) {
  const title = memoryFirst(item, [
    'requirement', 'milestone', 'commitment', 'risk',
    'action', 'question', 'finding', 'title', 'name'
  ], `Finding ${index + 1}`)

  const description = memoryFirst(item, [
    'business_impact', 'impact', 'rationale',
    'description', 'summary', 'reason'
  ])

  const quoteValue =
    item.supporting_evidence_quotes ??
    item.matched_source_quotations ??
    item.evidence_quotes ??
    []

  const quotes = memoryArray(quoteValue).filter(
    quote => typeof quote === 'string' && quote.trim()
  )

  const status = memoryFirst(item, [
    'claim_support_status', 'evidence_status', 'claim_type'
  ])

  const priority = memoryFirst(item, ['priority'])

  const tone =
    type === 'verified' ? 'success' :
      type === 'inference' ? 'warning' : 'info'

  const label =
    type === 'verified' ? 'Source quotation · Review interpretation' :
      type === 'inference' ? 'Inference · Needs review' :
        'AI recommendation'

  return (
    <div style={{
      border: '1px solid #edf0f5',
      borderRadius: 10,
      padding: 13,
      background: '#fff',
      display: 'grid',
      gap: 9
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'flex-start',
        justifyContent: 'space-between',
        gap: 10
      }}>
        <div style={{
          display: 'flex',
          gap: 9,
          minWidth: 0
        }}>
          <span style={{
            width: 23,
            height: 23,
            flexShrink: 0,
            borderRadius: 7,
            display: 'grid',
            placeItems: 'center',
            background: '#f2f3f8',
            color: '#667085',
            fontSize: 10,
            fontWeight: 750
          }}>{index + 1}</span>
          <div style={{
            color: '#30394c',
            fontSize: 13,
            fontWeight: 700,
            lineHeight: 1.5
          }}>{title}</div>
        </div>
        <MemoryBadge tone={tone}>{label}</MemoryBadge>
      </div>

      {description && (
        <p style={{
          margin: 0,
          color: '#667085',
          fontSize: 12,
          lineHeight: 1.65
        }}>{description}</p>
      )}

      {priority && (
        <div>
          <MemoryBadge tone={priority.toLowerCase() === 'high' ? 'warning' : 'neutral'}>
            {priority} priority · AI assigned
          </MemoryBadge>
        </div>
      )}

      {quotes.length > 0 && (
        <details style={{
          borderTop: '1px solid #f0f1f5',
          paddingTop: 9
        }}>
          <summary style={{
            cursor: 'pointer',
            color: '#6259d9',
            fontSize: 11,
            fontWeight: 700
          }}>
            View supporting source quotation{quotes.length > 1 ? 's' : ''}
          </summary>
          <div style={{
            display: 'grid',
            gap: 7,
            marginTop: 9
          }}>
            {quotes.map((quote, quoteIndex) => (
              <blockquote key={quoteIndex} style={{
                margin: 0,
                padding: '9px 11px',
                borderLeft: '3px solid #a59cf0',
                background: '#f8f8ff',
                color: '#485267',
                fontSize: 12,
                lineHeight: 1.6
              }}>
                “{quote}”
              </blockquote>
            ))}
          </div>
        </details>
      )}

      {status && (
        <div style={{
          color: '#98a2b3',
          fontSize: 10
        }}>
          Evidence classification: {humanizeKey(status)}
        </div>
      )}
    </div>
  )
}

function MemoryRecallView({ value }: { value: any }) {
  const root = memoryObject(value)

  const rawResults = memoryArray(
    root.results ??
    root.memories ??
    root.items ??
    root.data?.results
  )

  const rawSourceFacts = memoryArray(
    root.source_facts ??
    root.sourceFacts ??
    root.source_fact_results
  )

  const sourceFacts = memoryUnique(
    rawSourceFacts,
    item => memoryFirst(memoryObject(item), [
      'text', 'content', 'fact', 'statement', 'memory'
    ])
  )

  const resultFacts = memoryUnique(
    rawResults.filter(item => {
      const record = memoryObject(item)
      const kind = memoryFirst(record, ['type', 'memory_type'])
      const tags = memoryArray(record.tags).map(String)
      return kind === 'world' ||
        tags.includes('verified-evidence') ||
        tags.includes('interaction-evidence')
    }),
    item => memoryFirst(memoryObject(item), [
      'text', 'content', 'fact', 'statement', 'memory'
    ])
  )

  const primaryFacts = sourceFacts.length ? sourceFacts : resultFacts

  const budget = primaryFacts.find(item => {
    const text = memoryFirst(memoryObject(item), [
      'text', 'content', 'fact', 'statement'
    ])
    return /budget|usd|\$|price/i.test(text)
  })

  const requirements = primaryFacts.filter(item => {
    const text = memoryFirst(memoryObject(item), [
      'text', 'content', 'fact', 'statement'
    ])
    return /require|integration|documentation|proposal|feature/i.test(text) &&
      !/budget/i.test(text)
  })

  const decisionCriteria = primaryFacts.find(item => {
    const text = memoryFirst(memoryObject(item), [
      'text', 'content', 'fact', 'statement'
    ])
    return /decision depends|decision criteria|security.*accuracy/i.test(text)
  })

  const timeline = primaryFacts.find(item => {
    const text = memoryFirst(memoryObject(item), [
      'text', 'content', 'fact', 'statement'
    ])
    return /demonstration|demo|next week|timeline/i.test(text)
  })

  const interest = primaryFacts.find(item => {
    const text = memoryFirst(memoryObject(item), [
      'text', 'content', 'fact', 'statement'
    ])
    return /interested/i.test(text)
  })

  const displayFact = (item: any) =>
    memoryFirst(memoryObject(item), [
      'text', 'content', 'fact', 'statement', 'memory'
    ], 'No fact description supplied.')

  const dateLabel = (item: any) => {
    const record = memoryObject(item)
    const date = record.occurred_start || record.mentioned_at
    if (!date) return ''
    const parsed = new Date(date)
    return Number.isNaN(parsed.getTime())
      ? ''
      : parsed.toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      })
  }

  return (
    <div style={{ display: 'grid', gap: 14 }}>
      <div style={{
        border: '1px solid #e5e1ff',
        background: 'linear-gradient(135deg,#f4f2ff,#fafaff)',
        borderRadius: 13,
        padding: 18
      }}>
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          color: '#6259d9',
          fontSize: 10,
          fontWeight: 800,
          letterSpacing: '.08em',
          textTransform: 'uppercase'
        }}>
          <Database size={15} />
          Historical deal knowledge
        </div>
        <h3 style={{
          margin: '10px 0 5px',
          color: '#273247',
          fontSize: 18
        }}>
          Retrieved opportunity facts
        </h3>
        <p style={{
          margin: 0,
          color: '#667085',
          fontSize: 12,
          lineHeight: 1.7
        }}>
          A consolidated view of relevant source-backed information retrieved from historical memory. Duplicate memory representations are grouped together.
        </p>
        <div style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 7,
          marginTop: 13
        }}>
          <MemoryBadge tone="success">
            {primaryFacts.length} distinct source facts
          </MemoryBadge>
          <MemoryBadge tone="info">
            {root.result_count ?? rawResults.length} retrieved records
          </MemoryBadge>
        </div>
      </div>

      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit,minmax(155px,1fr))',
        gap: 11
      }}>
        <div style={{
          border: '1px solid #e8ebf2',
          borderRadius: 11,
          padding: 14,
          background: '#fff'
        }}>
          <div style={{
            color: '#8992a5',
            fontSize: 10,
            fontWeight: 750,
            textTransform: 'uppercase'
          }}>Budget reference</div>
          <div style={{
            marginTop: 8,
            color: '#273247',
            fontSize: 17,
            fontWeight: 800
          }}>
            {budget
              ? (displayFact(budget).match(/(?:USD|\$)\s?[\d,]+|[\d,]+\s?USD/i)?.[0] || 'Recorded')
              : 'Not found'}
          </div>
          <div style={{
            color: '#8992a5',
            fontSize: 10,
            marginTop: 5
          }}>From retrieved source evidence</div>
        </div>

        <div style={{
          border: '1px solid #e8ebf2',
          borderRadius: 11,
          padding: 14,
          background: '#fff'
        }}>
          <div style={{
            color: '#8992a5',
            fontSize: 10,
            fontWeight: 750,
            textTransform: 'uppercase'
          }}>Requirements</div>
          <div style={{
            marginTop: 8,
            color: '#273247',
            fontSize: 21,
            fontWeight: 800
          }}>{requirements.length}</div>
          <div style={{
            color: '#8992a5',
            fontSize: 10,
            marginTop: 5
          }}>Distinct relevant findings</div>
        </div>

        <div style={{
          border: '1px solid #e8ebf2',
          borderRadius: 11,
          padding: 14,
          background: '#fff'
        }}>
          <div style={{
            color: '#8992a5',
            fontSize: 10,
            fontWeight: 750,
            textTransform: 'uppercase'
          }}>Decision criteria</div>
          <div style={{
            marginTop: 8,
            color: '#273247',
            fontSize: 14,
            fontWeight: 750
          }}>{decisionCriteria ? 'Available' : 'Not found'}</div>
          <div style={{
            color: '#8992a5',
            fontSize: 10,
            marginTop: 5
          }}>Customer-stated criteria</div>
        </div>

        <div style={{
          border: '1px solid #e8ebf2',
          borderRadius: 11,
          padding: 14,
          background: '#fff'
        }}>
          <div style={{
            color: '#8992a5',
            fontSize: 10,
            fontWeight: 750,
            textTransform: 'uppercase'
          }}>Next milestone</div>
          <div style={{
            marginTop: 8,
            color: '#273247',
            fontSize: 14,
            fontWeight: 750
          }}>{timeline ? 'Demo requested' : 'Not found'}</div>
          <div style={{
            color: '#8992a5',
            fontSize: 10,
            marginTop: 5
          }}>From retrieved timeline evidence</div>
        </div>
      </div>

      {budget && (
        <MemorySection
          title="Budget"
          icon={TrendingUp}
          description="Recorded financial information"
        >
          <p style={{
            margin: 0,
            color: '#344054',
            fontSize: 13,
            lineHeight: 1.7
          }}>{displayFact(budget)}</p>
          <div style={{ marginTop: 9 }}>
            <MemoryBadge tone="success">Source-backed memory</MemoryBadge>
          </div>
        </MemorySection>
      )}

      {requirements.length > 0 && (
        <MemorySection
          title="Customer requirements"
          icon={Target}
          count={requirements.length}
          description="Requirements retrieved from source-backed memory"
        >
          <div style={{ display: 'grid', gap: 9 }}>
            {requirements.map((item, index) => (
              <div key={index} style={{
                border: '1px solid #edf0f5',
                borderRadius: 10,
                padding: 13
              }}>
                <div style={{
                  color: '#344054',
                  fontSize: 13,
                  lineHeight: 1.65
                }}>{displayFact(item)}</div>
                <div style={{ marginTop: 8 }}>
                  <MemoryBadge tone="success">Verified source quotation</MemoryBadge>
                </div>
              </div>
            ))}
          </div>
        </MemorySection>
      )}

      {decisionCriteria && (
        <MemorySection
          title="Decision criteria"
          icon={ShieldCheck}
          description="Factors mentioned in the customer conversation"
        >
          <div style={{
            color: '#344054',
            fontSize: 13,
            lineHeight: 1.7
          }}>{displayFact(decisionCriteria)}</div>
          <div style={{ marginTop: 9 }}>
            <MemoryBadge tone="success">Source-backed memory</MemoryBadge>
          </div>
        </MemorySection>
      )}

      {timeline && (
        <MemorySection
          title="Next milestone"
          icon={CalendarDays}
          description="Recorded timeline information"
        >
          <div style={{
            color: '#344054',
            fontSize: 13,
            lineHeight: 1.7
          }}>{displayFact(timeline)}</div>
          {dateLabel(timeline) && (
            <div style={{
              color: '#8992a5',
              fontSize: 11,
              marginTop: 7
            }}>Recorded date: {dateLabel(timeline)}</div>
          )}
          <div style={{ marginTop: 9 }}>
            <MemoryBadge tone="success">Source-backed memory</MemoryBadge>
          </div>
        </MemorySection>
      )}

      {interest && (
        <MemorySection
          title="Customer interest"
          icon={Sparkles}
        >
          <div style={{
            color: '#344054',
            fontSize: 13,
            lineHeight: 1.7
          }}>{displayFact(interest)}</div>
        </MemorySection>
      )}

      <MemorySection
        title="Retrieved source facts"
        icon={FileText}
        count={primaryFacts.length}
        description="Distinct facts retained from the memory retrieval response"
      >
        {primaryFacts.length > 0 ? (
          <div style={{ display: 'grid', gap: 9 }}>
            {primaryFacts.map((item, index) => (
              <details key={index} style={{
                border: '1px solid #edf0f5',
                borderRadius: 9,
                padding: 12
              }}>
                <summary style={{
                  cursor: 'pointer',
                  color: '#344054',
                  fontSize: 12,
                  fontWeight: 650,
                  lineHeight: 1.6
                }}>
                  {displayFact(item)}
                </summary>
                <div style={{
                  marginTop: 10,
                  display: 'flex',
                  flexWrap: 'wrap',
                  gap: 7
                }}>
                  <MemoryBadge tone="success">Source-backed</MemoryBadge>
                  {dateLabel(item) && (
                    <MemoryBadge>{dateLabel(item)}</MemoryBadge>
                  )}
                  {memoryArray(memoryObject(item).tags)
                    .filter(tag => !String(tag).includes('verified-evidence'))
                    .slice(0, 3)
                    .map((tag, tagIndex) => (
                      <MemoryBadge key={tagIndex}>
                        {humanizeKey(String(tag))}
                      </MemoryBadge>
                    ))}
                </div>
              </details>
            ))}
          </div>
        ) : (
          <p style={{
            margin: 0,
            color: '#8992a5',
            fontSize: 12
          }}>
            No source facts were returned for this query.
          </p>
        )}
      </MemorySection>

      <div style={{
        padding: 13,
        background: '#f8f9fc',
        border: '1px solid #edf0f5',
        borderRadius: 10,
        color: '#667085',
        fontSize: 11,
        lineHeight: 1.7
      }}>
        <b style={{ color: '#344054' }}>Evidence note</b>
        <p style={{ margin: '5px 0 0' }}>
          Source-backed memory indicates that information was matched to a stored interaction. It does not independently establish speaker identity, semantic interpretation, or the truth of a business conclusion.
        </p>
      </div>
    </div>
  )
}

function MemoryReflectionView({ value }: { value: any }) {
  const root = memoryObject(value)

  const structured = memoryObject(
    root.structured_output ??
    root.structuredOutput ??
    root.structured ??
    root.analysis ??
    root
  )

  const executiveValue =
    structured.executive_summary ??
    structured.executiveSummary ??
    structured.summary

  const executive = typeof executiveValue === 'string'
    ? executiveValue
    : memoryFirst(memoryObject(executiveValue), [
      'text', 'content', 'summary'
    ])

  const requirements = memoryArray(
    structured.verified_requirements ??
    structured.verifiedRequirements ??
    structured.requirements
  )

  const timeline = memoryArray(
    structured.decision_timeline ??
    structured.decisionTimeline ??
    structured.timeline
  )

  const commitments = memoryArray(
    structured.outstanding_commitments ??
    structured.outstandingCommitments ??
    structured.commitments
  )

  const risks = memoryArray(
    structured.risks_and_objections ??
    structured.risksAndObjections ??
    structured.risks
  )

  const actions = memoryArray(
    structured.recommended_next_actions ??
    structured.recommendedNextActions ??
    structured.recommendations ??
    structured.next_actions
  )

  const uncertainties = memoryArray(
    structured.uncertainties ??
    structured.open_questions ??
    structured.openQuestions
  )

  const sourceSummary = memoryFirst(structured, [
    'source_evidence_summary', 'sourceEvidenceSummary'
  ])

  const validation = memoryObject(
    root.evidence_validation ??
    structured.evidence_validation ??
    structured.evidenceValidation
  )

  const referenceCount =
    validation.reference_count ??
    validation.referenceCount ??
    root.reference_count

  const validCount =
    validation.valid_reference_count ??
    validation.validReferenceCount ??
    root.valid_reference_count

  const invalidCount =
    validation.invalid_reference_count ??
    validation.invalidReferenceCount ??
    root.invalid_reference_count

  const hasStructuredSections =
    requirements.length +
    timeline.length +
    commitments.length +
    risks.length +
    actions.length +
    uncertainties.length > 0

  const rawReflection = memoryFirst(root, [
    'reflection', 'narrative', 'answer', 'content'
  ])

  return (
    <div style={{
      display: 'grid',
      gap: 14,
      minWidth: 0
    }}>
      <div style={{
        borderRadius: 13,
        padding: 18,
        background: 'linear-gradient(135deg,#f4f2ff 0%,#fafaff 100%)',
        border: '1px solid #e5e1ff'
      }}>
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          color: '#6259d9',
          fontSize: 10,
          fontWeight: 800,
          letterSpacing: '.08em',
          textTransform: 'uppercase',
          marginBottom: 9
        }}>
          <Sparkles size={14} />
          Deal intelligence summary
        </div>

        <p style={{
          margin: 0,
          color: '#344054',
          fontSize: 13,
          lineHeight: 1.8,
          whiteSpace: 'pre-wrap'
        }}>
          {executive ||
            (rawReflection
              ? rawReflection.slice(0, 1200)
              : 'The analysis has been generated. Review the findings below.')}
        </p>

        <div style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 7,
          marginTop: 13
        }}>
          <MemoryBadge tone="success">Source-aware analysis</MemoryBadge>
          <MemoryBadge tone="warning">Interpretations require review</MemoryBadge>
        </div>
      </div>

      {sourceSummary && (
        <div style={{
          padding: 13,
          borderRadius: 10,
          background: '#f8f9fc',
          color: '#667085',
          fontSize: 12,
          lineHeight: 1.7
        }}>
          <b style={{ color: '#344054' }}>Source evidence</b>
          <div style={{ marginTop: 5 }}>{sourceSummary}</div>
        </div>
      )}

      {hasStructuredSections ? (
        <>
          {requirements.length > 0 && (
            <MemorySection
              title="Customer requirements"
              icon={Target}
              count={requirements.length}
              description="Needs identified from the available conversation evidence"
            >
              <div style={{ display: 'grid', gap: 9 }}>
                {requirements.map((item, index) => (
                  <MemoryFinding
                    key={index}
                    item={memoryObject(item)}
                    index={index}
                    type="verified"
                  />
                ))}
              </div>
            </MemorySection>
          )}

          {timeline.length > 0 && (
            <MemorySection
              title="Decision timeline"
              icon={Clock3}
              count={timeline.length}
            >
              <div style={{ display: 'grid', gap: 9 }}>
                {timeline.map((item, index) => (
                  <MemoryFinding
                    key={index}
                    item={memoryObject(item)}
                    index={index}
                    type="verified"
                  />
                ))}
              </div>
            </MemorySection>
          )}

          {commitments.length > 0 && (
            <MemorySection
              title="Outstanding commitments"
              icon={Activity}
              count={commitments.length}
              description="Potential follow-through items identified from the conversation"
            >
              <div style={{ display: 'grid', gap: 9 }}>
                {commitments.map((item, index) => (
                  <MemoryFinding
                    key={index}
                    item={memoryObject(item)}
                    index={index}
                    type="inference"
                  />
                ))}
              </div>
            </MemorySection>
          )}

          {risks.length > 0 && (
            <MemorySection
              title="Risks and objections"
              icon={AlertCircle}
              count={risks.length}
            >
              <div style={{ display: 'grid', gap: 9 }}>
                {risks.map((item, index) => (
                  <MemoryFinding
                    key={index}
                    item={memoryObject(item)}
                    index={index}
                    type="inference"
                  />
                ))}
              </div>
            </MemorySection>
          )}

          {actions.length > 0 && (
            <MemorySection
              title="Recommended next actions"
              icon={Lightbulb}
              count={actions.length}
              description="AI-generated suggestions, not confirmed customer commitments"
            >
              <div style={{ display: 'grid', gap: 9 }}>
                {actions.map((item, index) => (
                  <MemoryFinding
                    key={index}
                    item={memoryObject(item)}
                    index={index}
                    type="recommendation"
                  />
                ))}
              </div>
            </MemorySection>
          )}

          {uncertainties.length > 0 && (
            <MemorySection
              title="Open questions"
              icon={CircleHelp}
              count={uncertainties.length}
              description="Information not yet established by the available evidence"
            >
              <div style={{ display: 'grid', gap: 8 }}>
                {uncertainties.map((item, index) => {
                  const question = typeof item === 'string'
                    ? item
                    : memoryFirst(memoryObject(item), [
                      'question', 'title', 'description', 'text'
                    ], 'Unspecified open question')

                  return (
                    <div key={index} style={{
                      padding: 11,
                      borderRadius: 9,
                      background: '#f8f9fc',
                      color: '#485267',
                      fontSize: 12,
                      lineHeight: 1.6
                    }}>
                      {question}
                    </div>
                  )
                })}
              </div>
            </MemorySection>
          )}
        </>
      ) : (
        <div style={{
          border: '1px solid #e8ebf2',
          borderRadius: 12,
          padding: 16,
          color: '#667085',
          fontSize: 12,
          lineHeight: 1.7
        }}>
          The service returned a reflection, but its structured business findings were not available in the expected fields. Check the technical response details before relying on the analysis.
        </div>
      )}

      {(referenceCount !== undefined ||
        validCount !== undefined ||
        invalidCount !== undefined) && (
          <details style={{
            border: '1px solid #e8ebf2',
            borderRadius: 11,
            padding: 13,
            background: '#fafbfc'
          }}>
            <summary style={{
              cursor: 'pointer',
              color: '#667085',
              fontSize: 11,
              fontWeight: 700
            }}>
              Evidence validation details
            </summary>
            <div style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit,minmax(100px,1fr))',
              gap: 9,
              marginTop: 12
            }}>
              {[
                ['References', referenceCount],
                ['Valid', validCount],
                ['Invalid', invalidCount]
              ].map(([label, number]) => (
                <div key={String(label)} style={{
                  background: '#fff',
                  border: '1px solid #edf0f5',
                  borderRadius: 9,
                  padding: 11
                }}>
                  <div style={{
                    color: '#8992a5',
                    fontSize: 10,
                    fontWeight: 700
                  }}>{label}</div>
                  <div style={{
                    color: '#30394c',
                    fontSize: 19,
                    fontWeight: 750,
                    marginTop: 4
                  }}>{number ?? '—'}</div>
                </div>
              ))}
            </div>
          </details>
        )}
    </div>
  )
}

/* ------------------------------------------------------------------
   Shared status and layout
   ------------------------------------------------------------------ */

function Status({ children, good = false }: any) {
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 6,
      borderRadius: 20, padding: '5px 9px', fontSize: 11,
      fontWeight: 700, color: good ? '#18794e' : '#667085',
      background: good ? '#eaf8f0' : '#f0f2f6'
    }}>
      <i style={{
        width: 6, height: 6, borderRadius: '50%',
        background: good ? '#22a06b' : '#98a2b3'
      }} />
      {children}
    </span>
  )
}

export default function FeaturePages({
  page, opportunities, accounts, user, onLogout
}: {
  page: string
  opportunities: Item[]
  accounts: Item[]
  user: Item | null
  onLogout: () => void
}) {
  const [selectedDeal, setSelectedDeal] = useState('')
  const [interactions, setInteractions] = useState<Item[]>([])
  const [selectedInteraction, setSelectedInteraction] = useState('')
  const [evidence, setEvidence] = useState<Item[]>([])

  const [interactionAvailability, setInteractionAvailability] =
    useState<Record<string, Availability>>({})
  const [availabilityLoading, setAvailabilityLoading] = useState(true)
  const [availabilityErrors, setAvailabilityErrors] = useState(0)

  const [recallQuery, setRecallQuery] = useState(
    'What customer requirements, budget, decision criteria and next steps are known for this opportunity?'
  )
  const [reflectQuery, setReflectQuery] = useState(
    'Analyze this opportunity. Identify buying signals, risks, missing information and recommended next actions using available evidence and historical memory.'
  )

  const [recallResult, setRecallResult] = useState<any>(null)
  const [reflectResult, setReflectResult] = useState<any>(null)
  const [syncResult, setSyncResult] = useState<any>(null)

  const [outcome, setOutcome] = useState('won')
  const [origin, setOrigin] = useState('real')
  const [reason, setReason] = useState('')
  const [outcomeDate, setOutcomeDate] = useState(
    new Date().toISOString().slice(0, 16)
  )
  const [outcomeResult, setOutcomeResult] = useState<any>(null)

  const [actionLoading, setActionLoading] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [profile, setProfile] = useState<any>(null)

  useEffect(() => {
    if (!selectedDeal && opportunities.length) {
      setSelectedDeal(String(opportunities[0].id))
    }
  }, [opportunities, selectedDeal])

  useEffect(() => {
    let cancelled = false

    async function checkInteractionAvailability() {
      setAvailabilityLoading(true)
      setAvailabilityErrors(0)
      setInteractionAvailability({})

      const results: Record<string, Availability> = {}
      let failures = 0

      for (let start = 0; start < opportunities.length; start += 5) {
        const batch = opportunities.slice(start, start + 5)

        const checked = await Promise.all(
          batch.map(async opportunity => {
            try {
              const response = await api.get('/api/v1/interactions', {
                params: {
                  opportunity_id: opportunity.id,
                  limit: 1,
                  offset: 0
                }
              })

              return {
                id: String(opportunity.id),
                status: getRows(response.data).length > 0
                  ? 'available' as Availability
                  : 'empty' as Availability
              }
            } catch {
              failures++
              return {
                id: String(opportunity.id),
                status: 'unknown' as Availability
              }
            }
          })
        )

        if (cancelled) return

        checked.forEach(item => {
          results[item.id] = item.status
        })

        setInteractionAvailability({ ...results })
        setAvailabilityErrors(failures)
      }

      if (!cancelled) setAvailabilityLoading(false)
    }

    checkInteractionAvailability()

    return () => {
      cancelled = true
    }
  }, [opportunities])

  useEffect(() => {
    if (!selectedDeal) {
      setInteractions([])
      setSelectedInteraction('')
      setEvidence([])
      return
    }

    let cancelled = false

    setInteractions([])
    setSelectedInteraction('')
    setEvidence([])
    setRecallResult(null)
    setReflectResult(null)
    setSyncResult(null)
    setOutcomeResult(null)
    setMessage('')
    setError('')

    api.get('/api/v1/interactions', {
      params: {
        opportunity_id: selectedDeal,
        limit: 100,
        offset: 0
      }
    }).then(response => {
      if (cancelled) return

      const list = getRows(response.data)
      setInteractions(list)

      if (list.length) {
        setSelectedInteraction(String(list[0].id))
      }
    }).catch(err => {
      if (!cancelled) {
        setError(
          err?.response?.data?.detail ||
          'Unable to load interactions for this opportunity.'
        )
      }
    })

    return () => {
      cancelled = true
    }
  }, [selectedDeal])

  useEffect(() => {
    if (!selectedInteraction) {
      setEvidence([])
      return
    }

    let cancelled = false

    api.get(`/api/v1/interactions/${selectedInteraction}/evidence`)
      .then(response => {
        if (!cancelled) setEvidence(getRows(response.data))
      })
      .catch(() => {
        if (!cancelled) setEvidence([])
      })

    return () => {
      cancelled = true
    }
  }, [selectedInteraction])

  useEffect(() => {
    if (page === 'Settings') {
      api.get('/api/v1/auth/me')
        .then(r => setProfile(r.data?.user || r.data))
        .catch(() => setProfile(user))
    }
  }, [page, user])

  const actionableOpportunities = useMemo(
    () => opportunities.filter(
      opportunity =>
        interactionAvailability[String(opportunity.id)] === 'available'
    ),
    [opportunities, interactionAvailability]
  )

  const selectedOpportunity = useMemo(
    () => opportunities.find(o => String(o.id) === selectedDeal),
    [opportunities, selectedDeal]
  )

  const selectedAccount = accounts.find(
    a => a.id === selectedOpportunity?.account_id
  )

  useEffect(() => {
    if (
      (page !== 'Intelligence' && page !== 'Outcomes') ||
      availabilityLoading
    ) return

    const currentIsEligible = actionableOpportunities.some(
      opportunity => String(opportunity.id) === selectedDeal
    )

    if (!currentIsEligible) {
      setSelectedDeal(
        actionableOpportunities.length
          ? String(actionableOpportunities[0].id)
          : ''
      )
    }
  }, [
    page,
    availabilityLoading,
    actionableOpportunities,
    selectedDeal
  ])

  async function runAction(key: string, action: () => Promise<any>) {
    setActionLoading(key)
    setError('')
    setMessage('')

    try {
      const response = await action()
      return response.data
    } catch (err: any) {
      setError(
        err?.response?.data?.detail ||
        err?.message ||
        'The requested operation failed.'
      )
      return null
    } finally {
      setActionLoading('')
    }
  }

  async function extractEvidence() {
    if (!selectedInteraction || actionLoading) return

    setActionLoading('extract')
    setError('')
    setMessage('')

    try {
      const response = await api.post(
        `/api/v1/interactions/${selectedInteraction}/extract-evidence`
      )

      let rows = getRows(response.data)

      if (!rows.length) {
        const refreshed = await api.get(
          `/api/v1/interactions/${selectedInteraction}/evidence`
        )
        rows = getRows(refreshed.data)
      }

      setEvidence(rows)
      setMessage(
        'Evidence extraction completed. Review the persisted evidence below.'
      )
    } catch (err: any) {
      if (err?.response?.status === 409) {
        try {
          const refreshed = await api.get(
            `/api/v1/interactions/${selectedInteraction}/evidence`
          )

          const rows = getRows(refreshed.data)
          setEvidence(rows)

          setMessage(
            rows.length
              ? 'Existing evidence found. Duplicate extraction was avoided.'
              : 'Extraction conflicted, but no persisted evidence was returned.'
          )
        } catch {
          setError(
            'Extraction conflicted and existing evidence could not be loaded.'
          )
        }
      } else {
        setError(
          err?.response?.data?.detail || 'Evidence extraction failed.'
        )
      }
    } finally {
      setActionLoading('')
    }
  }

  async function syncMemory() {
    if (!selectedInteraction) return

    const data = await runAction('sync', () =>
      api.post(
        `/api/v1/interactions/${selectedInteraction}/memory-sync`
      )
    )

    if (data) {
      setSyncResult(data)
      setMessage('Memory sync operation returned a response.')
    }
  }

  async function recallMemory() {
    if (!selectedDeal || recallQuery.trim().length < 3) return

    setRecallResult(null)

    const data = await runAction('recall', () =>
      api.post(
        `/api/v1/opportunities/${selectedDeal}/memory-recall`,
        { query: recallQuery }
      )
    )

    if (data) setRecallResult(data)
  }

  async function reflectMemory() {
    if (!selectedDeal || reflectQuery.trim().length < 3) return

    setReflectResult(null)

    const data = await runAction('reflect', () =>
      api.post(
        `/api/v1/opportunities/${selectedDeal}/memory-reflect`,
        { query: reflectQuery }
      )
    )

    if (data) setReflectResult(data)
  }

  async function recordOutcome() {
    if (
      !selectedDeal ||
      !selectedInteraction ||
      reason.trim().length < 10
    ) return

    const data = await runAction('outcome', () =>
      api.post(
        `/api/v1/opportunities/${selectedDeal}/outcome`,
        {
          source_interaction_id: selectedInteraction,
          outcome,
          origin,
          reason: reason.trim(),
          outcome_at: new Date(outcomeDate).toISOString()
        }
      )
    )

    if (data) {
      setMessage(
        'Outcome record created. Review its response and verification status below.'
      )
      setReason('')
      setOutcomeResult(data)
    }
  }

  const selectorOpportunities =
    page === 'Memory' ? opportunities : actionableOpportunities

  const dealSelector = (
    <Field label="Select opportunity">
      <Select value={selectedDeal} onChange={setSelectedDeal}>
        <option value="">
          {availabilityLoading && page !== 'Memory'
            ? 'Checking interaction availability…'
            : 'Choose an opportunity'}
        </option>

        {selectorOpportunities.map(o => (
          <option key={o.id} value={o.id}>
            {o.name || o.id}
            {o.learning_origin
              ? ` · ${pretty(o.learning_origin)}`
              : ''}
          </option>
        ))}
      </Select>
    </Field>
  )

  const interactionSelector = (
    <Field label="Source interaction">
      <Select
        value={selectedInteraction}
        onChange={setSelectedInteraction}
      >
        <option value="">Choose an interaction</option>
        {interactions.map(i => (
          <option key={i.id} value={i.id}>
            {i.title ||
              i.subject ||
              i.source_reference ||
              i.interaction_type ||
              i.id}
          </option>
        ))}
      </Select>
    </Field>
  )

  const heading = (
    eyebrow: string,
    title: string,
    description: string,
    icon: any
  ) => {
    const Icon = icon

    return (
      <div style={{
        display: 'flex', gap: 14, alignItems: 'flex-start',
        marginBottom: 22
      }}>
        <div style={{
          width: 48, height: 48, borderRadius: 14,
          background: '#eeedff', color: '#6259d9',
          display: 'grid', placeItems: 'center', flexShrink: 0
        }}>
          <Icon size={24} />
        </div>
        <div>
          <div style={{
            color: '#7569d9', fontSize: 10,
            letterSpacing: 1.5, fontWeight: 800
          }}>{eyebrow}</div>
          <h2 style={{
            margin: '5px 0', color: '#20283a', fontSize: 25
          }}>{title}</h2>
          <p style={{
            margin: 0, color: '#7b8497', fontSize: 13
          }}>{description}</p>
        </div>
      </div>
    )
  }

  const availabilityNotice = (
    <Panel style={{
      marginBottom: 16,
      borderColor: '#f1d6a5',
      background: '#fffbf2'
    }}>
      <b style={{ color: '#946200' }}>
        No opportunities with available interactions
      </b>
      <p style={{
        color: '#7b8497', fontSize: 13, marginBottom: 0
      }}>
        Evidence extraction and outcome recording require a recorded
        source interaction. Opportunities without interactions remain
        accessible in Memory.
        {availabilityErrors > 0 &&
          ` ${availabilityErrors} opportunities could not be checked because of API errors.`}
      </p>
    </Panel>
  )

  if (page === 'Intelligence') return (
    <div>
      {heading(
        'AI DEAL ANALYSIS',
        'Deal Intelligence',
        'Turn customer conversations into structured, traceable sales evidence.',
        BrainCircuit
      )}

      <Panel style={{ marginBottom: 16 }}>
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))',
          gap: 15
        }}>
          {dealSelector}
          {interactionSelector}
        </div>

        {selectedOpportunity && (
          <p style={{
            color: '#737d91', fontSize: 12, marginBottom: 0
          }}>
            Account: <b>{selectedAccount?.name || 'Unlinked account'}</b>
            {' · '}Stage: <b>{pretty(selectedOpportunity.stage)}</b>
            {selectedOpportunity.learning_origin &&
              <> · Origin: <b>{pretty(selectedOpportunity.learning_origin)}</b></>}
          </p>
        )}
      </Panel>

      {!availabilityLoading &&
        actionableOpportunities.length === 0 &&
        availabilityNotice}

      {error && (
        <Panel style={{
          borderColor: '#f1b7b7', color: '#b42318', marginBottom: 14
        }}>{error}</Panel>
      )}

      {message && (
        <Panel style={{
          color: '#18794e', marginBottom: 14
        }}>{message}</Panel>
      )}

      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit,minmax(260px,1fr))',
        gap: 15
      }}>
        <Panel>
          <FileSearch size={21} color="#6259d9" />
          <h3>Evidence extraction</h3>
          <p style={{
            color: '#7b8497', fontSize: 13
          }}>
            Extract customer requirements, budget, decision criteria,
            timelines and other evidence from the selected conversation.
          </p>
          <Button
            onClick={extractEvidence}
            disabled={!selectedInteraction || !!actionLoading}
          >
            {actionLoading === 'extract'
              ? 'Extracting…'
              : 'Extract evidence'}
          </Button>
        </Panel>

        <Panel>
          <Database size={21} color="#269a83" />
          <h3>Hindsight memory sync</h3>
          <p style={{
            color: '#7b8497', fontSize: 13
          }}>
            Submit verified conversation evidence to the connected memory service.
          </p>
          <Button
            onClick={syncMemory}
            disabled={!selectedInteraction || !!actionLoading}
          >
            {actionLoading === 'sync'
              ? 'Syncing…'
              : 'Sync evidence to memory'}
          </Button>

          {syncResult && (
            <div style={{ marginTop: 12 }}>
              <Status good={syncResult.completed === true}>
                {pretty(syncResult.status)}
              </Status>
              <p style={{
                fontSize: 12, color: '#697386'
              }}>
                Retained: {syncResult.retained_evidence_count ?? '—'}
                {' / '}
                {syncResult.submitted_evidence_count ?? '—'}
              </p>
            </div>
          )}
        </Panel>
      </div>

      <Panel style={{ marginTop: 16 }}>
        <div style={{
          display: 'flex', justifyContent: 'space-between',
          gap: 12, flexWrap: 'wrap'
        }}>
          <div>
            <h3 style={{ margin: 0 }}>Extracted customer evidence</h3>
            <p style={{
              color: '#7b8497', fontSize: 12
            }}>
              Records returned by the evidence API for the selected interaction.
            </p>
          </div>
          <Status good={evidence.length > 0}>
            {evidence.length} evidence records
          </Status>
        </div>

        {evidence.length ? (
          <div style={{ display: 'grid', gap: 10 }}>
            {evidence.map((e, i) => (
              <div key={e.id || i} style={{
                border: '1px solid #edf0f5',
                borderRadius: 10, padding: 14
              }}>
                <div style={{
                  display: 'flex', justifyContent: 'space-between',
                  gap: 10, flexWrap: 'wrap'
                }}>
                  <b style={{ color: '#30394c' }}>
                    {pretty(e.category || e.evidence_type || 'Evidence')}
                  </b>
                  <Status good={e.verification === 'exact_quote_match'}>
                    {pretty(e.verification || 'Verification not supplied')}
                  </Status>
                </div>

                <p style={{
                  color: '#485267', fontSize: 13, lineHeight: 1.6
                }}>
                  {e.content || e.text || e.value || e.quote ||
                    e.summary || 'Evidence content not supplied in this response.'}
                </p>

                <div style={{
                  display: 'flex', gap: 14, flexWrap: 'wrap',
                  color: '#8992a5', fontSize: 11
                }}>
                  <span>
                    Confidence: {e.confidence == null
                      ? '—'
                      : `${Math.round(Number(e.confidence) * 100)}%`}
                  </span>
                  <span>
                    Source: {e.source_reference ||
                      e.source_document_id || 'API record'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p style={{
            color: '#8992a5', fontSize: 13
          }}>
            No evidence records loaded. Select an interaction and run evidence extraction.
          </p>
        )}
      </Panel>
    </div>
  )

  if (page === 'Memory') return (
    <div>
      {heading(
        'HINDSIGHT · HISTORICAL LEARNING',
        'Memory Intelligence',
        'Recall relevant deal knowledge and reflect on what it means for the current opportunity.',
        Sparkles
      )}

      <Panel style={{ marginBottom: 16 }}>
        {dealSelector}
        {selectedOpportunity && (
          <p style={{
            color: '#7b8497', fontSize: 12
          }}>
            Selected deal: <b>{selectedOpportunity.name}</b>
            {' · '}{pretty(selectedOpportunity.stage)}
            {selectedOpportunity.learning_origin &&
              <> · Origin: <b>{pretty(selectedOpportunity.learning_origin)}</b></>}
          </p>
        )}
      </Panel>

      {error && (
        <Panel style={{
          color: '#b42318', marginBottom: 14
        }}>{error}</Panel>
      )}

      {message && (
        <Panel style={{
          color: '#18794e', marginBottom: 14
        }}>{message}</Panel>
      )}

      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit,minmax(280px,1fr))',
        gap: 16,
        alignItems: 'start'
      }}>
        <Panel>
          <div style={{
            display: 'flex', gap: 10, alignItems: 'center'
          }}>
            <Database color="#6259d9" />
            <h3>Historical memory recall</h3>
          </div>

          <p style={{
            color: '#7b8497', fontSize: 13, lineHeight: 1.6
          }}>
            Retrieve relevant historical facts and observations connected to this opportunity.
          </p>

          <Field label="Question">
            <textarea
              value={recallQuery}
              onChange={e => setRecallQuery(e.target.value)}
              rows={4}
              style={{ ...inputStyle, resize: 'vertical' }}
            />
          </Field>

          <div style={{ marginTop: 12 }}>
            <Button
              onClick={recallMemory}
              disabled={
                !selectedDeal ||
                recallQuery.trim().length < 3 ||
                !!actionLoading
              }
            >
              {actionLoading === 'recall'
                ? 'Searching memory…'
                : 'Recall historical memory'}
            </Button>
          </div>
        </Panel>

        <Panel>
          <div style={{
            display: 'flex', gap: 10, alignItems: 'center'
          }}>
            <Lightbulb color="#d58c31" />
            <h3>AI memory reflection</h3>
          </div>

          <p style={{
            color: '#7b8497', fontSize: 13, lineHeight: 1.6
          }}>
            Analyze accumulated opportunity memory to identify business insights, patterns, risks and possible next steps.
          </p>

          <Field label="Business question">
            <textarea
              value={reflectQuery}
              onChange={e => setReflectQuery(e.target.value)}
              rows={4}
              style={{ ...inputStyle, resize: 'vertical' }}
            />
          </Field>

          <div style={{ marginTop: 12 }}>
            <Button
              onClick={reflectMemory}
              disabled={
                !selectedDeal ||
                reflectQuery.trim().length < 3 ||
                !!actionLoading
              }
            >
              {actionLoading === 'reflect'
                ? 'Analyzing memory…'
                : 'Run memory reflection'}
            </Button>
          </div>
        </Panel>
      </div>

      {recallResult && (
        <div style={{ marginTop: 18 }}>
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: 9,
            marginBottom: 12
          }}>
            <Database size={20} color="#6259d9" />
            <div>
              <h3 style={{
                margin: 0,
                color: '#273247',
                fontSize: 17
              }}>Historical memory findings</h3>
              <p style={{
                margin: '3px 0 0',
                color: '#8992a5',
                fontSize: 11
              }}>Consolidated source-backed information</p>
            </div>
          </div>
          <MemoryRecallView value={recallResult} />
        </div>
      )}

      {reflectResult && (
        <div style={{ marginTop: 18 }}>
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: 9,
            marginBottom: 12
          }}>
            <Sparkles size={20} color="#6259d9" />
            <div>
              <h3 style={{
                margin: 0,
                color: '#273247',
                fontSize: 17
              }}>Opportunity intelligence report</h3>
              <p style={{
                margin: '3px 0 0',
                color: '#8992a5',
                fontSize: 11
              }}>Structured business insights and evidence classification</p>
            </div>
          </div>
          <MemoryReflectionView value={reflectResult} />
        </div>
      )}

      <Panel style={{ marginTop: 16 }}>
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: 9,
          marginBottom: 14
        }}>
          <ShieldCheck size={20} color="#269a83" />
          <h3 style={{ margin: 0 }}>Memory quality and interpretation</h3>
        </div>

        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))',
          gap: 12
        }}>
          <div>
            <Status good>Source-aware retrieval</Status>
            <p style={{
              fontSize: 12, color: '#7b8497', lineHeight: 1.6
            }}>
              Review source references and evidence returned by the memory API.
            </p>
          </div>
          <div>
            <Status>Verification matters</Status>
            <p style={{
              fontSize: 12, color: '#7b8497', lineHeight: 1.6
            }}>
              AI observations are not automatically verified customer facts.
            </p>
          </div>
          <div>
            <Status>Tenant scoped</Status>
            <p style={{
              fontSize: 12, color: '#7b8497', lineHeight: 1.6
            }}>
              Requests use the current authenticated session.
            </p>
          </div>
        </div>
      </Panel>
    </div>
  )

  if (page === 'Outcomes') return (
    <div>
      {heading(
        'REVENUE LEARNING',
        'Outcome Intelligence',
        'Capture deal results with traceable source interactions and reasons.',
        TrendingUp
      )}

      <Panel style={{ marginBottom: 16 }}>
        {dealSelector}
        {interactionSelector}
        <p style={{
          color: '#7b8497', fontSize: 12
        }}>
          An outcome must reference an interaction belonging to the selected opportunity.
        </p>
      </Panel>

      {!availabilityLoading &&
        actionableOpportunities.length === 0 &&
        availabilityNotice}

      {error && (
        <Panel style={{
          color: '#b42318', marginBottom: 14
        }}>{error}</Panel>
      )}

      {message && (
        <Panel style={{
          color: '#18794e', marginBottom: 14
        }}>{message}</Panel>
      )}

      <div style={{
        display: 'grid',
        gridTemplateColumns: 'minmax(0,1.2fr) minmax(240px,.8fr)',
        gap: 16
      }}>
        <Panel>
          <h3>Record deal outcome</h3>
          <p style={{
            color: '#7b8497', fontSize: 13
          }}>
            Record a reported result. Only submit outcomes supported by your actual business records.
          </p>

          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))',
            gap: 14
          }}>
            <Field label="Outcome">
              <Select value={outcome} onChange={setOutcome}>
                <option value="won">Won</option>
                <option value="lost">Lost</option>
                <option value="stalled">Stalled</option>
              </Select>
            </Field>

            <Field label="Data origin">
              <Select value={origin} onChange={setOrigin}>
                <option value="real">Real business data</option>
                <option value="synthetic">Synthetic / test data</option>
              </Select>
            </Field>

            <Field label="Outcome date">
              <input
                type="datetime-local"
                value={outcomeDate}
                onChange={e => setOutcomeDate(e.target.value)}
                style={inputStyle}
              />
            </Field>
          </div>

          <div style={{ marginTop: 14 }}>
            <Field label="Reason / supporting context (minimum 10 characters)">
              <textarea
                value={reason}
                onChange={e => setReason(e.target.value)}
                rows={5}
                placeholder="Explain why the opportunity was won, lost or stalled. Include the evidence source and distinguish confirmed facts from assumptions."
                style={{ ...inputStyle, resize: 'vertical' }}
              />
            </Field>
          </div>

          <div style={{ marginTop: 14 }}>
            <Button
              onClick={recordOutcome}
              disabled={
                !selectedDeal ||
                !selectedInteraction ||
                reason.trim().length < 10 ||
                !!actionLoading
              }
            >
              {actionLoading === 'outcome'
                ? 'Saving outcome…'
                : 'Save outcome record'}
            </Button>
          </div>

          {outcomeResult && (
            <div style={{ marginTop: 18 }}>
              <Result
                title="Outcome record confirmation"
                subtitle="Response returned by the outcome API"
                value={outcomeResult}
              />
            </div>
          )}
        </Panel>

        <Panel>
          <Target size={23} color="#6259d9" />
          <h3>Outcome data integrity</h3>
          <div style={{
            display: 'grid', gap: 14, marginTop: 18
          }}>
            <div>
              <Status good>Source-linked</Status>
              <p style={{
                color: '#7b8497', fontSize: 12
              }}>
                Every new record is linked to a selected source interaction.
              </p>
            </div>
            <div>
              <Status>Origin separated</Status>
              <p style={{
                color: '#7b8497', fontSize: 12
              }}>
                Real and synthetic records are labelled separately.
              </p>
            </div>
            <div>
              <Status>Not independently verified</Status>
              <p style={{
                color: '#7b8497', fontSize: 12
              }}>
                A successful API response does not prove the customer outcome itself.
              </p>
            </div>
          </div>
        </Panel>
      </div>

      <Panel style={{ marginTop: 16 }}>
        <h3>Historical learning availability</h3>
        <p style={{
          color: '#7b8497', fontSize: 13
        }}>
          The current API exposes outcome creation and individual outcome memory-sync operations, but no general endpoint to list every outcome. This screen therefore does not invent an outcome history or performance statistics.
        </p>
      </Panel>
    </div>
  )

  if (page === 'Settings') return (
    <div>
      {heading(
        'WORKSPACE CONFIGURATION',
        'Settings',
        'Review your authenticated identity and manage your current workspace session.',
        LockKeyhole
      )}

      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit,minmax(260px,1fr))',
        gap: 16
      }}>
        <Panel>
          <ShieldCheck size={23} color="#269a83" />
          <h3>Account identity</h3>

          {[
            ['Name', profile?.full_name || profile?.name || 'Not supplied'],
            ['Email', profile?.email || user?.email || 'Not supplied'],
            ['Role', profile?.role || user?.role || 'Not supplied'],
            ['User ID', profile?.id || profile?.user_id || 'Not supplied'],
            ['Tenant ID', profile?.tenant_id || user?.tenant_id || 'Not supplied']
          ].map(([k, v]) => (
            <div key={k} style={{
              display: 'flex', justifyContent: 'space-between',
              gap: 12, borderBottom: '1px solid #eef0f5',
              padding: '12px 0', fontSize: 12
            }}>
              <span style={{ color: '#7b8497' }}>{k}</span>
              <b style={{
                textAlign: 'right', overflowWrap: 'anywhere'
              }}>{v}</b>
            </div>
          ))}
        </Panel>

        <Panel>
          <LockKeyhole size={23} color="#6259d9" />
          <h3>Session & security</h3>
          <div style={{ margin: '15px 0' }}>
            <Status good>Authenticated session</Status>
          </div>
          <p style={{
            color: '#7b8497', fontSize: 13, lineHeight: 1.6
          }}>
            Your API requests use the active bearer token stored for this browser session. Signing out removes that session token from session storage.
          </p>
          <Button onClick={onLogout}>
            <LockKeyhole size={15} /> Sign out securely
          </Button>
        </Panel>

        <Panel>
          <Activity size={23} color="#d58c31" />
          <h3>Workspace data</h3>
          <div style={{
            display: 'grid', gap: 12, marginTop: 15
          }}>
            <div>
              <b>{opportunities.length}</b>
              <span style={{
                color: '#7b8497', fontSize: 12
              }}> opportunities loaded</span>
            </div>
            <div>
              <b>{accounts.length}</b>
              <span style={{
                color: '#7b8497', fontSize: 12
              }}> accounts loaded</span>
            </div>
          </div>
          <p style={{
            color: '#7b8497', fontSize: 12
          }}>
            Workspace records are retrieved through the authenticated API.
          </p>
        </Panel>
      </div>
    </div>
  )

  return (
    <div>
      {heading(
        'DEALMIND HELP CENTER',
        'Help & Support',
        'Understand the platform workflows and how to interpret their results.',
        CircleHelp
      )}

      <Panel style={{ marginBottom: 16 }}>
        <div style={{
          display: 'flex', alignItems: 'center', gap: 12
        }}>
          <div style={{
            width: 44, height: 44, display: 'grid',
            placeItems: 'center', borderRadius: 12,
            background: '#eeedff', color: '#6259d9'
          }}>
            <BrainCircuit size={22} />
          </div>
          <div>
            <h3 style={{ margin: 0 }}>How DealMind works</h3>
            <p style={{
              margin: '4px 0 0', color: '#7b8497', fontSize: 12
            }}>
              A connected intelligence workflow for revenue teams.
            </p>
          </div>
        </div>

        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))',
          gap: 12, marginTop: 20
        }}>
          {[
            ['01', 'Capture', 'Create an opportunity and attach customer interactions.'],
            ['02', 'Extract', 'Use AI to extract structured customer evidence from conversations.'],
            ['03', 'Remember', 'Sync verified evidence to Hindsight and recall relevant context.'],
            ['04', 'Learn', 'Record real deal outcomes and use available historical memory.']
          ].map(([n, t, d]) => (
            <div key={n} style={{
              border: '1px solid #edf0f5',
              borderRadius: 11, padding: 14
            }}>
              <b style={{ color: '#766be5' }}>{n}</b>
              <h4 style={{ margin: '8px 0' }}>{t}</h4>
              <p style={{
                margin: 0, color: '#7b8497',
                fontSize: 12, lineHeight: 1.5
              }}>{d}</p>
            </div>
          ))}
        </div>
      </Panel>

      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit,minmax(260px,1fr))',
        gap: 14
      }}>
        {[
          [FileSearch, 'Evidence extraction', 'Extracted statements should be checked against the source conversation. Confidence is not the same as factual verification.'],
          [Database, 'Memory recall', 'Recall retrieves stored knowledge relevant to the selected opportunity and the question you provide.'],
          [Lightbulb, 'Memory reflection', 'Reflection analyzes available memory and may include inferences. Review citations and verification labels before acting.'],
          [Target, 'Outcome recording', 'Record only genuine outcomes with a source interaction and a clear reason. Label test or generated data as synthetic.'],
          [ShieldCheck, 'Tenant security', 'The application sends authenticated requests to tenant-scoped backend endpoints. Never share access tokens or passwords.'],
          [Clock3, 'Unavailable data', 'When an API does not expose a list or metric, DealMind should show that limitation instead of inventing information.']
        ].map(([Icon, title, body]: any) => (
          <Panel key={title}>
            <Icon size={21} color="#6259d9" />
            <h3>{title}</h3>
            <p style={{
              color: '#7b8497', fontSize: 13, lineHeight: 1.6
            }}>{body}</p>
          </Panel>
        ))}
      </div>

      <Panel style={{ marginTop: 16 }}>
        <div style={{
          display: 'flex', alignItems: 'center', gap: 10
        }}>
          <AlertCircle size={20} color="#d58c31" />
          <b>Need technical support?</b>
        </div>
        <p style={{
          color: '#7b8497', fontSize: 13
        }}>
          For a backend error, note the endpoint, the action you performed and the response message. Do not include passwords, JWT tokens or confidential customer transcripts in support requests.
        </p>
      </Panel>
    </div>
  )
}
