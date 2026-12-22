/**
 * Enterprise knowledge base — desktop half of the `enterprise-kb` plugin.
 *
 * A picker pill in the composer's leading lane (beside "+"): shows the account,
 * toggles the datasets this conversation may search, refreshes the list, and
 * signs in to a personal knowledge base account. Ported from the fork's
 * kb-picker-popover.tsx and enterprise-kb-login-dialog.tsx; every call goes to
 * this plugin's own backend (`ctx.rest` -> /api/plugins/enterprise-kb/*), so the
 * dashboard routes and the Python half stay the single source of truth.
 */
import {
  COMPOSER_AREAS,
  Badge,
  Button,
  Input,
  Popover,
  PopoverContent,
  PopoverTrigger,
  Tip,
  icons,
  useComposerSession
} from '@hermes/plugin-sdk'
import { jsx, jsxs } from 'react/jsx-runtime'
import { useEffect, useState } from 'react'

const PLUGIN_ID = 'enterprise-kb'
const PILL =
  'inline-flex h-(--composer-control-size) min-w-0 max-w-44 shrink items-center gap-1 rounded-lg px-2 text-xs font-normal ' +
  'text-(--ui-text-tertiary) hover:bg-(--chrome-action-hover) hover:text-foreground'

let ctx = null

async function api(path, opts) {
  return ctx.rest(path, opts)
}

function KbLoginFields({ onDone }) {
  const [baseUrl, setBaseUrl] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const submit = async event => {
    event.preventDefault()
    if (!username.trim() || !password.trim()) {
      setError('请输入知识库账号与密码')
      return
    }
    setLoading(true)
    setError('')
    try {
      const res = await api('/login', {
        method: 'POST',
        body: { username: username.trim(), password: password.trim(), base_url: baseUrl.trim() || undefined }
      })
      onDone(res)
    } catch (err) {
      setError(err?.message || '登录失败，请检查服务器地址与账号密码')
    } finally {
      setLoading(false)
    }
  }

  return jsxs('form', {
    className: 'flex flex-col gap-2 p-1',
    onSubmit: submit,
    children: [
      jsx(Input, { placeholder: '服务器地址（默认 RAGFlow）', value: baseUrl, onChange: e => setBaseUrl(e.target.value) }),
      jsx(Input, { placeholder: '账号 / 邮箱', value: username, onChange: e => setUsername(e.target.value), autoComplete: 'username' }),
      jsx(Input, {
        placeholder: '密码', type: 'password', value: password, onChange: e => setPassword(e.target.value), autoComplete: 'current-password'
      }),
      error ? jsx('div', { className: 'text-xs text-destructive', children: error }) : null,
      jsx(Button, {
        type: 'submit', size: 'sm', disabled: loading,
        children: loading ? jsx(icons.Loader2, { className: 'size-3.5 animate-spin' }) : '登录知识库'
      })
    ]
  })
}

function KbPicker() {
  const { sessionId, storedSessionId } = useComposerSession()
  const sessionKey = sessionId || storedSessionId || ''
  const [status, setStatus] = useState(null)
  const [selected, setSelected] = useState([])
  const [open, setOpen] = useState(false)
  const [loginMode, setLoginMode] = useState(false)
  const [refreshing, setRefreshing] = useState(false)

  const refresh = async () => {
    setRefreshing(true)
    try {
      setStatus(await api('/status'))
    } catch {
      setStatus(null)
    } finally {
      setRefreshing(false)
    }
  }

  useEffect(() => {
    void refresh()
  }, [])

  useEffect(() => {
    if (!sessionKey) {
      setSelected([])
      return
    }
    api(`/session-datasets?session_id=${encodeURIComponent(sessionKey)}`)
      .then(res => setSelected(res?.dataset_ids || []))
      .catch(() => setSelected([]))
  }, [sessionKey])

  const toggle = async id => {
    const next = selected.includes(id) ? selected.filter(x => x !== id) : [...selected, id]
    setSelected(next)
    if (sessionKey) {
      await api('/session-datasets', { method: 'POST', body: { session_id: sessionKey, dataset_ids: next } })
    }
  }

  const datasets = status?.datasets || []
  const label = selected.length ? `${selected.length} 个知识库` : status?.logged_in ? '知识库' : '连接知识库'

  return jsxs(Popover, {
    open,
    onOpenChange: next => {
      setOpen(next)
      if (!next) setLoginMode(false)
    },
    children: [
      jsx(PopoverTrigger, {
        asChild: true,
        children: jsx(Tip, {
          label: status?.logged_in ? `企业知识库：${status.username ?? ''}` : '企业知识库：未连接',
          children: jsxs('button', {
            type: 'button',
            className: PILL,
            'data-testid': 'enterprise-kb-picker',
            children: [
              jsx(icons.Book, { className: 'size-3.5' }),
              jsx('span', { className: 'truncate', children: label }),
              jsx(icons.ChevronDown, { className: 'size-3' })
            ]
          })
        })
      }),
      jsxs(PopoverContent, {
        className: 'w-72 p-2',
        align: 'start',
        children: [
          jsxs('div', {
            className: 'mb-2 flex items-center justify-between gap-2',
            children: [
              jsxs('div', {
                className: 'flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground',
                children: [
                  jsx(icons.Book, { className: 'size-3.5 shrink-0' }),
                  jsxs('span', {
                    className: 'truncate',
                    children: [
                      '企业知识库',
                      status?.logged_in ? ` · ${status.username}` : ' · 未连接'
                    ]
                  })
                ]
              }),
              jsxs('div', {
                className: 'flex items-center gap-1',
                children: [
                  jsx(Button, {
                    type: 'button', variant: 'ghost', size: 'icon-sm', disabled: refreshing, onClick: refresh,
                    'aria-label': '刷新知识库列表',
                    children: jsx(icons.RefreshCw, { className: refreshing ? 'size-3.5 animate-spin' : 'size-3.5' })
                  }),
                  jsx(Button, {
                    type: 'button', variant: 'ghost', size: 'icon-sm', onClick: () => setLoginMode(value => !value),
                    'aria-label': '切换知识库账号',
                    children: jsx(icons.KeyRound, { className: 'size-3.5' })
                  })
                ]
              })
            ]
          }),
          loginMode
            ? jsx(KbLoginFields, {
                onDone: res => {
                  setStatus(current => ({ ...(current || {}), ...res, logged_in: true }))
                  setLoginMode(false)
                  void refresh()
                }
              })
            : null,
          status && !status.logged_in
            ? jsx('div', {
                className: 'rounded-md bg-muted p-2 text-xs text-muted-foreground',
                children: '尚未连接企业知识库。点击右上角钥匙图标登录。'
              })
            : null,
          jsxs('div', {
            className: 'flex max-h-64 flex-col gap-0.5 overflow-y-auto',
            children: datasets.length
              ? datasets.map(dataset => {
                  const id = String(dataset.id)
                  const active = selected.includes(id)
                  return jsxs('button', {
                    key: id,
                    type: 'button',
                    onClick: () => void toggle(id),
                    className:
                      'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-accent' +
                      (active ? ' bg-accent/60' : ''),
                    'data-testid': `enterprise-kb-dataset-${id}`,
                    children: [
                      jsx('span', {
                        className: 'flex size-3.5 shrink-0 items-center justify-center',
                        children: active ? jsx(icons.Check, { className: 'size-3.5 text-primary' }) : null
                      }),
                      jsxs('span', {
                        className: 'flex min-w-0 flex-1 flex-col',
                        children: [
                          jsx('span', { className: 'truncate font-medium', children: dataset.name || id }),
                          jsxs('span', {
                            className: 'truncate text-[0.6875rem] text-muted-foreground',
                            children: [`${dataset.document_count ?? 0} 篇文档`, dataset.description ? ` · ${dataset.description}` : '']
                          })
                        ]
                      }),
                      active ? jsx(Badge, { variant: 'secondary', children: '本会话' }) : null
                    ]
                  })
                })
              : jsx('div', {
                  className: 'rounded-md border border-dashed p-3 text-center text-xs text-muted-foreground',
                  children: status?.logged_in ? '当前账号没有可用的知识库' : '登录后显示可用知识库'
                })
          }),
          selected.length ? jsx('div', { className: 'mt-1 text-[0.6875rem] text-muted-foreground', children: '仅选中的知识库会被本会话检索。' }) : null
        ]
      })
    ]
  })
}

export default {
  id: PLUGIN_ID,
  name: '企业知识库',
  description: '在输入框旁选择本会话可检索的企业知识库，并登录个人知识库账号。',
  register(pluginCtx) {
    ctx = pluginCtx
    pluginCtx.register({
      id: `${PLUGIN_ID}:picker`,
      area: COMPOSER_AREAS.leading,
      render: () => jsx(KbPicker, {})
    })
  }
}
