import {
  ArrowUpDown,
  Award,
  Gift,
  KeyRound,
  Landmark,
  RotateCcw,
  Wallet,
  Bus,
  Clapperboard,
  Coffee,
  Ellipsis,
  GraduationCap,
  HeartPulse,
  House,
  PiggyBank,
  ReceiptText,
  ShoppingBag,
  ShoppingBasket,
  type LucideIcon,
} from "lucide-react";

export type Tint = "green" | "beige" | "grey";

interface CategoryMeta {
  label: string;
  Icon: LucideIcon;
  tint: Tint;
}

// The backend's fixed category keys, shown with the design's friendly names.
// Order here is the order used in pickers.
export const CATEGORY_META: Record<string, CategoryMeta> = {
  housing: { label: "Rent", Icon: House, tint: "green" },
  groceries: { label: "Groceries", Icon: ShoppingBasket, tint: "green" },
  dining: { label: "Dining out", Icon: Coffee, tint: "beige" },
  transport: { label: "Transport", Icon: Bus, tint: "grey" },
  utilities: { label: "Bills", Icon: ReceiptText, tint: "beige" },
  shopping: { label: "Shopping", Icon: ShoppingBag, tint: "green" },
  health: { label: "Health", Icon: HeartPulse, tint: "beige" },
  entertainment: { label: "Entertainment", Icon: Clapperboard, tint: "grey" },
  education: { label: "Education", Icon: GraduationCap, tint: "grey" },
  other: { label: "Other", Icon: Ellipsis, tint: "grey" },
};

// Where money comes from. "income" is the catch-all, and what income saved
// before these categories existed has.
export const INCOME_META: Record<string, CategoryMeta> = {
  salary: { label: "Payday", Icon: Wallet, tint: "green" },
  loan: { label: "Loan", Icon: Landmark, tint: "beige" },
  grant: { label: "Grant", Icon: Award, tint: "green" },
  rental: { label: "Rental income", Icon: KeyRound, tint: "beige" },
  gift: { label: "Gift", Icon: Gift, tint: "green" },
  refund: { label: "Refund", Icon: RotateCcw, tint: "grey" },
  income: { label: "Other income", Icon: ArrowUpDown, tint: "grey" },
};

const SAVINGS: CategoryMeta = { label: "Savings goal", Icon: PiggyBank, tint: "green" };

export const EXPENSE_CATEGORIES = Object.keys(CATEGORY_META);
export const INCOME_CATEGORIES = Object.keys(INCOME_META);

export function categoryMeta(key: string): CategoryMeta {
  if (key === "savings") return SAVINGS;
  return INCOME_META[key] ?? CATEGORY_META[key] ?? CATEGORY_META.other;
}
