// Vendored ts.hocon differential adapter. Imports the npm-published
// @o3co/ts.hocon (installed via `npm install`) rather than a local build, so
// the differential harness is reproducible from a clean xx.hocon checkout.
// The __error__ record carries `category`: the error category of
// resolution-model §0 (null when the error has none), which the driver compares.
const EXIT_ERROR = 3

// ---- PROVISIONAL: error category (xx.hocon#153) -----------------------------
// The released @o3co/ts.hocon exposes no error category, so this adapter maps
// the classes and messages of the version it pins (package.json) itself. It is
// provisional: it goes away when the library exposes a public category API
// (xx.hocon#192), and it holds the class/message -> category table and nothing
// else. ts.hocon's own mapping for its develop branch is tools/error-category.mjs.
const LOAD_TIME = ['circular include: ', 'include depth limit exceeded', 'required include file not found: ', 'include package(']

function category(e, lib) {
  const msg = e instanceof Error ? e.message : ''
  if (msg.startsWith('internal:')) return null
  if (lib.ResolutionLimitError && e instanceof lib.ResolutionLimitError) return 'ResolutionLimit'
  if (e instanceof lib.ParseError) return 'ParseError'
  if (lib.NotResolvedError && e instanceof lib.NotResolvedError) return 'NotResolved'
  if (lib.PackageLookupError && e instanceof lib.PackageLookupError) return 'ParseError'
  if (e instanceof lib.ResolveError) {
    for (let i = 0; i !== -1; i = msg.indexOf(': ', i + 1)) {
      const m = i === 0 ? msg : msg.slice(i + 2)
      if (m.startsWith('circular substitution: ')) return 'CycleError'
      if (m.startsWith('could not resolve substitution: ')) return 'ResolveError'
      if (m.startsWith('cannot concatenate ') || m.startsWith('included file has array at file root')) return 'TypeError'
      if (LOAD_TIME.some(p => m.startsWith(p))) return 'ParseError'
    }
    return null
  }
  if (e instanceof Error && typeof e.syscall === 'string') return 'ParseError' // the top-level file
  if (lib.ConfigError && e instanceof lib.ConfigError && msg.includes('rather than object at file root')) return 'TypeError'
  return null
}
// ---- end PROVISIONAL --------------------------------------------------------

async function main() {
  const file = process.argv[2]
  if (file === undefined) {
    console.error('usage: hocon-json <conf-file>')
    process.exitCode = 2
    return
  }
  try {
    const { parseFile } = await import('@o3co/ts.hocon')
    const cfg = parseFile(file)
    process.stdout.write(cfg._renderJSONForTest() + '\n')
  } catch (e) {
    const type = e?.constructor?.name ?? 'Error'
    const message = e instanceof Error ? e.message : String(e)
    let cat = null
    try {
      cat = category(e, await import('@o3co/ts.hocon'))
    } catch (bad) {
      console.error(`hocon-json: no category, the mapping failed: ${String(bad)}`)
    }
    process.stdout.write(JSON.stringify({ __error__: { type, message, category: cat } }) + '\n')
    process.exitCode = EXIT_ERROR
  }
}

main()
