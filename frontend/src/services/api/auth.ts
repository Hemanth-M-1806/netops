import { apiClient } from './client'
import {
  AuditLogListResponse,
  LoginPayload,
  RegisterPayload,
  TokenResponse,
  User,
} from '@/types'

export const authApi = {
  login: async (payload: LoginPayload): Promise<TokenResponse> => {
    const res = await apiClient.post<TokenResponse>('/auth/login', payload)
    return res.data
  },

  register: async (payload: RegisterPayload): Promise<TokenResponse> => {
    const res = await apiClient.post<TokenResponse>('/auth/register', payload)
    return res.data
  },

  me: async (): Promise<User> => {
    const res = await apiClient.get<User>('/auth/me')
    return res.data
  },

  auditLogs: async (params?: {
    action?: string
    status?: string
    user_id?: number
    limit?: number
    offset?: number
  }): Promise<AuditLogListResponse> => {
    const res = await apiClient.get<AuditLogListResponse>('/auth/audit-logs', { params })
    return res.data
  },
}

