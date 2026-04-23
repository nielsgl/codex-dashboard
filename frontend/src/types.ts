export type Kpis = {
  total_threads: number
  total_tokens: number
  total_log_events: number
  total_chat_turn_events: number
  estimated_cost_usd: number
  reported_cost_usd: number
  reconciled_cost_usd: number
}

export type TimeseriesPoint = { bucket: string; value: number }

export type ProjectWorktreeItem = {
  project_id: string
  project_name: string
  cwd_normalized: string
  tokens_total: number
  log_events_total: number
  chat_turn_events_total: number
  estimated_cost_usd: number
  reported_cost_usd: number
  threads_active: number
  error_rate: number
}

export type ProjectGroupItem = {
  project_name: string
  tokens_total: number
  log_events_total: number
  chat_turn_events_total: number
  estimated_cost_usd: number
  reported_cost_usd: number
  threads_active: number
  error_rate: number
  worktrees: ProjectWorktreeItem[]
}

export type ProjectWorktreeSeries = {
  project_id: string
  project_name: string
  worktrees: ProjectWorktreeItem[]
  series: {
    tokens: {
      total: TimeseriesPoint[]
      by_worktree: Record<string, TimeseriesPoint[]>
    }
    estimated_cost: {
      total: TimeseriesPoint[]
      by_worktree: Record<string, TimeseriesPoint[]>
    }
  }
}

export type PaginatedProjectsResponse = {
  total: number
  limit: number
  offset: number
  items: ProjectGroupItem[]
}

export type ThreadItem = {
  thread_id: string
  session_directory?: string | null
  title_redacted: string
  updated_at: string
  tokens_total: number
  cost_usd: number
  cost_confidence: 'estimated' | 'reported' | 'reconciled' | string
  model: string | null
}

export type PaginatedThreadItemsResponse = {
  total: number
  limit: number
  offset: number
  items: ThreadItem[]
}

export type AllThreadsItem = ThreadItem & {
  project_id: string
  project_name: string
  created_at: string
  chat_turn_events_total: number
}

export type AllThreadsResponse = {
  total: number
  limit: number
  offset: number
  items: AllThreadsItem[]
}

export type SearchMessageItem = {
  thread_id: string
  project_id: string
  project_name: string
  session_directory: string | null
  message_timestamp: string
  role: 'user' | 'assistant' | string
  snippet: string
  match_ranges: Array<{ start: number; end: number }>
  score: number
}

export type SearchMessagesResponse = {
  total: number
  limit: number
  offset: number
  items: SearchMessageItem[]
}

export type ThreadTimelineItem = {
  date: string
  tokens_total: number
  message_events: number
  chat_turn_events: number
  error_events: number
  warn_events: number
  estimated_cost_usd: number
  reported_cost_usd: number
  cost_confidence: string
  pricing_snapshot_id: string | null
}

export type ThreadDetail = {
  thread: {
    thread_id: string
    project_id: string
    project_name: string | null
    session_directory: string | null
    title_redacted: string
    source: string | null
    model_provider: string | null
    model: string | null
    reasoning_effort: string | null
    created_at: string
    updated_at: string
    archived: boolean
    cli_version: string | null
    token_usage?: {
      total_tokens: number
      input_tokens: number
      cached_input_tokens: number
      output_tokens: number
      reasoning_output_tokens: number
    } | null
    chat_turn_breakdown?: {
      user_messages: number
      assistant_messages: number
      total_messages: number
      turn_context_count: number
      unique_turn_id_count: number
      daily: {
        date: string
        user_messages: number
        assistant_messages: number
        total_messages: number
      }[]
    } | null
    transcript?: {
      total_messages: number
      items: {
        timestamp: string
        role: 'user' | 'assistant' | string
        text_redacted: string
        text_unredacted?: string
      }[]
    } | null
    can_view_unredacted?: boolean
    transcript_mode?: 'redacted' | 'unredacted' | string
  }
  timeline: ThreadTimelineItem[]
}

export type PricingSnapshot = {
  pricing_snapshot_id: string
  source_url: string
  captured_at: string
  effective_from: string | null
  effective_to: string | null
  raw_snapshot_hash: string
  source_status: string
  model_count: number
}

export type ModelPrice = {
  model: string
  input_per_1m: number | null
  cached_input_per_1m: number | null
  output_per_1m: number | null
  notes: string
}

export type PricingSnapshotDetail = {
  snapshot: {
    pricing_snapshot_id: string
    source_url: string
    captured_at: string
    effective_from: string | null
    effective_to: string | null
    raw_snapshot_hash: string
    source_status: string
  }
  items: ModelPrice[]
}

export type ModelTimelineItem = {
  pricing_snapshot_id: string
  captured_at: string
  effective_from: string | null
  effective_to: string | null
  source_status: string
  input_per_1m: number | null
  cached_input_per_1m: number | null
  output_per_1m: number | null
}

export type PricingCostDiagnostics = {
  summary: {
    rows_total: number
    estimated_cost_total: number
    usage_coverage: {
      rollout_daily_cost: number
      rollout_latest_cost: number
      stored_usage_cost: number
    }
    rate_coverage: {
      snapshot_model_cost: number
      latest_model_cost: number
      default_model_cost: number
    }
  }
  usage_sources: {
    usage_source: string
    row_count: number
    cost_total: number
    cost_share: number
  }[]
  rate_sources: {
    rate_source: string
    row_count: number
    cost_total: number
    cost_share: number
  }[]
  top_models: {
    model: string
    row_count: number
    cost_total: number
    cost_share: number
  }[]
}
