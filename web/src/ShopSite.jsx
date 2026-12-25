/** The shop's real page. It reloads only when its files or the orders change. */
export default function ShopSite({ version }) {
  return (
    <section className="flex min-h-40 flex-[3] flex-col overflow-hidden rounded-lg border border-line bg-white">
      <h2 className="flex shrink-0 justify-between border-b border-line px-3 py-1 text-xs text-soft">
        Shop website
        <a className="underline" href="/site/" target="_blank" rel="noreferrer">Open large</a>
      </h2>
      <iframe key={version} title="Shop website" src={`/site/?v=${version}`} sandbox="" className="min-h-0 w-full flex-1" />
    </section>
  )
}
