import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, SlidersHorizontal, X } from "lucide-react";
import { api, type Breakdown, type CategoryTotal } from "../api";
import { EXPENSE_CATEGORIES, INCOME_CATEGORIES, categoryMeta } from "../categories";
import { isoDate, longRange, money, parseDate, todayIso } from "../format";
import { useApi } from "../hooks";
import { BarChart, Empty, IconTile, LoadState, SectionHead, Sheet, type BarItem } from "./ui";

export type RangeKey = "3m" | "6m" | "1y" | "custom";

const RANGE_MONTHS: Record<Exclude<RangeKey, "custom">, number> = { "3m": 3, "6m": 6, "1y": 12 };

/** The last n calendar months, this one included, up to today. */
function lastMonths(n: number): { start: string; end: string } {
  const today = parseDate(todayIso());
  return { start: isoDate(new Date(today.getFullYear(), today.getMonth() - (n - 1), 1)), end: todayIso() };
}

const FILTER_KEY = "stashflow.breakdownFilters";

function readFilters(): string[] {
  try {
    const saved = JSON.parse(sessionStorage.getItem(FILTER_KEY) ?? "[]");
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
}

/** Spending and income over the last 3, 6 or 12 months or any custom range, by month and category. */
export function PeriodBreakdown({ range, onPickMonth }: { range: RangeKey; onPickMonth: (month: string) => void }) {
  const [custom, setCustom] = useState(() => lastMonths(2));
  const [filters, setFilters] = useState<string[]>(readFilters);
  const [filtersOpen, setFiltersOpen] = useState(false);

  useEffect(() => {
    try {
      sessionStorage.setItem(FILTER_KEY, JSON.stringify(filters));
    } catch {
      // storage unavailable; filters just won't survive a reload
    }
  }, [filters]);

  const { start, end } = range === "custom" ? custom : lastMonths(RANGE_MONTHS[range]);
  const rangeError = !start || !end ? "Pick a start and an end date." : start > end ? "The start date is after the end date." : null;

  const breakdown = useApi(
    () => (rangeError ? Promise.reject(new Error(rangeError)) : api.breakdown(start, end, filters)),
    [start, end, filters.join(",")],
  );
  const d = breakdown.data;

  const toggle = (c: string) => setFilters((f) => (f.includes(c) ? f.filter((x) => x !== c) : [...f, c]));

  return (
    <>
      {range === "custom" && (
        <div className="field-pair">
          <label className="field">
            <span className="field-label">From</span>
            <input className="text-input" type="date" value={custom.start} max={todayIso()} onChange={(e) => setCustom({ ...custom, start: e.target.value })} />
          </label>
          <label className="field">
            <span className="field-label">To</span>
            <input className="text-input" type="date" value={custom.end} max={todayIso()} onChange={(e) => setCustom({ ...custom, end: e.target.value })} />
          </label>
        </div>
      )}

      <div className="active-filters">
        <button className={`chip ${filters.length ? "chip-on" : ""}`} onClick={() => setFiltersOpen(true)}>
          <SlidersHorizontal size={14} /> {filters.length ? `${filters.length} ${filters.length === 1 ? "category" : "categories"}` : "All categories"}
        </button>
        {filters.map((c) => (
          <button key={c} className="chip" onClick={() => toggle(c)} aria-label={`Remove filter ${categoryMeta(c).label}`}>
            {categoryMeta(c).label} <X size={14} />
          </button>
        ))}
      </div>

      {rangeError ? (
        <p className="error-text">{rangeError}</p>
      ) : !d ? (
        <LoadState loading={breakdown.loading} error={breakdown.error} onRetry={breakdown.reload} />
      ) : (
        <>
          <SummaryCard data={d} onPickMonth={onPickMonth} />
          <div className="totals-row">
            <div>
              <span className="muted small">Average spend a month</span>
              <strong>{money(d.monthly_average_spent)}</strong>
            </div>
            <div>
              <span className="muted small">Put into goals</span>
              <strong>{money(d.saved_to_goals)}</strong>
            </div>
          </div>

          <SectionHead title="Spending by category" />
          {d.spending_by_category.length ? (
            <CategoryList items={d.spending_by_category} noun={["purchase", "purchases"]} />
          ) : (
            <Empty title="No spending" body="Nothing spent in this period with these filters." />
          )}

          <SectionHead title="Income by category" />
          {d.income_by_category.length ? (
            <CategoryList items={d.income_by_category} noun={["payment", "payments"]} positive />
          ) : (
            <Empty title="No income" body="No income recorded in this period with these filters." />
          )}
        </>
      )}

      <Sheet open={filtersOpen} onClose={() => setFiltersOpen(false)} title="Categories">
        <div className="form">
          <p className="muted small">Only the categories you pick are counted. Pick none to see everything.</p>
          <span className="field-label">Spending</span>
          <MultiPicker options={EXPENSE_CATEGORIES} value={filters} onToggle={toggle} />
          <span className="field-label">Income</span>
          <MultiPicker options={[...INCOME_CATEGORIES, "savings"]} value={filters} onToggle={toggle} labels={{ savings: "From savings goals" }} />
          <button className="primary-button" onClick={() => setFiltersOpen(false)}>
            Show results
          </button>
          <button className="secondary-button" onClick={() => setFilters([])} disabled={!filters.length}>
            Clear categories
          </button>
        </div>
      </Sheet>
    </>
  );
}

function SummaryCard({ data, onPickMonth }: { data: Breakdown; onPickMonth: (month: string) => void }) {
  const down = data.change_pct !== null && data.change_pct <= 0;
  const many = data.months.length > 6;
  const scrolls = data.months.length > 12;
  const thisMonth = todayIso().slice(0, 7);
  const bars: BarItem[] = data.months.map((m, i) => {
    const date = parseDate(`${m.month}-01`);
    const label = date.toLocaleDateString("en-US", { month: "short" });
    const year = date.getFullYear();
    // Mark where each year starts once the chart spans more than one.
    const startsYear = data.months.length > 1 && (i === 0 || date.getMonth() === 0);
    return {
      key: m.month,
      label: many && !scrolls ? label.charAt(0) : label,
      sub: scrolls && startsYear ? `'${String(year).slice(2)}` : undefined,
      value: m.spent,
      title: `${label} ${year}: ${money(m.spent, true)} spent, ${money(m.income, true)} in. Open this month`,
      highlight: m.month === thisMonth,
    };
  });
  return (
    <section className="hero">
      <div className="hero-top">
        <p className="hero-label">Spent</p>
        <span className="hero-faint">{longRange(data.period.start, data.period.end)}</span>
      </div>
      <div className="hero-top align-end">
        <p className="hero-amount small">{money(data.spent)}</p>
        {data.change_pct !== null && (
          <span className={`hero-change ${down ? "" : "up"}`}>
            {down ? <ArrowDown size={18} /> : <ArrowUp size={18} />}
            {Math.abs(Math.round(data.change_pct))}%
          </span>
        )}
      </div>
      <p className="hero-sub">
        {data.previous.spent > 0
          ? `vs. ${money(data.previous.spent)} in the ${data.period.days} days before`
          : "Nothing recorded in the period before to compare with"}
      </p>

      {data.months.length > 1 && (
        <>
          <BarChart items={bars} onPick={onPickMonth} label={`Spending per month, ${money(data.spent)} in total. Choose a month to see it in detail`} />
          <p className="hero-faint small">Tap a month to see it in detail{scrolls ? " · swipe for earlier months" : ""}</p>
        </>
      )}

      <div className="hero-stats">
        <div>
          <strong>+{money(data.income)}</strong>
          <span>income</span>
        </div>
        <div className="right">
          <strong>
            {data.net < 0 ? "−" : "+"}
            {money(Math.abs(data.net))}
          </strong>
          <span>{data.net < 0 ? "more out than in" : "left over"}</span>
        </div>
      </div>
    </section>
  );
}

function CategoryList({ items, noun, positive = false }: { items: CategoryTotal[]; noun: [string, string]; positive?: boolean }) {
  return (
    <ul className="breakdown-list">
      {items.map((c) => {
        const meta = categoryMeta(c.category);
        const label = c.category === "savings" && positive ? "From savings goals" : meta.label;
        return (
          <li key={c.category} className="breakdown-row">
            <IconTile category={c.category} />
            <span className="row-main">
              <span className="row-title">{label}</span>
              <span className="row-sub">
                {c.count} {c.count === 1 ? noun[0] : noun[1]} · {money(c.monthly_average)}/mo
              </span>
            </span>
            <span className="breakdown-amount">
              <strong className={positive ? "positive" : ""}>{money(c.amount)}</strong>
              <span>{Math.round(c.pct)}%</span>
            </span>
            <span className="share" aria-hidden>
              <span style={{ width: `${Math.max(2, c.pct)}%` }} />
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function MultiPicker({
  options,
  value,
  onToggle,
  labels = {},
}: {
  options: string[];
  value: string[];
  onToggle: (c: string) => void;
  labels?: Record<string, string>;
}) {
  return (
    <div className="chip-wrap" role="group">
      {options.map((key) => {
        const { label, Icon } = categoryMeta(key);
        const on = value.includes(key);
        return (
          <button key={key} type="button" aria-pressed={on} className={`chip ${on ? "chip-on" : ""}`} onClick={() => onToggle(key)}>
            <Icon size={16} strokeWidth={1.8} /> {labels[key] ?? label}
          </button>
        );
      })}
    </div>
  );
}
