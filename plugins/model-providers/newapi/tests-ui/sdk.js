// Minimal stand-in for `@hermes/plugin-sdk` so the desktop half runs under vitest without the app.
import { createElement } from 'react'

export const STATUSBAR_AREAS = { right: 'statusBar.right' }
export const Button = ({ variant, size, ...props }) => createElement('button', props)
export const Input = props => createElement('input', props)
export const Tip = ({ label, children }) => createElement('div', { title: label }, children)
export const Popover = ({ open, children }) => createElement('div', { 'data-open': open ? '1' : '0' }, children)
export const PopoverTrigger = ({ children }) => children
export const PopoverContent = ({ children }) => createElement('div', { 'data-popover': '' }, children)
export const icons = new Proxy({}, {
  get: (_, name) => props => createElement('svg', { 'data-icon': String(name), ...props })
})
