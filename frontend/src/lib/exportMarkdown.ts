import type { Book, Chapter, ReadingSession } from "@/lib/api";

export function exportBookNotesToMarkdown(
  book: Book,
  chapters: Chapter[],
  sessions: ReadingSession[]
): void {
  const lines: string[] = [
    `# ${book.title}`,
    book.author ? `*by ${book.author}*` : "",
    "",
    `- **Language:** ${book.preferred_language}`,
    `- **Mastery:** ${book.mastery_pct.toFixed(0)}%`,
    `- **Exported:** ${new Date().toISOString().slice(0, 10)}`,
    "",
  ];

  if (book.rolling_summary) {
    lines.push("## Rolling Summary", "", book.rolling_summary, "");
  }

  if (chapters.length > 0) {
    lines.push("## Chapters", "");
    for (const ch of chapters) {
      lines.push(`### ${ch.title}`);
      lines.push(`- Pages: ${ch.page_count} · Chunks: ${ch.chunk_count}`);
      if (ch.keyterms.length > 0) {
        lines.push(`- Keyterms: ${ch.keyterms.join(", ")}`);
      }
      if (ch.idioms.length > 0) {
        lines.push(`- Idioms: ${ch.idioms.join(", ")}`);
      }
      lines.push("");
    }
  }

  if (sessions.length > 0) {
    lines.push("## Recall Sessions", "");
    for (const s of sessions) {
      const prob =
        s.top_probability !== null
          ? `${Math.round(s.top_probability * 100)}%`
          : "n/a";
      lines.push(`- **${s.routed_action || "evaluated"}** (${prob}): ${s.transcript}`);
    }
    lines.push("");
  }

  const blob = new Blob([lines.join("\n")], {
    type: "text/markdown;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const slug = book.title
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
  a.href = url;
  a.download = `${slug || "vachanloop"}-notes.md`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
