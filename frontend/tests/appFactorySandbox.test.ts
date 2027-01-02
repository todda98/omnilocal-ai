import assert from 'node:assert/strict';
import test from 'node:test';
import {
  buildWebAppFrameUrl,
  extractAppSlug,
  getWebAppSandboxAttr,
  isAllowedBridgePath,
  isBuiltinTrustedWebApp,
  sanitizeOwnerId,
} from '../src/lib/appFactorySandbox.ts';

const getApi = (p: string) => `http://127.0.0.1:8765${p}`;

test('generated App Factory apps never get allow-same-origin or popups', () => {
  const generated = { id: 'app-habit-notes', target_url: '/apps/habit-notes/', builtin: false };
  assert.equal(isBuiltinTrustedWebApp(generated), false);
  const sandbox = getWebAppSandboxAttr(false);
  assert.ok(sandbox.includes('allow-scripts'));
  assert.ok(!sandbox.includes('allow-same-origin'));
  assert.ok(!sandbox.includes('allow-popups'));
  assert.ok(!sandbox.includes('allow-top-navigation'));
});

test('generated App Factory apps never receive master API token in iframe URL', () => {
  const url = buildWebAppFrameUrl('/apps/habit-notes/#token=leaked', getApi, false, 'super-secret-master-token');
  assert.equal(url, 'http://127.0.0.1:8765/apps/habit-notes/');
  assert.ok(!url.includes('super-secret-master-token'));
  assert.ok(!url.includes('token='));
});

test('first-party bundled apps preserve same-origin support', () => {
  const exp = { id: 'builtin-expense-tracker', target_url: '/apps/expense-tracker/', builtin: true };
  assert.equal(isBuiltinTrustedWebApp(exp), true);
  assert.ok(getWebAppSandboxAttr(true).includes('allow-same-origin'));
  const url = buildWebAppFrameUrl('/apps/expense-tracker/', getApi, true, 'tok-123');
  assert.ok(url.includes('#token=tok-123'));
});

test('postMessage bridge path validation restricts strictly to own app state endpoint', () => {
  assert.equal(extractAppSlug('/apps/my-notes/?owner_id=default'), 'my-notes');
  assert.equal(isAllowedBridgePath('my-notes', '/api/apps/my-notes/state'), true);
  assert.equal(isAllowedBridgePath('my-notes', '/api/apps/my-notes/state?owner_id=default'), true);
  // Reject cross-app, core APIs, path traversal, and external URLs
  assert.equal(isAllowedBridgePath('my-notes', '/api/apps/other-app/state'), false);
  assert.equal(isAllowedBridgePath('my-notes', '/api/settings'), false);
  assert.equal(isAllowedBridgePath('my-notes', '/api/apps/my-notes/../other/state'), false);
  assert.equal(isAllowedBridgePath('my-notes', 'https://evil.example/api/apps/my-notes/state'), false);
  assert.equal(sanitizeOwnerId('../admin'), 'default');
  assert.equal(sanitizeOwnerId('user_42'), 'user_42');
});
