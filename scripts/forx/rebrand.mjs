#!/usr/bin/env node
// ForX build-time brand overlay: stamps the ForX identity onto a WORKING COPY of the desktop
// app before it is packaged, so the committed tree stays byte-identical to upstream/main.
//
//   node scripts/forx/rebrand.mjs apply [--root <repo>]   patch apps/desktop in place (idempotent)
//   node scripts/forx/rebrand.mjs check [--root <repo>]   fail if apps/desktop carries a brand patch
//
// The brand pack is branding/forx/rebrand.json; icons come from branding/forx/icons/.
import { readFileSync, writeFileSync, copyFileSync, existsSync, mkdirSync } from 'node:fs'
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
const brandDir = resolve(root, 'branding/forx')

function fail(message) {
  console.error(`rebrand: ${message}`)
  process.exit(1)
}

if (mode !== 'apply' && mode !== 'check') fail("usage: rebrand.mjs apply|check [--root <repo>]")
if (!existsSync(resolve(brandDir, 'rebrand.json'))) fail(`missing ${resolve(brandDir, 'rebrand.json')}`)

const brand = JSON.parse(readFileSync(resolve(brandDir, 'rebrand.json'), 'utf8'))
const product = brand.product
const targets = {
  identity: resolve(desktop, 'product-identity.cjs'),
  exe: resolve(desktop, 'scripts/set-exe-identity.mjs'),
  pkg: resolve(desktop, 'package.json'),
}
const iconTargets = Object.entries(brand.icons || {}).map(([name, src]) => [resolve(desktop, 'assets', name), resolve(brandDir, src)])

const read = (p) => readFileSync(p, 'utf8')
const once = (text, from, to, label) => {
  const count = text.split(from).length - 1
  if (count !== 1) fail(`${label}: expected exactly one ${JSON.stringify(from)}, found ${count}`)
  return text.replace(from, to)
}

const variantsBlock = () => {
  const v = (entry) => `  ${entry}: { display: '${brand.variants[entry].display}', kebab: '${brand.variants[entry].kebab}', pascal: '${brand.variants[entry].pascal}' }`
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
  return `// ${MARKER} applied by scripts/forx/rebrand.mjs — never commit this state\n` + text
}

function patchExe(text) {
  text = once(text, "ProductName: 'Hermes'", `ProductName: ${JSON.stringify(brand.exe.ProductName)}`, 'ProductName')
  text = once(text, "FileDescription: 'Hermes'", `FileDescription: ${JSON.stringify(brand.exe.FileDescription)}`, 'FileDescription')
  text = once(text, "CompanyName: 'Nous Research'", `CompanyName: ${JSON.stringify(brand.exe.CompanyName)}`, 'CompanyName')
  text = once(text, "LegalCopyright: 'Copyright (c) 2026 Nous Research'",
    `LegalCopyright: ${JSON.stringify(brand.exe.LegalCopyright)}`, 'LegalCopyright')
  return `// ${MARKER} applied by scripts/forx/rebrand.mjs — never commit this state\n` + text
}

function patchPackage(text) {
  const pkg = JSON.parse(text)
  pkg.name = brand.package.name
  pkg.productName = brand.package.productName
  return JSON.stringify(pkg, null, 2) + '\n'
}

if (mode === 'check') {
  const branded = []
  for (const [label, path] of Object.entries(targets)) {
    if (!existsSync(path)) fail(`${label}: ${path} missing`)
    if (read(path).includes(MARKER)) branded.push(label)
  }
  for (const [target, source] of iconTargets) {
    if (existsSync(target) && existsSync(source) && readFileSync(target).equals(readFileSync(source))) branded.push(`icon:${dirname(target)}`)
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
if ([targets.identity, targets.exe].every((path) => read(path).includes(MARKER))) {
  console.log(`rebrand: ${desktop} already carries the ${product.display} brand; nothing to do`)
  process.exit(0)
}
writeFileSync(targets.identity, patchIdentity(read(targets.identity)))
writeFileSync(targets.exe, patchExe(read(targets.exe)))
const pkg = JSON.parse(read(targets.pkg))
if (pkg.name !== brand.package.name || pkg.productName !== brand.package.productName) {
  writeFileSync(targets.pkg, patchPackage(read(targets.pkg)))
}
for (const [target, source] of iconTargets) {
  if (!existsSync(source)) fail(`icon ${source} missing from the brand pack`)
  mkdirSync(dirname(target), { recursive: true })
  copyFileSync(source, target)
}
const syntax = spawnSync(process.execPath, ['--check', targets.identity], { encoding: 'utf8' })
if (syntax.status !== 0) fail(`patched product-identity.cjs has a syntax error:\n${syntax.stderr}`)
console.log(`rebrand: applied ${product.display} (${product.appIdPrefix}) to ${desktop}`)
// Loading the identity needs the repo's scripts/msix-shared.mjs; a partial tree only gets the syntax check.
if (existsSync(resolve(root, 'scripts/msix-shared.mjs'))) {
  const probe = spawnSync(process.execPath, ['-e', `const id = require(${JSON.stringify(targets.identity)}); console.log(id.displayName, id.appId)`], { encoding: 'utf8' })
  if (probe.status !== 0) fail(`patched product-identity.cjs does not load:\n${probe.stderr}`)
  console.log(`rebrand: identity -> ${probe.stdout.trim()}`)
}
