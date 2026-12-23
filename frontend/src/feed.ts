export type Category = { id: number; title: string };
export type Entry = {
  id: number;
  title: string;
  sourceTitle: string;
  excerpt: string;
  originalUrl: string | null;
  publishedAt: string | null;
  status: "read" | "unread";
  starred: boolean;
};
export type Page = {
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
export function stamp(value: string | null, now = Date.now()) {
  const date = Date.parse(value ?? "");
  if (!Number.isFinite(date)) return "Date unavailable";
  const minutes = Math.floor((now - date) / 60000);
  const local = new Date(date).toLocaleString("en-AU", {
    timeZone: "Australia/Sydney",
    dateStyle: "medium",
    timeStyle: "short",
  });
  if (minutes < 0) return "Future · " + local;
  return minutes < 1
    ? "Just now"
    : minutes < 60
      ? minutes + " min ago"
      : minutes < 1440
        ? Math.floor(minutes / 60) + " hr ago"
        : local;
}
