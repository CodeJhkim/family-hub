import { FormEvent, useState } from "react";
import { api, CalendarEvent, dateKey, Member } from "./api";

const WEEK = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"];
const DAY_LABELS = ["월", "화", "수", "목", "금", "토", "일"];
const OPTIONS = [
  ["none", "반복 없음"], ["daily", "매일"], ["weekly", "매주"],
  ["monthly", "매월"], ["month_end", "매월 말일"], ["yearly", "매년"],
];
const BUTTON = "rounded-md px-4 py-2 font-medium";

export function EventForm({ event, members, close, saved }: {
  event: CalendarEvent | null;
  members: Member[];
  close: () => void;
  saved: () => void;
}) {
  const rule = event?.recurrence_rule ?? "";
  const existingRecurrence = rule.includes("BYMONTHDAY=-1") ? "month_end" : rule.match(/^FREQ=([A-Z]+)/)?.[1].toLowerCase();
  const [recurrence, setRecurrence] = useState(existingRecurrence ?? "none");
  const [allDay, setAllDay] = useState(event?.is_all_day ?? false);
  const day = dateKey(new Date());
  const [start, setStart] = useState(event?.start_at?.slice(0, 16) ?? `${day}T09:00`);
  const [end, setEnd] = useState(event?.end_at?.slice(0, 16) ?? `${day}T10:00`);
  const [month31, setMonth31] = useState(rule.includes("BYMONTHDAY=31") ? "exact" : "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const needsMonthChoice = recurrence === "monthly" && start.slice(8, 10) === "31";

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const offsetText = String(form.get("offsets") ?? "").trim();
    const offsets = offsetText ? offsetText.split(",").map((value) => Number(value.trim())) : [];
    if (offsets.some((value) => !Number.isInteger(value) || value < 0)) {
      setError("알림 시간을 0 이상의 정수(분)로 입력해 주세요.");
      return;
    }
    const exclusiveEnd = new Date(`${end.slice(0, 10)}T12:00`);
    exclusiveEnd.setDate(exclusiveEnd.getDate() + 1);
    await submit(() => api(event ? `/events/${event.id}` : "/events", event ? "PATCH" : "POST", {
      title: form.get("title"), location: form.get("location"), description: form.get("description"),
      start_at: allDay ? `${start.slice(0, 10)}T00:00` : start,
      end_at: allDay ? `${dateKey(exclusiveEnd)}T00:00` : end,
      is_all_day: allDay, recurrence: needsMonthChoice && month31 === "last" ? "month_end" : recurrence,
      month_31_confirmed: month31 === "exact", weekdays: form.getAll("weekday"),
      recurrence_until: form.get("until") || null, participant_ids: form.getAll("participant").map(Number),
      offsets, notify_channel: form.get("channel"),
    }));
  }

  async function submit(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
      saved();
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function toggleAllDay(value: boolean) {
    if (value) {
      setStart(start.slice(0, 10));
      setEnd(end.slice(0, 10));
    } else {
      setStart(`${start.slice(0, 10)}T09:00`);
      setEnd(`${end.slice(0, 10)}T10:00`);
    }
    setAllDay(value);
  }

  const readOnly = event !== null && !event.can_edit;
  let endValue = end;
  if (allDay && end.includes("T")) {
    const lastDate = new Date(`${end.slice(0, 10)}T12:00`);
    lastDate.setDate(lastDate.getDate() - 1);
    endValue = dateKey(lastDate);
  }

  return (
    <dialog open aria-labelledby="event-heading" className="fixed inset-0 z-10 m-auto max-h-[90dvh] w-[min(94vw,36rem)] overflow-auto rounded-xl bg-white p-5 shadow-xl ring-1 ring-stone-300">
      <div className="mb-4 flex items-center justify-between">
        <h2 id="event-heading" className="text-xl font-semibold">{event ? "일정 상세" : "일정 등록"}</h2>
        <button type="button" onClick={close} className={BUTTON}>닫기</button>
      </div>
      <form onSubmit={save}>
        <fieldset disabled={readOnly || busy} className="grid gap-4">
          <label>제목<input name="title" required maxLength={200} defaultValue={event?.title} /></label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={allDay} onChange={(e) => toggleAllDay(e.target.checked)} /> 종일 일정</label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label>시작<input type={allDay ? "date" : "datetime-local"} required value={allDay ? start.slice(0, 10) : start} onChange={(e) => setStart(e.target.value)} /></label>
            <label>종료<input type={allDay ? "date" : "datetime-local"} required value={endValue} onChange={(e) => setEnd(e.target.value)} /></label>
          </div>
          <label>장소<input name="location" maxLength={200} defaultValue={event?.location} /></label>
          <label>메모<textarea name="description" maxLength={1000} defaultValue={event?.description} /></label>
          <fieldset>
            <legend className="mb-1 text-sm font-medium">대상 구성원 (선택 없으면 가족 전체)</legend>
            <div className="flex flex-wrap gap-3">
              {members.map((member) => <label key={member.id} className="flex items-center gap-1"><input type="checkbox" name="participant" value={member.id} defaultChecked={event?.participant_ids.includes(member.id)} />{member.display_name}</label>)}
            </div>
          </fieldset>
          <label>반복<select aria-label="반복" value={recurrence} onChange={(e) => setRecurrence(e.target.value)}>{OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
          {needsMonthChoice && <label>매월 말일에 반복할까요?<select aria-label="매월 말일에 반복할까요?" required value={month31} onChange={(e) => setMonth31(e.target.value)}><option value="">선택</option><option value="last">매월 말일</option><option value="exact">매월 31일</option></select></label>}
          {recurrence === "weekly" && <fieldset><legend className="text-sm">반복 요일</legend><div className="flex flex-wrap gap-3">{WEEK.map((weekday, index) => <label key={weekday} className="flex items-center gap-1"><input type="checkbox" name="weekday" value={weekday} defaultChecked={rule.includes(weekday)} />{DAY_LABELS[index]}</label>)}</div></fieldset>}
          {recurrence !== "none" && <label>반복 종료일<input type="date" name="until" defaultValue={event?.recurrence_until ?? ""} /></label>}
          <label>사전 알림 (분 단위, 쉼표로 구분)<input name="offsets" placeholder="30, 60, 1440" defaultValue={event?.offsets.join(", ")} /></label>
          <label>사전 알림 채널<select name="channel" defaultValue={event?.notify_channel ?? "group"}><option value="group">가족방</option><option value="dm">대상자 DM</option><option value="both">가족방과 DM</option></select></label>
          {!readOnly && <div className="flex justify-between gap-2">
            {event && <button type="button" className={`${BUTTON} text-red-700`} onClick={() => { if (window.confirm("이 일정을 삭제할까요? 반복 일정은 전체 삭제됩니다.")) void submit(() => api(`/events/${event.id}`, "DELETE")); }}>삭제</button>}
            <button className={`${BUTTON} ml-auto bg-teal-800 text-white`} type="submit">저장</button>
          </div>}
        </fieldset>
        {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      </form>
    </dialog>
  );
}
