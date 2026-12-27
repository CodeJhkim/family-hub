import { FormEvent, useEffect, useState } from "react";
import { api } from "./api";

const categories = ["생활", "집 관리", "가전", "가족 일정 참고", "기타"];
const button = "rounded-md border border-stone-300 px-3 py-2 text-sm font-medium hover:bg-stone-100";
const primary = "rounded-md bg-teal-800 px-4 py-2 text-sm font-medium text-white hover:bg-teal-900";
const modes = { ollama: "Ollama", lm_studio: "LM Studio", markdown: "Markdown 입력", unused: "미사용" };
const statuses: Record<string, string> = { pending: "추출 전", indexed: "추출 완료", needs_markdown: "Markdown 필요" };
type Mode = keyof typeof modes;
type Settings = { priorities: Mode[]; model_configured: Record<string, boolean> };
type Attachment = { id: number; filename: string; status: string };
type Match = { attachment_id: number; filename: string; page: number | null; excerpt: string };
type Result = { id: number; title: string; summary: string; category: string; tags: string[]; published: boolean; matches: Match[] };
type Entry = {
  id: number; title: string; body: string; summary: string; category: string; tags: string[];
  published: boolean; can_edit: boolean; attachments: Attachment[];
};

async function upload<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.set("file", file);
  const response = await fetch(`/api/v1/knowledge${path}`, { method: "POST", body: form });
  const payload = await response.json();
  if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "첨부를 처리하지 못했습니다.");
  return payload;
}

function downloadUrl(id: number, attachmentId: number) {
  return `/api/v1/knowledge/${id}/attachments/${attachmentId}`;
}

export function KnowledgeSettings() {
  const [config, setConfig] = useState<Settings>();
  const [message, setMessage] = useState("");
  useEffect(() => {
    api<Settings>("/knowledge/settings").then(setConfig).catch((error) => setMessage(error.message));
  }, []);
  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      setConfig(await api<Settings>("/knowledge/settings", "PUT", { priorities: config?.priorities }));
      setMessage("추출 우선순위를 저장했습니다.");
    } catch (error) {
      setMessage((error as Error).message);
    }
  }
  return <section className="mt-5 max-w-xl rounded-xl border border-stone-200 bg-white p-5">
    <h2 className="mb-3 text-lg font-semibold">정보 추출 우선순위</h2>
    {config && <form onSubmit={save} className="grid gap-3">
      {config.priorities.map((mode, index) => <label key={index}>{index + 1}순위
        <select value={mode} onChange={(e) => setConfig({ ...config, priorities: config.priorities.map((item, slot) => slot === index ? e.target.value as Mode : item) })}>
          {Object.entries(modes).map(([id, name]) => <option value={id} key={id}>{name}{config.model_configured[id] === false ? " (모델 미설정)" : ""}</option>)}
        </select>
      </label>)}
      <p className="text-sm text-stone-600">Markdown 입력 순서에 도달하면 파일을 요청합니다.</p>
      <button className={primary}>우선순위 저장</button>
    </form>}
    {message && <p role="status" className="mt-2 text-sm">{message}</p>}
  </section>;
}

const emptyEntry: Entry = {
  id: 0, title: "", body: "", summary: "", category: "기타", tags: [],
  published: false, can_edit: true, attachments: [],
};

function Editor({ current, close, saved }: { current: Entry; close: () => void; saved: () => void }) {
  const [entry, setEntry] = useState(current);
  const [tags, setTags] = useState(current.tags.join(", "));
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState("");
  const [needsMarkdown, setNeedsMarkdown] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<File[]>([]);
  const [attachmentText, setAttachmentText] = useState<Record<number, { page: number | null; content: string }[]>>({});

  function change<K extends keyof Entry>(name: K, value: Entry[K]) {
    setEntry((prev) => ({ ...prev, [name]: value }));
  }

  async function persist(published = entry.published, fallbackTitle = "") {
    const data = {
      title: entry.title.trim() || fallbackTitle, body: entry.body, summary: entry.summary, category: entry.category,
      tags: [...new Set(tags.split(",").map((tag) => tag.trim()).filter(Boolean))], published,
    };
    if (!data.title) throw new Error("먼저 제목을 입력해 주세요.");
    const record = await api<Entry>(entry.id ? `/knowledge/${entry.id}` : "/knowledge", entry.id ? "PUT" : "POST", data);
    setEntry((prev) => ({ ...prev, ...record }));
    return record.id;
  }

  async function perform(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function addFiles() {
    await perform(async () => {
      const id = await persist(entry.published, selected[0]?.name.slice(0, 150));
      for (const file of selected) {
        const result = await upload<Attachment>(`/${id}/attachments`, file);
        setEntry((prev) => ({ ...prev, attachments: [...prev.attachments, result] }));
        setSelected((prev) => prev.filter((candidate) => candidate !== file));
      }
      setHint("원본을 저장했습니다. 내용을 추출하거나 본문을 직접 입력할 수 있습니다.");
    });
  }

  async function extract() {
    await perform(async () => {
      const id = await persist();
      const result = await api<{ status: string; provider: string | null; summary_draft: string; attempts: { message: string }[] }>(
        `/knowledge/${id}/extract`, "POST",
      );
      const updated = await api<Entry>(`/knowledge/${id}`);
      setEntry((prev) => ({ ...prev, attachments: updated.attachments }));
      if (result.summary_draft) {
        change("summary", result.summary_draft);
        if (updated.attachments.some((attachment) => attachment.filename === updated.title)) {
          const firstLine = result.summary_draft.split("\n")[0].replace(/^[#*\s]+/, "").trim();
          if (firstLine) change("title", firstLine.slice(0, 150));
        }
      }
      setAttachmentText({});
      setNeedsMarkdown(result.status !== "ready");
      const note = result.attempts.map((attempt) => attempt.message).join(" ");
      setHint(result.status === "ready"
        ? `${modes[result.provider as Mode]}에서 만든 요약 초안을 확인하고 저장하세요.`
        : `${note ? note + " " : ""}추가로 읽을 내용이 있으면 준비한 Markdown 파일을 올려 주세요.`);
    });
  }

  async function importMarkdown(file: File) {
    await perform(async () => {
      const id = await persist(entry.published, file.name.slice(0, 150));
      const result = await upload<{ body: string }>(`/${id}/markdown`, file);
      change("body", entry.body.trim() ? `${entry.body.trimEnd()}\n\n${result.body}` : result.body);
      setNeedsMarkdown(false);
      setHint("본문에 Markdown을 추가했습니다. 내용을 확인하고 저장하세요.");
    });
  }

  return <section className="mt-4 rounded-xl border border-stone-200 bg-white p-5">
    <div className="mb-4 flex items-center justify-between gap-3">
      <h2 className="text-lg font-semibold">{entry.id ? "지식 기록" : "정보 추가"}</h2>
      <button className={button} onClick={close}>목록</button>
    </div>
    <form onSubmit={(event) => { event.preventDefault(); void perform(async () => { await persist(true); saved(); }); }}>
      <fieldset disabled={!entry.can_edit || busy} className="grid gap-3">
        <label>제목<input value={entry.title} onChange={(e) => change("title", e.target.value)} required maxLength={150} /></label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label>카테고리<select value={entry.category} onChange={(e) => change("category", e.target.value)}>
            {categories.map((item) => <option key={item}>{item}</option>)}
          </select></label>
          <label>태그<input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="쉼표로 구분" /></label>
        </div>
        <label>본문<textarea aria-label="본문" rows={7} value={entry.body} onChange={(e) => change("body", e.target.value)} maxLength={100000} /></label>
        <label>요약<textarea aria-label="요약" rows={4} value={entry.summary} onChange={(e) => change("summary", e.target.value)} maxLength={8000} /></label>
        {entry.can_edit && <>
          <label>원본 이미지·파일<input type="file" accept=".jpg,.jpeg,.png,.webp,.pdf,.txt,.md,.docx" multiple
            onChange={(e) => { setSelected(Array.from(e.target.files ?? [])); e.currentTarget.value = ""; }} /></label>
          {!!selected.length && <p className="text-sm">{selected.map((file) => file.name).join(", ")}</p>}
          <div className="flex flex-wrap gap-2">
            <button type="button" className={button} disabled={!selected.length} onClick={() => void addFiles()}>첨부 저장</button>
            <button type="button" className={button} disabled={(!entry.attachments.length && !entry.body.trim()) || !!selected.length} onClick={() => void extract()}>내용 추출 및 요약</button>
          </div>
          <label className={needsMarkdown ? "rounded-md bg-amber-50 p-3" : ""}>Markdown 본문 가져오기
            <input type="file" accept=".md,text/markdown" onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void importMarkdown(file);
              e.currentTarget.value = "";
            }} />
          </label>
          <div className="flex flex-wrap justify-end gap-2">
            {entry.id !== 0 && <button type="button" className={`${button} mr-auto text-red-700`} onClick={() => {
              if (window.confirm("이 기록과 원본 첨부를 삭제할까요?")) void perform(async () => {
                await api(`/knowledge/${entry.id}`, "DELETE");
                saved();
              });
            }}>기록 삭제</button>}
            {!entry.published && <button type="button" className={button} onClick={() => void perform(async () => { await persist(false); setHint("초안을 저장했습니다."); })}>초안 저장</button>}
            <button className={primary} disabled={!!selected.length}>가족에게 공유</button>
          </div>
        </>}
      </fieldset>
    </form>
    {!!entry.attachments.length && <ul aria-label="원본 첨부" className="mt-4 grid gap-2">
      {entry.attachments.map((attachment) => <li key={attachment.id} className="flex flex-wrap items-center gap-3 text-sm">
        <a className="font-medium text-teal-800 underline" href={downloadUrl(entry.id, attachment.id)}>{attachment.filename}</a>
        <span className="text-stone-600">{statuses[attachment.status]}</span>
        {attachment.status !== "pending" && <button className={button} disabled={busy} onClick={() => {
          void perform(async () => {
            const rows = await api<{ page: number | null; content: string }[]>(`/knowledge/${entry.id}/attachments/${attachment.id}/text`);
            setAttachmentText((prev) => ({ ...prev, [attachment.id]: rows }));
          });
        }}>추출 내용 보기</button>}
        {entry.can_edit && <button className={button} disabled={busy} onClick={() => {
          if (window.confirm("이 첨부를 삭제할까요?")) void perform(async () => {
            await api(`/knowledge/${entry.id}/attachments/${attachment.id}`, "DELETE");
            setEntry((prev) => ({ ...prev, attachments: prev.attachments.filter((row) => row.id !== attachment.id) }));
          });
        }}>첨부 삭제</button>}
        {attachmentText[attachment.id] && <div className="max-h-64 w-full overflow-auto whitespace-pre-wrap rounded bg-stone-50 p-3">
          {attachmentText[attachment.id].length === 0 && <p>표시할 추출 결과가 없습니다.</p>}
          {attachmentText[attachment.id].map((row, index) => <p key={index} className="mb-3">
            {row.page && <strong className="block">{row.page}페이지</strong>}{row.content}
          </p>)}
        </div>}
      </li>)}
    </ul>}
    {busy && <p role="status" className="mt-3 text-sm">처리 중</p>}
    {hint && <p role="status" className="mt-3 text-sm">{hint}</p>}
    {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
  </section>;
}

export function Knowledge() {
  const [results, setResults] = useState<Result[]>([]);
  const [entry, setEntry] = useState<Entry>();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [tag, setTag] = useState("");
  const [error, setError] = useState("");

  async function search() {
    try {
      setResults(await api<Result[]>(`/knowledge?${new URLSearchParams({ q: query, category, tag })}`));
      setError("");
    } catch (error) {
      setError((error as Error).message);
    }
  }

  useEffect(() => { void search(); }, []);

  async function open(id: number) {
    try {
      setEntry(await api<Entry>(`/knowledge/${id}`));
    } catch (error) {
      setError((error as Error).message);
    }
  }

  if (entry) return <Editor key={entry.id || "new"} current={entry} close={() => { setEntry(undefined); void search(); }}
    saved={() => { setEntry(undefined); void search(); }} />;

  return <section className="mt-5">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-xl font-semibold">지식 베이스</h2>
      <button className={primary} onClick={() => setEntry(emptyEntry)}>정보 추가</button>
    </div>
    <form className="my-4 grid gap-2 sm:grid-cols-[2fr_1fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); void search(); }}>
      <label>키워드<input value={query} onChange={(e) => setQuery(e.target.value)} /></label>
      <label>카테고리<select value={category} onChange={(e) => setCategory(e.target.value)}>
        <option value="">전체</option>{categories.map((item) => <option key={item}>{item}</option>)}
      </select></label>
      <label>태그<input value={tag} onChange={(e) => setTag(e.target.value)} /></label>
      <button className={button + " self-end"}>검색</button>
    </form>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    {!results.length && <p className="text-sm text-stone-600">표시할 기록이 없습니다.</p>}
    <ul className="grid gap-3">{results.map((item) => <li key={item.id} className="rounded-xl border border-stone-200 bg-white p-4">
      <button className="text-left font-semibold text-teal-900 underline" onClick={() => void open(item.id)}>{item.title}</button>
      <p className="text-sm text-stone-600">{[item.category, ...item.tags, ...(!item.published ? ["초안"] : [])].join(" · ")}</p>
      {item.summary && <p className="mt-2 line-clamp-3 text-sm">{item.summary}</p>}
      {item.matches.map((match, index) => <div className="mt-2 rounded bg-stone-50 p-2 text-sm" key={index}>
        <a className="text-teal-800 underline" href={downloadUrl(item.id, match.attachment_id)}>{match.filename}{match.page ? ` · ${match.page}페이지` : ""}</a>
        <p>{match.excerpt}</p>
      </div>)}
    </li>)}</ul>
  </section>;
}
