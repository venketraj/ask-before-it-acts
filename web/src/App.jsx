import { useState } from 'react'
import ActivityLog from './ActivityLog.jsx'
import AgentRun from './AgentRun.jsx'
import { useDemo } from './api.js'
import ApprovalCard from './ApprovalCard.jsx'
import PresenterBar from './PresenterBar.jsx'
import RulesPanel from './RulesPanel.jsx'
import ShopSite from './ShopSite.jsx'
import TaskBox from './TaskBox.jsx'

export default function App() {
  const { state, offline, send } = useDemo()
  const [bigLog, setBigLog] = useState(false)

  if (!state) return <p className="p-6">{offline ? 'Server stopped. Start server.py again.' : 'Loading'}</p>

  const { run, request } = state
  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <header className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line bg-white px-5 py-2">
        <h1 className="text-lg font-bold">Star Print House</h1>
        <PresenterBar state={state} send={send} onLog={() => setBigLog((v) => !v)} />
        <p className="ml-auto text-right text-xs text-soft">
          {offline ? 'Server stopped. Start server.py again.' : state.status}
          <br />Gemini backup {state.backup ? 'on' : 'off, no key'}
        </p>
      </header>
      {run && !run.brake && (
        <p role="status" className="bg-deny py-1 text-center font-bold text-white">BRAKE OFF: ask rules are skipped, no person is asked</p>
      )}
      <main className="grid min-h-0 flex-1 grid-cols-[1.35fr_1fr] grid-rows-[minmax(0,1fr)] gap-4 p-4">
        <section aria-label="Agent run" className="flex min-h-0 min-w-0 flex-col rounded-lg border border-line bg-white/60">
          <AgentRun run={run} busy={state.busy} />
          <TaskBox state={state} send={send} />
        </section>
        <aside className="flex min-h-0 min-w-0 flex-col gap-3">
          <ShopSite version={state.site} />
          {request && <ApprovalCard key={request.id} request={request} send={send} />}
          <RulesPanel rules={state.rules} run={run} />
          {(!request || bigLog) && <ActivityLog entries={state.log} big={bigLog} close={() => setBigLog(false)} />}
        </aside>
      </main>
    </div>
  )
}
