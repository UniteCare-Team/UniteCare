import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { render } from '@testing-library/react';
import { isPublicRoute, isWorkspaceRoute } from './lib/route-policy';
import PublicWelcomePage from './app/(public)/page';
import { LanguageProvider } from './context/LanguageContext';

test('Route policy classifies volunteer public onboarding routes and keeps workspace protected', () => {
  assert.equal(isPublicRoute('/volunteer/apply'), true);
  assert.equal(isPublicRoute('/volunteer/status'), true);
  assert.equal(isPublicRoute('/volunteer/invite'), true);
  assert.equal(isWorkspaceRoute('/members'), true);
  assert.equal(isPublicRoute('/members'), false);
});

test('Public landing page clearly distinguishes Apply as NGO, Apply as Volunteer, and Sign In', () => {
  const { container } = render(
    React.createElement(LanguageProvider, null, React.createElement(PublicWelcomePage))
  );

  const text = container.textContent || '';
  assert.match(text, /Apply as NGO/i);
  assert.match(text, /Apply as Volunteer/i);
  assert.match(text, /Existing User Sign In/i);

  const links = Array.from(container.querySelectorAll('a')).map((a) => a.getAttribute('href'));
  assert.ok(links.includes('/register'), 'Expected /register link for NGO application');
  assert.ok(links.includes('/volunteer/apply'), 'Expected /volunteer/apply link for Volunteer application');
  assert.ok(links.includes('/volunteer/status'), 'Expected /volunteer/status link');
  assert.ok(links.includes('/volunteer/invite'), 'Expected /volunteer/invite link');
  assert.ok(links.includes('/login'), 'Expected /login link');
});
