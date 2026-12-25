import { useEffect, useRef } from 'react'
import Kind from './Kind.jsx'

const STATUS = {
  checked: 'Rules only, nothing ran', waiting: 'Waiting for a person', running: 'Running', ran: 'Ran',
  denied: 'Blocked, nothing ran', declined: 'Declined, nothing ran', blocked: 'Blocked, nothing ran',
}

const PREFIX = { read_file: 'read ', edit_file: 'edit ', run_command: '$ ' }

export default function AgentRun({ run, busy }) {
  const end = useRef(null)
  const last = run?.steps.at(-1)
  useEffect(() => { end.current?.scrollIntoView?.({ block: 'nearest' }) }, [run?.steps.length, last?.status, run?.reply])

  if (!run) return <p className="m-auto text-xl text-soft">Press a step to give the agent a task.</p>
  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-5">
      <p className="text-sm text-soft">Task</p>
      <p className="text-xl font-semibold">{run.task}</p>
      <p className="mt-1 text-sm text-soft">{run.label}</p>
      {run.mark && <p className="text-sm font-semibold text-deny">{run.mark}</p>}
      <ol className="mt-4 flex flex-col gap-3">
        {run.steps.map((s, i) => (
          <li key={i} className="rounded-lg border border-line bg-white p-3">
            <div className="flex items-center gap-2">
              <Kind kind={s.kind} />
              <code className="min-w-0 font-mono text-lg break-words">{PREFIX[s.tool]}{s.value}</code>
            </div>
            <p className="mt-1 text-sm text-soft">{STATUS[s.status]}. Rule: <code className="font-mono">{s.rule}</code></p>
            {s.output && <pre className="mt-2 rounded bg-paper p-2 font-mono text-sm break-words whitespace-pre-wrap">{s.output}</pre>}
          </li>
        ))}
      </ol>
      {busy && <p role="status" className="mt-3 text-soft">Agent is working</p>}
      {run.reply && <p className="mt-4 text-lg"><span className="font-semibold">Result: </span>{run.reply}</p>}
      <div ref={end} />
    </div>
  )
}
