import { FormEvent, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, CalendarEvent, dateKey, Member } from "./api";
import { EventForm } from "./EventForm";
import { Knowledge, KnowledgeSettings } from "./Knowledge";
import "./style.css";

const button = "rounded-md border border-stone-300 px-3 py-2 text-sm font-medium hover:bg-stone-100";
const primary = "rounded-md bg-teal-800 px-4 py-2 font-medium text-white hover:bg-teal-900";
const monthName = new Intl.DateTimeFormat("ko-KR", { year: "numeric", month: "long" });

function Login({ onLogin }: { onLogin: (member: Member) => void }) {
  const [error, setError] = useState("");
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    const form = new FormData(e.currentTarget);
    try {
      onLogin(await api<Member>("/auth/login", "POST", {
        username: form.get("username"), password: form.get("password"),
      }));
    } catch (error) {
      setError((error as Error).message);
    }
  }
  return <main className="mx-auto mt-16 w-[min(92vw,26rem)] rounded-xl border border-stone-200 bg-white p-6">
    <h1 className="mb-5 text-2xl font-semibold">Family Hub</h1>
    <form className="grid gap-4" onSubmit={login}>
      <label>아이디<input required name="username" autoComplete="username" /></label>
      <label>비밀번호<input required name="password" type="password" autoComplete="current-password" /></label>
      <button className={primary}>로그인</button>
      {error && <p role="alert" className="text-red-700">{error}</p>}
    </form>
  </main>;
}

function Settings({ actor, members, refresh }: { actor: Member; members: Member[]; refresh: () => void }) {
  const [current, setCurrent] = useState<Member | null>(null);
  const [status, setStatus] = useState<{ enabled: boolean; group_configured: boolean } | null>(null);
  const [message, setMessage] = useState("");
  async function selectMember(id: number) {
    setMessage("");
    try {
      setCurrent(await api<Member>(`/members/${id}`));
    } catch (error) {
      setMessage((error as Error).message);
    }
  }
  useEffect(() => {
    void selectMember(actor.id);
    api<typeof status>("/telegram/status").then(setStatus).catch((error) => setMessage(error.message));
  }, [actor.id]);

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!current) return;
    const form = new FormData(e.currentTarget);
    const password = String(form.get("password") ?? "");
    try {
      setCurrent(await api<Member>(`/members/${current.id}`, "PATCH", {
        display_name: form.get("display_name"), color_hex: form.get("color_hex"),
        telegram_user_id: Number(form.get("telegram_user_id")) || null,
        ...(password ? { password } : {}),
      }));
      if (password && current.id === actor.id) {
        window.location.reload();
        return;
      }
      setMessage("저장했습니다.");
      refresh();
    } catch (error) {
      setMessage((error as Error).message);
    }
  }

  async function test(group: boolean) {
    try {
      const result = await api<{ status: string }>("/telegram/test", "POST", { group });
      setMessage(result.status === "sent" ? "테스트 알림을 보냈습니다." : "Dry-run으로 확인했습니다.");
    } catch (error) {
      setMessage((error as Error).message);
    }
  }

  return <section className="mt-5 max-w-xl rounded-xl border border-stone-200 bg-white p-5">
    <h2 className="mb-4 text-lg font-semibold">가족 설정</h2>
    {actor.role === "admin" && <label className="mb-4">구성원<select value={current?.id ?? actor.id} onChange={(e) => void selectMember(Number(e.target.value))}>{members.map((member) => <option key={member.id} value={member.id}>{member.display_name}</option>)}</select></label>}
    {current && <form key={JSON.stringify(current)} onSubmit={save} className="grid gap-3">
      <label>표시 이름<input name="display_name" required maxLength={60} defaultValue={current.display_name} /></label>
      <label>캘린더 색상<input name="color_hex" type="color" defaultValue={current.color_hex} className="h-10 w-16" /></label>
      <label>텔레그램 사용자 ID<input name="telegram_user_id" inputMode="numeric" pattern="[0-9]+" defaultValue={current.telegram_user_id ?? ""} /></label>
      <label>새 비밀번호<input name="password" type="password" minLength={8} autoComplete="new-password" /></label>
      <button className={primary}>저장</button>
    </form>}
    {status && <p className="mt-4 text-sm">텔레그램 {status.enabled ? "연결됨" : "Dry-run"} · 가족방 {status.group_configured ? "설정됨" : "미설정"}</p>}
    {actor.role === "admin" && <div className="mt-3 flex flex-wrap gap-2">
      <button className={button} onClick={() => void test(false)}>내 DM 테스트</button>
      <button className={button} disabled={!status?.group_configured} onClick={() => void test(true)}>가족방 테스트</button>
    </div>}
    {message && <p role="status" className="mt-3 text-sm">{message}</p>}
  </section>;
}

function Calendar({ actor, logout }: { actor: Member; logout: () => void }) {
  const [month, setMonth] = useState(() => new Date());
  const [members, setMembers] = useState<Member[]>([]);
  const [filter, setFilter] = useState("");
  const [items, setItems] = useState<CalendarEvent[]>([]);
  const [upcoming, setUpcoming] = useState<CalendarEvent[]>([]);
  const [editor, setEditor] = useState<CalendarEvent | null | undefined>();
  const [screen, setScreen] = useState<"calendar" | "knowledge" | "settings">("calendar");
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const firstDay = new Date(month.getFullYear(), month.getMonth(), 1);
  const last = new Date(month.getFullYear(), month.getMonth() + 1, 1);
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  const startKey = dateKey(firstDay);
  const endKey = dateKey(last);

  useEffect(() => {
    let current = true;
    const suffix = filter ? `&member_id=${filter}` : "";
    setError("");
    Promise.all([
      api<Member[]>("/members"),
      api<CalendarEvent[]>(`/events?start=${startKey}&end=${endKey}${suffix}`),
      api<CalendarEvent[]>(`/events/upcoming?days=14${suffix}`),
    ]).then(([family, monthItems, nextItems]) => {
      if (!current) return;
      setMembers(family);
      setItems(monthItems);
      setUpcoming(nextItems);
    }).catch((error) => { if (current) setError(error.message); });
    return () => { current = false; };
  }, [startKey, endKey, filter, revision]);

  async function openEvent(id: number) {
    try {
      setEditor(await api<CalendarEvent>(`/events/${id}`));
    } catch (error) {
      setError((error as Error).message);
    }
  }

  function move(offset: number) {
    setMonth(new Date(month.getFullYear(), month.getMonth() + offset, 1));
  }

  return <main className="mx-auto max-w-6xl p-4 sm:p-6">
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-200 pb-4">
      <h1 className="text-2xl font-semibold">Family Hub</h1>
      <nav className="flex flex-wrap items-center gap-2">
        <span className="text-sm">{actor.display_name}</span>
        <button className={button} onClick={() => setScreen("calendar")}>캘린더</button>
        <button className={button} onClick={() => setScreen("knowledge")}>지식 베이스</button>
        <button className={button} onClick={() => setScreen("settings")}>가족 설정</button>
        <button className={button} onClick={logout}>로그아웃</button>
      </nav>
    </header>
    {error && <p role="alert" className="mt-4 text-red-700">{error}</p>}
    {screen === "knowledge" ? <Knowledge /> : screen === "settings" ? <>
      <Settings actor={actor} members={members} refresh={() => setRevision(revision + 1)} />
      {actor.role === "admin" && <KnowledgeSettings />}
    </> : <>
      <div className="my-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button aria-label="지난달" className={button} onClick={() => move(-1)}>‹</button>
          <h2 className="text-xl font-semibold">{monthName.format(firstDay)}</h2>
          <button aria-label="다음 달" className={button} onClick={() => move(1)}>›</button>
        </div>
        <div className="flex items-center gap-2">
          <select aria-label="구성원 필터" value={filter} onChange={(event) => setFilter(event.target.value)}>
            <option value="">가족 전체</option>
            {members.map((member) => <option key={member.id} value={member.id}>{member.display_name}</option>)}
          </select>
          <button className={primary} onClick={() => setEditor(null)}>일정 등록</button>
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <section aria-label="월간 캘린더" className="grid grid-cols-7 overflow-hidden rounded-xl border border-stone-200 bg-white">
          {["일", "월", "화", "수", "목", "금", "토"].map((day) => <div key={day} className="bg-stone-100 py-2 text-center text-xs font-semibold">{day}</div>)}
          {Array.from({ length: firstDay.getDay() }, (_, index) => <div key={`blank-${index}`} className="border-b border-r border-stone-100" />)}
          {Array.from({ length: days }, (_, index) => {
            const date = dateKey(new Date(month.getFullYear(), month.getMonth(), index + 1));
            const events = items.filter((item) => item.start_at < `${date}T23:59:59` && item.end_at > `${date}T00:00:00`);
            return <div key={date} className="min-h-16 min-w-0 border-b border-r border-stone-100 p-1 sm:min-h-24 sm:p-2">
              <span className={`text-xs ${date === dateKey(new Date()) ? "rounded-full bg-teal-800 px-1.5 py-0.5 text-white" : ""}`}>{index + 1}</span>
              {events.map((event) => <button key={`${event.id}-${event.start_at}`} onClick={() => void openEvent(event.id)} title={event.title} style={{ borderLeftColor: members.find((member) => member.id === event.participant_ids[0])?.color_hex ?? "#28766b" }} className="mt-1 block w-full truncate rounded border-l-2 bg-stone-100 px-1 py-0.5 text-left text-xs hover:bg-teal-100">{event.title}</button>)}
            </div>;
          })}
        </section>
        <aside className="rounded-xl border border-stone-200 bg-white p-4">
          <h2 className="mb-3 font-semibold">다가오는 일정</h2>
          {!upcoming.length && <p className="text-sm text-stone-600">향후 14일 일정이 없습니다.</p>}
          {upcoming.map((event) => <button key={`${event.id}-${event.start_at}`} onClick={() => void openEvent(event.id)} className="block w-full rounded-md border-b border-stone-100 px-2 py-2 text-left hover:bg-stone-100"><span className="block font-medium">{event.title}</span><span className="text-xs text-stone-600">{event.start_at.slice(0, 10)} {event.is_all_day ? "종일" : event.start_at.slice(11, 16)}</span></button>)}
        </aside>
      </div>
    </>}
    {editor !== undefined && <><div className="fixed inset-0 z-10 bg-stone-950/40" /><EventForm event={editor} members={members} close={() => setEditor(undefined)} saved={() => { setEditor(undefined); setRevision(revision + 1); }} /></>}
  </main>;
}

function App() {
  const [actor, setActor] = useState<Member | null | undefined>();
  const [error, setError] = useState("");
  useEffect(() => { api<Member>("/auth/me").then(setActor).catch(() => setActor(null)); }, []);
  async function logout() {
    try {
      await api("/auth/logout", "POST");
      setActor(null);
    } catch (error) {
      setError((error as Error).message);
    }
  }
  if (actor === undefined) return <p role="status" className="p-4">불러오는 중</p>;
  return actor ? <>{error && <p role="alert">{error}</p>}<Calendar actor={actor} logout={() => void logout()} /></> : <Login onLogin={setActor} />;
}

createRoot(document.getElementById("root")!).render(<App />);
