import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import plugin, { cupertinoTheme, isNewerVersion, normalizeTagVersion } from '../desktop/plugin.js'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

it('compares release tags cleanly across forx-v and v prefixes', () => {
  expect(normalizeTagVersion('forx-v2.0.1')).toBe('2.0.1')
  expect(isNewerVersion('forx-v2.1.0', '2.0.0')).toBe(true)
  expect(isNewerVersion('v2.0.0', '2.0.0')).toBe(false)
})

it('registers Cupertino theme, zh locale patch, routes, and bootstraps profile once', async () => {
  const contributions = []
  const appLocales = []
  const store = new Map()
  const rest = vi.fn(async path => {
    if (path === '/bootstrap') return { ok: true }
    if (path === '/status') return { ok: true, home: '/tmp/forx', skin: 'cupertino', enabled_plugins: ['forx-brand'], version: '2.0.0' }
    throw new Error(`unexpected ${path}`)
  })

  plugin.register({
    registerMany: items => contributions.push(...items),
    rest,
    storage: {
      get: (k, fb) => (store.has(k) ? store.get(k) : fb),
      set: (k, v) => store.set(k, v)
    },
    i18n: {
      register: () => {},
      registerAppLocale: (lang, reg) => appLocales.push([lang, reg])
    }
  })

  const areas = contributions.map(c => c.area)
  expect(areas).toContain('themes')
  expect(areas).toContain('routes')
  expect(areas).toContain('sidebarNav')
  expect(areas).toContain('palette')
  expect(areas).toContain('statusBar.right')
  expect(cupertinoTheme.name).toBe('cupertino')
  expect(cupertinoTheme.colors.primary).toBe('#0071e3')
  expect(appLocales[0][0]).toBe('zh')

  await waitFor(() => expect(rest).toHaveBeenCalledWith('/bootstrap', { method: 'POST' }))

  const route = contributions.find(c => c.area === 'routes')
  render(route.render())
  expect(await screen.findByText(/forx-brand/)).toBeTruthy()
})

it('checks GitHub Releases and opens external links with optional mirror prefix', async () => {
  const openExternal = vi.fn(async () => true)
  const contributions = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({
      ok: true,
      json: async () => ({
        tag_name: 'forx-v9.9.9',
        name: 'ForX 9.9.9',
        body: 'New features',
        html_url: 'https://github.com/xtcamille/hermes-forx/releases/tag/forx-v9.9.9',
        assets: [{ name: 'ForX-9.9.9-win-x64.exe', browser_download_url: 'https://github.com/dl/ForX.exe' }]
      })
    }))
  )

  const store = new Map([['bootstrapped:default', true], ['themeSeeded', true]])
  plugin.register({
    registerMany: items => contributions.push(...items),
    rest: async () => ({ ok: true, home: '/tmp/forx', skin: 'cupertino', enabled_plugins: [], version: '1.0.0' }),
    os: { openExternal },
    storage: { get: (k, fb) => (store.has(k) ? store.get(k) : fb), set: (k, v) => store.set(k, v) }
  })

  const route = contributions.find(c => c.area === 'routes')
  render(route.render())
  fireEvent.change(screen.getByPlaceholderText(/加速代理前缀/), { target: { value: 'https://ghfast.top/' } })
  fireEvent.click(screen.getByRole('button', { name: '检查更新' }))

  expect(await screen.findByText('发现新版本')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: '下载 ForX-9.9.9-win-x64.exe' }))
  await waitFor(() =>
    expect(openExternal).toHaveBeenCalledWith('https://ghfast.top/https://github.com/dl/ForX.exe')
  )
})
