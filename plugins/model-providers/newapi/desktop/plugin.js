/**
 * New API / LatticeCode account — desktop half of the `newapi-provider` plugin.
 *
 * A statusbar item showing the signed-in account, with a popover to sign in
 * (username + password + optional portal URL), see the endpoint and models, and
 * log out (which revokes the server session). Every call goes to this plugin's
 * own backend (`ctx.rest` -> /api/plugins/forx-newapi-auth/auth/*); the provider
 * registration itself lives in the Python half.
 */
import { Button, Input, Popover, PopoverContent, PopoverTrigger, STATUSBAR_AREAS, Tip, icons } from '@hermes/plugin-sdk'
import { jsx, jsxs } from 'react/jsx-runtime'
import { useEffect, useState } from 'react'

const PLUGIN_ID = 'forx-newapi-auth'
let ctx = null

const api = (path, opts) => ctx.rest(path, opts)

function LoginFields({ status, onDone }) {
  const [portalUrl, setPortalUrl] = useState(status?.portal_url || '')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const submit = async event => {
    event.preventDefault()
    if (!username.trim() || !password) {
      setError('请输入 New API 平台账号与密码')
      return
    }
    setLoading(true)
    setError('')
    try {
      const res = await api('/auth/login', {
        method: 'POST',
        body: { username: username.trim(), password, portal_url: portalUrl.trim() || null }
      })
      if (!res?.ok) {
        setError(res?.message || '登录失败')
        return
      }
      onDone(res)
    } catch (err) {
      setError(err?.message || '登录失败，请检查平台地址与账号密码')
    } finally {
      setLoading(false)
    }
  }

  return jsxs('form', {
    className: 'flex flex-col gap-2 p-1',
    onSubmit: submit,
    children: [
      jsx(Input, {
        placeholder: '平台地址（可选，默认使用当前配置）', value: portalUrl, onChange: e => setPortalUrl(e.target.value)
      }),
      jsx(Input, { placeholder: '账号 / 邮箱', value: username, onChange: e => setUsername(e.target.value), autoComplete: 'username' }),
      jsx(Input, {
        placeholder: '密码', type: 'password', value: password, onChange: e => setPassword(e.target.value), autoComplete: 'current-password'
      }),
      error ? jsx('div', { className: 'text-xs text-destructive', children: error }) : null,
      jsx(Button, {
        type: 'submit', size: 'sm', disabled: loading,
        children: loading ? jsx(icons.Loader2, { className: 'size-3.5 animate-spin' }) : '登录 New API'
      })
    ]
  })
}

function AccountItem() {
  const [status, setStatus] = useState(null)
  const [open, setOpen] = useState(false)
  const [loggingOut, setLoggingOut] = useState(false)

  const refresh = async () => {
    try {
      setStatus(await api('/auth/status'))
    } catch {
      setStatus(null)
    }
  }

  useEffect(() => {
    void refresh()
  }, [])

  const logout = async () => {
    setLoggingOut(true)
    try {
      await api('/auth/logout', { method: 'POST' })
      await refresh()
      setOpen(false)
    } finally {
      setLoggingOut(false)
    }
  }

  const loggedIn = Boolean(status?.logged_in)
  const models = status?.models || []

  return jsxs(Popover, {
    open,
    onOpenChange: setOpen,
    children: [
      jsx(PopoverTrigger, {
        asChild: true,
        children: jsx(Tip, {
          label: loggedIn ? `New API：${status.username || '已登录'}` : 'New API：未登录，点击登录',
          children: jsxs('button', {
            type: 'button',
            className:
              'inline-flex h-full items-center gap-1 px-1.5 text-[0.6875rem] text-(--ui-text-tertiary) hover:text-foreground',
            'data-testid': 'newapi-account',
            children: [
              jsx(icons.KeyRound, { className: 'size-3.5' }),
              jsx('span', {
                className: 'max-w-36 truncate',
                children: loggedIn ? `New API · ${status.username || ''}` : 'New API 未登录'
              })
            ]
          })
        })
      }),
      jsxs(PopoverContent, {
        className: 'w-80 p-3',
        align: 'end',
        children: [
          jsxs('div', {
            className: 'mb-2 text-xs font-medium',
            children: [loggedIn ? `已登录：${status.username || ''}` : '登录 New API 平台']
          }),
          loggedIn
            ? jsxs('div', {
                className: 'mb-2 flex flex-col gap-1 text-[0.6875rem] text-muted-foreground',
                children: [
                  jsxs('div', { children: ['平台：', status.portal_url || '—'] }),
                  jsxs('div', { children: ['接口：', status.inference_base_url || '—'] }),
                  jsxs('div', { children: ['默认模型：', status.model || '—'] }),
                  jsxs('div', {
                    className: 'flex flex-wrap gap-1',
                    children: [
                      '可用模型：',
                      ...models.slice(0, 6).map(model => jsx('span', { key: model, className: 'rounded bg-muted px-1', children: model })),
                      models.length > 6 ? jsx('span', { children: `+${models.length - 6}` }) : null
                    ]
                  }),
                  jsx(Button, {
                    type: 'button', size: 'sm', variant: 'outline', disabled: loggingOut, onClick: logout,
                    className: 'mt-1',
                    children: loggingOut ? jsx(icons.Loader2, { className: 'size-3.5 animate-spin' }) : '退出登录（吊销会话）'
                  })
                ]
              })
            : jsx(LoginFields, {
                status,
                onDone: async () => {
                  await refresh()
                  setOpen(false)
                }
              })
        ]
      })
    ]
  })
}

export default {
  id: PLUGIN_ID,
  name: 'New API 账号',
  description: '状态栏显示 New API 登录账号，可在此登录、查看接口与模型、退出登录。',
  register(pluginCtx) {
    ctx = pluginCtx
    pluginCtx.register({
      id: `${PLUGIN_ID}:account`,
      area: STATUSBAR_AREAS.right,
      render: () => jsx(AccountItem, {})
    })
  }
}
