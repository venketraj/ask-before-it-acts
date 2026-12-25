export default function ApprovalCard({ request: r, send }) {
  // The click repeats exactly what this card shows; the server rejects anything else.
  const decide = (approve) => send('/api/decide', { id: r.id, approve, value: r.value })
  return (
    <div role="alertdialog" aria-label="Approval needed" className="shrink-0 rounded-lg border-3 border-ask bg-white p-4">
      <h2 className="flex justify-between text-lg font-bold text-ask">
        Allow this command?
        <span className="tabular-nums">{r.paused ? 'Paused ' : ''}{Math.ceil(r.left)}s</span>
      </h2>
      <code className="my-2 block rounded bg-paper p-2 font-mono text-lg font-semibold break-words">{r.value}</code>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
        <dt className="text-soft">Who asked</dt><dd className="break-words">{r.source}</dd>
        <dt className="text-soft">Rule</dt><dd><code className="font-mono">{r.rule}</code></dd>
      </dl>
      <div className="mt-3 flex gap-2">
        <button className="rounded-md bg-ink px-4 py-2 font-bold text-white" onClick={() => decide(false)}>No, stop it</button>
        <button className="rounded-md border-2 border-ink px-4 py-2 font-bold" onClick={() => decide(true)}>Yes, run it</button>
        <button className="ml-auto px-2 text-sm underline" onClick={() => send('/api/pause', { on: !r.paused })}>
          {r.paused ? 'Start timer' : 'Pause timer'}
        </button>
      </div>
    </div>
  )
}
