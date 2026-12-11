import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, type ReactNode, useContext, useState } from 'react'
import { get, getApiUser, setApiUser } from '../api/client'
import type { DemoUser, Meta, OptionsResponse } from '../api/types'

interface Session {
  user: DemoUser | null
  meta: Meta | undefined
  options: OptionsResponse | undefined
  switchUser: (id: string) => void
}

const Ctx = createContext<Session>({ user: null, meta: undefined, options: undefined, switchUser: () => {} })

export function SessionProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const [userId, setUserId] = useState(getApiUser())
  const meta = useQuery({ queryKey: ['meta'], queryFn: () => get<Meta>('meta') })
  const options = useQuery({ queryKey: ['options'], queryFn: () => get<OptionsResponse>('options') })
  const user = meta.data?.users.find((u) => u.id === userId) ?? meta.data?.users[0] ?? null
  const switchUser = (id: string) => {
    setApiUser(id)
    setUserId(id)
    qc.invalidateQueries()
  }
  return <Ctx.Provider value={{ user, meta: meta.data, options: options.data, switchUser }}>{children}</Ctx.Provider>
}

export const useSession = () => useContext(Ctx)

export function optionLabel(options: OptionsResponse | undefined, field: string, key: string): string {
  return options?.options[field]?.find((o) => o.key === key)?.label ?? key
}
