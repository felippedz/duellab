import { Fragment, useEffect, useMemo, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import './App.css'

type Card = {
  id: number
  ygopro_id: number
  name: string
  type?: string
  card_type?: string
  category?: string
  attribute?: string
  race?: string
  level?: number | null
  atk?: number | null
  def?: number | null
  archetype?: string
  image_url?: string
  image_small_url?: string
  is_extra_deck?: boolean
  points?: number | null
  point_status?: string
}

type ReviewEntry = {
  line: number
  raw_name: string
  quantity: number
  section: 'main' | 'extra' | 'side'
  suggested_section?: string | null
  status: 'exact' | 'fuzzy' | 'unknown' | string
  needs_review: boolean
  card: Card | null
  candidates: { score: number; card: Card }[]
  warnings: string[]
  selectedCardId: string
}

type Review = {
  entries: ReviewEntry[]
  warnings: string[]
  summary: {
    counts: Record<'main' | 'extra' | 'side', number>
    exact: number
    fuzzy: number
    unknown: number
    needs_review: number
  }
}

type Issue = { code: string; severity: 'error' | 'warning' | 'info'; message: string }
type Analysis = {
  validation: {
    status: 'legal' | 'illegal' | 'indeterminate' | string
    sizes: { main: number; extra: number; side: number }
    points: {
      main_extra: number
      total_with_side: number
      budget: number | null
      complete: boolean
      point_list: { version: string } | null
      unverified_cards: string[]
    }
    issues: Issue[]
  }
  stats: {
    category_counts: Record<string, number>
    unresolved_cards: number
  }
}

type StrategyObservation = {
  title: string
  detail: string
  evidence?: Card[]
  evidence_card_ids?: number[]
  roles?: string[]
  role_evidence?: { role: string; matches: string[] }[]
  activation_profile?: string
  conditions?: { kind: string; text: string }[]
  possible_costs?: { kind: string; text: string }[]
  dependencies?: { kind: string; text: string }[]
}

type StrategyRecommendation = {
  category: 'consistency' | 'offensive' | 'defensive'
  card: Card
  role: string
  reason: string
  synergy: string
  disadvantages: string
  expected_benefit: string
  quantity: number
  replace_card: Card | null
  remove_quantity: number
  projected_main_size: number
  main_size_status: 'within_limits' | 'outside_limits'
  projected_points: number | null
  point_budget_status: 'within_budget' | 'over_budget' | 'unverified'
  evidence: Card[]
  validation: string
}

type CardRelationship = {
  source: Card
  target: Card
  relation_types: string[]
  zone_transfers?: string[]
  reference_kind?: 'card_name' | 'archetype'
  evidence: string
  confidence: string
  validation: string
  selector_validation?: { validated_filters: string[]; unresolved_filters: string[]; status: string }
}

type EngineGroup = { key: string; name: string; kind: string; copy_count: number; share_percent: number; distinct_card_count?: number; position?: string; classification?: string; cards: Card[] }
type IsolatedArchetypeCard = { name: string; copy_count: number; share_percent: number; cards: Card[]; classification: string; reason: string }
type EngineAnalysis = { architecture: string; engine_count: number; package_candidate_count?: number; main_copy_count: number; engines: EngineGroup[]; package_candidates?: EngineGroup[]; isolated_archetype_cards?: IsolatedArchetypeCard[]; generic_support: EngineGroup | null; synergy_index: number | null; synergy_status: string; method: string; limitations: string[] }
type PackageRelationshipAnalysis = { observed_connections: Array<{ source_package: string; target_package: string; relationship_count: number; relation_types: string[]; reference_kinds: string[]; evidence: Array<{ source: string; target: string; text: string }>; assessment: string }>; connection_count: number; status: string; limitations: string[] }
type StructuralCompatibilityAnalysis = { matches: Array<{ source_package: string; supporting_package: string; source_card: Card; supporting_card: Card; requirement: string; matching_attribute: string; source_attribute: string; evidence: string; assessment: string; confidence: string; copy_count: number }>; match_count: number; status: string; method: string; limitations: string[] }
type ResourceProfileAnalysis = { profiles: Array<{ card: Card; section: string; quantity: number; signals: Array<{ kind: string; resource: string; operation: string; evidence: string }>; assessment: string }>; profile_count: number; classified_cards: number; resource_counts: Record<string, number>; method: string; status: string; limitations: string[] }
type FunctionalSynergyAnalysis = {
  relations: Array<{ relation_type: string; classification: string; source_package: string; target_package: string; provider_card: Card; consumer_card: Card; resource: string; provider_operation: string; consumer_operation: string; provider_evidence: string; consumer_evidence: string; provider_quantity: number; consumer_quantity: number; confidence: string; resource_availability?: { status: string; source_zone: string | null; eligible_card_count: number | null; eligible_cards: Array<{ card: Card; quantity: number }>; detail: string }; assessment: string; limitations: string[] }>
  relation_count: number
  eligibility_reviews: Array<{ provider_card: Card; consumer_card: Card; provider_package: string; consumer_package: string; resource: string; eligibility: string; evidence: string[]; provider_subject: Record<string, unknown>; consumer_subject: Record<string, unknown> }>
  eligibility_review_count: number
  generic_resource_matches: Array<{ provider_card: Card; consumer_card: Card; provider_package: string; consumer_package: string; resource: string; classification: string; provider_operation: string; consumer_operation: string; provider_evidence: string; consumer_evidence: string; resource_availability?: { status: string; source_zone: string | null; eligible_card_count: number | null; eligible_cards: Array<{ card: Card; quantity: number }>; detail: string }; assessment: string }>
  generic_resource_match_count: number
  ineligible_resource_match_count: number
  unverified_resource_match_count: number
  interference_candidates: Array<{ relation_type: string; classification: string; source_package: string; target_package: string; restricting_card: Card; potentially_affected_card: Card; restriction_evidence: string; affected_card_evidence: string; confidence: string; assessment: string }>
  interference_candidate_count: number
  package_assessments: Array<{ package_a: string; package_b: string; classification: string; observed_relation_types?: string[]; assessment: string }>
  classification_counts: Record<string, number>
  status: string
  method: string
  limitations: string[]
}

type StrategyReport = {
  mode: 'local' | 'ai'
  version: number
  playstyle: string
  priority: string
  generated_at: string
  overview: string
  baseline: {
    sizes: { main: number; extra: number; side: number }
    rules: { main_min: number; main_max: number; max_copies: number; verified: boolean }
    known_copies: number
    unresolved_copies: number
    category_counts: Record<string, number>
    category_ratios: Record<string, number>
    archetype_distribution: Record<string, number>
    monster_level_distribution: Record<string, number>
    points: Analysis['validation']['points']
  }
  findings: StrategyObservation[]
  strengths: StrategyObservation[]
  risks: StrategyObservation[]
  role_assessments: StrategyObservation[]
  card_relationships: { relationships: CardRelationship[]; relationship_count: number; method: string; limitations: string[] }
  engine_analysis: EngineAnalysis
  package_relationship_analysis?: PackageRelationshipAnalysis
  structural_compatibility_analysis?: StructuralCompatibilityAnalysis
  resource_profile_analysis?: ResourceProfileAnalysis
  functional_synergy_analysis?: FunctionalSynergyAnalysis
  combo_discovery: { strategic_routes?: { routes: Array<{ id: string; title: string; cards: Card[]; supporting_cards: Card[]; extra_deck_targets: Card[]; requirements: string[]; evidence: Record<string, string>; validation: string; missing_conditions: string[] }>; route_count: number; type_conversion_synergies: Array<{ card: Card; evidence: string[]; deck_machine_cards: Card[]; strategic_note: string; limitations: string[] }>; type_conversion_count: number; limitations: string[] }; functional_link_candidates?: Array<{ provider_card: Card; consumer_card: Card; provider_package: string; consumer_package: string; resource: string; classification: string; provider_evidence: string; consumer_evidence: string; confidence: string; resource_availability?: { status: string; source_zone: string | null; eligible_card_count: number | null; eligible_cards: Array<{ card: Card; quantity: number }>; detail: string }; assessment: string }>; lines: Array<{ functional_support_evidence?: Array<{ provider_card: Card; consumer_card: Card; resource: string; classification: string }>; functional_support_status?: string; start_card: Card; end_card: Card; cards: Card[]; engine_path?: string[]; cross_engine?: boolean; steps: Array<{ from: Card; to: Card; actions: string[]; zone_transfers: string[]; evidence: string; requirements: Array<{ kind: string; value: string; evidence: string }>; potential_interruption_windows: Array<{ kind: string; note: string }>; assessment: string }>; step_count: number; confidence: string; validation: string }>; candidate_line_count: number; starter_count: number; max_steps: number; method: string; limitations: string[] }
  recommendations: StrategyRecommendation[]
  candidate_pool_size: number
  limitations: string[]
}

function normalizeStrategyReport(report: StrategyReport): StrategyReport {
  // Reports saved by older app versions may not contain newer analysis fields.
  const legacy = report as StrategyReport & {
    card_relationships?: Partial<StrategyReport['card_relationships']>
  }
  return {
    ...report,
    findings: Array.isArray(report.findings) ? report.findings : [],
    strengths: Array.isArray(report.strengths) ? report.strengths : [],
    risks: Array.isArray(report.risks) ? report.risks : [],
    role_assessments: Array.isArray(report.role_assessments) ? report.role_assessments : [],
    recommendations: Array.isArray(report.recommendations) ? report.recommendations : [],
    limitations: Array.isArray(report.limitations) ? report.limitations : [],
    engine_analysis: (() => {
      const engine = (report as StrategyReport & { engine_analysis?: Partial<EngineAnalysis> }).engine_analysis
      return {
        architecture: engine?.architecture ?? 'unclassified',
        engine_count: engine?.engine_count ?? 0,
        package_candidate_count: engine?.package_candidate_count ?? engine?.engine_count ?? 0,
        package_candidates: Array.isArray(engine?.package_candidates) ? engine.package_candidates : [],
        isolated_archetype_cards: Array.isArray(engine?.isolated_archetype_cards) ? engine.isolated_archetype_cards : [],
        main_copy_count: engine?.main_copy_count ?? 0,
        engines: Array.isArray(engine?.engines) ? engine.engines : [],
        generic_support: engine?.generic_support ?? null,
        synergy_index: engine?.synergy_index ?? null,
        synergy_status: engine?.synergy_status ?? 'legacy_report',
        method: engine?.method ?? 'legacy_report',
        limitations: Array.isArray(engine?.limitations) ? engine.limitations : ['Este informe anterior no contiene una arquitectura de motores completa. Genera un nuevo análisis.'],
      }
    })(),
    structural_compatibility_analysis: (() => {
      const compatibility = (report as StrategyReport & { structural_compatibility_analysis?: Partial<StructuralCompatibilityAnalysis> }).structural_compatibility_analysis
      return {
        matches: Array.isArray(compatibility?.matches) ? compatibility.matches : [],
        match_count: compatibility?.match_count ?? 0,
        status: compatibility?.status ?? 'legacy_report',
        method: compatibility?.method ?? 'legacy_report',
        limitations: Array.isArray(compatibility?.limitations) ? compatibility.limitations : ['Este informe anterior no contiene compatibilidad estructural. Genera un nuevo análisis.'],
      }
    })(),
    resource_profile_analysis: (() => {
      const resource = (report as StrategyReport & { resource_profile_analysis?: Partial<ResourceProfileAnalysis> }).resource_profile_analysis
      return {
        profiles: Array.isArray(resource?.profiles) ? resource.profiles : [],
        profile_count: resource?.profile_count ?? 0,
        classified_cards: resource?.classified_cards ?? 0,
        resource_counts: resource?.resource_counts ?? {},
        method: resource?.method ?? 'legacy_report',
        status: resource?.status ?? 'legacy_report',
        limitations: Array.isArray(resource?.limitations) ? resource.limitations : ['Este informe anterior no contiene perfiles de recursos. Genera un nuevo análisis.'],
      }
    })(),
    functional_synergy_analysis: (() => {
      const synergy = (report as StrategyReport & { functional_synergy_analysis?: Partial<FunctionalSynergyAnalysis> }).functional_synergy_analysis
      return {
        relations: Array.isArray(synergy?.relations) ? synergy.relations : [],
        relation_count: synergy?.relation_count ?? 0,
        eligibility_reviews: Array.isArray(synergy?.eligibility_reviews) ? synergy.eligibility_reviews : [],
        eligibility_review_count: synergy?.eligibility_review_count ?? 0,
        generic_resource_matches: Array.isArray(synergy?.generic_resource_matches) ? synergy.generic_resource_matches : [],
        generic_resource_match_count: synergy?.generic_resource_match_count ?? 0,
        ineligible_resource_match_count: synergy?.ineligible_resource_match_count ?? 0,
        unverified_resource_match_count: synergy?.unverified_resource_match_count ?? 0,
        interference_candidates: Array.isArray(synergy?.interference_candidates) ? synergy.interference_candidates : [],
        interference_candidate_count: synergy?.interference_candidate_count ?? 0,
        package_assessments: Array.isArray(synergy?.package_assessments) ? synergy.package_assessments : [],
        classification_counts: synergy?.classification_counts ?? {},
        status: synergy?.status ?? 'legacy_report',
        method: synergy?.method ?? 'legacy_report',
        limitations: Array.isArray(synergy?.limitations) ? synergy.limitations : ['Este informe anterior no contiene relaciones funcionales entre recursos. Genera un nuevo análisis.'],
      }
    })(),
    card_relationships: {
      relationships: Array.isArray(legacy.card_relationships?.relationships)
        ? legacy.card_relationships.relationships
        : [],
      relationship_count: legacy.card_relationships?.relationship_count ?? 0,
      method: legacy.card_relationships?.method ?? 'legacy_report',
      limitations: Array.isArray(legacy.card_relationships?.limitations)
        ? legacy.card_relationships.limitations
        : ['Este informe fue generado por una versión anterior y no incluye el análisis de relaciones entre cartas. Genera un nuevo informe para actualizarlo.'],
    },
    combo_discovery: (() => {
      const combo = (report as StrategyReport & { combo_discovery?: Partial<StrategyReport['combo_discovery']> }).combo_discovery
      return {
        strategic_routes: combo?.strategic_routes ?? undefined,
        functional_link_candidates: Array.isArray(combo?.functional_link_candidates) ? combo.functional_link_candidates : [],
        lines: Array.isArray(combo?.lines) ? combo.lines : [],
        candidate_line_count: combo?.candidate_line_count ?? 0,
        starter_count: combo?.starter_count ?? 0,
        max_steps: combo?.max_steps ?? 4,
        method: combo?.method ?? 'legacy_report',
        limitations: Array.isArray(combo?.limitations) ? combo.limitations : ['Este informe no incluye descubrimiento de líneas de combo. Genera un nuevo análisis para actualizarlo.'],
      }
    })(),
  }
}

type DeckListItem = {
  id: number
  name: string
  format: string
  updated_at: string
  version: number | null
  sizes: { main: number; extra: number; side: number } | null
  status: string | null
  points: number | null
}

type DeckSection = 'main' | 'extra' | 'side'

type DeckDetail = {
  id: number
  name: string
  format: string
  description: string
  point_budget: number | null
  updated_at: string
  version: { number: number; label: string; created_at: string }
  latest_version: number
  cards: { section: DeckSection; quantity: number; raw_name: string; known: boolean; card: Card | null }[]
  analysis: Analysis
}

type DeckDraftEntry = {
  card: Card | null
  raw_name: string
  section: DeckSection
  quantity: number
}

type DeckDraft = {
  id: number
  name: string
  pointBudget: string
  entries: DeckDraftEntry[]
}

type PointList = { id: number; version: string; is_active: boolean; card_count: number }
type ApiPage<T> = T[] | { results: T[] }
type Tab = 'overview' | 'decks' | 'builder' | 'cards' | 'editor' | 'strategy' | 'research'

type TacticalResearchResult = {
  status: string
  format: string
  deck: { id: number; name: string; version: number }
  query_plan: { engines: string[]; focus_cards: string[]; strategic_routes?: string[]; queries: Array<{ source: string; query: string }>; limitations: string[] }
  providers: Record<string, { configured?: boolean; mode?: string; note?: string; supports?: string[] }>
  source_status: Record<string, string>
  results: Array<{ title: string; url: string; description: string; source: string; source_label: string; author: string; published_at: string | null; query: string; format: string; validation_status: string }>
  result_count: number
  errors: string[]
  limitations: string[]
}

const RESEARCH_SOURCES = [
  { id: 'reddit', label: 'Reddit' },
  { id: 'forums', label: 'Foros' },
  { id: 'youtube', label: 'YouTube' },
  { id: 'facebook', label: 'Facebook público' },
  { id: 'web', label: 'Web general' },
]

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController()
  const timeoutId = window.setTimeout(() => controller.abort(), 45000)
  try {
    // Keep the timeout active until the response body has been fully read.
    // Previously it was cleared after fetch() returned headers, which could
    // leave the UI waiting indefinitely while response.text() was pending.
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
    })
    const responseText = await response.text()
    let payload: unknown
    try {
      payload = responseText ? JSON.parse(responseText) : null
    } catch {
      payload = responseText
    }
    if (!response.ok) {
      throw new Error(apiError(payload, response.statusText || 'Request failed'))
    }
    return payload as T
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error('No se pudo conectar con Django. Inicia el backend en el puerto 8000 y vuelve a intentarlo.')
    }
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new Error('La solicitud tardó más de 45 segundos y fue cancelada. Comprueba el backend e inténtalo de nuevo.')
    }
    throw error
  } finally {
    window.clearTimeout(timeoutId)
  }
}

function apiError(payload: unknown, fallback: string): string {
  if (typeof payload === 'string') return payload || fallback
  if (payload && typeof payload === 'object') {
    const data = payload as Record<string, unknown>
    if (typeof data.detail === 'string') return data.detail
    const messages = Object.values(data).flatMap((value) =>
      Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [],
    )
    if (messages.length) return messages.join(' ')
  }
  return fallback
}

function resultsOf<T>(page: ApiPage<T>): T[] {
  return Array.isArray(page) ? page : page.results
}

function statusLabel(status: string | null | undefined): string {
  if (status === 'legal') return 'Legal'
  if (status === 'illegal') return 'Revisar deck'
  if (status === 'indeterminate') return 'Datos incompletos'
  return 'Sin análisis'
}

function App() {
  const [tab, setTab] = useState<Tab>('overview')
  const [apiOnline, setApiOnline] = useState<boolean | null>(null)
  const [aiProviderConfigured, setAiProviderConfigured] = useState(false)
  const [decks, setDecks] = useState<DeckListItem[]>([])
  const [activeDeckId, setActiveDeckId] = useState<number | null>(null)
  const [activeDeck, setActiveDeck] = useState<DeckDetail | null>(null)
  const [failedDeckId, setFailedDeckId] = useState<number | null>(null)
  const [pointLists, setPointLists] = useState<PointList[]>([])
  const [notice, setNotice] = useState<{ kind: 'error' | 'success'; message: string } | null>(null)

  const [deckName, setDeckName] = useState('')
  const [pointBudget, setPointBudget] = useState('')
  const [deckText, setDeckText] = useState('')
  const [review, setReview] = useState<Review | null>(null)
  const [importSource, setImportSource] = useState<'text' | 'ocr'>('text')
  const [importing, setImporting] = useState(false)
  const [savingDeck, setSavingDeck] = useState(false)

  const [cardQuery, setCardQuery] = useState('')
  const [cards, setCards] = useState<Card[]>([])
  const [searchingCards, setSearchingCards] = useState(false)
  const [deckDraft, setDeckDraft] = useState<DeckDraft | null>(null)
  const [editorQuery, setEditorQuery] = useState('')
  const [editorCards, setEditorCards] = useState<Card[]>([])
  const [editorSection, setEditorSection] = useState<DeckSection | 'auto'>('auto')
  const [searchingEditorCards, setSearchingEditorCards] = useState(false)
  const [savingEdit, setSavingEdit] = useState(false)
  const [deletingDeck, setDeletingDeck] = useState(false)
  const [strategyPlaystyle, setStrategyPlaystyle] = useState('balanced')
  const [strategyPriority, setStrategyPriority] = useState('balanced')
  const [strategyUseAi, setStrategyUseAi] = useState(false)
  const [strategyResult, setStrategyResult] = useState<{ deckId: number; report: StrategyReport } | null>(null)
  const [loadingStrategy, setLoadingStrategy] = useState(false)
  const [researchSources, setResearchSources] = useState<string[]>(['reddit', 'forums', 'youtube', 'facebook', 'web'])
  const [researchResult, setResearchResult] = useState<TacticalResearchResult | null>(null)
  const [loadingResearch, setLoadingResearch] = useState(false)

  useEffect(() => {
    let current = true
    void api<{ status: string; strategic_ai_configured: boolean }>('/health/')
      .then((health) => {
        if (!current) return
        setApiOnline(true)
        setAiProviderConfigured(health.strategic_ai_configured)
        if (!health.strategic_ai_configured) setStrategyUseAi(false)
      })
      .catch(() => current && setApiOnline(false))
    void api<DeckListItem[]>('/decks/')
      .then((items) => {
        if (!current) return
        setDecks(items)
        if (items.length) setActiveDeckId(items[0].id)
      })
      .catch((error: Error) => {
        if (current) {
          setApiOnline(false)
          setNotice({ kind: 'error', message: `No se pudo conectar con la API: ${error.message}` })
        }
      })
    void api<ApiPage<PointList>>('/point-lists/')
      .then((page) => current && setPointLists(resultsOf(page)))
      .catch((error: Error) => {
        if (current) setNotice({ kind: 'error', message: `No se pudieron cargar las listas de puntos: ${error.message}` })
      })
    return () => {
      current = false
    }
  }, [])

  useEffect(() => {
    if (activeDeckId === null) {
      return
    }
    let current = true
    void api<DeckDetail>(`/decks/${activeDeckId}/`)
      .then((deck) => {
        if (!current) return
        setActiveDeck(deck)
        setFailedDeckId(null)
      })
      .catch((error: Error) => {
        if (!current) return
        setFailedDeckId(activeDeckId)
        setNotice({ kind: 'error', message: error.message })
      })
    return () => {
      current = false
    }
  }, [activeDeckId])

  useEffect(() => {
    if (tab !== 'strategy' || !activeDeck) return
    let current = true
    const deckId = activeDeck.id
    const version = activeDeck.version.number
    void api<StrategyReport | null>(`/decks/${deckId}/strategy/?version=${version}`)
      .then((report) => {
        if (current && report) setStrategyResult({ deckId, report: normalizeStrategyReport(report) })
      })
      .catch((error: Error) => {
        if (current) setNotice({ kind: 'error', message: `No se pudo cargar el informe guardado: ${error.message}` })
      })
    return () => {
      current = false
    }
  }, [tab, activeDeck])

  const activePointList = useMemo(() => pointLists.find((list) => list.is_active), [pointLists])
  const loadingDeck = activeDeckId !== null && activeDeck?.id !== activeDeckId && failedDeckId !== activeDeckId
  const totalCards = useMemo(
    () => decks.reduce((total, deck) => total + (deck.sizes?.main ?? 0) + (deck.sizes?.extra ?? 0), 0),
    [decks],
  )
  const reviewSummary = review?.entries.reduce((summary, entry) => {
    if (entry.status === 'exact') summary.exact += 1
    else if (entry.status === 'fuzzy') summary.fuzzy += 1
    else summary.unknown += 1
    summary.counts[entry.section] += entry.quantity
    return summary
  }, { exact: 0, fuzzy: 0, unknown: 0, counts: { main: 0, extra: 0, side: 0 } })

  async function submitImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!deckText.trim()) {
      setNotice({ kind: 'error', message: 'Pega una lista de cartas antes de continuar.' })
      return
    }
    setImporting(true)
    setReview(null)
    setNotice(null)
    try {
      const imported = await api<Omit<Review, 'entries'> & { entries: Omit<ReviewEntry, 'selectedCardId'>[] }>(
        '/imports/text/',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: deckText }),
        },
      )
      setReview({
        ...imported,
        entries: imported.entries.map((entry) => ({
          ...entry,
          selectedCardId: entry.status === 'exact' && entry.card ? String(entry.card.ygopro_id) : '',
        })),
      })
      setImportSource('text')
      setNotice({ kind: 'success', message: `Lista analizada: ${imported.entries.length} líneas detectadas.` })
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudo analizar la lista.' })
    } finally {
      setImporting(false)
    }
  }

  async function submitScreenshot(file: File | undefined) {
    if (!file) return
    const form = new FormData()
    form.append('image', file)
    setImporting(true)
    setReview(null)
    setNotice(null)
    try {
      const imported = await api<Omit<Review, 'entries'> & { entries: Omit<ReviewEntry, 'selectedCardId'>[] }>(
        '/imports/screenshot/',
        { method: 'POST', body: form },
      )
      setReview({
        ...imported,
        entries: imported.entries.map((entry) => ({
          ...entry,
          selectedCardId: entry.status === 'exact' && entry.card ? String(entry.card.ygopro_id) : '',
        })),
      })
      setImportSource('ocr')
      setNotice({ kind: 'success', message: `Imagen analizada: ${imported.entries.length} líneas detectadas.` })
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudo leer la imagen.' })
    } finally {
      setImporting(false)
    }
  }

  function updateReviewEntry(index: number, patch: Partial<ReviewEntry>) {
    setReview((current) => current
      ? { ...current, entries: current.entries.map((entry, i) => i === index ? { ...entry, ...patch } : entry) }
      : current)
  }

  async function saveDeck(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!review || !deckName.trim()) {
      setNotice({ kind: 'error', message: 'Escribe un nombre para el deck y analiza una lista.' })
      return
    }
    setSavingDeck(true)
    setNotice(null)
    const entries = review.entries.map((entry) => {
      const chosenId = entry.selectedCardId ? Number(entry.selectedCardId) : null
      return {
        ...(chosenId ? { card_id: chosenId } : { raw_name: entry.raw_name }),
        section: entry.section,
        quantity: entry.quantity,
      }
    })
    try {
      const created = await api<DeckDetail>('/decks/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: deckName.trim(),
          format: 'genesys',
          point_budget: pointBudget ? Number(pointBudget) : null,
          entries,
          label: 'Importación inicial',
          origin: importSource,
        }),
      })
      const listItem: DeckListItem = {
        id: created.id,
        name: created.name,
        format: created.format,
        updated_at: created.updated_at,
        version: created.version.number,
        sizes: created.analysis.validation.sizes,
        status: created.analysis.validation.status,
        points: created.analysis.validation.points.main_extra,
      }
      setDecks((current) => [listItem, ...current.filter((deck) => deck.id !== created.id)])
      setActiveDeck(created)
      setActiveDeckId(created.id)
      setTab('overview')
      setDeckName('')
      setPointBudget('')
      setDeckText('')
      setReview(null)
      setNotice({ kind: 'success', message: `“${created.name}” se guardó correctamente.` })
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudo guardar el deck.' })
    } finally {
      setSavingDeck(false)
    }
  }

  async function loadCards(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault()
    setSearchingCards(true)
    try {
      const query = cardQuery.trim()
      const page = await api<ApiPage<Card>>(`/cards/${query ? `?q=${encodeURIComponent(query)}` : ''}`)
      setCards(resultsOf(page))
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudieron cargar las cartas.' })
    } finally {
      setSearchingCards(false)
    }
  }

  function startDeckEdit() {
    if (!activeDeck) return
    setDeckDraft({
      id: activeDeck.id,
      name: activeDeck.name,
      pointBudget: activeDeck.point_budget === null ? '' : String(activeDeck.point_budget),
      entries: activeDeck.cards.map((entry) => ({
        card: entry.card,
        raw_name: entry.raw_name,
        section: entry.section,
        quantity: entry.quantity,
      })),
    })
    setEditorQuery('')
    setEditorCards([])
    setEditorSection('auto')
    setTab('editor')
    setNotice(null)
  }

  function updateDraftEntry(index: number, patch: Partial<DeckDraftEntry>) {
    setDeckDraft((current) => current
      ? { ...current, entries: current.entries.map((entry, i) => i === index ? { ...entry, ...patch } : entry) }
      : current)
  }

  function addEditorCard(card: Card) {
    if (!deckDraft) return
    const section: DeckSection = editorSection === 'auto'
      ? card.is_extra_deck ? 'extra' : 'main'
      : editorSection
    const existing = deckDraft.entries.findIndex(
      (entry) => entry.card?.ygopro_id === card.ygopro_id && entry.section === section,
    )
    if (existing >= 0) {
      if (deckDraft.entries[existing].quantity >= 3) {
        setNotice({ kind: 'error', message: `${card.name}: el máximo permitido es 3 copias.` })
        return
      }
      updateDraftEntry(existing, { quantity: deckDraft.entries[existing].quantity + 1 })
      return
    }
    setDeckDraft({
      ...deckDraft,
      entries: [...deckDraft.entries, { card, raw_name: '', section, quantity: 1 }],
    })
    setNotice({ kind: 'success', message: `${card.name} agregada al deck.` })
  }

  function removeEditorEntry(index: number) {
    setDeckDraft((current) => current
      ? { ...current, entries: current.entries.filter((_, i) => i !== index) }
      : current)
  }

  async function searchEditorCards(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const query = editorQuery.trim()
    if (query.length < 2) {
      setNotice({ kind: 'error', message: 'Escribe al menos dos caracteres para buscar cartas.' })
      return
    }
    setSearchingEditorCards(true)
    setNotice(null)
    try {
      const page = await api<ApiPage<Card>>(`/cards/?q=${encodeURIComponent(query)}`)
      setEditorCards(resultsOf(page))
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudieron buscar cartas.' })
    } finally {
      setSearchingEditorCards(false)
    }
  }

  async function saveDeckEdit() {
    if (!deckDraft || !deckDraft.name.trim()) {
      setNotice({ kind: 'error', message: 'El deck necesita un nombre.' })
      return
    }
    setSavingEdit(true)
    setNotice(null)
    try {
      const updated = await api<DeckDetail>(`/decks/${deckDraft.id}/`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: deckDraft.name.trim(),
          format: activeDeck?.format ?? 'genesys',
          point_budget: deckDraft.pointBudget ? Number(deckDraft.pointBudget) : null,
          entries: deckDraft.entries.map((entry) => ({
            ...(entry.card ? { card_id: entry.card.ygopro_id } : { raw_name: entry.raw_name }),
            section: entry.section,
            quantity: entry.quantity,
          })),
          label: 'Edición desde DuelLab',
          origin: 'manual',
        }),
      })
      setDecks((current) => current.map((deck) => deck.id === updated.id ? {
        ...deck,
        name: updated.name,
        updated_at: updated.updated_at,
        version: updated.version.number,
        sizes: updated.analysis.validation.sizes,
        status: updated.analysis.validation.status,
        points: updated.analysis.validation.points.main_extra,
      } : deck))
      setActiveDeck(updated)
      setActiveDeckId(updated.id)
      setDeckDraft(null)
      setTab('overview')
      setNotice({ kind: 'success', message: `“${updated.name}” se actualizó correctamente.` })
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudo actualizar el deck.' })
    } finally {
      setSavingEdit(false)
    }
  }

  async function deleteActiveDeck() {
    if (!activeDeck || deletingDeck) return
    if (!window.confirm(`¿Eliminar “${activeDeck.name}” y todo su historial? Esta acción no se puede deshacer.`)) return
    setDeletingDeck(true)
    setNotice(null)
    try {
      await api<void>(`/decks/${activeDeck.id}/`, { method: 'DELETE' })
      const remaining = decks.filter((deck) => deck.id !== activeDeck.id)
      setDecks(remaining)
      setActiveDeck(null)
      setActiveDeckId(remaining[0]?.id ?? null)
      setFailedDeckId(null)
      setNotice({ kind: 'success', message: `“${activeDeck.name}” se eliminó.` })
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudo eliminar el deck.' })
    } finally {
      setDeletingDeck(false)
    }
  }

  async function exportDeck(format: 'txt' | 'ydk') {
    if (!activeDeck) return
    try {
      const response = await fetch(`${API_BASE}/decks/${activeDeck.id}/export/?format=${format}`)
      if (!response.ok) {
        const message = await response.text()
        let payload: unknown
        try {
          payload = message ? JSON.parse(message) : null
        } catch {
          payload = message
        }
        throw new Error(apiError(payload, 'No se pudo exportar el deck.'))
      }
      const blob = await response.blob()
      const href = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = href
      link.download = `${activeDeck.name}.${format}`
      link.click()
      URL.revokeObjectURL(href)
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudo exportar el deck.' })
    }
  }

  async function runStrategy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!activeDeck) return
    setLoadingStrategy(true)
    setNotice(null)
    try {
      const report = await api<StrategyReport>(`/decks/${activeDeck.id}/strategy/?version=${activeDeck.version.number}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          use_ai: strategyUseAi,
          playstyle: strategyPlaystyle,
          priority: strategyPriority,
        }),
      })
      setStrategyResult({ deckId: activeDeck.id, report: normalizeStrategyReport(report) })
      setNotice({ kind: 'success', message: strategyUseAi ? 'Informe estratégico asistido por IA generado.' : 'Informe local generado.' })
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudo generar el informe estratégico.' })
    } finally {
      setLoadingStrategy(false)
    }
  }

  async function runTacticalResearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!activeDeck) return
    if (!researchSources.length) {
      setNotice({ kind: 'error', message: 'Selecciona al menos una fuente de investigación.' })
      return
    }
    setLoadingResearch(true)
    setNotice(null)
    try {
      const result = await api<TacticalResearchResult>(
        `/decks/${activeDeck.id}/tactical-research/?version=${activeDeck.version.number}`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ sources: researchSources, max_results: 6 }),
        },
      )
      setResearchResult(result)
      setNotice({
        kind: result.result_count ? 'success' : 'error',
        message: result.result_count
          ? `Investigación completada: ${result.result_count} fuentes encontradas.`
          : 'Se generó el plan de búsqueda, pero no hay proveedores configurados o no se encontraron resultados.',
      })
    } catch (error) {
      setNotice({ kind: 'error', message: error instanceof Error ? error.message : 'No se pudo ejecutar la investigación táctica.' })
    } finally {
      setLoadingResearch(false)
    }
  }

  function chooseTab(nextTab: Tab) {
    setTab(nextTab)
    setNotice(null)
    if (nextTab === 'cards' && !cards.length) void loadCards()
  }

  const navItems: { id: Tab; label: string; icon: string }[] = [
    { id: 'overview', label: 'Inicio', icon: '⌂' },
    { id: 'decks', label: 'Mis decks', icon: '▤' },
    { id: 'strategy', label: 'Inteligencia', icon: '⌁' },
    { id: 'research', label: 'Investigación táctica', icon: '⌕' },
    { id: 'builder', label: 'Crear deck', icon: '+' },
    { id: 'cards', label: 'Cartas', icon: '◈' },
  ]

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <button className="brand" onClick={() => chooseTab('overview')} aria-label="Ir al inicio">
          <span className="brand-mark">D</span>
          <span className="brand-copy"><strong>DUELLAB</strong><small>DECK WORKSHOP</small></span>
        </button>
        <div className="sidebar-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Navegación principal">
          {navItems.map((item) => (
            <button key={item.id} className={`nav-item ${tab === item.id ? 'active' : ''}`} onClick={() => chooseTab(item.id)}>
              <span className="nav-icon">{item.icon}</span>{item.label}
              {item.id === 'decks' && decks.length > 0 && <span className="nav-count">{decks.length}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-spacer" />
        <div className="format-card">
          <span className="format-symbol">✦</span>
          <div><small>FORMATO ACTIVO</small><strong>Genesys</strong></div>
          <span className="format-dot" />
        </div>
        <div className="sidebar-footer">
          <span className={`connection-dot ${apiOnline ? 'online' : apiOnline === false ? 'offline' : ''}`} />
          {apiOnline === true ? 'API conectada' : apiOnline === false ? 'API sin conexión' : 'Conectando…'}
          <span className="version-label">v1.0</span>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs"><span>DuelLab</span><span className="crumb-slash">/</span><strong>{tab === 'editor' ? 'Editar deck' : navItems.find((item) => item.id === tab)?.label}</strong></div>
          <div className="topbar-right">
            {activePointList && <span className="point-list-chip"><span className="live-dot" /> Lista {activePointList.version}</span>}
            <button className="avatar" title="Perfil local">DL</button>
          </div>
        </header>

        <div className="page-content">
          {notice && (
            <div className={`notice ${notice.kind}`} role="status">
              <span>{notice.kind === 'error' ? '!' : '✓'}</span>{notice.message}
              <button onClick={() => setNotice(null)} aria-label="Cerrar aviso">×</button>
            </div>
          )}

          {tab === 'editor' && deckDraft ? (
            <section className="deck-editor-page">
              <div className="page-heading editor-page-heading">
                <div><div className="eyebrow">DECK WORKSHOP <span>•</span> v{activeDeck?.version.number}</div><h1>Editar deck</h1><p>Agrega, quita o mueve cartas y guarda una nueva versión.</p></div>
                <button className="button button-outline" type="button" onClick={() => { setDeckDraft(null); setTab('overview') }}>Volver al deck</button>
              </div>
              <div className="editor-config panel">
                <label htmlFor="edit-deck-name">Nombre del deck<input id="edit-deck-name" maxLength={200} value={deckDraft.name} onChange={(event) => setDeckDraft({ ...deckDraft, name: event.target.value })} /></label>
                <label htmlFor="edit-deck-budget">Presupuesto de puntos<input id="edit-deck-budget" type="number" min="0" value={deckDraft.pointBudget} placeholder="Sin límite" onChange={(event) => setDeckDraft({ ...deckDraft, pointBudget: event.target.value })} /></label>
                <span className="editor-version">Se guardará como v{(activeDeck?.version.number ?? 0) + 1}</span>
              </div>
              <div className="deck-editor-layout">
                <section className="panel deck-editor-list">
                  <div className="editor-panel-heading"><div><h2>Cartas del deck</h2><p>{deckDraft.entries.reduce((sum, entry) => sum + entry.quantity, 0)} cartas en la lista</p></div></div>
                  {(['main', 'extra', 'side'] as const).map((section) => {
                    const count = deckDraft.entries
                      .filter((entry) => entry.section === section)
                      .reduce((sum, entry) => sum + entry.quantity, 0)
                    const sectionName = section === 'main' ? 'Main Deck' : section === 'extra' ? 'Extra Deck' : 'Side Deck'
                    const sectionLimit = section === 'main' ? '40–60' : section === 'extra' ? 'máx. 15' : 'máx. 10'
                    return (
                      <section className="editor-section" key={section}>
                        <div className="editor-section-heading"><h3>{sectionName}</h3><span>{count} / {sectionLimit}</span></div>
                        {deckDraft.entries.map((entry, index) => entry.section === section && (
                          <article className="editor-deck-row" key={`${entry.card?.ygopro_id ?? entry.raw_name}-${index}`}>
                            {(entry.card?.image_small_url || entry.card?.image_url)
                              ? <img className="editor-card-thumb" src={entry.card?.image_small_url || entry.card?.image_url} alt="" />
                              : <span className="editor-card-thumb editor-card-placeholder">✦</span>}
                            <div className="editor-deck-card-info"><strong>{entry.card?.name || entry.raw_name}</strong><small>{entry.card?.type || entry.card?.card_type || 'Carta no reconocida'}</small></div>
                            <select aria-label={`Sección de ${entry.card?.name || entry.raw_name}`} value={entry.section} onChange={(event) => updateDraftEntry(index, { section: event.target.value as DeckSection })}>
                              <option value="main">Main</option><option value="extra">Extra</option><option value="side">Side</option>
                            </select>
                            <div className="editor-quantity">
                              <button type="button" aria-label={`Quitar una copia de ${entry.card?.name || entry.raw_name}`} disabled={entry.quantity <= 1} onClick={() => updateDraftEntry(index, { quantity: entry.quantity - 1 })}>−</button>
                              <input aria-label={`Copias de ${entry.card?.name || entry.raw_name}`} type="number" min="1" max="3" value={entry.quantity} onChange={(event) => updateDraftEntry(index, { quantity: Math.min(3, Math.max(1, Number(event.target.value) || 1)) })} />
                              <button type="button" aria-label={`Agregar una copia de ${entry.card?.name || entry.raw_name}`} disabled={entry.quantity >= 3} onClick={() => updateDraftEntry(index, { quantity: entry.quantity + 1 })}>+</button>
                            </div>
                            <button className="editor-remove-button" type="button" aria-label={`Quitar ${entry.card?.name || entry.raw_name} del deck`} onClick={() => removeEditorEntry(index)}>×</button>
                          </article>
                        ))}
                        {!deckDraft.entries.some((entry) => entry.section === section) && <p className="editor-empty-section">No hay cartas en esta sección.</p>}
                      </section>
                    )
                  })}
                </section>
                <aside className="panel deck-editor-catalog">
                  <div className="editor-panel-heading"><div><h2>Biblioteca de cartas</h2><p>Busca y agrega cartas a tu deck.</p></div></div>
                  <form className="editor-card-search" onSubmit={(event) => void searchEditorCards(event)}>
                    <input aria-label="Buscar cartas para agregar" value={editorQuery} onChange={(event) => setEditorQuery(event.target.value)} placeholder="Nombre de carta…" />
                    <select aria-label="Sección para cartas nuevas" value={editorSection} onChange={(event) => setEditorSection(event.target.value as DeckSection | 'auto')}>
                      <option value="auto">Sección automática</option><option value="main">Main Deck</option><option value="extra">Extra Deck</option><option value="side">Side Deck</option>
                    </select>
                    <button className="button button-primary" type="submit" disabled={searchingEditorCards}>{searchingEditorCards ? 'Buscando…' : 'Buscar'}</button>
                  </form>
                  <div className="editor-card-results">
                    {searchingEditorCards ? <div className="editor-catalog-empty">Buscando cartas…</div>
                      : editorCards.length ? editorCards.map((card) => {
                        const section: DeckSection = editorSection === 'auto' ? card.is_extra_deck ? 'extra' : 'main' : editorSection
                        const existing = deckDraft.entries.find((entry) => entry.card?.ygopro_id === card.ygopro_id && entry.section === section)
                        return (
                          <article className="editor-catalog-card" key={card.ygopro_id}>
                            {card.image_small_url || card.image_url ? <img src={card.image_small_url || card.image_url} alt="" /> : <span className="editor-card-thumb editor-card-placeholder">✦</span>}
                            <div><strong>{card.name}</strong><small>{card.card_type || card.category || 'Carta'}</small></div>
                            <button className="editor-add-button" type="button" disabled={existing?.quantity === 3} aria-label={`Agregar ${card.name}`} onClick={() => addEditorCard(card)}>+</button>
                          </article>
                        )
                      })
                        : <div className="editor-catalog-empty">{editorQuery.trim().length < 2 ? 'Escribe al menos dos caracteres y busca una carta.' : 'No se encontraron cartas.'}</div>}
                  </div>
                </aside>
              </div>
              <div className="editor-actions">
                <button className="button button-outline" type="button" onClick={() => { setDeckDraft(null); setTab('overview') }}>Cancelar</button>
                <button className="button button-primary" type="button" disabled={savingEdit} onClick={() => void saveDeckEdit()}>{savingEdit ? 'Guardando…' : 'Guardar cambios'}</button>
              </div>
            </section>
          ) : tab === 'builder' ? (
            <section className="builder-page">
              <div className="page-heading">
                <div><div className="eyebrow">DECK WORKSHOP <span>•</span> NUEVO</div><h1>Crea tu próximo deck</h1><p>Importa una lista, revisa las coincidencias y analiza su legalidad.</p></div>
                <div className="heading-stamp">01 <span>/</span> 03</div>
              </div>
              <div className="builder-grid">
                <section className="panel import-panel">
                  <div className="panel-heading"><div><span className="step-number">01</span><h2>Importar lista</h2></div><span className="muted-pill">TEXTO O IMAGEN</span></div>
                  <form onSubmit={submitImport}>
                    <label className="field-label" htmlFor="deck-text">Pega tu decklist</label>
                    <textarea id="deck-text" value={deckText} onChange={(event) => { setDeckText(event.target.value); setReview(null) }} placeholder={'Main Deck:\n3 Ash Blossom & Joyous Spring\n3 Effect Veiler\n\nExtra Deck:\n1 Accesscode Talker'} rows={11} />
                    <div className="import-footer">
                      <span className="helper-text">Acepta cantidades, secciones y listas .ydk en texto.</span>
                      <button className="button button-primary" type="submit" disabled={importing}>{importing ? <><span className="spinner" /> Analizando</> : <>Analizar lista <span>↗</span></>}</button>
                    </div>
                  </form>
                  <div className="upload-divider"><span /> o importa desde imagen <span /></div>
                  <label className="upload-zone">
                    <span className="upload-icon">↑</span><span><strong>Selecciona una captura</strong><small>PNG o JPG · requiere Tesseract instalado en el servidor</small></span>
                    <input type="file" accept=".png,.jpg,.jpeg,image/png,image/jpeg" onChange={(event) => void submitScreenshot(event.target.files?.[0])} />
                  </label>
                </section>

                <section className="panel settings-panel">
                  <div className="panel-heading"><div><span className="step-number">02</span><h2>Configuración</h2></div></div>
                  <label className="field-label" htmlFor="deck-name">Nombre del deck</label>
                  <input id="deck-name" value={deckName} onChange={(event) => setDeckName(event.target.value)} placeholder="Ej. Control Genesys" maxLength={200} />
                  <label className="field-label spaced-label" htmlFor="point-budget">Presupuesto de puntos <span className="optional">OPCIONAL</span></label>
                  <div className="input-suffix"><input id="point-budget" type="number" min="0" value={pointBudget} onChange={(event) => setPointBudget(event.target.value)} placeholder="Sin límite" /><span>PTS</span></div>
                  <div className="format-summary"><div className="format-summary-icon">✦</div><div><strong>Genesys</strong><small>{activePointList ? `Lista activa · ${activePointList.version}` : 'No hay una lista de puntos activa'}</small></div><span className="chevron">›</span></div>
                  <div className="settings-tip"><span>i</span><p>Podrás editar cartas y secciones antes de guardar. Las cartas no reconocidas se conservan para que no pierdas información.</p></div>
                </section>
              </div>

              {review && reviewSummary && (
                <form className="panel review-panel" onSubmit={saveDeck}>
                  <div className="panel-heading review-heading">
                    <div><span className="step-number">03</span><div><h2>Revisa las coincidencias</h2><p>{reviewSummary.exact} exactas · {reviewSummary.fuzzy} posibles · {reviewSummary.unknown} sin coincidencia</p></div></div>
                    <button className="button button-primary" type="submit" disabled={savingDeck}>{savingDeck ? 'Guardando…' : 'Guardar y analizar →'}</button>
                  </div>
                  {review.warnings.length > 0 && <div className="warning-box">{review.warnings.map((warning) => <p key={warning}>ⓘ {warning}</p>)}</div>}
                  <div className="review-list">
                    <div className="review-row review-table-head"><span>CARTA IMPORTADA</span><span>COINCIDENCIA</span><span>SECCIÓN</span><span>COPIAS</span></div>
                    {review.entries.map((entry, index) => (
                      <div className="review-row" key={`${entry.line}-${index}`}>
                        <div className="imported-name"><span className={`match-dot ${entry.status}`} /><div><strong>{entry.raw_name}</strong>{entry.warnings.length > 0 && <small>{entry.warnings[0]}</small>}</div></div>
                        <select aria-label={`Coincidencia para ${entry.raw_name}`} value={entry.selectedCardId} onChange={(event) => updateReviewEntry(index, { selectedCardId: event.target.value })}>
                          <option value="">{entry.status === 'unknown' ? 'Sin coincidencia — conservar texto' : 'Elige una coincidencia'}</option>
                          {entry.status === 'exact' && entry.card && <option value={entry.card.ygopro_id}>{entry.card.name} · exacta</option>}
                          {entry.candidates.map(({ card, score }) => <option key={card.ygopro_id} value={card.ygopro_id}>{card.name} · {Math.round(score * 100)}%</option>)}
                        </select>
                        <select aria-label={`Sección para ${entry.raw_name}`} value={entry.section} onChange={(event) => updateReviewEntry(index, { section: event.target.value as ReviewEntry['section'] })}>
                          <option value="main">Main deck</option><option value="extra">Extra deck</option><option value="side">Side deck</option>
                        </select>
                        <input aria-label={`Copias de ${entry.raw_name}`} type="number" min="1" max="3" value={entry.quantity} onChange={(event) => updateReviewEntry(index, { quantity: Math.min(3, Math.max(1, Number(event.target.value) || 1)) })} />
                      </div>
                    ))}
                  </div>
                  <div className="review-bottom"><span>Los emparejamientos dudosos no se aceptan automáticamente.</span><span>{review.entries.length} líneas · {Object.values(reviewSummary.counts).reduce((sum, count) => sum + count, 0)} cartas</span></div>
                </form>
              )}
            </section>
          ) : tab === 'strategy' ? (
            <section className="strategy-page">
              <div className="page-heading">
                <div><div className="eyebrow">DECK INTELLIGENCE <span>•</span> FASE 2</div><h1>Inteligencia estratégica</h1><p>Hechos locales primero; asesoría IA opcional, acotada y verificable.</p></div>
              </div>
              {!activeDeck ? (
                <EmptyState title="Selecciona un deck" body="Elige un deck guardado en Inicio o Mis decks para analizarlo." action={<button className="button button-outline" onClick={() => chooseTab('decks')}>Ver mis decks</button>} />
              ) : (
                <>
                  <form className="panel strategy-controls" onSubmit={(event) => void runStrategy(event)}>
                    <div className="strategy-controls-heading"><div><span className="eyebrow">VERSIÓN v{activeDeck.version.number}</span><h2>{activeDeck.name}</h2><p>La asesoría IA es opcional; el informe local no envía datos fuera de tu equipo.</p></div><span className="strategy-symbol">⌁</span></div>
                    <div className="strategy-fields">
                      <label>Estilo de juego
                        <select value={strategyPlaystyle} onChange={(event) => setStrategyPlaystyle(event.target.value)}>
                          <option value="balanced">Equilibrado</option><option value="aggressive">Agresivo</option><option value="control">Control</option><option value="combo">Combo</option><option value="defensive">Defensivo</option>
                        </select>
                      </label>
                      <label>Prioridad
                        <select value={strategyPriority} onChange={(event) => setStrategyPriority(event.target.value)}>
                          <option value="balanced">Equilibrio general</option><option value="consistency">Consistencia</option><option value="power">Potencia</option>
                        </select>
                      </label>
                      <label className="strategy-ai-toggle"><input type="checkbox" checked={strategyUseAi} disabled={!aiProviderConfigured} onChange={(event) => setStrategyUseAi(event.target.checked)} /><span><strong>Solicitar asesoría IA</strong><small>{aiProviderConfigured ? 'Proveedor configurado.' : 'No disponible: falta configurar el proveedor.'}</small></span></label>
                    </div>
                    {!aiProviderConfigured && <p className="strategy-config-note" role="note">Para habilitarla, define STRATEGY_AI_API_KEY y STRATEGY_AI_MODEL en backend/.env (STRATEGY_AI_BASE_URL es opcional; por defecto usa OpenAI) y reinicia Django. No pegues la clave en el navegador.</p>}
                    {strategyUseAi && <p className="strategy-privacy-notice" role="note">Al continuar, se enviarán al proveedor configurado los nombres, textos de efectos, metadatos de cartas y candidatos locales de este deck.</p>}
                    <div className="strategy-form-footer"><span>Sin scores arbitrarios ni reglas inventadas.</span><button className="button button-primary" type="submit" disabled={loadingStrategy}>{loadingStrategy ? 'Analizando…' : strategyUseAi ? 'Generar con IA' : 'Generar informe local'} <span>↗</span></button></div>
                  </form>

                  {loadingStrategy && <div className="panel strategy-loading"><span className="spinner" /> Construyendo el informe para v{activeDeck.version.number}…</div>}
                  {strategyResult?.deckId === activeDeck.id && strategyResult.report.version === activeDeck.version.number && (
                    <StrategyReportView key={`${activeDeck.id}-${activeDeck.version.number}`} report={strategyResult.report} deck={activeDeck} />
                  )}
                </>
              )}
            </section>
          ) : tab === 'research' ? (
            <section className="research-page">
              <div className="page-heading">
                <div><div className="eyebrow">DECK INTELLIGENCE <span>•</span> FASE 6.2</div><h1>Investigación táctica</h1><p>Busca estrategias de la comunidad a partir de las cartas y motores de tu versión actual.</p></div>
              </div>
              {!activeDeck ? (
                <EmptyState title="Selecciona un deck" body="Elige un deck guardado para generar búsquedas tácticas contextualizadas." action={<button className="button button-outline" onClick={() => chooseTab('decks')}>Ver mis decks</button>} />
              ) : (
                <>
                  <form className="panel research-controls" onSubmit={(event) => void runTacticalResearch(event)}>
                    <div className="section-heading"><div><span className="eyebrow">VERSIÓN v{activeDeck.version.number} · {activeDeck.format}</span><h2>{activeDeck.name}</h2><p>Las búsquedas se generan desde el Main y Extra Deck reconocidos.</p></div><span className="analysis-mark">⌕</span></div>
                    <div className="research-source-grid">
                      {RESEARCH_SOURCES.map((source) => (
                        <label className="research-source-option" key={source.id}>
                          <input type="checkbox" checked={researchSources.includes(source.id)} onChange={(event) => setResearchSources((current) => event.target.checked ? [...current, source.id] : current.filter((item) => item !== source.id))} />
                          <span>{source.label}</span>
                        </label>
                      ))}
                    </div>
                    <div className="strategy-form-footer"><span>Cada resultado incluye fuente, fecha y enlace original.</span><button className="button button-primary" type="submit" disabled={loadingResearch || !researchSources.length}>{loadingResearch ? 'Investigando…' : 'Investigar tácticas'} <span>↗</span></button></div>
                  </form>
                  {researchResult && researchResult.deck.id === activeDeck.id && researchResult.deck.version === activeDeck.version.number && (
                    <div className="research-results">
                      <section className="panel research-summary">
                        <div className="section-heading"><div><span className="eyebrow">PLAN DE INVESTIGACIÓN</span><h2>{researchResult.query_plan.engines.join(' + ') || 'Cartas reconocidas'}</h2></div><strong>{researchResult.result_count} resultados</strong></div>
                        <p className="research-focus">Cartas de enfoque: {researchResult.query_plan.focus_cards.join(' · ') || 'Sin cartas reconocidas'}</p>
                        {researchResult.query_plan.strategic_routes?.length ? <p className="research-focus">Rutas estratégicas detectadas: {researchResult.query_plan.strategic_routes.join(' · ')}</p> : null}
                        <div className="research-provider-status">
                          {Object.entries(researchResult.source_status).map(([source, state]) => <span className={state === 'ok' ? 'provider-ready' : 'provider-pending'} key={source}>{source}: {state}</span>)}
                        </div>
                        <p className="research-focus">Proveedores: Brave Search {researchResult.providers.brave_search?.configured ? 'configurado' : 'sin configurar'} · YouTube Data API {researchResult.providers.youtube_data_api?.configured ? 'configurado' : 'sin configurar'}.</p>
                        {researchResult.query_plan.queries.map((item, index) => <div className="research-query" key={`${item.source}-${index}`}><strong>{item.source}</strong><span>{item.query}</span></div>)}
                      </section>
                      {researchResult.errors.map((error) => <div className="warning-box" key={error}><p>{error}</p></div>)}
                      {researchResult.results.length ? (
                        <section className="research-result-list">
                          {researchResult.results.map((item, index) => (
                            <article className="panel research-result" key={`${item.url}-${index}`}>
                              <div className="research-result-meta"><span>{item.source_label}</span><span>{item.published_at || 'Fecha no disponible'}</span></div>
                              <h3><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a></h3>
                              <p>{item.description || 'La fuente no proporcionó una descripción.'}</p>
                              <div className="research-result-footer"><span>{item.author || 'Autor no identificado'}</span><span className="pending-validation">Pendiente de validar</span></div>
                            </article>
                          ))}
                        </section>
                      ) : (
                        <EmptyState title="No se encontraron resultados" body="El plan de consultas está listo. Configura las claves de búsqueda en backend/.env y reinicia Django para consultar fuentes externas." />
                      )}
                      <div className="research-limitations">{researchResult.limitations.map((item) => <p key={item}>ⓘ {item}</p>)}</div>
                    </div>
                  )}
                </>
              )}
            </section>
          ) : tab === 'cards' ? (
            <section className="cards-page">
              <div className="page-heading"><div><div className="eyebrow">DATABASE <span>•</span> {cards.length} RESULTADOS</div><h1>Biblioteca de cartas</h1><p>Busca en las cartas sincronizadas con tu base de datos local.</p></div></div>
              <form className="search-bar panel" onSubmit={(event) => void loadCards(event)}>
                <span className="search-icon">⌕</span><input aria-label="Buscar carta" value={cardQuery} onChange={(event) => setCardQuery(event.target.value)} placeholder="Busca por nombre de carta…" />
                <button className="button button-primary" type="submit" disabled={searchingCards}>{searchingCards ? 'Buscando…' : 'Buscar'}</button>
              </form>
              {cards.length ? <div className="card-grid">{cards.map((card) => <article className="card-tile" key={card.ygopro_id}>
                <div className="card-art">{card.image_url ? <img src={card.image_url} alt="" loading="lazy" /> : <span>✦</span>}</div>
                <div className="card-info"><span className="card-kind">{card.category || card.card_type || 'CARTA'}</span><h3>{card.name}</h3><p>{[card.attribute, card.race, card.level ? `Nivel ${card.level}` : ''].filter(Boolean).join(' · ') || 'Detalles no disponibles'}</p><small>ID {card.ygopro_id}{card.archetype ? ` · ${card.archetype}` : ''}</small></div>
              </article>)}</div> : <EmptyState title={searchingCards ? 'Buscando cartas…' : 'No hay cartas para mostrar'} body="Sincroniza la base de datos desde el backend o cambia tu búsqueda." />}
            </section>
          ) : (
            <section className="overview-page">
              <div className="page-heading overview-heading">
                <div><div className="eyebrow">DUELLAB <span>•</span> DECK INTELLIGENCE</div><h1>{tab === 'decks' ? 'Tu colección' : 'Piensa. Construye. Domina.'}</h1><p>{tab === 'decks' ? 'Todos tus decks, organizados y listos para analizar.' : 'Una mesa de trabajo para afinar cada decisión.'}</p></div>
                <button className="button button-primary new-deck-button" onClick={() => chooseTab('builder')}><span>＋</span> Nuevo deck</button>
              </div>

              <div className="welcome-banner">
                <div className="banner-copy"><span className="banner-kicker">TU SIGUIENTE JUGADA EMPIEZA AQUÍ</span><h2>Construye con intención.</h2><p>Valida tu lista, descubre puntos sin verificar y llega al duelo con un plan.</p><button className="button button-light" onClick={() => chooseTab('builder')}>Crear un deck <span>↗</span></button></div>
                <div className="banner-art" aria-hidden="true"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="orb-core">D</div><span className="spark spark-one">✦</span><span className="spark spark-two">✧</span><span className="spark spark-three">✦</span></div>
              </div>

              <div className="stat-grid">
                <StatCard label="DECKS GUARDADOS" value={decks.length} foot="versionados y listos" icon="▤" />
                <StatCard label="CARTAS EN TUS LISTAS" value={totalCards} foot="Main + Extra deck" icon="◈" />
                <StatCard label="FORMATO ACTIVO" value="Genesys" foot={activePointList ? `Lista ${activePointList.version}` : 'Sin lista de puntos'} icon="✦" />
                <StatCard label="PRESUPUESTO" value={activeDeck?.point_budget ?? '—'} foot={activeDeck?.point_budget ? 'puntos configurados' : 'configúralo en tu deck'} icon="◎" />
              </div>

              <div className="content-grid">
                <section className="panel decks-panel">
                  <div className="section-heading"><div><span className="eyebrow">TU WORKSPACE</span><h2>{tab === 'decks' ? 'Todos los decks' : 'Decks recientes'}</h2></div><button className="text-button" onClick={() => chooseTab('decks')}>Ver todo <span>→</span></button></div>
                  {decks.length ? (
                    <div className="deck-table">
                      <div className="deck-table-head"><span>NOMBRE</span><span>FORMATO</span><span>TAMAÑO</span><span>ESTADO</span><span /></div>
                      {decks.slice(0, tab === 'decks' ? undefined : 5).map((deck) => (
                        <button className={`deck-row ${activeDeckId === deck.id ? 'selected' : ''}`} key={deck.id} onClick={() => { if (activeDeckId !== deck.id) { setActiveDeck(null); setFailedDeckId(null); setActiveDeckId(deck.id) } setTab('overview') }}>
                          <span className="deck-name-cell"><span className="deck-mini-icon">✦</span><span><strong>{deck.name}</strong><small>Actualizado {new Date(deck.updated_at).toLocaleDateString()}</small></span></span>
                          <span className="format-cell">{deck.format}</span>
                          <span className="size-cell">{deck.sizes ? `${deck.sizes.main} / ${deck.sizes.extra} / ${deck.sizes.side}` : '—'}</span>
                          <span><StatusPill status={deck.status} /></span>
                          <span className="row-arrow">→</span>
                        </button>
                      ))}
                    </div>
                  ) : <EmptyState title="Tu workspace está vacío" body="Importa tu primera lista para ver su legalidad, puntos y estadísticas." action={<button className="button button-primary" onClick={() => chooseTab('builder')}>Crear primer deck</button>} />}
                </section>

                <aside className="panel analysis-panel">
                  <div className="section-heading"><div><span className="eyebrow">ANÁLISIS RECIENTE</span><h2>{activeDeck?.name || 'Resumen'}</h2></div><span className="analysis-mark">⌁</span></div>
                  {loadingDeck ? <div className="loading-line"><span className="spinner" /> Cargando análisis…</div> : activeDeck ? (
                    <>
                      <div className="analysis-status"><StatusPill status={activeDeck.analysis?.validation.status} /><span>v{activeDeck.version.number}</span></div>
                      <div className="deck-size-bars">
                        {(['main', 'extra', 'side'] as const).map((section) => {
                          const count = activeDeck.analysis.validation.sizes[section]
                          const max = section === 'main' ? 60 : section === 'extra' ? 15 : 10
                          const limit = section === 'main' ? '40–60' : `≤${max}`
                          return <div className="bar-row" key={section}><div><span>{section === 'main' ? 'Main deck' : section === 'extra' ? 'Extra deck' : 'Side deck'}</span><strong>{count}<small> / {limit}</small></strong></div><div className="bar-track"><span className={section} style={{ width: `${Math.min(100, (count / max) * 100)}%` }} /></div></div>
                        })}
                      </div>
                      <div className="analysis-metrics"><span><small>PUNTOS</small><strong>{activeDeck.analysis.validation.points.main_extra}</strong></span><i /><span><small>NO VERIFICADAS</small><strong>{activeDeck.analysis.validation.points.unverified_cards.length}</strong></span><i /><span><small>DESCONOCIDAS</small><strong>{activeDeck.analysis.stats.unresolved_cards}</strong></span></div>
                      <div className="issue-preview">{activeDeck.analysis.validation.issues.slice(0, 2).map((issue) => <p key={issue.code} className={`issue-line ${issue.severity}`}><span>{issue.severity === 'error' ? '!' : 'i'}</span>{issue.message}</p>)}{activeDeck.analysis.validation.issues.length === 0 && <p className="all-clear">✓ Sin problemas detectados en esta versión.</p>}</div>
                      <div className="analysis-actions">
                        <button className="button button-primary" onClick={() => chooseTab('strategy')}>Inteligencia estratégica <span>↗</span></button>
                        <button className="button button-outline" onClick={startDeckEdit}>Ver y editar deck</button>
                        <button className="button button-danger" disabled={deletingDeck} onClick={() => void deleteActiveDeck()}>{deletingDeck ? 'Eliminando…' : 'Eliminar deck'}</button>
                        <button className="button button-outline" onClick={() => void exportDeck('txt')}>Exportar .txt</button>
                        <button className="button button-primary" onClick={() => void exportDeck('ydk')}>Exportar .ydk <span>↗</span></button>
                      </div>
                    </>
                  ) : <EmptyState title="Sin análisis todavía" body="Guarda un deck para consultar sus puntos y reglas." />}
                </aside>
              </div>
            </section>
          )}
        </div>
      </main>
    </div>
  )
}

function CardThumbnail({ card, size = 'medium' }: { card: Card; size?: 'small' | 'medium' | 'large' }) {
  const imageCandidates = [...new Set([
    card.image_small_url,
    card.image_url,
    `https://images.ygoprodeck.com/images/cards/${card.ygopro_id}.jpg`,
  ].filter((url): url is string => Boolean(url)))]
  const [imageIndex, setImageIndex] = useState(0)

  useEffect(() => {
    setImageIndex(0)
  }, [card.ygopro_id, card.image_small_url, card.image_url])

  const image = imageCandidates[imageIndex]
  return (
    <span className={`combo-card-thumb ${size}`} title={card.name}>
      {image ? (
        <img
          src={image}
          alt={card.name}
          loading="lazy"
          onError={() => setImageIndex((current) => current + 1)}
        />
      ) : <span className="combo-card-placeholder" aria-label={card.name}>✦</span>}
    </span>
  )
}

type ComboSimulationResult = {
  status: string
  detail: string
  steps: Array<{ step: number; status: string; from: Card; to: Card; reason?: string; zone_transfer?: string; source_assumption?: string; unresolved_requirements?: Array<{ kind: string; value: string }> }>
  final_state?: Record<string, Array<{ card: Card; quantity: number }>>
  limitations?: string[]
}

function StrategyReportView({ report, deck }: { report: StrategyReport; deck: DeckDetail }) {
  const [simulationHandIds, setSimulationHandIds] = useState<number[]>([])
  const [selectedHandCardId, setSelectedHandCardId] = useState('')
  const [simulationLineIndex, setSimulationLineIndex] = useState('0')
  const [interruptAtStep, setInterruptAtStep] = useState('none')
  const [simulationResult, setSimulationResult] = useState<ComboSimulationResult | null>(null)
  const [simulationLoading, setSimulationLoading] = useState(false)
  const mainDeckCards = deck.cards.filter((entry) => entry.section === 'main' && entry.card)
  const selectedComboLine = report.combo_discovery.lines[Number(simulationLineIndex)]

  function addSimulationHandCard() {
    const cardId = Number(selectedHandCardId)
    const entry = mainDeckCards.find((item) => item.card?.ygopro_id === cardId)
    if (!entry || !entry.card) return
    const currentCount = simulationHandIds.filter((id) => id === cardId).length
    if (currentCount >= entry.quantity) return
    setSimulationHandIds((current) => [...current, cardId])
    setSimulationResult(null)
  }

  async function runComboSimulation() {
    if (!simulationHandIds.length) return
    setSimulationLoading(true)
    setSimulationResult(null)
    try {
      const result = await api<ComboSimulationResult>(`/decks/${deck.id}/combo-simulation/?version=${deck.version.number}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          line_index: Number(simulationLineIndex),
          starting_hand_ids: simulationHandIds,
          interrupt_at_step: interruptAtStep === 'none' ? null : Number(interruptAtStep),
        }),
      })
      setSimulationResult(result)
    } catch (error) {
      setSimulationResult({
        status: 'error',
        detail: error instanceof Error ? error.message : 'No se pudo simular la línea.',
        steps: [],
      })
    } finally {
      setSimulationLoading(false)
    }
  }

  const categoryLabel = (category: StrategyRecommendation['category']) => ({
    consistency: 'Consistencia',
    offensive: 'Ofensiva',
    defensive: 'Defensiva',
  })[category]
  const relationLabels: Record<string, string> = {
    searches: 'Busca',
    recovers: 'Recupera',
    summons: 'Invoca',
    sends_to_gy: 'Envía al Cementerio',
    destroys: 'Destruye',
    banishes: 'Destierra',
    negates: 'Niega',
    draws: 'Roba',
    returns: 'Devuelve',
    equips: 'Equipa',
    protects: 'Protege',
  }
  const zoneTransferLabels: Record<string, string> = {
    deck_to_hand: 'Deck → mano',
    gy_to_hand: 'Cementerio → mano',
    hand_to_field: 'Mano → campo',
    gy_to_field: 'Cementerio → campo',
    to_gy: '→ Cementerio',
  }

  return (
    <div className="strategy-report">
      <section className="panel strategy-summary">
        <div className="strategy-report-title"><div><span className={`strategy-mode ${report.mode}`}>{report.mode === 'ai' ? 'HIPÓTESIS IA' : 'ANÁLISIS LOCAL'}</span><h2>Informe · {report.playstyle} · prioridad {report.priority}</h2></div><small>Versión v{report.version} · {new Date(report.generated_at).toLocaleString()}</small></div>
        <p>{report.overview}</p>
        <div className="strategy-metrics">
          <span><small>CARTAS RECONOCIDAS</small><strong>{report.baseline.known_copies}</strong></span>
          <span><small>SIN RESOLVER</small><strong>{report.baseline.unresolved_copies}</strong></span>
          <span><small>MAIN / EXTRA / SIDE</small><strong>{report.baseline.sizes.main} / {report.baseline.sizes.extra} / {report.baseline.sizes.side}</strong></span>
          <span><small>PUNTOS MAIN + EXTRA</small><strong>{report.baseline.points.main_extra}{report.baseline.points.budget !== null ? ` / ${report.baseline.points.budget}` : ''}</strong></span>
        </div>
      </section>

      <section className="strategy-report-grid">
        <article className="panel strategy-section">
          <div className="strategy-section-heading"><span className="eyebrow">LECTURA MEDIBLE</span><h2>Hallazgos locales</h2></div>
          {report.findings.length ? <div className="strategy-observations">{report.findings.map((item, index) => (
            <div className="strategy-observation" key={`${item.title}-${index}`}><strong>{item.title}</strong><p>{item.detail}</p></div>
          ))}</div> : <p className="strategy-empty">No hay suficientes datos locales para mostrar hallazgos.</p>}
          <div className="strategy-composition">
            <strong>Composición del Main Deck</strong>
            {Object.entries(report.baseline.category_counts).map(([category, count]) => (
              <div className="strategy-composition-row" key={category}><span>{category}</span><span>{count} · {Math.round((report.baseline.category_ratios[category] || 0) * 100)}%</span></div>
            ))}
          </div>
        </article>
        <article className="panel strategy-section">
          <div className="strategy-section-heading"><span className="eyebrow">CONTEXTO Y LÍMITES</span><h2>Alcance del informe</h2></div>
          <ul className="strategy-limitations">{report.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul>
          <p className="strategy-point-list">Lista de puntos: {report.baseline.points.point_list?.version || 'sin lista activa'} · {report.baseline.points.complete ? 'datos completos' : 'datos incompletos'}</p>
        </article>
      </section>

      <section className="panel strategy-section">
        <div className="strategy-section-heading">
          <span className="eyebrow">RESUMEN TÁCTICO · {report.role_assessments.length} CARTAS</span>
          <h2>Funciones detectadas</h2>
          <p>Vista resumida. Abre una carta para consultar requisitos, costes y texto de respaldo.</p>
        </div>
        {report.role_assessments.length ? (
          <div className="strategy-role-list">
            {report.role_assessments.map((item, index) => (
              <details className="strategy-role-item" key={`${item.title}-${index}`}>
                <summary>
                  <span className="strategy-role-name">{item.title}</span>
                  <span className="strategy-role-tags">
                    {item.roles?.map((role) => <span className="strategy-role-tag" key={role}>{({ starter: 'Inicio', extender: 'Extensión', interaction: 'Interacción', protection: 'Protección', recovery: 'Recuperación', draw: 'Robo' } as Record<string, string>)[role] || role}</span>)}
                  </span>
                  <small>{({ autonomous_candidate: 'Sin requisito detectado', conditional: 'Condicionada', state_dependent_candidate: 'Depende del estado', context_dependent: 'Depende del contexto', not_detected: 'Sin señal' } as Record<string, string>)[item.activation_profile || ''] || 'Ver detalle'}</small>
                </summary>
                <div className="strategy-role-detail">
                  {item.evidence?.[0] && <div className="strategy-role-card"><CardThumbnail card={item.evidence[0]} size="small" /><strong>{item.title}</strong></div>}
                  {item.conditions?.length ? <p><strong>Requisitos:</strong> {item.conditions.map((entry) => entry.text).join(' · ')}</p> : null}
                  {item.possible_costs?.length ? <p><strong>Costes:</strong> {item.possible_costs.map((entry) => entry.text).join(' · ')}</p> : null}
                  {item.role_evidence?.length ? <p><strong>Texto detectado:</strong> {item.role_evidence.flatMap((entry) => entry.matches).slice(0, 2).join(' · ')}</p> : null}
                </div>
              </details>
            ))}
          </div>
        ) : <p className="strategy-empty">No se detectaron señales textuales suficientes para sugerir funciones.</p>}
      </section>

      <section className="panel strategy-section">
        <div className="strategy-section-heading">
          <span className="eyebrow">ARQUITECTURA DEL DECK</span>
          <h2>Paquetes y motores candidatos</h2>
          <p>{report.engine_analysis.architecture === 'hybrid' ? 'Construcción con varios paquetes candidatos' : report.engine_analysis.architecture === 'single_package_candidate' ? 'Un paquete candidato' : 'Sin paquetes de arquetipo suficientes'} · {report.engine_analysis.package_candidate_count ?? report.engine_analysis.engine_count} paquetes candidatos · {report.engine_analysis.main_copy_count} copias reconocidas.</p>
        </div>
        {report.engine_analysis.engines.length || report.engine_analysis.isolated_archetype_cards?.length || report.engine_analysis.generic_support ? (
          <div className="strategy-observations">
            {report.engine_analysis.engines.map((engine) => (
              <article className="strategy-observation" key={engine.key}>
                <div className="strategy-relation-pair"><strong>{engine.name}</strong><span>{engine.position === 'primary' ? 'Mayor cantidad' : engine.position === 'co_primary' ? 'Empate en cantidad' : 'Menor cantidad'}</span></div>
                <p>{engine.copy_count} copias · {engine.share_percent}% del Main Deck · {engine.distinct_card_count ?? engine.cards.length} cartas distintas</p>
                <p className="strategy-muted">Paquete candidato por metadatos; su función como motor aún no está validada.</p>
              </article>
            ))}
            {report.engine_analysis.isolated_archetype_cards?.map((item) => (
              <article className="strategy-observation" key={item.name}>
                <div className="strategy-relation-pair"><strong>{item.name}</strong><span>Carta aislada</span></div>
                <p>{item.copy_count} copias · {item.share_percent}% del Main Deck · no cuenta como motor independiente.</p>
              </article>
            ))}
            {report.engine_analysis.generic_support && (
              <article className="strategy-observation">
                <strong>Cartas sin arquetipo asignado</strong>
                <p>{report.engine_analysis.generic_support.copy_count} copias · {report.engine_analysis.generic_support.share_percent}% del Main Deck. Su función debe evaluarse por efectos y relaciones, no asumirse neutral.</p>
              </article>
            )}
          </div>
        ) : <p className="strategy-empty">No hay paquetes candidatos identificados. Las cartas siguen participando en el resto del análisis.</p>}
        <div className="strategy-observations">
          <h3>Compatibilidad estructural detectada</h3>
          {report.structural_compatibility_analysis?.matches.length ? (
            report.structural_compatibility_analysis.matches.slice(0, 20).map((match, index) => (
              <article className="strategy-observation" key={`${match.source_card.ygopro_id}-${match.supporting_card.ygopro_id}-${index}`}>
                <div className="strategy-relation-pair"><strong>{match.source_package}</strong><span>← apoyo desde {match.supporting_package}</span></div>
                <p><strong>{match.source_card.name}</strong> ({match.source_attribute}) tiene un requisito de revelar un monstruo con atributo {match.requirement === "reveal_same_attribute" ? "igual" : "diferente"}.</p>
                <p><strong>{match.supporting_card.name}</strong> ({match.matching_attribute}) cumple ese filtro textual si está en la mano.</p>
                <details className="strategy-evidence-details"><summary>Ver evidencia del efecto</summary><p>{match.evidence}</p></details>
                <p className="strategy-muted">Compatibilidad estructural potencial; no confirma disponibilidad en mano ni activación legal.</p>
              </article>
            ))
          ) : <p className="strategy-empty">No se detectaron requisitos explícitos de este tipo que otro paquete pueda satisfacer. No se concluye incompatibilidad.</p>}
          <ul className="strategy-limitations">
            {(report.structural_compatibility_analysis?.limitations || []).map((limitation) => <li key={limitation}>{limitation}</li>)}
          </ul>
        </div>
        <div className="strategy-observations">
          <h3>Recursos que los efectos producen o consumen</h3>
          <p className="strategy-muted">Inventario textual inicial para detectar si un motor puede habilitar recursos que otro necesita. Todavía no afirma que exista una combinación ejecutable.</p>
          {report.resource_profile_analysis?.profiles.length ? (
            report.resource_profile_analysis.profiles.map((profile) => (
              <article className="strategy-observation" key={profile.card.ygopro_id}>
                <div className="strategy-relation-pair"><strong>{profile.card.name}</strong><span>{profile.section === 'main' ? 'Main Deck' : 'Extra Deck'} · {profile.quantity} copia(s)</span></div>
                {profile.signals.map((signal, index) => (
                  <div key={index}>
                    <p><strong>{({ provides_gy_card: 'Produce recurso en Cementerio', provides_hand_card: 'Recupera recurso a la mano', provides_field_body: 'Invoca desde otra zona', consumes_hand_card: 'Consume carta de la mano', consumes_hand_monster: 'Requiere revelar monstruo de la mano', consumes_gy_card: 'Consume o selecciona recurso del Cementerio' } as Record<string, string>)[signal.kind] || signal.kind}</strong> · {signal.operation}</p>
                    <p>{signal.evidence}</p>
                  </div>
                ))}
              </article>
            ))
          ) : <p className="strategy-empty">No se detectaron movimientos de recursos cubiertos por los patrones actuales.</p>}
          <ul className="strategy-limitations">
            {(report.resource_profile_analysis?.limitations || []).map((limitation) => <li key={limitation}>{limitation}</li>)}
          </ul>
        </div>
        <div className="strategy-observations">
          <h3>Relaciones funcionales entre motores</h3>
          <p className="strategy-muted">Se muestran coincidencias explícitas entre recursos que una carta produce y otra consume. Son candidatos de apoyo, no combos confirmados.</p>
          <p className="strategy-muted">
            Relaciones detectadas: {Object.entries(report.functional_synergy_analysis?.classification_counts || {}).map(([kind, count]) => `${({ support: 'apoyo', dependency: 'dependencia', complementarity_candidate: 'complementariedad candidata', interference_candidate: 'interferencia candidata' } as Record<string, string>)[kind] || kind}: ${count}`).join(' · ') || 'ninguna'}.
          </p>
          {report.functional_synergy_analysis?.relations.length ? (
            report.functional_synergy_analysis.relations.slice(0, 30).map((relation, index) => (
              <article className="strategy-observation" key={`${relation.provider_card.ygopro_id}-${relation.consumer_card.ygopro_id}-${index}`}>
                <div className="strategy-relation-pair"><strong>{relation.source_package}</strong><span>apoya →</span><strong>{relation.target_package}</strong></div>
                <p><strong>{relation.provider_card.name}</strong> puede producir el recurso que utiliza <strong>{relation.consumer_card.name}</strong>.</p>
                <p>Recurso: {({ graveyard_card: 'carta en Cementerio', hand_card: 'carta en mano', hand_monster: 'monstruo en mano', monster_on_field: 'monstruo en el campo' } as Record<string, string>)[relation.resource] || relation.resource} · {relation.provider_operation} → {relation.consumer_operation}</p>
                <details className="strategy-evidence-details"><summary>Evidencia y disponibilidad</summary><p><strong>Proveedor:</strong> {relation.provider_evidence}</p><p><strong>Consumidor:</strong> {relation.consumer_evidence}</p>
                  {relation.resource_availability ? <div><p><strong>Recurso en la zona de origen:</strong> {({ target_present_in_deck: 'Objetivo elegible presente en el Deck', requires_starting_hand: 'Requiere que el objetivo esté en la mano', requires_prior_graveyard_setup: 'Requiere preparación previa del Cementerio', no_matching_card_in_source_zone: 'No hay objetivo elegible en la zona de origen', unverified_selector: 'Selector no verificado', unresolved: 'Movimiento no cubierto' } as Record<string, string>)[relation.resource_availability.status] || relation.resource_availability.status}</p><p>{relation.resource_availability.detail}</p>
                    {relation.resource_availability.eligible_cards?.length ? <p><strong>Cartas elegibles:</strong> {relation.resource_availability.eligible_cards.map((entry) => `${entry.quantity}× ${entry.card.name}`).join(' · ')}</p> : null}
                  </div> : null}
                </details>
                <p className="strategy-muted">Candidato funcional. La disponibilidad comprueba composición de zonas, no activación, timing, costes ni resolución legal.</p>
              </article>
            ))
          ) : <p className="strategy-empty">No se encontró una coincidencia de recursos compatible entre paquetes. Los pares permanecen sin evaluar; no se consideran incompatibles.</p>}
          {report.functional_synergy_analysis?.generic_resource_matches.length ? (
            <div className="strategy-observations">
              <h4>Coincidencias genéricas de recursos (no son apoyo confirmado)</h4>
              <p className="strategy-muted">
                {report.functional_synergy_analysis.generic_resource_match_count} coincidencias comparten una zona o clase de recurso, pero al menos un efecto no identifica qué carta o categoría concreta necesita. Se conservan como pistas secundarias y no cuentan como apoyo ni complementariedad.
              </p>
              {report.functional_synergy_analysis.generic_resource_matches.slice(0, 20).map((item, index) => (
                <article className="strategy-observation" key={`generic-resource-${item.provider_card.ygopro_id}-${item.consumer_card.ygopro_id}-${index}`}>
                  <p><strong>{item.provider_card.name}</strong> → <strong>{item.consumer_card.name}</strong></p>
                  <p className="strategy-muted">{item.provider_package} → {item.consumer_package} · {item.resource} · coincidencia genérica</p>
                  <details className="strategy-evidence-details"><summary>Ver textos y disponibilidad</summary>
                    <p><strong>Produce:</strong> {item.provider_evidence}</p>
                    <p><strong>Consume/requiere:</strong> {item.consumer_evidence}</p>
                    {item.resource_availability ? <p>{item.resource_availability.detail}</p> : null}
                  </details>
                </article>
              ))}
            </div>
          ) : null}
          {report.functional_synergy_analysis?.eligibility_reviews.length ? (
            <div className="strategy-observations">
              <h4>Coincidencias de recursos descartadas o no verificadas</h4>
              <p className="strategy-muted">
                {report.functional_synergy_analysis.ineligible_resource_match_count} no elegibles · {report.functional_synergy_analysis.unverified_resource_match_count} sin evidencia suficiente. No se cuentan como apoyo funcional.
              </p>
              {report.functional_synergy_analysis.eligibility_reviews.slice(0, 20).map((item, index) => (
                <article className="strategy-observation" key={`eligibility-${item.provider_card.ygopro_id}-${item.consumer_card.ygopro_id}-${index}`}>
                  <p><strong>{item.provider_card.name}</strong> → <strong>{item.consumer_card.name}</strong></p>
                  <p className="strategy-muted">{item.provider_package} → {item.consumer_package} · {item.resource} · {item.eligibility === 'ineligible' ? 'No elegible' : 'No verificado'}</p>
                  <p>{item.evidence.join(', ')}</p>
                </article>
              ))}
            </div>
          ) : null}
          {report.functional_synergy_analysis?.interference_candidates.length ? (
            <div className="strategy-observations">
              <h4>Posibles interferencias por restricciones de Invocación Especial</h4>
              {report.functional_synergy_analysis.interference_candidates.slice(0, 20).map((item, index) => (
                <article className="strategy-observation" key={`${item.restricting_card.ygopro_id}-${item.potentially_affected_card.ygopro_id}-${index}`}>
                  <div className="strategy-relation-pair"><strong>{item.source_package}</strong><span>posible restricción →</span><strong>{item.target_package}</strong></div>
                  <p><strong>{item.restricting_card.name}</strong> contiene una restricción que podría afectar a <strong>{item.potentially_affected_card.name}</strong>.</p>
                  <details className="strategy-evidence-details"><summary>Ver texto de respaldo</summary><p>{item.restriction_evidence}</p><p>{item.affected_card_evidence}</p></details>
                  <p className="strategy-muted">Riesgo candidato: requiere validar cuándo se aplica la restricción y si la otra carta necesita Invocación Especial en ese momento.</p>
                </article>
              ))}
            </div>
          ) : null}
          {report.functional_synergy_analysis?.package_assessments.map((pair) => (
            <p className="strategy-muted" key={`${pair.package_a}-${pair.package_b}`}>{pair.package_a} + {pair.package_b}: {pair.assessment}</p>
          ))}
          <ul className="strategy-limitations">
            {(report.functional_synergy_analysis?.limitations || []).map((limitation) => <li key={limitation}>{limitation}</li>)}
          </ul>
        </div>
        {report.package_relationship_analysis?.observed_connections.length ? (
          <div className="strategy-observations">
            <h3>Conexiones observadas entre paquetes</h3>
            {report.package_relationship_analysis.observed_connections.map((connection, index) => (
              <article className="strategy-observation" key={index}>
                <div className="strategy-relation-pair"><strong>{connection.source_package}</strong><span>→ {connection.target_package}</span></div>
                <p>{connection.relationship_count} referencias · {connection.relation_types.join(', ') || 'referencia sin acción clasificada'}</p>
                {connection.evidence.slice(0, 2).map((evidence, evidenceIndex) => <p key={evidenceIndex}>{evidence.source} → {evidence.target}: {evidence.text}</p>)}
                <p className="strategy-muted">Conexión textual observada; no equivale a sinergia validada.</p>
              </article>
            ))}
          </div>
        ) : <p className="strategy-empty">No se detectaron conexiones textuales entre paquetes. Esto no demuestra que no exista sinergia.</p>}
        <p className="strategy-muted">No se calcula una puntuación de sinergia. Los paquetes se proponen por metadatos y diversidad de cartas; las conexiones son observaciones textuales, no pruebas de compatibilidad ni recomendaciones de pureza.</p>
      </section>

      <section className="panel strategy-section">
        <div className="strategy-section-heading">
          <span className="eyebrow">CONEXIONES TEXTUALES</span>
          <h2>Relaciones entre cartas</h2>
          <p>{report.card_relationships.relationships.filter((relation) => relation.reference_kind !== 'archetype').length} menciones directas · {report.card_relationships.relationships.filter((relation) => relation.reference_kind === 'archetype').length} inferencias por arquetipo.</p>
        </div>
        {report.card_relationships.relationships.some((relation) => relation.reference_kind !== 'archetype') ? (
          <div className="strategy-observations">
            {report.card_relationships.relationships.filter((relation) => relation.reference_kind !== 'archetype').slice(0, 12).map((relation, index) => (
              <article className="strategy-observation" key={`${relation.source.ygopro_id}-${relation.target.ygopro_id}-${index}`}>
                <div className="strategy-relation-pair"><strong>{relation.source.name}</strong><span>→</span><strong>{relation.target.name}</strong></div>
                <p>{relation.relation_types.length ? relation.relation_types.map((type) => relationLabels[type] || type).join(' · ') : 'Mención directa sin acción clasificada'}{relation.zone_transfers?.length ? ` · ${relation.zone_transfers.map((transfer) => zoneTransferLabels[transfer] || transfer).join(' · ')}` : ''}</p>
                <details className="strategy-evidence-details"><summary>Ver texto de respaldo</summary><p>{relation.evidence}</p></details>
              </article>
            ))}
          </div>
        ) : <p className="strategy-empty">No se encontraron menciones directas entre cartas del deck.</p>}
        {report.card_relationships.relationships.some((relation) => relation.reference_kind === 'archetype') && (
          <details className="strategy-inferred-relations">
            <summary>Ver relaciones inferidas por arquetipo ({report.card_relationships.relationships.filter((relation) => relation.reference_kind === 'archetype').length})</summary>
            <p className="strategy-muted">El motor comprueba categoría y algunos filtros explícitos (nivel, atributo y raza). Los requisitos no interpretados siguen siendo hipótesis.</p>
            <div className="strategy-observations">
              {report.card_relationships.relationships.filter((relation) => relation.reference_kind === 'archetype').slice(0, 10).map((relation, index) => (
                <article className="strategy-observation" key={`inferred-${relation.source.ygopro_id}-${relation.target.ygopro_id}-${index}`}>
                  <div className="strategy-relation-pair"><strong>{relation.source.name}</strong><span>→</span><strong>{relation.target.name}</strong></div>
                  <p>{relation.relation_types.map((type) => relationLabels[type] || type).join(' · ')}</p>
                  <p className="strategy-muted">{relation.validation}</p>
                  {relation.selector_validation?.unresolved_filters.length ? <p className="strategy-muted">Filtros pendientes: {relation.selector_validation.unresolved_filters.join(' · ')}</p> : null}
                  <details className="strategy-evidence-details"><summary>Ver texto de respaldo</summary><p>{relation.evidence}</p></details>
                </article>
              ))}
            </div>
          </details>
        )}
        <ul className="strategy-limitations">
          {report.card_relationships.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}
        </ul>
      </section>

      <section className="panel strategy-section">
        <div className="strategy-section-heading">
          <span className="eyebrow">LÍNEAS CANDIDATAS · {report.combo_discovery.candidate_line_count}</span>
          <h2>Descubrimiento de combos</h2>
          <p>Inicios detectados: {report.combo_discovery.starter_count}. Se muestran secuencias de dos o más acciones enlazadas.</p>
        </div>

        {(report.combo_discovery.strategic_routes?.route_count || report.combo_discovery.strategic_routes?.type_conversion_count) ? <h3>Rutas estratégicas reconocidas</h3> : null}
        {report.combo_discovery.strategic_routes?.routes.map((route) => (
          <article className="strategy-observation" key={route.id}>
            <strong>{route.title}</strong><p>{route.validation}</p>
            <p><strong>Cartas principales:</strong> {route.cards.map((card) => card.name).join(' · ')}</p>
            <p><strong>Cuerpos compatibles:</strong> {route.supporting_cards.map((card) => card.name).join(' · ')}</p>
            <p><strong>Destinos Extra Deck:</strong> {route.extra_deck_targets.map((card) => card.name).join(' · ')}</p>
            <details className="strategy-evidence-details"><summary>Requisitos y evidencia</summary>
              <ul>{route.requirements.map((item) => <li key={item}>{item}</li>)}</ul>
              {route.missing_conditions.map((item) => <p key={item}>{item}</p>)}
              {Object.entries(route.evidence).map(([key, value]) => <p key={key}>{key}: {value}</p>)}
            </details>
          </article>
        ))}
        {report.combo_discovery.strategic_routes?.type_conversion_synergies.map((item) => (
          <article className="strategy-observation" key={item.card.ygopro_id}>
            <strong>{item.card.name}: conversión de Tipo y ATK</strong><p>{item.strategic_note}</p>
            <p>Máquinas en el Main: {item.deck_machine_cards.map((card) => card.name).join(' · ')}</p>
            <p>{item.evidence.join(' · ')}</p>
            {item.limitations.map((limitation) => <small key={limitation}>{limitation}</small>)}
          </article>
        ))}
        {report.combo_discovery.functional_link_candidates?.length ? (
          <div className="strategy-observations">
            <h3>Enlaces funcionales candidatos</h3>
            <p className="strategy-muted">Relaciones de dos cartas detectadas por producción y consumo de recursos. Se muestran como conexiones potenciales, no como secuencias ejecutables.</p>
            {report.combo_discovery.functional_link_candidates.slice(0, 20).map((candidate, index) => (
              <article className="strategy-observation" key={`${candidate.provider_card.ygopro_id}-${candidate.consumer_card.ygopro_id}-${index}`}>
                <div className="strategy-relation-pair"><strong>{candidate.provider_card.name}</strong><span>→</span><strong>{candidate.consumer_card.name}</strong></div>
                <p>{candidate.provider_package} → {candidate.consumer_package} · recurso: {candidate.resource} · {candidate.classification}</p>
                <details className="strategy-evidence-details"><summary>Ver requisitos y evidencia</summary><p><strong>Produce:</strong> {candidate.provider_evidence}</p><p><strong>Consume/requiere:</strong> {candidate.consumer_evidence}</p>
                  {candidate.resource_availability ? <div><p><strong>Disponibilidad del recurso:</strong> {({ target_present_in_deck: 'Objetivo elegible presente en el Deck', requires_starting_hand: 'Requiere que el objetivo esté en la mano', requires_prior_graveyard_setup: 'Requiere preparación previa del Cementerio', no_matching_card_in_source_zone: 'No hay objetivo elegible en la zona de origen', unverified_selector: 'Selector no verificado', unresolved: 'Movimiento no cubierto' } as Record<string, string>)[candidate.resource_availability.status] || candidate.resource_availability.status}</p><p>{candidate.resource_availability.detail}</p>
                    {candidate.resource_availability.eligible_cards?.length ? <p><strong>Objetivos posibles:</strong> {candidate.resource_availability.eligible_cards.map((entry) => `${entry.quantity}× ${entry.card.name}`).join(' · ')}</p> : null}
                  </div> : null}
                </details>
                <p className="strategy-muted">La disponibilidad se calcula sobre la composición del deck; no confirma activación, timing ni resolución legal.</p>
              </article>
            ))}
          </div>
        ) : null}
        {report.combo_discovery.lines.length ? (
          <div className="strategy-observations">
            {report.combo_discovery.lines.map((line, index) => (
              <article className="strategy-observation" key={line.cards.map(card => card.ygopro_id).join('-') + '-' + index}>
                <div className="combo-visual-line" aria-label={line.cards.map(card => card.name).join(' seguido de ')}>
                  {line.cards.map((card, cardIndex) => (
                    <Fragment key={card.ygopro_id}>
                      <div className="combo-visual-item">
                        <CardThumbnail card={card} size="medium" />
                        <span>{card.name}</span>
                      </div>
                      {cardIndex < line.cards.length - 1 && <span className="combo-visual-arrow" aria-hidden="true">→</span>}
                    </Fragment>
                  ))}
                </div>
                <p>{line.step_count} pasos · Candidato textual (no confirmado){line.cross_engine ? ' · Conexión entre motores' : ''}</p>
                {line.functional_support_evidence?.length ? (
                  <details className="strategy-evidence-details">
                    <summary>Evidencia funcional adicional ({line.functional_support_evidence.length})</summary>
                    {line.functional_support_evidence.map((relation, relationIndex) => (
                      <p key={relationIndex}>{relation.provider_card.name} → {relation.consumer_card.name}: recurso {relation.resource}. Esta evidencia no confirma que sea un paso de la línea.</p>
                    ))}
                  </details>
                ) : null}
                {line.engine_path?.length ? <p className="strategy-muted">Motores: {line.engine_path.join(' → ')}</p> : null}
                {line.steps.map((step, stepIndex) => (
                  <details className="strategy-evidence-details" key={stepIndex}>
                    <summary>
                      <span className="combo-step-heading">
                        <CardThumbnail card={step.from} size="small" />
                        <span>{step.from.name} → {step.to.name}: {step.actions.join(' · ')}</span>
                        <CardThumbnail card={step.to} size="small" />
                      </span>
                    </summary>
                    <p>{step.evidence}</p>
                    {step.requirements.length > 0 && (
                      <p><strong>Pistas de requisitos:</strong> {step.requirements.map(item => item.value).join(' · ')}</p>
                    )}
                    {step.potential_interruption_windows.length > 0 && (
                      <div>
                        <strong>Posibles ventanas de interacción</strong>
                        <ul>{step.potential_interruption_windows.map((window, windowIndex) => <li key={windowIndex}>{window.note}</li>)}</ul>
                      </div>
                    )}
                    <small>Evaluación: indicios textuales; no es una validación de reglas.</small>
                  </details>
                ))}
                <small>{line.validation}</small>
              </article>
            ))}
          </div>
        ) : <p className="strategy-empty">Todavía no se detectan secuencias de dos o más acciones enlazadas. Esto no significa que el deck no tenga combos; el motor aún requiere referencias literales entre cartas.</p>}
        {report.combo_discovery.lines.length > 0 && (
          <div className="strategy-observation">
            <strong>Simulador inicial de mano y secuencia</strong>
            <p>Selecciona una línea, construye una mano inicial con cartas del Main Deck y, opcionalmente, simula una interrupción exitosa antes de un paso.</p>
            <label>
              Línea candidata
              <select value={simulationLineIndex} onChange={(event) => { setSimulationLineIndex(event.target.value); setSimulationResult(null) }}>
                {report.combo_discovery.lines.map((line, index) => (
                  <option key={index} value={index}>{index + 1}. {line.cards.map((card) => card.name).join(' → ')}</option>
                ))}
              </select>
            </label>
            <label>
              Carta para agregar a la mano
              <select value={selectedHandCardId} onChange={(event) => setSelectedHandCardId(event.target.value)}>
                <option value="">Selecciona una carta del Main Deck</option>
                {mainDeckCards.filter((entry) => entry.card).map((entry) => (
                  <option key={entry.card!.ygopro_id} value={entry.card!.ygopro_id}>
                    {entry.card!.name} · {simulationHandIds.filter((id) => id === entry.card!.ygopro_id).length}/{entry.quantity}
                  </option>
                ))}
              </select>
            </label>
            <button className="button button-secondary" type="button" onClick={addSimulationHandCard} disabled={!selectedHandCardId}>Agregar a la mano</button>
            <div className="strategy-evidence">
              <strong>Mano inicial ({simulationHandIds.length})</strong>
              {simulationHandIds.length ? (
                <div className="combo-card-strip">{simulationHandIds.map((id, index) => {
                  const card = mainDeckCards.find((entry) => entry.card?.ygopro_id === id)?.card
                  return card ? (
                    <div className="combo-hand-card" key={`${id}-${index}`}>
                      <CardThumbnail card={card} size="small" />
                      <span>{card.name}</span>
                      <button type="button" className="button button-ghost" onClick={() => { setSimulationHandIds((current) => current.filter((_, itemIndex) => itemIndex !== index)); setSimulationResult(null) }}>Quitar</button>
                    </div>
                  ) : null
                })}</div>
              ) : <p>Aún no has agregado cartas.</p>}
            </div>
            <label>
              Interrupción hipotética
              <select value={interruptAtStep} onChange={(event) => { setInterruptAtStep(event.target.value); setSimulationResult(null) }}>
                <option value="none">Sin interrupción</option>
                {selectedComboLine?.steps.map((step, index) => (
                  <option key={index} value={index + 1}>Interrumpir antes del paso {index + 1}: {step.from.name} → {step.to.name}</option>
                ))}
              </select>
            </label>
            <button className="button button-primary" type="button" onClick={() => void runComboSimulation()} disabled={simulationLoading || !simulationHandIds.length}>
              {simulationLoading ? 'Simulando…' : 'Simular secuencia'}
            </button>
            {simulationResult && (
              <div className="strategy-evidence">
                <strong>Resultado: {({ completed: 'Secuencia recorrida', interrupted: 'Interrumpida', blocked: 'Bloqueada', incomplete: 'Incompleta', invalid_hand: 'Mano inválida', invalid_line: 'Línea inválida', error: 'Error' } as Record<string, string>)[simulationResult.status] || simulationResult.status}</strong>
                <p>{simulationResult.detail}</p>
                {simulationResult.steps.map((step) => (
                  <div key={step.step}>
                    <p>Paso {step.step}: {step.from.name} → {step.to.name} · {step.status}{step.zone_transfer ? ` · ${step.zone_transfer}` : ''}{step.reason ? ` · ${step.reason}` : ''}</p>
                    {step.unresolved_requirements?.length ? <small>Requisitos sin validar: {step.unresolved_requirements.map((item) => item.value).join(' · ')}</small> : null}
                    {step.source_assumption ? <small>{step.source_assumption}</small> : null}
                  </div>
                ))}
                {simulationResult.final_state && (
                  <div>
                    <p><strong>Estado final estimado</strong></p>
                    {(['hand', 'field', 'gy', 'deck_remaining', 'extra_deck_remaining'] as const).map((zone) => (
                      <div className="combo-zone" key={zone}>
                        <strong>{({ hand: 'Mano', field: 'Campo', gy: 'Cementerio', deck_remaining: 'Deck restante', extra_deck_remaining: 'Extra Deck restante' })[zone]}</strong>
                        {simulationResult.final_state?.[zone]?.length ? (
                          <div className="combo-card-strip">{simulationResult.final_state[zone].map((entry) => (
                            <div className="combo-zone-card" key={entry.card.ygopro_id}>
                              <CardThumbnail card={entry.card} size="small" />
                              <span>{entry.quantity}× {entry.card.name}</span>
                            </div>
                          ))}</div>
                        ) : <small>—</small>}
                      </div>
                    ))}
                  </div>
                )}
                {simulationResult.limitations?.map((limitation) => <small key={limitation}>{limitation}<br /></small>)}
              </div>
            )}
          </div>
        )}
        <ul className="strategy-limitations">
          {report.combo_discovery.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}
        </ul>
      </section>

      {(report.strengths.length > 0 || report.risks.length > 0 || report.mode === 'ai') && (
        <>
          <StrategyObservationSection title={report.mode === 'ai' ? 'Fortalezas observadas' : 'Señales favorables'} items={report.strengths} empty="No se identificaron señales favorables adicionales con la evidencia disponible." />
          <StrategyObservationSection title={report.mode === 'ai' ? 'Riesgos observados' : 'Aspectos por revisar'} items={report.risks} empty="No se identificaron aspectos adicionales que requieran revisión." />
          {report.mode === 'ai' && (
          <section className="panel strategy-section">
            <div className="strategy-section-heading"><span className="eyebrow">CANDIDATAS LOCALES: {report.candidate_pool_size}</span><h2>Recomendaciones hipotéticas</h2></div>
            {report.recommendations.length ? <div className="strategy-recommendations">{report.recommendations.map((recommendation, index) => (
              <article className="strategy-recommendation" key={`${recommendation.card.ygopro_id}-${index}`}>
                <div className="strategy-recommendation-heading">
                  <CardThumbnail card={recommendation.card} size="medium" />
                  <div><span className="strategy-category">{categoryLabel(recommendation.category)}</span><h3>{recommendation.card.name}</h3><small>{recommendation.role} · sugerencia de {recommendation.quantity} copia(s)</small></div>
                  {recommendation.card.points !== undefined && <span className="strategy-card-points">{recommendation.card.points ?? '—'} pts</span>}
                </div>
                <p>{recommendation.reason}</p><p><strong>Sinergia:</strong> {recommendation.synergy}</p><p><strong>Beneficio esperado:</strong> {recommendation.expected_benefit}</p><p><strong>Desventaja:</strong> {recommendation.disadvantages}</p>
                {recommendation.replace_card && <p><strong>Posible reemplazo:</strong> {recommendation.remove_quantity} × {recommendation.replace_card.name}</p>}
                <div className={`strategy-projection ${recommendation.main_size_status === 'outside_limits' || recommendation.point_budget_status === 'over_budget' ? 'warning' : ''}`}>
                  Main estimado: {recommendation.projected_main_size} ({recommendation.main_size_status === 'within_limits' ? 'dentro del límite local' : 'fuera del límite local'})
                  <span>Presupuesto: {recommendation.projected_points === null ? 'no verificable' : `${recommendation.projected_points} pts`}{recommendation.point_budget_status === 'over_budget' ? ' · excedido' : ''}</span>
                </div>
                <div className="strategy-evidence"><strong>Evidencia del deck:</strong> {recommendation.evidence.map((card) => card.name).join(', ')}</div>
                <small className="strategy-disclaimer">{recommendation.validation}</small>
              </article>
            ))}</div> : <p className="strategy-empty">No hay recomendaciones que cumplan los criterios de evidencia y catálogo.</p>}
          </section>
          )}
        </>
      )}
    </div>
  )
}

function StrategyObservationSection({ title, items, empty }: { title: string; items: StrategyObservation[]; empty: string }) {
  return (
    <section className="panel strategy-section">
      <div className="strategy-section-heading"><span className="eyebrow">BASADO EN CARTAS DEL DECK</span><h2>{title}</h2></div>
      {items.length ? <div className="strategy-observations">{items.map((item, index) => (
        <div className="strategy-observation" key={`${item.title}-${index}`}>
          <div className="combo-card-strip">
            {item.evidence?.map((card) => (
              <span className="combo-hand-card" key={card.ygopro_id}>
                <CardThumbnail card={card} size="small" />
                <small>{card.name}</small>
              </span>
            ))}
          </div>
          <strong>{item.title}</strong><p>{item.detail}</p>
          {item.activation_profile && (
            <p className="strategy-point-list">
              Perfil: {({
                autonomous_candidate: 'candidato autónomo (sin condición/coste detectado)',
                conditional: 'condicionado por requisito o coste',
                state_dependent_candidate: 'dependiente del estado del juego',
                context_dependent: 'dependiente del contexto',
                not_detected: 'sin función detectada',
              } as Record<string, string>)[item.activation_profile] || item.activation_profile}
            </p>
          )}
          {item.conditions?.length ? <p><strong>Condiciones:</strong> {item.conditions.map((entry) => entry.text).join(' · ')}</p> : null}
          {item.possible_costs?.length ? <p><strong>Costes posibles:</strong> {item.possible_costs.map((entry) => entry.text).join(' · ')}</p> : null}
          {item.dependencies?.length ? <p><strong>Dependencias:</strong> {item.dependencies.map((entry) => entry.text).join(' · ')}</p> : null}
          {item.role_evidence?.length ? <p><strong>Evidencia de rol:</strong> {item.role_evidence.flatMap((entry) => entry.matches).join(' · ')}</p> : null}
        </div>
      ))}</div> : <p className="strategy-empty">{empty}</p>}
    </section>
  )
}

function StatCard({ label, value, foot, icon }: { label: string; value: string | number; foot: string; icon: string }) {
  return <div className="stat-card"><div className="stat-top"><span>{label}</span><span className="stat-icon">{icon}</span></div><strong className="stat-value">{value}</strong><small>{foot}</small></div>
}

function StatusPill({ status }: { status: string | null | undefined }) {
  return <span className={`status-pill ${status || 'unknown'}`}><span />{statusLabel(status)}</span>
}

function EmptyState({ title, body, action }: { title: string; body: string; action?: ReactNode }) {
  return <div className="empty-state"><span className="empty-symbol">✦</span><h3>{title}</h3><p>{body}</p>{action}</div>
}

export default App
