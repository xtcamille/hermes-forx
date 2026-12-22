import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import plugin from '../desktop/plugin.js'

const DATASETS = [
  { id: 'kb_1', name: '研发规范', document_count: 12, description: '代码标准' },
  { id: 'kb_2', name: '人事制度', document_count: 3, description: '' }
]

function mount(status = { logged_in: true, username: 'alice', datasets: DATASETS, base_url: 'http://rag.test' }) {
  const contributions = []
  let current = status
  const rest = vi.fn(async (path, options) => {
    if (path === '/status') return current
    if (path.startsWith('/session-datasets?')) return { session_id: 'sess-1', dataset_ids: current.logged_in ? ['kb_2'] : [] }
    if (path === '/session-datasets') return { success: true, ...options.body }
    if (path === '/login') {
      if (options.body.password !== 'secret') throw new Error('Invalid password')
      current = { ...current, logged_in: true, username: 'alice', datasets: DATASETS }
      return { success: true, username: 'alice', base_url: 'http://rag.test', datasets: DATASETS }
    }
    throw new Error(`unexpected ${path}`)
  })
  rest.status = value => { current = value }
  plugin.register({ register: c => contributions.push(c), rest })
  expect(contributions).toHaveLength(1)
  expect(contributions[0].area).toBe('composer.leading')
  render(contributions[0].render())
  return rest
}

afterEach(cleanup)
const posts = rest => rest.mock.calls.filter(call => call[0] === '/session-datasets').map(call => call[1])

it('registers a leading-lane picker that shows the session selection and toggles datasets through the backend', async () => {
  const rest = mount()
  const picker = await screen.findByTestId('enterprise-kb-picker')
  expect(picker.textContent).toContain('1 个知识库')
  expect(rest.mock.calls.map(call => call[0])).toContain('/session-datasets?session_id=sess-1')

  fireEvent.click(screen.getByTestId('enterprise-kb-dataset-kb_1'))
  await waitFor(() => expect(posts(rest)).toContainEqual({ method: 'POST', body: { session_id: 'sess-1', dataset_ids: ['kb_2', 'kb_1'] } }))
  fireEvent.click(screen.getByTestId('enterprise-kb-dataset-kb_2'))
  await waitFor(() => expect(posts(rest).at(-1)).toEqual({ method: 'POST', body: { session_id: 'sess-1', dataset_ids: ['kb_1'] } }))
})

it('offers a login form when signed out and reports the backend failure', async () => {
  const rest = mount({ logged_in: false, username: '', datasets: [] })
  expect((await screen.findByTestId('enterprise-kb-picker')).textContent).toContain('连接知识库')

  fireEvent.click(screen.getByLabelText('切换知识库账号'))
  fireEvent.change(screen.getByPlaceholderText('账号 / 邮箱'), { target: { value: 'alice' } })
  fireEvent.change(screen.getByPlaceholderText('密码'), { target: { value: 'wrong' } })
  fireEvent.submit(screen.getByRole('button', { name: '登录知识库' }).closest('form'))
  expect(await screen.findByText('Invalid password')).toBeTruthy()

  fireEvent.change(screen.getByPlaceholderText('密码'), { target: { value: 'secret' } })
  fireEvent.submit(screen.getByRole('button', { name: '登录知识库' }).closest('form'))
  await waitFor(() => expect(posts(rest).length).toBe(0))
  expect(rest.mock.calls.filter(call => call[0] === '/login').at(-1)[1]).toEqual({
    method: 'POST', body: { username: 'alice', password: 'secret', base_url: undefined }
  })
  await waitFor(() => expect(screen.getByTestId('enterprise-kb-dataset-kb_1')).toBeTruthy())
})
