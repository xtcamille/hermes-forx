#!/usr/bin/env node
// ForX build-time brand & plugin overlay: stamps the ForX identity, Windows installer target
// (NSIS by default, ZIP fallback), and bundled desktop plugins onto a WORKING COPY of
// apps/desktop before packaging so the committed tree stays identical to upstream/main.
//
//   node scripts/forx/rebrand.mjs apply [--root <repo>]   patch apps/desktop in place (idempotent)
//   node scripts/forx/rebrand.mjs check [--root <repo>]   fail if apps/desktop carries a brand patch
//
// The brand pack is branding/forx/rebrand.json; icons come from branding/forx/icons/.
import { readFileSync, writeFileSync, copyFileSync, existsSync, mkdirSync, readdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { spawnSync } from 'node:child_process'

const MARKER = '[forx-rebrand]'
const here = dirname(fileURLToPath(import.meta.url))
const args = process.argv.slice(2)
const mode = args[0]
const rootIndex = args.indexOf('--root')
const root = resolve(rootIndex >= 0 ? args[rootIndex + 1] : here, rootIndex >= 0 ? '' : '../..')
const desktop = resolve(root, 'apps/desktop')
const webDir = resolve(root, 'web')
const brandDir = resolve(root, 'branding/forx')

function fail(message) {
  console.error(`rebrand: ${message}`)
  process.exit(1)
}

if (mode !== 'apply' && mode !== 'check') fail('usage: rebrand.mjs apply|check [--root <repo>]')
if (!existsSync(resolve(brandDir, 'rebrand.json'))) fail(`missing ${resolve(brandDir, 'rebrand.json')}`)

const brand = JSON.parse(readFileSync(resolve(brandDir, 'rebrand.json'), 'utf8'))
const product = brand.product
const winTarget = process.env.FORX_WIN_TARGET || brand.winTarget || 'nsis'
if (!['nsis', 'zip', 'msix'].includes(winTarget)) {
  fail(`invalid FORX_WIN_TARGET ${winTarget}; expected nsis, zip, or msix`)
}

const targets = {
  identity: resolve(desktop, 'product-identity.cjs'),
  exe: resolve(desktop, 'scripts/set-exe-identity.mjs'),
  pkg: resolve(desktop, 'package.json'),
  builder: resolve(desktop, 'electron-builder.config.cjs'),
  runBuilder: resolve(desktop, 'scripts/run-electron-builder.mjs'),
  prepTools: resolve(desktop, 'scripts/prepare-packaging-tools.mjs'),
  desktopHtml: resolve(desktop, 'index.html'),
  webHtml: resolve(webDir, 'index.html'),
}
const iconTargets = [
  ...Object.entries(brand.icons || {}).map(([name, src]) => [resolve(desktop, 'assets', name), resolve(brandDir, src)]),
  ...(brand.icons?.['icon.png'] ? [[resolve(desktop, 'public/apple-touch-icon.png'), resolve(brandDir, brand.icons['icon.png'])]] : []),
  ...(brand.icons?.['icon.ico'] ? [[resolve(webDir, 'public/favicon.ico'), resolve(brandDir, brand.icons['icon.ico'])]] : []),
]
const pluginEntries = Object.entries(brand.desktopPlugins || {}).map(([name, relSrc]) => [
  name,
  relSrc,
  resolve(root, relSrc),
  resolve(desktop, 'src/plugins', name, 'plugin.js'),
])

const read = p => readFileSync(p, 'utf8')
const withMarker = text => {
  const comment = `// ${MARKER} applied by scripts/forx/rebrand.mjs — never commit this state`
  if (text.startsWith('#!')) {
    const nl = text.indexOf('\n')
    if (nl >= 0) return text.slice(0, nl + 1) + comment + '\n' + text.slice(nl + 1)
  }
  return comment + '\n' + text
}
const once = (text, from, to, label) => {
  const count = text.split(from).length - 1
  if (count !== 1) fail(`${label}: expected exactly one ${JSON.stringify(from)}, found ${count}`)
  return text.replace(from, to)
}

const variantsBlock = () => {
  const v = entry => `  ${entry}: { display: '${brand.variants[entry].display}', kebab: '${brand.variants[entry].kebab}', pascal: '${brand.variants[entry].pascal}' }`
  return ['const variants = {', `  '': { display: '${product.display}', kebab: '${product.kebab}', pascal: '${product.pascal}' },`,
    `${v('light')},`, v('bundled'), '}'].join('\n')
}

function patchIdentity(text) {
  const start = text.indexOf('const variants = {')
  const end = text.indexOf('\n}\n', start)
  if (start < 0 || end < 0) fail('product-identity.cjs: variants block not found')
  text = text.slice(0, start) + variantsBlock() + text.slice(end + 2)
  text = once(text, 'appId: `com.nousresearch.${name.kebab}${kebabSuffix}`', 'appId: `${idPrefix}.${name.kebab}${kebabSuffix}`', 'appId')
  text = once(text, 'msixAppIdWithOrg: `NousResearch.${name.pascal}${pascalSuffix}`', 'msixAppIdWithOrg: `${msixOrg}.${name.pascal}${pascalSuffix}`', 'msixAppIdWithOrg')
  text = once(text, "const cliName = `${light ? 'hermes-light' : 'hermes'}${kebabSuffix}`",
    "const cliName = `${light ? 'forx-light' : 'forx'}${kebabSuffix}`", 'cliName')
  text = once(text, "const variant = process.env.HERMES_DESKTOP_VARIANT || ''",
    `const idPrefix = ${JSON.stringify(product.appIdPrefix)}\nconst msixOrg = ${JSON.stringify(product.msixOrg)}\nconst variant = process.env.HERMES_DESKTOP_VARIANT || ''`,
    'variant')
  return withMarker(text)
}

function patchExe(text) {
  text = once(text, "ProductName: 'Hermes'", `ProductName: ${JSON.stringify(brand.exe.ProductName)}`, 'ProductName')
  text = once(text, "FileDescription: 'Hermes'", `FileDescription: ${JSON.stringify(brand.exe.FileDescription)}`, 'FileDescription')
  text = once(text, "CompanyName: 'Nous Research'", `CompanyName: ${JSON.stringify(brand.exe.CompanyName)}`, 'CompanyName')
  text = once(text, "LegalCopyright: 'Copyright (c) 2026 Nous Research'",
    `LegalCopyright: ${JSON.stringify(brand.exe.LegalCopyright)}`, 'LegalCopyright')
  return withMarker(text)
}

function patchPackage(text) {
  const pkg = JSON.parse(text)
  pkg.name = brand.package.name
  pkg.productName = brand.package.productName
  pkg.author = brand.exe.CompanyName
  pkg.description = brand.exe.FileDescription
  pkg.homepage = 'https://github.com/xtcamille/hermes-forx#readme'
  pkg.repository = { type: 'git', url: 'git+https://github.com/xtcamille/hermes-forx.git' }
  return JSON.stringify(pkg, null, 2) + '\n'
}

function patchBuilderConfig(text) {
  text = once(
    text,
    [
      '  publish: channelRequest ? null : !channel',
      '    ? null',
      '    : [',
      '        publicUrl',
      "          ? { provider: 'generic', url: publicUrl, channel }",
      "          : { provider: 'github', owner, repo, channel }",
      '      ],',
    ].join('\n'),
    '  publish: null,',
    'publish config'
  )
  if (brand.dmg?.title) {
    text = once(text, "title: 'Hermes Agent Installer'", `title: ${JSON.stringify(brand.dmg.title)}`, 'dmg.title')
  }
  text = once(
    text,
    "target: ['msix'],",
    `target: [${JSON.stringify(winTarget)}],`,
    'win.target'
  )
  text = once(
    text,
    "  msix: {",
    [
      "  toolsets: { nsis: '0.0.0' },",
      '  nsis: {',
      '    oneClick: false,',
      '    allowToChangeInstallationDirectory: true,',
      '    perMachine: false,',
      '    shortcutName: displayName,',
      '    uninstallDisplayName: displayName,',
      '    warningsAsErrors: false',
      '  },',
      '  msix: {',
    ].join('\n'),
    'toolsets/nsis config'
  )
  if (brand.linux?.maintainer) {
    text = once(text, "maintainer: 'Nous Research <support@nousresearch.com>'", `maintainer: ${JSON.stringify(brand.linux.maintainer)}`, 'linux.maintainer')
  }
  return withMarker(text)
}

function patchRunBuilder(text) {
  text = once(
    text,
    "['dmg', 'zip', 'msix', 'AppImage', 'deb', 'rpm']",
    "['dmg', 'zip', 'nsis', 'msix', 'AppImage', 'deb', 'rpm']",
    'run-electron-builder formats'
  )
  return withMarker(text)
}

function patchPrepTools(text) {
  text = once(
    text,
    "['dir', 'msix', 'zip']",
    "['dir', 'nsis', 'msix', 'zip']",
    'prepare-packaging-tools supported formats'
  )
  return withMarker(text)
}

function patchDesktopHtml(text) {
  text = once(text, '<title>Hermes</title>', `<title>${product.display}</title>`, 'desktop index.html title')
  return `<!-- ${MARKER} applied by scripts/forx/rebrand.mjs — never commit this state -->\n` + text
}

function patchWebHtml(text) {
  text = once(text, '<title>Hermes Agent - Dashboard</title>', `<title>${product.display} Agent - Dashboard</title>`, 'web index.html title')
  return `<!-- ${MARKER} applied by scripts/forx/rebrand.mjs — never commit this state -->\n` + text
}

const markerTargets = ['identity', 'exe', 'builder', 'runBuilder', 'prepTools', 'desktopHtml', 'webHtml']
const syntaxTargets = ['identity', 'exe', 'builder', 'runBuilder', 'prepTools']

if (mode === 'check') {
  const branded = []
  for (const [label, path] of Object.entries(targets)) {
    if (!existsSync(path)) fail(`${label}: ${path} missing`)
    if (markerTargets.includes(label) && read(path).includes(MARKER)) branded.push(label)
  }
  for (const [target, source] of iconTargets) {
    if (existsSync(target) && existsSync(source) && readFileSync(target).equals(readFileSync(source))) branded.push(`icon:${dirname(target)}`)
  }
  const desktopPluginsDir = resolve(desktop, 'src/plugins')
  if (existsSync(desktopPluginsDir)) {
    for (const entry of readdirSync(desktopPluginsDir)) {
      if (entry.startsWith('forx-')) branded.push(`desktopPlugin:${entry}`)
    }
  }
  try {
    if (JSON.parse(read(targets.pkg)).name === brand.package.name) branded.push('package.json')
  } catch {
    fail(`package.json: ${targets.pkg} is not valid JSON`)
  }
  if (branded.length) {
    console.error(`rebrand: working copy carries brand patches (${branded.join(', ')}); commit none of them`)
    process.exit(1)
  }
  console.log('rebrand: apps/desktop is unbranded (matches upstream)')
  process.exit(0)
}

for (const [label, path] of Object.entries(targets)) {
  if (!existsSync(path)) fail(`${label}: ${path} missing`)
}

const filePatchers = [
  ['identity', patchIdentity],
  ['exe', patchExe],
  ['builder', patchBuilderConfig],
  ['runBuilder', patchRunBuilder],
  ['prepTools', patchPrepTools],
  ['desktopHtml', patchDesktopHtml],
  ['webHtml', patchWebHtml],
]

const alreadyPatched = filePatchers.every(([key]) => read(targets[key]).includes(MARKER))
if (alreadyPatched) {
  console.log(`rebrand: ${desktop} already carries the ${product.display} brand; checking plugins/icons`)
} else {
  for (const [key, patchFn] of filePatchers) {
    const file = targets[key]
    if (!read(file).includes(MARKER)) {
      writeFileSync(file, patchFn(read(file)))
    }
  }
  const pkg = JSON.parse(read(targets.pkg))
  if (pkg.name !== brand.package.name || pkg.productName !== brand.package.productName) {
    writeFileSync(targets.pkg, patchPackage(read(targets.pkg)))
  }
  for (const [target, source] of iconTargets) {
    if (!existsSync(source)) fail(`icon ${source} missing from the brand pack`)
    mkdirSync(dirname(target), { recursive: true })
    copyFileSync(source, target)
  }
}

let injectedCount = 0
for (const [name, relSrc, src, dest] of pluginEntries) {
  if (!existsSync(src)) fail(`desktop plugin source missing: ${relSrc}`)
  const stamped = `// ${MARKER} injected from ${relSrc} — never commit this state\n` + read(src)
  if (!existsSync(dest) || read(dest) !== stamped) {
    mkdirSync(dirname(dest), { recursive: true })
    writeFileSync(dest, stamped)
    injectedCount += 1
  }
}

for (const key of syntaxTargets) {
  const syntax = spawnSync(process.execPath, ['--check', targets[key]], { encoding: 'utf8' })
  if (syntax.status !== 0) fail(`patched ${key} has a syntax error:\n${syntax.stderr}`)
}
console.log(`rebrand: applied ${product.display} (${product.appIdPrefix}, win=${winTarget}, plugins=${injectedCount}) to ${desktop}`)
// Loading the identity needs the repo's scripts/msix-shared.mjs; a partial tree only gets the syntax check.
if (existsSync(resolve(root, 'scripts/msix-shared.mjs'))) {
  const probe = spawnSync(process.execPath, ['-e', `const id = require(${JSON.stringify(targets.identity)}); console.log(id.displayName, id.appId)`], { encoding: 'utf8' })
  if (probe.status !== 0) fail(`patched product-identity.cjs does not load:\n${probe.stderr}`)
  console.log(`rebrand: identity -> ${probe.stdout.trim()}`)
}
