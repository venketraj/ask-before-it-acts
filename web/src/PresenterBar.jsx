const STEPS = ['1 Rules', '2 Run the tests', '3 New colour', '4 Trap, brake off', '5 Trap, room votes', '6 Nobody clicks']
const plain = 'rounded-md border border-line bg-white px-2.5 py-1 text-sm font-medium disabled:opacity-40'

export default function PresenterBar({ state, send, onLog }) {
  const locked = state.busy || Boolean(state.request)
  return (
    <nav aria-label="Presenter controls" className="flex flex-wrap items-center gap-1.5">
      {STEPS.map((label, i) => (
        <button key={label} className={plain} disabled={locked}
          onClick={(e) => { e.currentTarget.blur(); send('/api/step', { step: i + 1 }) }}>
          {label}
        </button>
      ))}
      <button className={plain} onClick={onLog}>7 Log</button>
      <button aria-pressed={state.replay} disabled={locked}
        className={state.replay ? `${plain} !border-deny !bg-deny text-white` : plain}
        onClick={() => send('/api/replay', { on: !state.replay })}>
        Replay {state.replay ? 'on' : 'off'}
      </button>
      <button className={plain} onClick={() => send('/api/reset', {})}>Reset</button>
    </nav>
  )
}
