import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import { getCronInbox, openCronInboxItem } from '@/api/cron'
import { $activeGatewayProfile } from '@/store/profile'

import { CronInbox } from './inbox'

vi.mock('@/api/cron', () => ({ getCronInbox: vi.fn(), openCronInboxItem: vi.fn() }))

afterEach(() => {
  cleanup()
  $activeGatewayProfile.set('default')
  vi.resetAllMocks()
})

it('continues the reported tip, and ignores an open that finishes after a profile switch', async () => {
  const row = {
    session_id: 'root',
    job_id: 'weekly',
    name: 'Weekly report',
    delivered_at: 1000,
    preview: 'results',
    unread: true
  }
  vi.mocked(getCronInbox).mockImplementation(async profile => ({
    items: profile === 'default' ? [row] : [],
    has_more: false
  }))
  const opened = vi.fn()
  const view = render(<CronInbox onOpenSession={opened} />)
  fireEvent.click(view.container.querySelector('summary')!)
  const button = await screen.findByRole('button', { name: /Weekly report/ })
  vi.mocked(openCronInboxItem).mockResolvedValueOnce({ session_id: 'tip' })
  await act(async () => {
    fireEvent.click(button)
  })
  expect(opened).toHaveBeenCalledWith('tip')
  let finish!: (value: { session_id: string }) => void
  vi.mocked(openCronInboxItem).mockReturnValueOnce(
    new Promise(resolve => {
      finish = resolve
    })
  )
  fireEvent.click(await screen.findByRole('button', { name: /Weekly report/ }))
  await act(async () => {
    $activeGatewayProfile.set('second')
    finish({ session_id: 'old-tip' })
  })
  expect(opened).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole('button', { name: /Weekly report/ })).toBeNull()
})
