import {
  Archive,
  BookOpen,
  Building2,
  CalendarClock,
  ChartNoAxesCombined,
  Coins,
  CreditCard,
  Database,
  FlaskConical,
  History,
  Layers,
  LayoutDashboard,
  LineChart,
  ListChecks,
  type LucideIcon,
  NotebookText,
  Repeat,
  Settings,
  Tag,
  TrendingUp,
  Users,
  Wallet,
} from 'lucide-react';

/** The dashboard views. */
export type Tab =
  | 'overview'
  | 'live'
  | 'trades'
  | 'personalities'
  | 'pnl'
  | 'regime'
  | 'coverage'
  | 'jobs'
  | 'optionslab'
  | 'commoditylab'
  | 'momentum'
  | 'tradebook'
  | 'brokerLogins'
  | 'pricing'
  | 'settings'
  | 'guide';

/** A deep link to a sub-route of a tab, e.g. /momentum/scores. */
export interface NavChild {
  /** First path segment after the tab. */
  segment: string;
  label: string;
  /**
   * A heading the sidebar shows above the first child of each run of children sharing it
   * (Options Lab's workspaces: Today, Explore data, Build and test, Advanced).
   */
  group?: string;
  /**
   * Reachable by URL and still a valid sub-route, but not listed in the sidebar (Options Lab's
   * a page kept out of the sidebar but still routed).
   */
  hidden?: boolean;
}

export interface NavItem {
  id: Tab;
  label: string;
  icon: LucideIcon;
  /**
   * The tab's sub-routes, shown nested under it while it is the active tab.
   * The view opens `defaultSegment` when the URL names none, else the first child.
   */
  children?: NavChild[];
  /** The child the bare tab path opens, when that is not the first one listed. */
  defaultSegment?: string;
}

/**
 * A sidebar entry. Most stand for a whole tab and share its id. A tab whose pages belong to two
 * sections has two entries, each owning some of its sub-routes: the Options Lab tab is `today`
 * (the rotation page) and `optionslab` (the research pages), the Momentum tab is `momentum` (the
 * weekly work) and `momentumlab` (the research). The URLs know nothing of this split.
 */
export type NavEntryId = Tab | 'today' | 'momentumlab';

export interface NavEntry {
  id: NavEntryId;
  /** The tab it opens. */
  tab: Tab;
  label: string;
  icon: LucideIcon;
  /** The tab's sub-routes it owns, the first of them opened by the entry; undefined = all. */
  segments?: readonly string[];
}

export type NavGroupId = 'today' | 'review' | 'momentum' | 'research' | 'ops' | 'archived';

export interface NavGroup {
  id: NavGroupId;
  heading: string;
  /** Stands for the whole section in the mobile bottom bar. */
  icon: LucideIcon;
  items: NavEntry[];
  /** One line under the section's heading in Settings › Navigation. */
  note?: string;
}

/**
 * Every tab with its label and sub-routes: what a URL can open, whichever section lists it.
 *
 * The YAML backtest is not a tab: it is the Options Lab builder's YAML mode
 * (/optionslab/builder/yaml), and /backtest redirects there. Backfill and Replay are the two
 * sections of Coverage (/coverage/backfill, /coverage/replay); their old paths redirect. Pricing
 * is labelled Billing and lives at /billing, and Live is labelled Replay and lives at /live; both
 * keep their ids so stored preferences and existing callers need no change. The Guide's children
 * are the guide's chapters (guide/registry.ts, a test checks).
 */
export const NAV_TABS: readonly NavItem[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  {
    id: 'optionslab',
    label: 'Options Lab',
    icon: Layers,
    // Three workspaces (BL-102): /optionslab opens Today, the rotation lists' page.
    defaultSegment: 'rotation',
    children: [
      { segment: 'rotation', label: 'Today', group: 'Today' },
      { segment: 'heatmap', label: 'Heatmap', group: 'Explore data' },
      { segment: 'matrix', label: 'Matrix', group: 'Explore data' },
      { segment: 'correlation', label: 'Correlation', group: 'Explore data' },
      { segment: 'strategies', label: 'Strategies and baskets', group: 'Build and test' },
      { segment: 'builder', label: 'Builder', group: 'Build and test' },
      // Archived: out of the sidebar (index regimes are only known after the day), still routed.
      { segment: 'regimes', label: 'Regimes', group: 'Advanced', hidden: true },
    ],
  },
  // The replay of a collected day, read from the options API until live capture exists.
  { id: 'live', label: 'Replay', icon: History },
  {
    id: 'commoditylab',
    label: 'Commodity Lab',
    icon: Coins,
    // MCX gold, silver, crude oil and natural gas minis (BL-148, BL-218, BL-219).
    defaultSegment: 'overview',
    children: [
      { segment: 'overview', label: 'Overview', group: 'Today' },
      { segment: 'forward', label: 'Forward tests', group: 'Today' },
      { segment: 'sweep', label: 'Sweep verdict', group: 'Research' },
      { segment: 'data', label: 'Contracts & data', group: 'Explore data' },
    ],
  },
  {
    id: 'momentum',
    label: 'Momentum',
    icon: LineChart,
    children: [
      { segment: 'backtest', label: 'Backtest' },
      { segment: 'scores', label: 'Scores' },
      { segment: 'options', label: 'Options overlay' },
      { segment: 'saved', label: 'Saved runs' },
      { segment: 'week', label: 'This week' },
      { segment: 'journal', label: 'Journal' },
    ],
  },
  {
    id: 'tradebook',
    label: 'Trade book',
    icon: NotebookText,
    // The realised book from the brokers' contract notes (BL-168): F&O opens first.
    children: [
      { segment: 'fno', label: 'F&O' },
      { segment: 'trades', label: 'Trades' },
      { segment: 'money', label: 'Money' },
      { segment: 'momentum', label: 'Momentum' },
    ],
  },
  { id: 'jobs', label: 'Jobs', icon: CalendarClock },
  { id: 'brokerLogins', label: 'Broker logins', icon: Building2 },
  { id: 'settings', label: 'Settings', icon: Settings },
  {
    id: 'guide',
    label: 'Guide',
    icon: BookOpen,
    children: [
      { segment: 'start', label: 'Start here' },
      { segment: 'momentum', label: 'Momentum' },
      { segment: 'optionslab', label: 'Options Lab' },
      { segment: 'commodity', label: 'Commodity Lab' },
      { segment: 'operations', label: 'Data & operations' },
      { segment: 'glossary', label: 'Glossary' },
    ],
  },
  { id: 'trades', label: 'Trades', icon: Repeat },
  { id: 'pnl', label: 'P&L', icon: Wallet },
  { id: 'personalities', label: 'Personalities', icon: Users },
  { id: 'regime', label: 'Regimes', icon: Tag },
  {
    id: 'coverage',
    label: 'Coverage',
    icon: Database,
    children: [
      { segment: 'backfill', label: 'Backfill' },
      { segment: 'replay', label: 'Replay' },
    ],
  },
  { id: 'pricing', label: 'Billing', icon: CreditCard },
];

export function navItem(tab: Tab): NavItem | undefined {
  return NAV_TABS.find((item) => item.id === tab);
}

/** The entry that stands for a whole tab. */
function wholeTab(tab: Tab): NavEntry {
  const item = navItem(tab);
  if (!item) throw new Error(`No such tab: ${tab}`);
  return { id: tab, tab, label: item.label, icon: item.icon };
}

/**
 * The sidebar, the mobile drawer, the mobile bottom bar and the Settings tab list: five sections
 * that follow the day. Today (the morning board and the picks), Review (the real P&L), Momentum
 * (the weekly orders), Research (everything that is not needed to trade today) and Ops. The last
 * group, Archived engine, holds the frozen personality engine's screens and the two that read the
 * same frozen server (Coverage, Billing); its tabs start hidden (store/navigation.ts), Settings ›
 * Navigation shows them again, and each still opens by its link.
 *
 * Every sub-route of a tab belongs to exactly one entry (a test checks).
 */
export const NAV_GROUPS: NavGroup[] = [
  {
    id: 'today',
    heading: 'Today',
    icon: LayoutDashboard,
    items: [
      wholeTab('overview'),
      {
        id: 'today',
        tab: 'optionslab',
        label: "Today's picks",
        icon: ListChecks,
        segments: ['rotation'],
      },
    ],
  },
  {
    id: 'review',
    heading: 'Review',
    icon: NotebookText,
    items: [wholeTab('tradebook')],
  },
  {
    id: 'momentum',
    heading: 'Momentum',
    icon: LineChart,
    items: [{ ...wholeTab('momentum'), segments: ['week', 'journal'] }],
  },
  {
    id: 'research',
    heading: 'Research',
    icon: FlaskConical,
    items: [
      {
        ...wholeTab('optionslab'),
        segments: ['heatmap', 'matrix', 'correlation', 'strategies', 'builder', 'regimes'],
      },
      {
        id: 'momentumlab',
        tab: 'momentum',
        label: 'Momentum Lab',
        icon: ChartNoAxesCombined,
        segments: ['backtest', 'scores', 'options', 'saved'],
      },
      wholeTab('commoditylab'),
      wholeTab('live'),
    ],
  },
  {
    id: 'ops',
    heading: 'Ops',
    icon: CalendarClock,
    items: [wholeTab('jobs'), wholeTab('brokerLogins'), wholeTab('settings'), wholeTab('guide')],
  },
  {
    id: 'archived',
    heading: 'Archived engine',
    icon: Archive,
    note: 'The frozen paper-trading engine and the screens that read its server (Coverage, Billing). Hidden until you show them here; each still opens by its link.',
    items: [
      wholeTab('trades'),
      wholeTab('pnl'),
      wholeTab('personalities'),
      wholeTab('regime'),
      wholeTab('coverage'),
      wholeTab('pricing'),
    ],
  },
];

const NAV_ENTRIES = NAV_GROUPS.flatMap((group) => group.items);

/** The Archived engine's tabs: hidden from the sidebar by default, still opened by their URL. */
export const ARCHIVED_TABS: readonly Tab[] =
  NAV_GROUPS.find((group) => group.id === 'archived')?.items.map((item) => item.tab) ?? [];

/**
 * Entries that cannot be hidden: Settings, so users can always restore what they have hidden, and
 * the Guide, so the help is always one click away.
 */
export const PINNED_TABS: readonly NavEntryId[] = ['settings', 'guide'];

export const CONFIGURABLE_ENTRIES = NAV_ENTRIES.filter((item) => !PINNED_TABS.includes(item.id));

export const BrandIcon = TrendingUp;

/**
 * The child a route points at: the one named by the first segment after the
 * tab, else the view's default (`defaultSegment`, or the first child). Undefined
 * for a tab with no sub-routes.
 */
export function activeNavChild(item: NavItem, rest: readonly string[]): NavChild | undefined {
  if (!item.children) return undefined;
  const find = (segment: string | undefined) =>
    item.children?.find((child) => child.segment === segment);
  return find(rest[0]) ?? find(item.defaultSegment) ?? item.children[0];
}

/** The sidebar entry a route belongs to: the one that owns the page it shows. */
export function navEntryFor(tab: Tab, rest: readonly string[] = []): NavEntry | undefined {
  const item = navItem(tab);
  const segment = item && activeNavChild(item, rest)?.segment;
  return NAV_ENTRIES.find(
    (entry) =>
      entry.tab === tab &&
      (!entry.segments || (segment !== undefined && entry.segments.includes(segment))),
  );
}

/** The sub-routes an entry owns, in its tab's order. */
export function navEntryChildren(entry: NavEntry): NavChild[] {
  const children = navItem(entry.tab)?.children ?? [];
  return entry.segments
    ? children.filter((child) => entry.segments?.includes(child.segment))
    : children;
}

/** The path segments an entry opens after its tab: none for a whole tab. */
export function navEntryRest(entry: NavEntry): string[] {
  return entry.segments ? entry.segments.slice(0, 1) : [];
}

/** The section an entry sits in. */
export function navEntryGroupId(id: NavEntryId | undefined): NavGroupId | undefined {
  return NAV_GROUPS.find((group) => group.items.some((item) => item.id === id))?.id;
}
