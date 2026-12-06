#!/usr/bin/env node
/**
 * Post-prebuild regression check for Expo / React Native Android autolinking.
 *
 * Verifies that:
 * 1. `expo-modules-autolinking react-native-config --platform android --json`
 *    resolves `expo` to `import expo.modules.ExpoModulesPackage;` (not the
 *    broken fallback `import expo.core.ExpoModulesPackage;` caused when pnpm
 *    isolated linking prevents `expo/react-native.config.js` from resolving
 *    `expo-modules-autolinking/exports`).
 * 2. Every autolinked Android dependency's `packageImportPath` corresponds to
 *    an actual `.kt` or `.java` source file declaring that exact package.
 */

import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const androidAppRoot = path.resolve(__dirname, '..');
const generatedAndroidDir = path.join(androidAppRoot, 'android');
const requirePostPrebuild = process.argv.includes('--post-prebuild');

if (requirePostPrebuild && !fs.existsSync(path.join(generatedAndroidDir, 'settings.gradle'))) {
  console.error(
    '[verify-autolinking] Expected generated android/settings.gradle after Expo Prebuild, but it was not found.'
  );
  process.exit(1);
}

const requireFromAndroid = createRequire(path.join(androidAppRoot, 'package.json'));
const expoPkgPath = requireFromAndroid.resolve('expo/package.json');
const autolinkingBin = requireFromAndroid.resolve(
  'expo-modules-autolinking/bin/expo-modules-autolinking.js',
  { paths: [expoPkgPath] }
);

const execCwd = fs.existsSync(generatedAndroidDir) ? generatedAndroidDir : androidAppRoot;
const rawJson = execFileSync(
  process.execPath,
  [autolinkingBin, 'react-native-config', '--platform', 'android', '--json'],
  { cwd: execCwd, encoding: 'utf8' }
);

const config = JSON.parse(rawJson);
const dependencies = config?.dependencies ?? {};

const expoImport = dependencies?.expo?.platforms?.android?.packageImportPath;
if (expoImport === 'import expo.core.ExpoModulesPackage;') {
  console.error(
    '[verify-autolinking] FATAL: Autolinking resolved `expo` to `import expo.core.ExpoModulesPackage;`.\n' +
      'This happens in pnpm isolated mode when `expo/react-native.config.js` cannot resolve `expo-modules-autolinking/exports`.\n' +
      'Ensure `expo-modules-autolinking` is listed in `publicHoistPattern` in root `pnpm-workspace.yaml` and run `pnpm install --frozen-lockfile`.'
  );
  process.exit(1);
}

if (expoImport !== 'import expo.modules.ExpoModulesPackage;') {
  console.error(
    `[verify-autolinking] FATAL: Expected expo packageImportPath to be "import expo.modules.ExpoModulesPackage;", got "${expoImport ?? '(missing)'}".`
  );
  process.exit(1);
}

function findSourceFiles(dir, results = []) {
  if (!fs.existsSync(dir)) return results;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === 'build' || entry.name === 'node_modules') continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      findSourceFiles(full, results);
    } else if (entry.name.endsWith('.kt') || entry.name.endsWith('.java')) {
      results.push(full);
    }
  }
  return results;
}

let verifiedCount = 0;
for (const [depName, dep] of Object.entries(dependencies)) {
  const androidCfg = dep?.platforms?.android;
  if (!androidCfg?.packageImportPath || !androidCfg?.sourceDir) continue;

  const match = androidCfg.packageImportPath.match(/^import\s+([\w.]+)\.(\w+);$/);
  if (!match) {
    console.error(
      `[verify-autolinking] FATAL: Could not parse packageImportPath for ${depName}: "${androidCfg.packageImportPath}"`
    );
    process.exit(1);
  }
  const [, expectedPkg, expectedClass] = match;
  const candidates = findSourceFiles(androidCfg.sourceDir).filter(
    (file) =>
      path.basename(file) === `${expectedClass}.kt` ||
      path.basename(file) === `${expectedClass}.java`
  );

  const matchedFile = candidates.find((file) => {
    const content = fs.readFileSync(file, 'utf8');
    const pkgMatch = content.match(/^\s*package\s+([\w.]+)/m);
    return pkgMatch?.[1] === expectedPkg;
  });

  if (!matchedFile) {
    console.error(
      `[verify-autolinking] FATAL: Dependency "${depName}" imports "${expectedPkg}.${expectedClass}", ` +
        `but no source file declaring "package ${expectedPkg}" for class "${expectedClass}" was found under ${androidCfg.sourceDir}.`
    );
    process.exit(1);
  }

  verifiedCount += 1;
  console.log(`[verify-autolinking] OK: ${depName} -> ${expectedPkg}.${expectedClass}`);
}

console.log(
  `[verify-autolinking] Verified ${verifiedCount} Android autolinked package(s) from cwd=${execCwd}.`
);
