/**
 * ForX Desktop core plugin:
 *  - Cupertino DesktopTheme (THEMES_AREA) + one-time default activation when unset
 *  - Chinese app-locale extensions (ctx.i18n.registerAppLocale)
 *  - Offline per-profile home bootstrap via /api/plugins/forx-desktop/bootstrap
 *  - Setup & onboarding guide (/forx-setup) + GitHub Releases update checker (C2 option 2)
 */
import {
  Badge,
  Button,
  Input,
  PALETTE_AREA,
  ROUTES_AREA,
  SIDEBAR_NAV_AREA,
  STATUSBAR_AREAS,
  THEMES_AREA,
  host,
  icons,
  requestTheme,
  useTheme
} from '@hermes/plugin-sdk'
import { useEffect, useState } from 'react'
import { jsx, jsxs } from 'react/jsx-runtime'

const PLUGIN_ID = 'forx-desktop'
const SETUP_ROUTE = '/forx-setup'
const RELEASES_API = 'https://api.github.com/repos/xtcamille/hermes-forx/releases/latest'
const RELEASES_PAGE = 'https://github.com/xtcamille/hermes-forx/releases'
const EMOJI_FALLBACK = '"Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji"'

export const cupertinoTheme = {
  name: 'cupertino',
  label: 'Cupertino',
  description: 'Apple Humanist — fluid translucency, warm neutrals & Apple Blue',
  colors: {
    background: '#fbfbfd',
    foreground: '#1d1d1f',
    card: '#ffffff',
    cardForeground: '#1d1d1f',
    muted: '#f5f5f7',
    mutedForeground: '#86868b',
    popover: '#ffffff',
    popoverForeground: '#1d1d1f',
    primary: '#0071e3',
    primaryForeground: '#ffffff',
    secondary: '#f5f5f7',
    secondaryForeground: '#1d1d1f',
    accent: '#e8e8ed',
    accentForeground: '#1d1d1f',
    border: 'rgba(0, 0, 0, 0.08)',
    input: '#ffffff',
    ring: '#0071e3',
    midground: '#0071e3',
    midgroundForeground: '#ffffff',
    composerRing: '#0071e3',
    destructive: '#ff3b30',
    destructiveForeground: '#ffffff',
    sidebarBackground: '#f5f5f7',
    sidebarBorder: 'rgba(0, 0, 0, 0.08)',
    userBubble: '#e8f2fe',
    userBubbleBorder: 'rgba(0, 113, 227, 0.15)'
  },
  darkColors: {
    background: '#161618',
    foreground: '#f5f5f7',
    card: '#1e1e20',
    cardForeground: '#f5f5f7',
    muted: '#242426',
    mutedForeground: '#a1a1a6',
    popover: '#242426',
    popoverForeground: '#f5f5f7',
    primary: '#2997ff',
    primaryForeground: '#ffffff',
    secondary: '#2c2c2e',
    secondaryForeground: '#f5f5f7',
    accent: '#3a3a3c',
    accentForeground: '#f5f5f7',
    border: 'rgba(255, 255, 255, 0.09)',
    input: '#1e1e20',
    ring: '#2997ff',
    midground: '#2997ff',
    midgroundForeground: '#ffffff',
    composerRing: '#2997ff',
    destructive: '#ff453a',
    destructiveForeground: '#ffffff',
    sidebarBackground: '#111113',
    sidebarBorder: 'rgba(255, 255, 255, 0.08)',
    userBubble: '#1b3252',
    userBubbleBorder: 'rgba(41, 151, 255, 0.25)'
  },
  typography: {
    fontSans:
      '-apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "SF Pro", "Segoe UI Variable Text", "Segoe UI Variable Display", "Segoe UI", system-ui, sans-serif, ' +
      EMOJI_FALLBACK,
    fontMono: '"SF Mono", "Cascadia Code", "Cascadia Mono", Menlo, Monaco, "Courier Prime", monospace, ' + EMOJI_FALLBACK
  },
  terminal: {
    foreground: '#1d1d1f',
    black: '#1d1d1f',
    red: '#ff3b30',
    green: '#34c759',
    yellow: '#ff9500',
    blue: '#0071e3',
    magenta: '#af52de',
    cyan: '#55bef0',
    white: '#86868b',
    brightBlack: '#636366',
    brightRed: '#ff453a',
    brightGreen: '#30d158',
    brightYellow: '#ffd60a',
    brightBlue: '#2997ff',
    brightMagenta: '#bf5af2',
    brightCyan: '#64d2ff',
    brightWhite: '#ffffff'
  },
  darkTerminal: {
    foreground: '#f5f5f7',
    black: '#161618',
    red: '#ff453a',
    green: '#30d158',
    yellow: '#ffd60a',
    blue: '#2997ff',
    magenta: '#bf5af2',
    cyan: '#64d2ff',
    white: '#a1a1a6',
    brightBlack: '#636366',
    brightRed: '#ff6961',
    brightGreen: '#4cd964',
    brightYellow: '#ffe066',
    brightBlue: '#5ac8fa',
    brightMagenta: '#da8fff',
    brightCyan: '#70d7ff',
    brightWhite: '#ffffff'
  }
}

export function normalizeTagVersion(tag) {
  return String(tag || '').trim().replace(/^(?:forx-)?v/i, '')
}

export function isNewerVersion(latestTag, currentVersion) {
  const parse = v =>
    normalizeTagVersion(v)
      .split('-')[0]
      .split('+')[0]
      .split('.')
      .map(n => Number.parseInt(n, 10) || 0)
  const a = parse(latestTag)
  const b = parse(currentVersion)
  const len = Math.max(a.length, b.length)
  for (let i = 0; i < len; i += 1) {
    const diff = (a[i] || 0) - (b[i] || 0)
    if (diff !== 0) return diff > 0
  }
  return false
}

function withMirror(url, mirrorPrefix) {
  const prefix = String(mirrorPrefix || '').trim()
  if (!prefix) return url
  return `${prefix.replace(/\/+$/, '')}/${url.replace(/^\/+/, '')}`
}

async function openExternalUrl(ctx, url) {
  if (ctx?.os?.openExternal) {
    await ctx.os.openExternal(url)
    return
  }
  window.open(url, '_blank', 'noopener,noreferrer')
}

function ForxCenterPage({ ctx }) {
  const { themeName } = useTheme()
  const [status, setStatus] = useState(null)
  const [bootstrapping, setBootstrapping] = useState(false)
  const [checking, setChecking] = useState(false)
  const [release, setRelease] = useState(null)
  const [updateError, setUpdateError] = useState('')
  const [mirror, setMirror] = useState(() => ctx.storage?.get?.('mirrorPrefix', '') || '')

  const loadStatus = async () => {
    try {
      const [backendStatus, hostStatus] = await Promise.all([
        ctx.rest('/status').catch(() => null),
        host?.status?.().catch(() => null)
      ])
      setStatus({
        home: backendStatus?.home || '',
        skin: backendStatus?.skin || themeName || '',
        enabled: backendStatus?.enabled_plugins || [],
        version: hostStatus?.version || backendStatus?.version || ''
      })
    } catch {
      setStatus(null)
    }
  }

  useEffect(() => {
    void loadStatus()
  }, [])

  const runBootstrap = async () => {
    setBootstrapping(true)
    try {
      await ctx.rest('/bootstrap', { method: 'POST' })
      requestTheme('cupertino')
      await loadStatus()
    } finally {
      setBootstrapping(false)
    }
  }

  const checkUpdates = async () => {
    setChecking(true)
    setUpdateError('')
    try {
      const res = await fetch(RELEASES_API, { headers: { Accept: 'application/vnd.github+json' } })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setRelease({
        tag: data.tag_name || '',
        name: data.name || data.tag_name || '',
        notes: data.body || '',
        htmlUrl: data.html_url || RELEASES_PAGE,
        assets: Array.isArray(data.assets)
          ? data.assets.map(a => ({ name: a.name, url: a.browser_download_url }))
          : []
      })
    } catch (err) {
      setUpdateError(err?.message || '检查更新失败，请检查网络或直接访问 GitHub Releases')
    } finally {
      setChecking(false)
    }
  }

  const saveMirror = val => {
    setMirror(val)
    ctx.storage?.set?.('mirrorPrefix', val)
  }

  const currentVersion = status?.version || '0.0.0'
  const hasUpdate = release?.tag ? isNewerVersion(release.tag, currentVersion) : false

  return jsxs('div', {
    className: 'mx-auto flex w-full max-w-3xl flex-col gap-5 p-6',
    'data-testid': 'forx-center-page',
    children: [
      jsxs('div', {
        className: 'flex items-center justify-between gap-3',
        children: [
          jsxs('div', {
            children: [
              jsx('h1', { className: 'text-xl font-semibold', children: 'ForX 中心与初始引导' }),
              jsx('p', {
                className: 'text-sm text-muted-foreground',
                children: '离线环境检查、Cupertino 主题、个人微信入口与版本更新下载'
              })
            ]
          }),
          jsx(Badge, { variant: 'secondary', children: `当前主题：${themeName || status?.skin || 'cupertino'}` })
        ]
      }),
      jsxs('div', {
        className: 'rounded-xl border border-border bg-card p-4 flex flex-col gap-3',
        children: [
          jsx('div', { className: 'text-sm font-medium', children: '1. 环境与快捷入口' }),
          jsxs('div', {
            className: 'text-xs text-muted-foreground flex flex-col gap-1',
            children: [
              jsx('div', { children: `数据目录：${status?.home || '当前配置档案'}` }),
              jsx('div', { children: `已启用 ForX 插件：${(status?.enabled || []).join(', ') || '待初始化'}` })
            ]
          }),
          jsxs('div', {
            className: 'flex flex-wrap gap-2',
            children: [
              jsx(Button, {
                size: 'sm',
                disabled: bootstrapping,
                onClick: () => void runBootstrap(),
                children: bootstrapping ? '正在初始化…' : '应用 Cupertino 与默认插件'
              }),
              jsx(Button, {
                size: 'sm',
                variant: 'secondary',
                onClick: () => host?.navigate?.('/messaging'),
                children: '配置个人微信（渠道中心）'
              }),
              jsx(Button, {
                size: 'sm',
                variant: 'secondary',
                onClick: () => requestTheme('cupertino'),
                children: '切换 Cupertino 主题'
              })
            ]
          })
        ]
      }),
      jsxs('div', {
        className: 'rounded-xl border border-border bg-card p-4 flex flex-col gap-3',
        children: [
          jsxs('div', {
            className: 'flex items-center justify-between gap-2',
            children: [
              jsx('div', { className: 'text-sm font-medium', children: '2. 版本检查与下载（GitHub Releases）' }),
              jsx(Badge, { variant: 'outline', children: `v${normalizeTagVersion(currentVersion)}` })
            ]
          }),
          jsxs('div', {
            className: 'flex items-center gap-2',
            children: [
              jsx(Input, {
                placeholder: '可选加速代理前缀（例如 https://ghfast.top/）',
                value: mirror,
                onChange: e => saveMirror(e.target.value)
              }),
              jsx(Button, {
                size: 'sm',
                disabled: checking,
                onClick: () => void checkUpdates(),
                children: checking ? '检查中…' : '检查更新'
              }),
              jsx(Button, {
                size: 'sm',
                variant: 'secondary',
                onClick: () => void openExternalUrl(ctx, RELEASES_PAGE),
                children: '打开发布页'
              })
            ]
          }),
          updateError ? jsx('div', { className: 'text-xs text-destructive', children: updateError }) : null,
          release
            ? jsxs('div', {
                className: 'rounded-lg bg-muted p-3 text-xs flex flex-col gap-2',
                children: [
                  jsxs('div', {
                    className: 'flex items-center justify-between',
                    children: [
                      jsx('span', { className: 'font-medium', children: `最新版本：${release.name}` }),
                      jsx(Badge, {
                        variant: hasUpdate ? 'default' : 'secondary',
                        children: hasUpdate ? '发现新版本' : '已是最新'
                      })
                    ]
                  }),
                  release.notes
                    ? jsx('pre', {
                        className: 'max-h-36 overflow-auto whitespace-pre-wrap text-muted-foreground',
                        children: release.notes
                      })
                    : null,
                  jsxs('div', {
                    className: 'flex flex-wrap gap-2',
                    children: [
                      jsx(Button, {
                        size: 'sm',
                        variant: 'secondary',
                        onClick: () => void openExternalUrl(ctx, release.htmlUrl),
                        children: '前往 Release 页面'
                      }),
                      ...release.assets.slice(0, 4).map(asset =>
                        jsx(
                          Button,
                          {
                            size: 'sm',
                            variant: 'outline',
                            onClick: () => void openExternalUrl(ctx, withMirror(asset.url, mirror)),
                            children: `下载 ${asset.name}`
                          },
                          asset.name
                        )
                      )
                    ]
                  })
                ]
              })
            : null
        ]
      })
    ]
  })
}

function StatusbarEntry() {
  return jsxs('button', {
    type: 'button',
    className:
      'inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground',
    onClick: () => host?.navigate?.(SETUP_ROUTE),
    'data-testid': 'forx-center-statusbar',
    children: [
      icons?.Zap ? jsx(icons.Zap, { className: 'size-3' }) : null,
      jsx('span', { children: 'ForX 中心' })
    ]
  })
}

export default {
  id: PLUGIN_ID,
  name: 'ForX 桌面中心',
  description: 'Cupertino 桌面主题、中文扩展、首启引导与 GitHub Releases 更新检查。',
  defaultEnabled: true,
  register(ctx) {
    ctx.i18n?.register?.('zh', { title: 'ForX 中心' })
    ctx.i18n?.register?.('en', { title: 'ForX Center' })
    ctx.i18n?.registerAppLocale?.('zh', {
      translations: {
        'chat.tool.actions.delegated': '已委派',
        'chat.tool.actions.delegating': '正在委派',
        'chat.tool.actions.edited': '已编辑',
        'chat.tool.actions.editing': '正在编辑',
        'chat.tool.actions.explored': '已查看',
        'chat.tool.actions.exploring': '正在查看',
        'chat.tool.actions.used': '已使用',
        'chat.tool.actions.using': '正在使用'
      }
    })

    ctx.registerMany([
      { id: 'cupertino-theme', area: THEMES_AREA, data: cupertinoTheme },
      { id: 'setup-route', area: ROUTES_AREA, data: { path: SETUP_ROUTE }, render: () => jsx(ForxCenterPage, { ctx }) },
      {
        id: 'setup-nav',
        area: SIDEBAR_NAV_AREA,
        data: { path: SETUP_ROUTE, label: 'ForX 中心', codicon: 'sparkle' }
      },
      {
        id: 'setup-palette',
        area: PALETTE_AREA,
        data: {
          id: 'forx-desktop.setup',
          label: '打开 ForX 中心（引导与更新检查）',
          keywords: ['forx', 'setup', 'update', '更新', '微信', '向导'],
          run: () => host?.navigate?.(SETUP_ROUTE)
        }
      },
      {
        id: 'setup-statusbar',
        area: STATUSBAR_AREAS.right,
        render: () => jsx(StatusbarEntry, {})
      }
    ])

    const ownerProfile = host?.state?.profile?.get?.() || 'default'
    if (typeof window !== 'undefined' && !ctx.storage?.get?.('themeSeeded', false)) {
      if (!window.localStorage?.getItem?.('hermes-desktop-theme-v2')) {
        requestTheme('cupertino')
      }
      ctx.storage?.set?.('themeSeeded', true)
    }

    const bootstrapKey = `bootstrapped:${ownerProfile}`
    if (!ctx.storage?.get?.(bootstrapKey, false) && typeof ctx.rest === 'function') {
      void ctx
        .rest('/bootstrap', { method: 'POST' })
        .then(() => ctx.storage?.set?.(bootstrapKey, true))
        .catch(() => undefined)
    }
  }
}
