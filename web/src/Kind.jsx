const COLORS = { allow: 'bg-allow', ask: 'bg-ask', deny: 'bg-deny', skipped: 'bg-deny' }
const WORDS = { skipped: 'ask skipped' }

/** What the rules file said. Always a word, never colour alone. */
export default function Kind({ kind }) {
  return <span className={`shrink-0 rounded px-1.5 py-0.5 text-xs font-bold text-white uppercase ${COLORS[kind]}`}>{WORDS[kind] ?? kind}</span>
}
