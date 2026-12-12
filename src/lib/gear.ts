import gearRaw from "../data/gear/gear-all-100.json";
import playersRaw from "../data/gear/players-20.json";

export type Category = "boots" | "headgear" | "mouthguard" | "shoulder" | "ball";
export interface Gear {
  slug: string; category: Category; brand: string; model_name: string; sku: string | null;
  list_price_jpy: number | null; reference_price_jpy: number | null;
  price_source: string | null; price_checked_date: string | null;
  product_url: string | null; affiliate_url?: string | null;
  size_range: string | null; target: string | null; notes: string | null;
  regulation_badge: string; badge_reason?: string | null; strong_warning?: boolean;
  source_urls: string[]; [k: string]: any;
}
export interface GearRecord {
  brand: string; category: string; evidence_level: "A" | "B" | "C"; evidence_note: string;
  is_current: boolean | null; linked_gear_slug: string | null; series_or_model: string;
  source_date: string; source_url: string;
}
export interface GearPlayer {
  player_slug: string; player_name_ja: string; player_name_en: string; team: string;
  national_team: string; position: string; notes: string; gear_records: GearRecord[];
}

export const CATEGORIES: { key: Category; label: string; desc: string }[] = [
  { key: "boots", label: "スパイク", desc: "ラグビー用とサッカー用を、スタッドと規定で比較" },
  { key: "headgear", label: "ヘッドギア", desc: "World Rugby承認品・ジュニアサイズの有無" },
  { key: "mouthguard", label: "マウスガード", desc: "色の規定・成形方法・矯正器具への対応" },
  { key: "shoulder", label: "ショルダーパッド", desc: "覆う範囲・パッド厚・承認の有無" },
  { key: "ball", label: "ボール", desc: "号数・試合球/練習球・認定の有無" },
];
export const categoryLabel = (c: string) => CATEGORIES.find((x) => x.key === c)?.label ?? c;

export const gears = gearRaw as unknown as Gear[];
export const players = playersRaw as unknown as GearPlayer[];
export const gearBySlug = new Map(gears.map((g) => [g.slug, g]));

/** 定価の1.5倍を超える参考価格は表示しない */
export function displayPrice(g: Gear): number | null {
  const r = g.reference_price_jpy;
  if (r == null) return null;
  if (g.list_price_jpy != null && r > g.list_price_jpy * 1.5) return null;
  return r;
}
export const yen = (n: number) => `¥${n.toLocaleString("ja-JP")}`;
export const buyUrl = (g: Gear) => g.affiliate_url || g.product_url;

/** 購入ボタン用の販売店ラベル (price_source から媒体名を抽出) */
export function buyLabel(g: Gear): string {
  const s = g.price_source ?? "";
  if (s.includes("楽天")) return "楽天市場で見る";
  if (s.includes("Y!") || s.includes("Yahoo")) return "Yahoo!ショッピングで見る";
  if (s.includes("Amazon")) return "Amazonで見る";
  return s ? `${s}で見る` : "販売ページを見る";
}

export function similar(g: Gear, n = 4): Gear[] {
  const p = displayPrice(g);
  return gears
    .filter((x) => x.category === g.category && x.slug !== g.slug)
    .map((x) => ({ x, d: p != null && displayPrice(x) != null ? Math.abs(displayPrice(x)! - p) : Infinity }))
    .sort((a, b) => a.d - b.d)
    .slice(0, n)
    .map((o) => o.x);
}

export interface Wearer { player: GearPlayer; record: GearRecord }
export function wearersOf(slug: string): Wearer[] {
  const out: Wearer[] = [];
  for (const p of players) for (const r of p.gear_records) if (r.linked_gear_slug === slug) out.push({ player: p, record: r });
  return out;
}
export const EVIDENCE_NOTE = (l: string) => (l === "C" ? "写真からの推定" : `証拠レベル${l}`);
