import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { App } from 'antd'
import { api, errorMessage } from './client'
import type { AlertDetail, Camera, CareProfile, DailyCount, FamilyHome, MlflowStatus, ModelVersion, OpsList, Overview, Page, User, Alert, AuditEntry } from './types'

export const useOverview = () =>
  useQuery({ queryKey: ['overview'], queryFn: async () => (await api.get<Overview>('/api/stats/overview')).data, refetchInterval: 30000 })

export const useDaily = (days: number) =>
  useQuery({ queryKey: ['daily', days], queryFn: async () => (await api.get<DailyCount[]>('/api/stats/daily', { params: { days } })).data })

export const useByHour = (days: number) =>
  useQuery({
    queryKey: ['by-hour', days],
    queryFn: async () => (await api.get<{ hour: number; count: number }[]>('/api/stats/by-hour', { params: { days } })).data,
  })

export const useCameras = () =>
  useQuery({ queryKey: ['cameras'], queryFn: async () => (await api.get<Camera[]>('/api/cameras')).data, refetchInterval: 15000 })

export interface AlertFilter {
  status?: string[]
  camera_id?: number
  verdict?: string
  since?: string
  until?: string
  include_cancelled?: boolean
  page?: number
  size?: number
}

export const useAlerts = (f: AlertFilter) =>
  useQuery({
    queryKey: ['alerts', f],
    queryFn: async () => (await api.get<Page<Alert>>('/api/alerts', { params: f, paramsSerializer: { indexes: null } })).data,
    placeholderData: (prev) => prev,
  })

export const useAlert = (id: number) =>
  useQuery({ queryKey: ['alert', id], queryFn: async () => (await api.get<AlertDetail>(`/api/alerts/${id}`)).data })

export const useFamilyHome = () =>
  useQuery({ queryKey: ['family'], queryFn: async () => (await api.get<FamilyHome>('/api/family/home')).data, refetchInterval: 10000 })

export const useCareProfile = (cameraId: number | null | undefined) =>
  useQuery({ queryKey: ['profile', cameraId], enabled: cameraId != null,
    queryFn: async () => (await api.get<CareProfile>(`/api/cameras/${cameraId}/profile`)).data })

export const useMlflow = () =>
  useQuery({ queryKey: ['mlflow'], queryFn: async () => (await api.get<MlflowStatus>('/api/mlflow/status')).data, refetchInterval: 20000 })

export const useOps = (openOnly: boolean) =>
  useQuery({ queryKey: ['ops', openOnly], refetchInterval: 30000,
    queryFn: async () => (await api.get<OpsList>('/api/ops/events', { params: { open_only: openOnly, limit: 30 } })).data })

export const useModels = () =>
  useQuery({ queryKey: ['models'], queryFn: async () => (await api.get<ModelVersion[]>('/api/models')).data })

export const useUsers = (q: string, page: number) =>
  useQuery({
    queryKey: ['users', q, page],
    queryFn: async () => (await api.get<Page<User>>('/api/users', { params: { q: q || undefined, page, size: 20 } })).data,
    placeholderData: (prev) => prev,
  })

export const useAudit = (page: number, action?: string) =>
  useQuery({
    queryKey: ['audit', page, action],
    queryFn: async () => (await api.get<Page<AuditEntry>>('/api/audit', { params: { page, size: 30, action } })).data,
    placeholderData: (prev) => prev,
  })

/** Mutation chung: báo thành công / lỗi bằng message, làm mới các query liên quan. */
export function useAction<TVars, TRes = unknown>(
  fn: (v: TVars) => Promise<TRes>,
  opts: { success?: string; invalidate?: unknown[][]; onSuccess?: (r: TRes) => void } = {},
) {
  const qc = useQueryClient()
  const { message } = App.useApp()
  return useMutation({
    mutationFn: fn,
    onSuccess: (r) => {
      if (opts.success) void message.success(opts.success)
      opts.invalidate?.forEach((k) => void qc.invalidateQueries({ queryKey: k }))
      opts.onSuccess?.(r)
    },
    onError: (e) => void message.error(errorMessage(e)),
  })
}
