import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import plugin from '../desktop/plugin.js'

const LOGGED_IN = {
  ok: true, logged_in: true, username: 'alice', portal_url: 'http://portal.test', inference_base_url: 'http://portal.test/v1',
  model: 'qwen3.8-27b-5090', models: ['qwen3.8-27b-5090', 'deepseek-chat']
}

function mount(status) {
  const contributions = []
  const rest = vi.fn(async (path, options) => {
    if (path === '/auth/status') return status
    if (path === '/auth/login') {
      return options.body.password === 'secret'
        ? { ok: true, username: 'alice', model: 'qwen3.8-27b-5090', models: ['qwen3.8-27b-5090'] }
        : { ok: false, message: 'Invalid password' }
    }
    if (path === '/auth/logout') return { ok: true }
    throw new Error(`unexpected ${path}`)
  })
  plugin.register({ register: c => contributions.push(c), rest })
  expect(contributions).toHaveLength(1)
  expect(contributions[0].area).toBe('statusBar.right')
  render(contributions[0].render())
  return rest
}

afterEach(cleanup)

it('shows the signed-in account with its endpoint and models, and logs out through the backend', async () => {
  const rest = mount(LOGGED_IN)
  expect((await screen.findByTestId('newapi-account')).textContent).toContain('alice')
  expect(screen.getByText('接口：http://portal.test/v1')).toBeTruthy()
  expect(screen.getByText('qwen3.8-27b-5090')).toBeTruthy()

  fireEvent.click(screen.getByRole('button', { name: '退出登录（吊销会话）' }))
  await waitFor(() => expect(rest).toHaveBeenCalledWith('/auth/logout', { method: 'POST' }))
})

it('offers the login form when signed out and surfaces the backend message on failure', async () => {
  const rest = mount({ ok: true, logged_in: false, username: '', models: [] })
  expect((await screen.findByTestId('newapi-account')).textContent).toContain('New API 未登录')

  fireEvent.change(screen.getByPlaceholderText('账号 / 邮箱'), { target: { value: 'alice' } })
  fireEvent.change(screen.getByPlaceholderText('密码'), { target: { value: 'wrong' } })
  fireEvent.submit(screen.getByRole('button', { name: '登录 New API' }).closest('form'))
  expect(await screen.findByText('Invalid password')).toBeTruthy()

  fireEvent.change(screen.getByPlaceholderText('密码'), { target: { value: 'secret' } })
  fireEvent.submit(screen.getByRole('button', { name: '登录 New API' }).closest('form'))
  await waitFor(() => expect(rest).toHaveBeenCalledWith('/auth/login', {
    method: 'POST', body: { username: 'alice', password: 'secret', portal_url: null }
  }))
})
