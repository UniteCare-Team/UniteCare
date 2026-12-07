import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  extractRendererVersionsFromSource,
  verifyAndroidReactCompatibility,
} from '../../scripts/verify-react-compatibility.mjs';

test('Android React Compatibility: installed react matches react-native vendored renderer and Expo SDK', () => {
  const summary = verifyAndroidReactCompatibility();
  assert.equal(summary.declaredReact, '19.0.0');
  assert.equal(summary.reactVersion, '19.0.0');
  assert.equal(summary.expoExpectedReact, '19.0.0');

  const rendererFiles = Object.keys(summary.rendererVersions);
  assert.ok(
    rendererFiles.includes('ReactNativeRenderer-prod.js'),
    'Expected ReactNativeRenderer-prod.js version check to be inspected'
  );
  assert.ok(
    rendererFiles.includes('ReactFabric-prod.js'),
    'Expected ReactFabric-prod.js version check to be inspected'
  );

  for (const [file, versions] of Object.entries(summary.rendererVersions)) {
    assert.deepEqual(
      versions,
      [summary.reactVersion],
      `Vendored renderer ${file} expected ${JSON.stringify(versions)} instead of ${summary.reactVersion}`
    );
  }
});

test('Android React Compatibility: extracts version assertions from vendored renderer formats', () => {
  const prodSnippet = `
    var isomorphicReactPackageVersion = React.version;
    if ("19.0.0" !== isomorphicReactPackageVersion)
      throw Error('Incompatible React versions...\\n  - react-native-renderer:  19.0.0');
  `;
  const fabricSnippet = `
    version: "19.0.0",
    reconcilerVersion: "19.0.0"
  `;
  assert.deepEqual(extractRendererVersionsFromSource(prodSnippet), ['19.0.0']);
  assert.deepEqual(extractRendererVersionsFromSource(fabricSnippet), ['19.0.0']);
});

test('Android React Compatibility: fails clearly on non-exact react range or renderer version mismatch', () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'uc-rn-compat-'));
  try {
    const appDir = path.join(tmpRoot, 'apps', 'android');
    const nmDir = path.join(appDir, 'node_modules');
    const reactDir = path.join(nmDir, 'react');
    const rnDir = path.join(nmDir, 'react-native');
    const implDir = path.join(rnDir, 'Libraries', 'Renderer', 'implementations');

    fs.mkdirSync(reactDir, { recursive: true });
    fs.mkdirSync(implDir, { recursive: true });

    // 1. Caret range in package.json must fail
    fs.writeFileSync(
      path.join(appDir, 'package.json'),
      JSON.stringify({ name: 'test-android', dependencies: { react: '^19.0.0', 'react-native': '0.79.7' } })
    );
    fs.writeFileSync(path.join(reactDir, 'package.json'), JSON.stringify({ name: 'react', version: '19.3.1' }));
    fs.writeFileSync(path.join(rnDir, 'package.json'), JSON.stringify({ name: 'react-native', version: '0.79.7' }));
    fs.writeFileSync(
      path.join(implDir, 'ReactNativeRenderer-prod.js'),
      'if ("19.0.0" !== isomorphicReactPackageVersion) throw Error("Incompatible React versions");'
    );

    assert.throws(
      () => verifyAndroidReactCompatibility({ androidAppRoot: appDir, workspaceRoot: tmpRoot }),
      /exact x\.y\.z version/
    );

    // 2. Exact react 19.3.1 vs vendored renderer 19.0.0 must fail with version mismatch details
    fs.writeFileSync(
      path.join(appDir, 'package.json'),
      JSON.stringify({ name: 'test-android', dependencies: { react: '19.3.1', 'react-native': '0.79.7' } })
    );

    assert.throws(
      () => verifyAndroidReactCompatibility({ androidAppRoot: appDir, workspaceRoot: tmpRoot }),
      /Incompatible React and React Native renderer versions/
    );
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});
