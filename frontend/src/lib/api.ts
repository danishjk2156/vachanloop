export const SUPPORTED_LANGUAGES = [
  { code: "ta-IN", label: "Tamil + English" },
  { code: "hi-IN", label: "Hindi + English" },
  { code: "te-IN", label: "Telugu + English" },
  { code: "bn-IN", label: "Bengali + English" },
  { code: "mr-IN", label: "Marathi + English" },
  { code: "kn-IN", label: "Kannada + English" },
  { code: "ml-IN", label: "Malayalam + English" },
  { code: "gu-IN", label: "Gujarati + English" },
  { code: "pa-IN", label: "Punjabi + English" },
  { code: "od-IN", label: "Odia + English" },
  { code: "en-IN", label: "English" },
] as const;

export type LanguageCode = (typeof SUPPORTED_LANGUAGES)[number]["code"];

export const LANGUAGE_LABEL_MAP: Record<LanguageCode, string> =
  SUPPORTED_LANGUAGES.reduce(
    (acc, item) => {
      acc[item.code] = item.label;
      return acc;
    },
    {} as Record<LanguageCode, string>
  );

export interface HealthResponse {
  status: string;
  service: string;
}

export interface Book {
  id: number;
  title: string;
  author: string;
  preferred_language: LanguageCode;
  rolling_summary: string;
  mastery_pct: number;
  created_at: string;
}

export interface CreateBookPayload {
  title: string;
  author: string;
  preferred_language: LanguageCode;
}

export interface Chapter {
  id: number;
  book_id: number;
  title: string;
  chapter_index: number;
  source_sha256: string;
  status: string;
  page_count: number;
  chunk_count: number;
  keyterms: string[];
  idioms: string[];
  created_at: string;
}

export interface ChapterUploadResult extends Chapter {
  cache_hit: boolean;
}

export interface RecallTranscribeResult {
  chapter_id: number;
  transcript: string;
  duration_seconds: number | null;
  route_used: "rest" | "stream";
  matched_keyterms: string[];
  all_keyterms_sent: string[];
}

export interface RetrievedChunkRef {
  chunk_id: number;
  chunk_index: number;
  score: number;
  excerpt: string;
}

export interface ProbabilityQuestionResult {
  type: string;
  top_option: string;
  top_probability: number;
  probabilities: Record<string, number>;
}

export interface MasteryEvaluateResult {
  session_id: number;
  book_id: number;
  chapter_id: number;
  comprehension_depth: ProbabilityQuestionResult;
  factual_misconception: ProbabilityQuestionResult;
  missed_key_causal_link: ProbabilityQuestionResult;
  next_action: ProbabilityQuestionResult;
  routed_action: string;
  top_probability: number;
  confidence_badge: string;
  retrieved_chunks: RetrievedChunkRef[];
  updated_rolling_summary: string;
  updated_mastery_pct: number;
}

export interface ReadingSession {
  id: number;
  book_id: number;
  chapter_id: number | null;
  transcript: string;
  matched_keyterms: string[];
  routed_action: string;
  top_probability: number | null;
  comprehension_score: number | null;
  factual_misconception_prob: number | null;
  missed_causal_link_prob: number | null;
  created_at: string;
}

export interface ModelTelemetryItem {
  model: string;
  calls: number;
  errors: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
}

export interface CacheStats {
  books_count: number;
  chapters_cached: number;
  chunks_embedded: number;
  glossary_entries_cached: number;
  sessions_saved: number;
}

export interface RecentApiCall {
  id: number;
  service: string;
  model: string | null;
  status_code: number | null;
  latency_ms: number;
  error_message: string | null;
  created_at: string;
}

export interface TelemetrySummary {
  total_calls: number;
  total_errors: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  by_service: Record<string, number>;
  by_model: ModelTelemetryItem[];
  cache_stats: CacheStats;
  recent_calls: RecentApiCall[];
}

export interface LegibilityCheckItem {
  filename: string;
  is_legible: boolean;
  legible_probability: number;
  warning: string | null;
}

export interface LegibilityCheckResponse {
  book_id: number;
  all_legible: boolean;
  results: LegibilityCheckItem[];
}

export interface CoachRequest {
  routed_action: string;
  transcript?: string;
  excerpt?: string;
  factual_misconception?: boolean;
  missed_causal_link?: boolean;
}

export interface CoachResponse {
  book_id: number;
  chapter_id: number;
  language: string;
  routed_action: string;
  nudge_text: string;
  sample_rate: number;
}

export interface GlossaryEntry {
  phrase: string;
  translation: string;
  mode: string;
}

export interface GlossaryResponse {
  chapter_id: number;
  target_language: string;
  mode: string;
  cache_hit: boolean;
  entries: GlossaryEntry[];
}

export interface RecapResponse {
  book_id: number;
  language: string;
  script_text: string;
  sample_rate: number;
  has_content: boolean;
}

import { getAccessToken, isSupabaseAuthConfigured } from "@/lib/supabase";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "http://localhost:8000";

function buildAuthHeaders(): Record<string, string> {
  const token = getAccessToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function handleUnauthorized(): void {
  if (
    typeof window !== "undefined" &&
    isSupabaseAuthConfigured() &&
    window.location.pathname !== "/login" &&
    window.location.pathname !== "/signup"
  ) {
    window.location.href = "/login";
  }
}

async function parseErrorDetail(response: Response): Promise<string> {
  let detail = response.statusText;
  try {
    const body = (await response.json()) as { detail?: string };
    if (typeof body?.detail === "string") {
      detail = body.detail;
    }
  } catch {
    // Ignore JSON parse failure and fall back to HTTP statusText.
  }
  return `API ${response.status}: ${detail}`;
}

export async function apiFetch<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const response = await fetch(`${API_BASE_URL}${normalizedPath}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...buildAuthHeaders(),
      ...options?.headers,
    },
    cache: "no-store",
  });

  if (response.status === 401) {
    handleUnauthorized();
  }

  if (!response.ok) {
    throw new Error(await parseErrorDetail(response));
  }

  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/api/health");
}

export function fetchBooks(): Promise<Book[]> {
  return apiFetch<Book[]>("/api/books");
}

export function fetchBookById(bookId: number): Promise<Book> {
  return apiFetch<Book>(`/api/books/${bookId}`);
}

export function createBook(payload: CreateBookPayload): Promise<Book> {
  return apiFetch<Book>("/api/books", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchChapters(bookId: number): Promise<Chapter[]> {
  return apiFetch<Chapter[]>(`/api/books/${bookId}/chapters`);
}

export async function uploadChapter(
  bookId: number,
  chapterLabel: string,
  files: File[]
): Promise<ChapterUploadResult> {
  const formData = new FormData();
  formData.append("chapter_label", chapterLabel);
  for (const file of files) {
    formData.append("files", file);
  }

  // WHY: Do NOT manually set Content-Type for FormData; the browser adds the multipart boundary.
  const response = await fetch(
    `${API_BASE_URL}/api/books/${bookId}/chapters/upload`,
    {
      method: "POST",
      headers: buildAuthHeaders(),
      body: formData,
    }
  );
  if (response.status === 401) handleUnauthorized();

  if (!response.ok) {
    throw new Error(await parseErrorDetail(response));
  }

  return (await response.json()) as ChapterUploadResult;
}

export async function checkPhotoLegibility(
  bookId: number,
  files: File[]
): Promise<LegibilityCheckResponse> {
  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }

  // WHY: Do NOT manually set Content-Type for FormData; the browser adds the multipart boundary.
  const response = await fetch(
    `${API_BASE_URL}/api/books/${bookId}/chapters/check-legibility`,
    {
      method: "POST",
      headers: buildAuthHeaders(),
      body: formData,
    }
  );
  if (response.status === 401) handleUnauthorized();

  if (!response.ok) {
    throw new Error(await parseErrorDetail(response));
  }

  return (await response.json()) as LegibilityCheckResponse;
}

export async function transcribeRecall(
  bookId: number,
  chapterId: number,
  audioFile: File,
  durationSeconds?: number
): Promise<RecallTranscribeResult> {
  const formData = new FormData();
  formData.append("file", audioFile);
  if (durationSeconds !== undefined && Number.isFinite(durationSeconds)) {
    formData.append("duration_seconds", String(durationSeconds));
  }

  // WHY: Do NOT manually set Content-Type for FormData; the browser adds the multipart boundary.
  const response = await fetch(
    `${API_BASE_URL}/api/books/${bookId}/chapters/${chapterId}/transcribe`,
    {
      method: "POST",
      headers: buildAuthHeaders(),
      body: formData,
    }
  );
  if (response.status === 401) handleUnauthorized();

  if (!response.ok) {
    throw new Error(await parseErrorDetail(response));
  }

  return (await response.json()) as RecallTranscribeResult;
}

export function evaluateMastery(
  bookId: number,
  chapterId: number,
  payload: { transcript: string; matched_keyterms: string[] }
): Promise<MasteryEvaluateResult> {
  return apiFetch<MasteryEvaluateResult>(
    `/api/books/${bookId}/chapters/${chapterId}/evaluate`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function fetchBookSessions(bookId: number): Promise<ReadingSession[]> {
  return apiFetch<ReadingSession[]>(`/api/books/${bookId}/sessions`);
}

export function fetchTelemetrySummary(): Promise<TelemetrySummary> {
  return apiFetch<TelemetrySummary>("/api/telemetry/summary");
}

export function requestCoachNudge(
  bookId: number,
  chapterId: number,
  payload: CoachRequest
): Promise<CoachResponse> {
  return apiFetch<CoachResponse>(
    `/api/books/${bookId}/chapters/${chapterId}/coach`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function fetchChapterGlossary(
  bookId: number,
  chapterId: number,
  mode: "code-mixed" | "modern-colloquial" = "code-mixed"
): Promise<GlossaryResponse> {
  return apiFetch<GlossaryResponse>(
    `/api/books/${bookId}/chapters/${chapterId}/glossary`,
    {
      method: "POST",
      body: JSON.stringify({ mode }),
    }
  );
}

export function requestBookRecap(bookId: number): Promise<RecapResponse> {
  return apiFetch<RecapResponse>(`/api/books/${bookId}/recap`, {
    method: "POST",
  });
}

export async function streamTtsAudio(
  text: string,
  language: string,
  pace = 0.9,
  speechSampleRate = 24000
): Promise<string> {
  const response = await fetch(`${API_BASE_URL}/api/tts/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...buildAuthHeaders(),
    },
    body: JSON.stringify({
      text,
      language,
      pace,
      speech_sample_rate: speechSampleRate,
    }),
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(await parseErrorDetail(response));
  }

  // WHY: Convert the streamed audio bytes into an object URL so <audio> can play immediately.
  const arrayBuffer = await response.arrayBuffer();
  const blob = new Blob([arrayBuffer], { type: "audio/mpeg" });
  return URL.createObjectURL(blob);
}
