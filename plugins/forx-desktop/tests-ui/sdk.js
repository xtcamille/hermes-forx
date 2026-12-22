import { createElement as h } from 'react'

export const THEMES_AREA = 'themes'
export const ROUTES_AREA = 'routes'
export const SIDEBAR_NAV_AREA = 'sidebarNav'
export const PALETTE_AREA = 'palette'
export const STATUSBAR_AREAS = { left: 'statusBar.left', right: 'statusBar.right' }

export const Button = ({ children, ...rest }) => h('button', rest, children)
export const Badge = ({ children, ...rest }) => h('span', rest, children)
export const Input = props => h('input', props)
export const icons = { Zap: props => h('span', props) }
export const host = {
  navigate: () => {},
  status: async () => ({ version: '0.28.0' }),
  state: { profile: { get: () => 'default' } }
}
export const requestTheme = () => true
export const useTheme = () => ({ themeName: 'cupertino', setTheme: () => {} })
