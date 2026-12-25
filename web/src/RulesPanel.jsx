import Kind from './Kind.jsx'

/** The rules file, with the rules this run has hit marked. */
export default function RulesPanel({ rules, run }) {
  const hit = new Set(run?.steps.map((s) => s.rule))
  return (
    <section className="shrink-0 rounded-lg border border-line bg-white px-4 py-3">
      <h2 className="font-semibold">Rules <code className="font-mono text-xs font-normal text-soft">.agent/settings.json</code></h2>
      {['deny', 'ask', 'allow'].map((kind) => (
        <div key={kind} className="mt-1.5 flex items-start gap-2">
          <span className="w-15 shrink-0"><Kind kind={kind} /></span>
          <ul className="flex flex-wrap gap-x-3 font-mono text-sm">
            {rules[kind].map((rule) => (
              <li key={rule} className={hit.has(rule) ? 'bg-yellow-200 font-bold' : ''}>{rule}</li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  )
}
