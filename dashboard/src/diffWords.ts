import type { DiffLine } from "./versions";

/** How many lines from `start` on were changed this way. */
function run(lines: DiffLine[], start: number, change: DiffLine["change"]) {
  let length = 0;
  while (lines[start + length]?.change === change) length += 1;
  return length;
}

/**
 * For each line replaced in place, by its position, the text on the other side:
 * where lines were removed and as many added in their stead.
 */
export function replacements(lines: DiffLine[]): Map<number, string> {
  const others = new Map<number, string>();
  let start = 0;
  while (start < lines.length) {
    const removed = run(lines, start, "removed");
    const added = run(lines, start + removed, "added");
    if (removed === added) {
      for (let old = start; old < start + removed; old += 1) {
        const now = old + removed;
        others.set(old, lines[now]?.text ?? "");
        others.set(now, lines[old]?.text ?? "");
      }
    }
    start += Math.max(1, removed + added);
  }
  return others;
}

// A word with the space before it, so that the words put together are the text.
function wordsOf(text: string): string[] {
  return text.split(/(?<=\S)(?=\s)/);
}

/**
 * A line in three: the words it starts with as the other line does, those that
 * differ, and those both end with. A line that shares less than half the
 * shorter one's words is rewritten, and none of it is marked.
 */
export function changedWords(
  text: string,
  other: string,
): [string, string, string] {
  const [words, others] = [wordsOf(text), wordsOf(other)];
  const shorter = Math.min(words.length, others.length);
  let start = 0;
  while (start < shorter && words[start] === others[start]) start += 1;
  let end = 0;
  while (end < shorter - start && words.at(-1 - end) === others.at(-1 - end))
    end += 1;
  if ((start + end) * 2 < shorter) return [text, "", ""];
  const last = words.length - end;
  return [
    words.slice(0, start).join(""),
    words.slice(start, last).join(""),
    words.slice(last).join(""),
  ];
}
