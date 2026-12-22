// Minimal stand-in for `@hermes/plugin-sdk` so the desktop half runs under vitest without the app.
import { createElement } from 'react'

export const COMPOSER_AREAS = { leading: 'composer.leading' }
export const STATUSBAR_AREAS = { right: 'statusBar.right' }
export const session = { sessionId: 'sess-1', storedSessionId: null }
export const useComposerSession = () => session

export const Button = ({ variant, size, ...props }) => createElement('button', props)
export const Input = props => createElement('input', props)
export const Badge = ({ variant, children }) => createElement('span', { 'data-badge': variant ?? '' }, children)
export const Tip = ({ label, children }) => createElement('div', { title: label }, children)
// The real Popover mounts its content only when open; the stub always mounts it so tests can drive it.
export const Popover = ({ open, children }) => createElement('div', { 'data-open': open ? '1' : '0' }, children)
export const PopoverTrigger = ({ children }) => children
export const PopoverContent = ({ children }) => createElement('div', { 'data-popover': '' }, children)
export const icons = new Proxy({}, {
  get: (_, name) => props => createElement('svg', { 'data-icon': String(name), ...props })
})
