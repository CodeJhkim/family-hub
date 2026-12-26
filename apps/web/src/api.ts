export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json();
    const detail = typeof error.detail === "string" ? error.detail : error.detail?.[0]?.msg;
    throw new Error(detail ?? "요청을 처리하지 못했습니다.");
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

export type Member = {
  id: number;
  username: string;
  display_name: string;
  role: "admin" | "member";
  color_hex: string;
  telegram_user_id?: number | null;
};

export type CalendarEvent = {
  id: number;
  title: string;
  location: string;
  description: string;
  start_at: string;
  end_at: string;
  is_all_day: boolean;
  participant_ids: number[];
  offsets: number[];
  notify_channel: "group" | "dm" | "both";
  recurrence_rule: string | null;
  recurrence_until: string | null;
  can_edit: boolean;
};

export function dateKey(date: Date) {
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"), String(date.getDate()).padStart(2, "0")].join("-");
}
