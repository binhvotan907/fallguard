// Kiểu dữ liệu trả về từ FallGuard API (khớp backend/app/schemas.py)
export type Role = 'admin' | 'viewer'
export type AlertStatus = 'suspected' | 'cancelled' | 'confirmed' | 'acknowledged' | 'resolved'
export type Verdict = 'true_fall' | 'false_alarm'

export interface Page<T> {
  items: T[]
  total: number
  page: number
  size: number
}

export interface User {
  id: number
  email: string
  full_name: string
  phone: string | null
  role: Role
  is_active: boolean
  notify_push: boolean
  notify_suspected: boolean
  created_at: string
  last_login_at: string | null
  camera_ids: number[]
}

export interface UserBrief {
  id: number
  full_name: string
  email: string
}

export interface Camera {
  id: number
  name: string
  location: string | null
  source_url: string | null
  enabled: boolean
  privacy_mode: boolean
  threshold: number | null
  confirm_seconds: number
  confirm_rule: 'k' | 'v0'
  note: string | null
  status: 'online' | 'offline' | 'error'
  status_message: string | null
  last_heartbeat_at: string | null
  fps: number | null
  model_version: string | null
  created_at: string
  open_alerts: number
  viewers: number
  created_by_id: number | null
  can_manage: boolean
}

export interface AlertEvent {
  id: number
  at: string
  kind: string
  message: string | null
  user: UserBrief | null
}

export interface Alert {
  id: number
  key: string
  camera: { id: number; name: string; location: string | null }
  track_id: number | null
  status: AlertStatus
  probability: number | null
  model_version: string | null
  onset_at: string
  confirmed_at: string | null
  cancelled_at: string | null
  acknowledged_at: string | null
  acknowledged_by: UserBrief | null
  resolved_at: string | null
  resolved_by: UserBrief | null
  resolution: string | null
  verdict: Verdict | null
  verdict_by: UserBrief | null
  verdict_at: string | null
  has_snapshot: boolean
  has_clip: boolean
}

export interface AlertDetail extends Alert {
  events: AlertEvent[]
}

export interface Overview {
  cameras_total: number
  cameras_online: number
  open_alerts: number
  alerts_today: number
  alerts_7d: number
  false_alarms_7d: number
  true_falls_7d: number
  median_ack_seconds_7d: number | null
  model_version: string | null
}

export interface DailyCount {
  day: string
  confirmed: number
  cancelled: number
  false_alarm: number
  true_fall: number
}

export interface MlflowVersion { version: number; run_id: string | null; experiment_id: string | null; aliases: string[]; stage: string | null }
export interface MlflowStatus {
  enabled: boolean
  tracking_uri: string | null
  ui_url: string | null
  registered_model: string
  reachable: boolean | null
  error: string | null
  last_sync: string | null
  experiments: number
  versions: Record<string, MlflowVersion>
}

export interface ModelVersion {
  id: number
  name: string
  version: number
  experiment: string
  algorithm: string
  package_path: string
  stage: 'production' | 'staging' | 'archived'
  threshold: number | null
  metrics: Record<string, number>
  params: Record<string, unknown>
  description: string | null
  mlflow_run_id: string | null
  created_at: string
  promoted_at: string | null
}

export interface AuditEntry {
  id: number
  at: string
  action: string
  target: string | null
  detail: Record<string, unknown>
  user: UserBrief | null
}

export interface SkeletonClip {
  version: number
  fps: number
  frame_size: [number, number]
  track_id: number
  onset_t: number
  confirm_t: number
  frames: { t: number; dets: number[][] }[]
}

// ---------- người nhà / người chăm sóc
export interface CareContact { name: string; phone: string; relation?: string | null }
export interface CareProfile {
  camera_id: number
  person_name: string | null
  birth_year: number | null
  phone: string | null
  address: string | null
  medical_notes: string | null
  contacts: CareContact[]
  emergency_number: string
  updated_at?: string | null
}
export type FamilyState = 'normal' | 'empty' | 'idle' | 'suspected' | 'fallen' | 'offline'
export interface FamilyCamera {
  id: number
  name: string
  location: string | null
  status: string
  status_message: string | null
  last_heartbeat_at: string | null
  privacy_mode: boolean
  state: FamilyState
  n_people: number | null
  open_alert: { id: number; status: string; onset_at: string; probability: number | null; acknowledged_by: string | null } | null
  last_fall_at: string | null
  falls_7d: number
  members: string[]
  profile: CareProfile | null
}
export interface FamilyHome { user: { id: number; full_name: string; role: Role }; open_alerts: number; cameras: FamilyCamera[] }
export interface Invite {
  id: number
  code: string
  cameras: { id: number; name: string; location: string | null }[]
  max_uses: number
  uses: number
  expires_at: string
  note: string | null
  state: 'active' | 'expired' | 'used_up' | 'revoked'
  created_at: string
  link_path: string
  link: string | null
}

export interface OpsEvent {
  id: number; at: string; key: string | null; kind: string; severity: 'critical' | 'warning' | 'info'; title: string
  message: string | null; camera_id: number | null; data: Record<string, unknown>; resolved_at: string | null; resolved_note: string | null
}
export interface OpsList { items: OpsEvent[]; open: { critical: number; warning: number; info: number } }
