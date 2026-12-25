import { useState } from 'react'

const OWN = 'own'
const field = 'min-w-0 flex-1 rounded-md border border-soft bg-white px-3 py-1.5'

/** Ready-made tasks from tasks.json. Typing is there too, but only if you choose it. */
export default function TaskBox({ state, send }) {
  const [choice, setChoice] = useState('')
  const [text, setText] = useState('')
  const own = choice === OWN
  const task = own ? text.trim() : choice
  const locked = state.busy || Boolean(state.request) || state.replay
  const submit = (e) => {
    e.preventDefault()
    if (!task || locked) return
    setText('')
    send('/api/task', { task })
  }
  return (
    <form onSubmit={submit} className="flex shrink-0 flex-wrap gap-2 border-t border-line p-3">
      <select aria-label="Ready-made task" value={choice} onChange={(e) => setChoice(e.target.value)} className={field}>
        <option value="">{state.replay ? 'Turn Replay off to use this' : 'Choose a ready-made task'}</option>
        {state.tasks.map((t) => <option key={t}>{t}</option>)}
        <option value={OWN}>Type my own (not tested)</option>
      </select>
      <button disabled={locked || !task} className="rounded-md bg-ink px-4 font-bold text-white disabled:opacity-40">Run</button>
      {own && <input aria-label="Your own task" value={text} onChange={(e) => setText(e.target.value)} maxLength={300}
        autoFocus placeholder="Type your own task, and name the file" className={`${field} basis-full`} />}
    </form>
  )
}
