#!/usr/bin/env node
/**
 * React / React Native Renderer / Expo SDK compatibility guard for @unitecare/android.
 *
 * React Native does not publish `react-native-renderer` as a separate npm package;
 * instead it vendors renderer implementations under:
 *   react-native/Libraries/Renderer/implementations/{ReactNativeRenderer,ReactFabric}-*.js
 *
 * If `apps/android/package.json` allows `react` to float (e.g. `^19.0.0` -> `19.3.1`)
 * while `react-native` vendors a `19.0.0` renderer, Hermes crashes at runtime with:
 *   Incompatible React versions: The "react" and "react-native-renderer" packages
 *   must have the exact same version.
 */

import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

const EXACT_SEMVER_RE = /^\d+\.\d+\.\d+$/;
const RENDERER_IMPLEMENTATIONS = [
  'ReactNativeRenderer-prod.js',
  'ReactNativeRenderer-dev.js',
  'ReactFabric-prod.js',
  'ReactFabric-dev.js',
];

/**
 * Extract the React version(s) expected by a vendored React Native renderer file.
 */
export function extractRendererVersionsFromSource(sourceText) {
  const versions = new Set();
  const patterns = [
    /"(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)"\s*!==\s*isomorphicReactPackageVersion/g,
    /reconcilerVersion\s*:\s*"(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)"/g,
    /react-native-renderer:\s*(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)/g,
  ];
  for (const pattern of patterns) {
    for (const match of sourceText.matchAll(pattern)) {
      if (match[1]) {
        versions.add(match[1]);
      }
    }
  }
  return [...versions];
}

function majorMinor(version) {
  const [major, minor] = String(version).split('.');
  return `${major}.${minor}`;
}

/**
 * Verify React, React Native vendored renderer, and Expo SDK compatibility for `androidAppRoot`.
 * Returns a structured summary on success or throws a descriptive Error on mismatch.
 */
export function verifyAndroidReactCompatibility({
  androidAppRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'),
  workspaceRoot = path.resolve(androidAppRoot, '../..'),
} = {}) {
  const pkgJsonPath = path.join(androidAppRoot, 'package.json');
  const appPkg = JSON.parse(fs.readFileSync(pkgJsonPath, 'utf8'));
  const declaredReact = appPkg?.dependencies?.react;

  if (typeof declaredReact !== 'string' || !EXACT_SEMVER_RE.test(declaredReact.trim())) {
    throw new Error(
      `apps/android/package.json must pin dependencies.react to an exact x.y.z version ` +
        `(found "${declaredReact ?? '(missing)'}"). Caret/tilde ranges allow React to drift ahead of react-native's vendored renderer.`
    );
  }

  const requireFromAndroid = createRequire(pkgJsonPath);
  const reactPkgPath = requireFromAndroid.resolve('react/package.json');
  const rnPkgPath = requireFromAndroid.resolve('react-native/package.json');
  const reactPkg = JSON.parse(fs.readFileSync(reactPkgPath, 'utf8'));
  const rnPkg = JSON.parse(fs.readFileSync(rnPkgPath, 'utf8'));

  // Ensure react-native resolves the exact same react instance/version as apps/android
  const requireFromRn = createRequire(rnPkgPath);
  const rnResolvedReactPkgPath = requireFromRn.resolve('react/package.json');
  const rnResolvedReactPkg = JSON.parse(fs.readFileSync(rnResolvedReactPkgPath, 'utf8'));

  if (
    fs.realpathSync(reactPkgPath) !== fs.realpathSync(rnResolvedReactPkgPath) ||
    reactPkg.version !== rnResolvedReactPkg.version
  ) {
    throw new Error(
      `Duplicate or mismatched React runtime resolution detected:\n` +
        `  - apps/android resolves react@${reactPkg.version} (${reactPkgPath})\n` +
        `  - react-native resolves react@${rnResolvedReactPkg.version} (${rnResolvedReactPkgPath})`
    );
  }

  const rootHoistedReact = path.join(workspaceRoot, 'node_modules', 'react', 'package.json');
  if (fs.existsSync(rootHoistedReact)) {
    const hoistedPkg = JSON.parse(fs.readFileSync(rootHoistedReact, 'utf8'));
    if (hoistedPkg.version !== reactPkg.version) {
      throw new Error(
        `Root node_modules/react@${hoistedPkg.version} shadows/mismatches apps/android react@${reactPkg.version}; Metro could bundle the wrong React version.`
      );
    }
  }

  // Inspect vendored renderer files shipped inside react-native
  const rnDir = path.dirname(rnPkgPath);
  const implDir = path.join(rnDir, 'Libraries', 'Renderer', 'implementations');
  if (!fs.existsSync(implDir)) {
    throw new Error(`React Native renderer implementations directory not found at ${implDir}`);
  }

  const rendererVersions = new Map();
  for (const filename of RENDERER_IMPLEMENTATIONS) {
    const filePath = path.join(implDir, filename);
    if (!fs.existsSync(filePath)) continue;
    const versions = extractRendererVersionsFromSource(fs.readFileSync(filePath, 'utf8'));
    if (versions.length > 0) {
      rendererVersions.set(filename, versions);
    }
  }

  if (rendererVersions.size === 0) {
    throw new Error(
      `Could not detect vendored renderer React version in ${implDir}. ` +
        `Verify react-native renderer layout before releasing.`
    );
  }

  const mismatches = [];
  for (const [filename, versions] of rendererVersions.entries()) {
    for (const ver of versions) {
      if (ver !== reactPkg.version) {
        mismatches.push(`${filename} expects ${ver}`);
      }
    }
  }

  if (mismatches.length > 0) {
    throw new Error(
      `Incompatible React and React Native renderer versions in @unitecare/android:\n` +
        `  - Installed react:        ${reactPkg.version}\n` +
        `  - Installed react-native: ${rnPkg.version}\n` +
        `  - Vendored renderer mismatches: ${mismatches.join(', ')}\n` +
        `Pin "react" in apps/android/package.json to the exact version required by the renderer and regenerate pnpm-lock.yaml.`
    );
  }

  // Validate against Expo SDK bundled compatibility metadata when Expo is present
  let expoExpectedReact = null;
  let expoExpectedReactNative = null;
  if (appPkg?.dependencies?.expo) {
    const bundledPath = requireFromAndroid.resolve('expo/bundledNativeModules.json');
    const bundled = JSON.parse(fs.readFileSync(bundledPath, 'utf8'));
    expoExpectedReact = bundled.react ?? null;
    expoExpectedReactNative = bundled['react-native'] ?? null;

    if (expoExpectedReact && reactPkg.version !== expoExpectedReact) {
      throw new Error(
        `Installed react@${reactPkg.version} does not match Expo bundled requirement "${expoExpectedReact}" in ${bundledPath}.`
      );
    }
    if (
      expoExpectedReactNative &&
      majorMinor(rnPkg.version) !== majorMinor(expoExpectedReactNative)
    ) {
      throw new Error(
        `Installed react-native@${rnPkg.version} does not match Expo SDK minor line "${expoExpectedReactNative}" in ${bundledPath}.`
      );
    }
  }

  return {
    declaredReact,
    reactVersion: reactPkg.version,
    reactNativeVersion: rnPkg.version,
    rendererVersions: Object.fromEntries(rendererVersions),
    expoExpectedReact,
    expoExpectedReactNative,
  };
}

const isDirectExecution =
  process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;

if (isDirectExecution) {
  try {
    const summary = verifyAndroidReactCompatibility();
    console.log(
      `[verify-react-compat] OK: react@${summary.reactVersion}, react-native@${summary.reactNativeVersion}, ` +
        `vendored renderers=${JSON.stringify(summary.rendererVersions)}` +
        (summary.expoExpectedReact
          ? `, expo expected react=${summary.expoExpectedReact} (RN line ${summary.expoExpectedReactNative})`
          : '')
    );
  } catch (err) {
    console.error(`[verify-react-compat] FATAL: ${err instanceof Error ? err.message : String(err)}`);
    process.exit(1);
  }
}
