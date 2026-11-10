// Kiểu dữ liệu của FallGuard API (khớp backend/app/schemas.py)
export type Role = 'admin' | 'viewer'
export type AlertStatus = 'suspected' | 'cancelled' | 'confirmed' | 'acknowledged' | 'resolved'
export type Verdict = 'true_fall' | 'false_alarm'

export interface Page<T> { items: T[]; total: number; page: number; size: number }

export interface UserBrief { id: number; full_name: string; email: string }

export interface User {
  id: number
  email: string
  full_name: string
  phone: string | null
  role: Role
  is_active: boolean
  notify_push: boolean
  notify_suspected: boolean
  camera_ids: number[]
}

export interface Camera {
  id: number
  name: string
  location: string | null
  enabled: boolean
  privacy_mode: boolean
  confirm_seconds: number
  confirm_rule: string
  status: 'online' | 'offline' | 'error'
  status_message: string | null
  last_heartbeat_at: string | null
  fps: number | null
  model_version: string | null
  open_alerts: number
  viewers: number
  source_url: string | null      // chỉ có khi được quản lý camera này
  created_by_id: number | null
  can_manage: boolean            // admin, hoặc thành viên đã thêm camera này
}

export interface AlertEvent { id: number; at: string; kind: string; message: string | null; user: UserBrief | null }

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

export interface AlertDetail extends Alert { events: AlertEvent[] }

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

export type VideoLabel = 'fall' | 'adl' | 'unknown'
export interface VideoEvent { t: number; kind: 'suspected' | 'confirmed' | 'cancelled' | 'cleared'; track: number; onset_t?: number; lost?: boolean }
export interface VideoTest {
  id: number; name: string; note: string | null; label: VideoLabel; status: 'queued' | 'processing' | 'done' | 'failed'; progress: number
  size_bytes: number; duration_s: number | null; model_version: string | null; error: string | null; created_at: string
  first_suspected_t: number | null; first_confirmed_t: number | null; n_confirmed: number | null; speed_x: number | null
  detected: boolean | null; confirmed?: boolean; pending_end?: boolean; correct: boolean | null
  result?: { events?: VideoEvent[]; series?: [number, number | null][]; threshold?: number; analysis_fps?: number; frames_processed?: number
    frame_size?: [number, number]; src_fps?: number; speed_x?: number; pose_ms?: number; confirm_seconds?: number; confirm_rule?: string; pending_at_end?: boolean }
}
export interface VideoSummary {
  total: number; done: number; queued: number; falls_total: number; falls_detected: number; adl_total: number; adl_alarmed: number
  false_alarms_per_hour: number | null; median_speed_x: number | null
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
}
export type FamilyState = 'normal' | 'empty' | 'idle' | 'suspected' | 'fallen' | 'offline'
export interface FamilyCamera {
  id: number
  name: string
  location: string | null
  status: string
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
export interface FamilyHome { user: { id: number; full_name: string; role: string }; open_alerts: number; cameras: FamilyCamera[] }
export interface Invite {
  id: number
  code: string
  cameras: { id: number; name: string; location: string | null }[]
  max_uses: number
  uses: number
  expires_at: string
  state: 'active' | 'expired' | 'used_up' | 'revoked'
  link_path: string
  link: string | null
}
