import { create } from 'zustand'
import { User, LoginPayload, TokenResponse } from '@/types'
import { authApi } from '@/services/api/auth'

interface AuthState {
  user: User | null
  token: string | null
  isAuthenticated: boolean
  isLoading: boolean
  error: string | null
  login: (payload: LoginPayload) => Promise<TokenResponse>
  logout: () => void
  checkAuth: () => Promise<void>
  clearError: () => void
}

const getStoredToken = (): string | null => {
  try {
    const t = localStorage.getItem('netops_token')
    return t && t !== 'null' && t !== 'undefined' ? t : null
  } catch {
    return null
  }
}

const getStoredUser = (): User | null => {
  try {
    const raw = localStorage.getItem('netops_user')
    if (!raw || raw === 'null' || raw === 'undefined') return null
    return JSON.parse(raw)
  } catch {
    return null
  }
}

const initialToken = getStoredToken()
const initialUser = getStoredUser()

export const useAuthStore = create<AuthState>((set) => ({
  user: initialUser,
  token: initialToken,
  isAuthenticated: Boolean(initialToken && initialUser),
  isLoading: false,
  error: null,

  login: async (payload: LoginPayload) => {
    set({ isLoading: true, error: null })
    try {
      const data = await authApi.login(payload)
      localStorage.setItem('netops_token', data.access_token)
      localStorage.setItem('netops_user', JSON.stringify(data.user))
      set({
        token: data.access_token,
        user: data.user,
        isAuthenticated: true,
        isLoading: false,
        error: null,
      })
      return data
    } catch (err: any) {
      const msg = err.message || 'Authentication failed'
      set({ error: msg, isLoading: false })
      throw err
    }
  },

  logout: () => {
    try {
      localStorage.removeItem('netops_token')
      localStorage.removeItem('netops_user')
    } catch {
      // Ignore
    }
    set({
      user: null,
      token: null,
      isAuthenticated: false,
      error: null,
    })
  },

  checkAuth: async () => {
    const token = getStoredToken()
    if (!token) {
      set({ isAuthenticated: false, user: null, token: null })
      return
    }

    try {
      const user = await authApi.me()
      localStorage.setItem('netops_user', JSON.stringify(user))
      set({ user, isAuthenticated: true, token })
    } catch {
      try {
        localStorage.removeItem('netops_token')
        localStorage.removeItem('netops_user')
      } catch {
        // Ignore
      }
      set({ user: null, token: null, isAuthenticated: false })
    }
  },

  clearError: () => set({ error: null }),
}))

