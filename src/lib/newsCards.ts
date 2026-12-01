// トップページのカルーセル／カード一覧用の表示情報。
// 記事データ（frontmatter・URL）は変えず、表示に必要な分類と見出しの分割だけをここで行う。
import { existsSync } from "node:fs";
import { join } from "node:path";
import type { CollectionEntry } from "astro:content";

/** data-accent の値。色は src/styles/global.css で定義する */
export type Accent = "default" | "league-one" | "high-school" | "university" | "super-rugby" | "rwc" | "top14";

export interface Section {
    id: Accent;
    label: string;
    latin: string;
    /** 記事が少ないカテゴリでもカルーセルが成立するように添える既存ページ */
    pages: { href: string; title: string }[];
}

// 先頭がいまのトレンド大会。入れ替えるときは並び順を変える。
export const SECTIONS: Section[] = [
    { id: "league-one", label: "リーグワン", latin: "LEAGUE ONE", pages: [
        { href: "/teams/league-one/", title: "リーグワン チーム一覧・順位表" },
        { href: "/results?league=league-one", title: "リーグワン 試合結果" },
    ] },
    { id: "high-school", label: "高校", latin: "HIGH SCHOOL", pages: [
        { href: "/players?league=high-school", title: "高校ラグビー 選手名鑑" },
    ] },
    { id: "university", label: "大学", latin: "UNIVERSITY", pages: [
        { href: "/players?league=university", title: "大学ラグビー 選手名鑑" },
    ] },
    { id: "super-rugby", label: "スーパーラグビー", latin: "SUPER RUGBY", pages: [
        { href: "/teams/super-rugby/", title: "スーパーラグビー チーム一覧・順位表" },
    ] },
    { id: "rwc", label: "ワールドカップ", latin: "RWC 2027", pages: [
        { href: "/rwc2027", title: "ラグビーワールドカップ2027 大会情報" },
        { href: "/national-teams", title: "ラグビーワールドカップ2027 出場国一覧" },
    ] },
    { id: "top14", label: "TOP14", latin: "TOP 14", pages: [
        { href: "/teams/top14/", title: "TOP14 チーム一覧・順位表" },
    ] },
];

type News = CollectionEntry<"news">;

// 上から順に判定する。slug と題名を優先し、タグは補助（視聴ガイドのように複数大会のタグを持つ記事があるため）
const RULES: [Accent, RegExp, RegExp][] = [
    ["high-school", /^hanazono|high-?school/, /【花園|^花園|高校ラグビー|高校日本代表/],
    ["university", /^univ|university/, /大学ラグビー/],
    ["league-one", /^league-one/, /^リーグワン/],
    ["super-rugby", /^super-rugby/, /^スーパーラグビー/],
    ["top14", /^top14/, /^(TOP ?14|トップ14)/i],
    ["rwc", /^rwc2027/, /RWC ?2027|ワールドカップ2027/],
];

export const accentOf = (e: News): Accent =>
    RULES.find(([, slug, title]) => slug.test(e.slug) || title.test(e.data.title))?.[0] ?? "default";

/** アイキャッチ。heroImage → public/images/news/<slug>.(webp|jpg|png) の順。無ければ null（CSSの地を表示） */
export const imageOf = (e: News): string | null => {
    if (e.data.heroImage) return e.data.heroImage;
    for (const ext of ["webp", "jpg", "png"]) {
        const path = `/images/news/${e.slug}.${ext}`;
        if (existsSync(join(process.cwd(), "public", path))) return path;
    }
    return null;
};

export const formatDate = (d: Date) =>
    d.toLocaleDateString("ja-JP", { timeZone: "Asia/Tokyo", year: "numeric", month: "2-digit", day: "2-digit" });

/**
 * 題名をカードの「ラベル・見出し・サブ」に分ける。新しい文言は作らず、題名の中の語句だけを使う。
 */
export const splitTitle = (title: string, fallbackLabel: string) => {
    const brackets = [...title.matchAll(/【(.+?)】/g)].map((m) => m[1]);
    const parts = title
        .replace(/【.+?】/g, "")
        .split(/\s*[｜|]\s*|\s+[―—]\s+/)
        .map((p) => p.trim())
        .filter(Boolean);
    const [first = title, second] = parts;
    const bracket = brackets[0];
    const isMatch = /\bvs\.?\s|\d+-\d+/i.test(first);

    if (isMatch && second) return { hook: bracket ?? fallbackLabel, headline: second, sub: first };
    if (second && first.length <= 12) return { hook: first, headline: second, sub: bracket ?? "" };
    return { hook: bracket ?? fallbackLabel, headline: first, sub: second ?? "" };
};

export const toCard = (e: News) => {
    const accent = accentOf(e);
    const section = SECTIONS.find((s) => s.id === accent);
    const category = e.data.category || "NEWS";
    const competition = section?.label ?? category;
    return {
        href: `/news/${e.slug}/`,
        accent,
        title: e.data.title,
        image: imageOf(e),
        date: formatDate(e.data.pubDate),
        competition,
        latin: section?.latin ?? "RUGBY PICKS",
        ...splitTitle(e.data.title, competition),
    };
};

export type Card = ReturnType<typeof toCard>;
