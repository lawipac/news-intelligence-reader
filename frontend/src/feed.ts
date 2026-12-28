export type Category = { id: number; title: string };
export type Entry = {
  id: number;
  title: string;
  sourceTitle: string;
  excerpt: string;
  originalUrl: string | null;
  createdAt: string | null;
  activity: Partial<Record<"star" | "unstar" | "read" | "unread", string>>;
  blocks?: {
    kind: "heading" | "paragraph" | "quote" | "row" | "bullet" | "number";
    text: string;
  }[];
  contentText?: string;
  historyAvailable?: boolean;
  publishedAt: string | null;
  status: "read" | "unread";
  starred: boolean;
};
export type Page = {
  omitted?: number;
  historyAvailable: boolean;
  items: Entry[];
  total: number;
  offset: number;
  limit: number;
};
export function merge(list: Entry[], items: Entry[]) {
  return [
    ...new Map([...list, ...items].map((item) => [item.id, item])).values(),
  ];
}
// A long queue rerenders many timestamps during confirmed read updates.
const displayDate = new Intl.DateTimeFormat("en-AU", {
  timeZone: "Australia/Sydney",
  dateStyle: "medium",
  timeStyle: "short",
});
export function stamp(value: string | null, now = Date.now()) {
  const date = Date.parse(value ?? "");
  if (!Number.isFinite(date)) return "Date unavailable";
  const minutes = Math.floor((now - date) / 60000);
  const local = displayDate.format(date);
  if (minutes < 0) return "Future · " + local;
  return minutes < 1
    ? "Just now"
    : minutes < 60
      ? minutes + " min ago"
      : minutes < 1440
        ? Math.floor(minutes / 60) + " hr ago"
        : local;
}

export type Counts = {
  strategy?: string;
  feeds?: Record<number, number>;
  starredFeeds?: Record<number, number>;
  unread: number;
  starredUnread: number;
  categories: Record<number, number | null>;
  starredCategories: Record<number, number | null>;
};
export function matches(item: Entry, view: string) {
  return (
    view === "all" ||
    (view === "starred" ? item.starred : item.status === "unread")
  );
}
export function title(
  counts: Counts | undefined,
  view: string,
  category?: Category,
  feed?: Category,
) {
  const star = view === "starred";
  const n = feed
    ? (star ? counts?.starredFeeds : counts?.feeds)?.[feed.id]
    : category
      ? (star ? counts?.starredCategories : counts?.categories)?.[category.id]
      : star
        ? counts?.starredUnread
        : counts?.unread;
  const label = [
    feed?.title ?? category?.title,
    star ? "Starred" : view === "all" ? "All articles" : "",
    "News Intelligence Reader",
  ]
    .filter(Boolean)
    .join(" — ");
  return (n ? "(" + n + ") " : "") + label;
}
export function localTime(time?: string | null) {
  if (!time) return "Unavailable";
  const date = Date.parse(time);
  return Number.isFinite(date) ? displayDate.format(date) : "Invalid Date";
}
