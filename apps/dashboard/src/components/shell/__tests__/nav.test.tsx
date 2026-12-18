// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { DEFAULT_NAVIGATION_PREFERENCES } from '../../../store/navigation';
import { BottomBar } from '../BottomBar';
import { Sidebar } from '../Sidebar';
import { NAV_GROUPS, NAV_TABS, navEntryFor } from '../nav';

const ENTRIES = NAV_GROUPS.flatMap((group) => group.items);

afterEach(cleanup);

describe('navigation entries', () => {
  it('give every page of every tab exactly one place', () => {
    for (const tab of NAV_TABS) {
      for (const segment of tab.children?.map((child) => child.segment) ?? [undefined]) {
        const owners = ENTRIES.filter(
          (entry) =>
            entry.tab === tab.id &&
            (!entry.segments || (segment !== undefined && entry.segments.includes(segment))),
        );
        expect(owners, `${tab.id}/${segment}`).toHaveLength(1);
      }
    }
  });

  it('name only sub-routes their tab has', () => {
    for (const entry of ENTRIES) {
      const known = NAV_TABS.find((tab) => tab.id === entry.tab)?.children?.map((c) => c.segment);
      for (const segment of entry.segments ?? []) expect(known, entry.id).toContain(segment);
    }
  });

  it.each([
    ['optionslab', [], 'today'],
    ['optionslab', ['rotation'], 'today'],
    ['optionslab', ['builder', 'yaml'], 'optionslab'],
    ['momentum', [], 'momentumlab'],
    ['momentum', ['week'], 'momentum'],
    ['momentum', ['backtest', 'broad'], 'momentumlab'],
    ['live', [], 'live'],
  ] as const)('%s %j belongs to %s', (tab, rest, id) => {
    expect(navEntryFor(tab, rest)?.id).toBe(id);
  });
});

describe('Sidebar', () => {
  function sidebar(tab: Parameters<typeof navEntryFor>[0], rest: string[], compact = false) {
    const onSelect = vi.fn();
    render(
      <Sidebar
        activeTab={tab}
        activeRest={rest}
        onSelect={onSelect}
        preferences={DEFAULT_NAVIGATION_PREFERENCES}
        compact={compact}
      />,
    );
    return onSelect;
  }
  const current = () =>
    screen.getAllByRole('link').filter((link) => link.getAttribute('aria-current') === 'page');

  it("marks Today's picks, not Options Lab, on the rotation page", () => {
    sidebar('optionslab', ['rotation']);
    expect(current().map((link) => link.textContent)).toEqual(["Today's picks"]);
    expect(screen.queryByRole('link', { name: 'Matrix' })).toBeNull();
  });

  it('nests only the research pages under Options Lab', () => {
    sidebar('optionslab', ['matrix']);
    expect(current().map((link) => link.textContent)).toEqual(['Matrix']);
    expect(screen.queryByRole('link', { name: 'Today' })).toBeNull();
  });

  it('opens the first page of the other half of a tab', () => {
    const onSelect = sidebar('momentum', ['backtest'], true);
    const link = screen.getByRole('link', { name: 'Momentum' });
    expect(link.getAttribute('href')).toBe('/momentum/week');
    fireEvent.click(link);
    expect(onSelect).toHaveBeenCalledWith('momentum', 'week');
  });
});

describe('BottomBar', () => {
  it('shows the five sections and lights the one the page is in', () => {
    render(
      <BottomBar
        activeTab="momentum"
        activeRest={['scores']}
        onSelect={vi.fn()}
        preferences={DEFAULT_NAVIGATION_PREFERENCES}
        onOpenMenu={vi.fn()}
        menuOpen={false}
      />,
    );
    const links = within(screen.getByRole('navigation', { name: 'Sections' })).getAllByRole('link');
    expect(links.map((link) => link.textContent)).toEqual([
      'Today',
      'Review',
      'Momentum',
      'Research',
      'Ops',
    ]);
    expect(
      links.filter((link) => link.getAttribute('aria-current')).map((link) => link.textContent),
    ).toEqual(['Research']);
  });
});
