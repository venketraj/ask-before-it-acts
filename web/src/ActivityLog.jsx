export default function ActivityLog({ entries, big, close }) {
  return (
    <section className={big
      ? 'fixed inset-x-[6vw] top-14 bottom-8 z-10 overflow-y-auto rounded-lg bg-white p-5 text-lg shadow-[0_0_0_100vmax_rgba(0,0,0,0.5)]'
      : 'min-h-0 flex-1 overflow-y-auto rounded-lg border border-line bg-white px-4 py-3 text-xs'}>
      <h2 className="flex justify-between text-base font-semibold">
        Activity log
        {big && <button className="rounded-md border border-line px-2 text-sm" onClick={close}>Close</button>}
      </h2>
      {[...entries].reverse().map((x) => (
        <div key={x.id} className="grid grid-cols-[5.5em_11em_1fr] gap-2 border-t border-line py-0.5">
          <span className="text-soft tabular-nums">{x.when}</span>
          <span className="font-semibold break-words">{x.who}</span>
          <span className="min-w-0 break-words">{x.what}</span>
        </div>
      ))}
    </section>
  )
}
