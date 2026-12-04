import type { CronInboxPage } from '@hermes/shared'
import { useStore } from '@nanostores/react'
import { useEffect, useRef, useState } from 'react'

import { getCronInbox, openCronInboxItem } from '@/api/cron'
import { useI18n } from '@/i18n'
import { $activeConnectionId } from '@/store/connections'
import { $cronChangeTick } from '@/store/live-sync'
import { $activeGatewayProfile } from '@/store/profile'

interface InboxProps {
  onOpenSession?: (id: string) => void
}

function InboxPage({
  profile,
  connection,
  onOpenSession
}: InboxProps & { profile: string; connection: string | null }) {
  const { t } = useI18n()
  const copy = t.cron.inbox
  const tick = useStore($cronChangeTick)
  const [offset, setOffset] = useState(0)
  const [revision, refresh] = useState(0)
  const [page, setPage] = useState<CronInboxPage>()
  const [error, setError] = useState('')
  const alive = useRef(false)
  const lastOpen = useRef(0)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])
  useEffect(() => {
    let current = true
    setError('')
    setPage(undefined)
    void getCronInbox(profile, offset).then(
      result => {
        if (current) setPage(result)
      },
      err => {
        if (current) setError(String(err))
      }
    )
    return () => {
      current = false
    }
  }, [profile, offset, revision, tick])

  async function open(id: string) {
    const request = ++lastOpen.current
    const ownsView = () =>
      request === lastOpen.current &&
      alive.current &&
      $activeGatewayProfile.get() === profile &&
      $activeConnectionId.get() === connection
    if (!ownsView()) return
    try {
      const result = await openCronInboxItem(profile, id)
      if (ownsView()) {
        refresh(value => value + 1)
        onOpenSession?.(result.session_id)
      }
    } catch (err) {
      if (ownsView()) setError(String(err))
    }
  }
  return (
    <div className="flex max-h-80 flex-col gap-2 overflow-auto px-3 pb-2 text-sm">
      {error && <span role="alert">{error}</span>}
      {!error && !page && <span>{t.common.loading}</span>}
      {page?.items.length === 0 && <span>{copy.empty}</span>}
      {page?.items.map(item => (
        <button
          className="rounded px-2 py-1 text-left hover:bg-(--chrome-action-hover)"
          disabled={!onOpenSession}
          key={item.session_id}
          onClick={() => void open(item.session_id)}
          type="button"
        >
          <span className={item.unread ? 'font-semibold' : ''}>
            {item.unread && <span aria-label={copy.unread}>● </span>}
            {item.name}
          </span>
          <time className="ml-2 text-xs" dateTime={new Date(item.delivered_at * 1000).toISOString()}>
            {new Date(item.delivered_at * 1000).toLocaleString()}
          </time>
          <span className="block truncate">{item.preview}</span>
        </button>
      ))}
      <div className="flex gap-3">
        <button onClick={() => refresh(value => value + 1)} type="button">
          {t.common.refresh}
        </button>
        {offset > 0 && (
          <button onClick={() => setOffset(offset - 20)} type="button">
            {copy.previous}
          </button>
        )}
        {page?.has_more && (
          <button onClick={() => setOffset(offset + 20)} type="button">
            {copy.next}
          </button>
        )}
      </div>
    </div>
  )
}

export function CronInbox({ onOpenSession }: InboxProps) {
  const { t } = useI18n()
  const profile = useStore($activeGatewayProfile)
  const connection = useStore($activeConnectionId)
  const [open, setOpen] = useState(false)
  return (
    <details className="px-3" onToggle={event => setOpen(event.currentTarget.open)}>
      <summary className="cursor-pointer py-2 text-sm">{t.cron.inbox.title}</summary>
      {open && (
        <InboxPage
          key={JSON.stringify([connection, profile])}
          connection={connection}
          onOpenSession={onOpenSession}
          profile={profile}
        />
      )}
    </details>
  )
}
