import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, FileUp, GitBranch, Save, ShieldCheck } from 'lucide-react'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, api, get, post, put } from '../api/client'
import type { VersionFull, VersionSummary } from '../api/types'
import { useSession } from '../lib/session'
import { Badge, Button, ErrorList, StatusBadge } from './ui'

export type Kind = 'rules' | 'rates'

/** Which version the admin is editing: the live one (a save makes a new draft) or one of their drafts. */
export function useEditable<P>(kind: Kind) {
  const [editing, setEditing] = useState<number | 'live'>('live')
  const versions = useQuery({ queryKey: ['versions', kind], queryFn: () => get<VersionSummary[]>(`knowledge/${kind}/versions`) })
  const doc = useQuery({
    queryKey: ['knowledge', kind, editing],
    queryFn: () => get<VersionFull<P>>(editing === 'live' ? `knowledge/${kind}/live` : `knowledge/${kind}/${editing}`),
  })
  const drafts = (versions.data ?? []).filter((v) => v.status === 'draft')
  return { editing, setEditing, versions, doc, drafts }
}

export function DraftBar<P>({
  kind,
  editing,
  setEditing,
  drafts,
  live,
  payload,
  dirty,
  onSaved,
}: {
  kind: Kind
  editing: number | 'live'
  setEditing: (v: number | 'live') => void
  drafts: VersionSummary[]
  live: VersionFull<P> | undefined
  payload: P | null
  dirty: boolean
  onSaved: () => void
}) {
  const { user } = useSession()
  const qc = useQueryClient()
  const nav = useNavigate()
  const [note, setNote] = useState('')
  const [errors, setErrors] = useState<string[]>([])
  const [validated, setValidated] = useState<boolean | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const isAdmin = user?.role === 'admin'

  const save = useMutation({
    mutationFn: () =>
      editing === 'live'
        ? post<VersionSummary>(`knowledge/${kind}/drafts`, { payload, note })
        : put<VersionSummary>(`knowledge/${kind}/${editing}`, { payload, note: note || undefined }),
    onSuccess: (v) => {
      setErrors([])
      setNote('')
      qc.invalidateQueries({ queryKey: ['versions', kind] })
      qc.invalidateQueries({ queryKey: ['knowledge', kind] })
      setEditing(v.version)
      onSaved()
    },
    onError: (e) => setErrors(e instanceof ApiError ? e.errors : [String(e)]),
  })
  const validate = useMutation({
    mutationFn: () => post<{ ok: boolean; errors: string[] }>(`knowledge/${kind}/validate`, { payload }),
    onSuccess: (r) => {
      setValidated(r.ok)
      setErrors(r.errors)
    },
  })
  const importFile = useMutation({
    mutationFn: async (f: File) => api<VersionSummary>(`knowledge/${kind}/import`, { method: 'POST', body: await f.text(), headers: { 'Content-Type': 'text/plain' } }),
    onSuccess: (v) => {
      qc.invalidateQueries({ queryKey: ['versions', kind] })
      setEditing(v.version)
      setErrors([])
    },
    onError: (e) => setErrors(e instanceof ApiError ? e.errors : [String(e)]),
  })

  const v = live?.version
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-thread bg-white px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <GitBranch size={16} className="text-ink-soft" aria-hidden />
        <label htmlFor={`edit-${kind}`} className="text-[13px] font-medium">
          Editing
        </label>
        <select
          id={`edit-${kind}`}
          value={String(editing)}
          onChange={(e) => setEditing(e.target.value === 'live' ? 'live' : Number(e.target.value))}
          className="h-8 rounded-md border border-thread bg-white px-2 text-[13px]"
        >
          <option value="live">Live version (changes become a new draft)</option>
          {drafts.map((d) => (
            <option key={d.version} value={d.version}>
              Draft v{d.version} by {d.author}
              {d.note ? `: ${d.note}` : ''}
            </option>
          ))}
        </select>
        {live && <StatusBadge status={live.status} />}
        {v && <Badge tone="neutral">v{v}</Badge>}
        {dirty && <Badge tone="warn">unsaved changes</Badge>}
        <span className="ml-auto flex items-center gap-1.5">
          <a href={`api/knowledge/${kind}/${v}/export?format=yaml`} download className="inline-flex h-8 items-center gap-1 rounded-md px-2 text-[12.5px] text-ink-soft hover:bg-linen">
            <Download size={14} /> YAML
          </a>
          <a href={`api/knowledge/${kind}/${v}/export?format=json`} download className="inline-flex h-8 items-center gap-1 rounded-md px-2 text-[12.5px] text-ink-soft hover:bg-linen">
            <Download size={14} /> JSON
          </a>
          {isAdmin && (
            <>
              <input ref={fileRef} type="file" accept=".yaml,.yml,.json" className="sr-only" aria-label={`Import ${kind} file`} onChange={(e) => e.target.files?.[0] && importFile.mutate(e.target.files[0])} />
              <Button size="sm" variant="ghost" onClick={() => fileRef.current?.click()}>
                <FileUp size={14} /> Import
              </Button>
            </>
          )}
        </span>
      </div>
      {isAdmin ? (
        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor={`note-${kind}`} className="sr-only">
            Change note
          </label>
          <input
            id={`note-${kind}`}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="What changed and why (shown to the approver)"
            className="h-8 min-w-[260px] flex-1 rounded-md border border-thread px-2.5 text-[13px]"
          />
          <Button size="sm" variant="secondary" onClick={() => validate.mutate()} disabled={!payload}>
            <ShieldCheck size={14} /> Check
          </Button>
          <Button size="sm" variant="clay" onClick={() => save.mutate()} disabled={!dirty || save.isPending}>
            <Save size={14} /> {editing === 'live' ? 'Save as draft' : `Save draft v${editing}`}
          </Button>
          {editing !== 'live' && (
            <Button size="sm" onClick={() => nav(`/approvals/${kind}/${editing}`)} disabled={dirty}>
              Review impact and submit →
            </Button>
          )}
          {validated && errors.length === 0 && <span className="text-[12px] text-moss">All checks pass.</span>}
        </div>
      ) : (
        <p className="text-[12.5px] text-ink-soft">You are signed in as a {user?.role}. Switch to Alex (admin) to propose changes. Changes never go live without an approver.</p>
      )}
      <ErrorList errors={errors} />
    </div>
  )
}
