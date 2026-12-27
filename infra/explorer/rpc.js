// Passes read-only questions from Blockscout to Besu.
//
// Besu keeps account states only for the most recent blocks and answers null for older ones. Blockscout repeats such
// a question without end. So balances and contract code are always read from the latest block: contract code cannot
// change, and the currency of this network has no value.
const besu = 'http://besu:8545'
const allowed = /^(eth_(get|call$|chainId$|blockNumber$|gasPrice$|syncing$)|net_version$|web3_clientVersion$)/
const latest = { eth_getBalance: 1, eth_getCode: 1 }

async function forward(r) {
  let body
  try {
    body = JSON.parse(r.requestText)
  } catch (e) {
    return r.return(400, 'not JSON')
  }
  const questions = Array.isArray(body) ? body : [body]
  const refused = []
  const passed = []
  questions.forEach((question) => {
    if (!allowed.test(question.method)) {
      refused.push({ jsonrpc: '2.0', id: question.id, error: { code: -32601, message: 'Method not found' } })
      return
    }
    if (latest[question.method]) question.params = [question.params[0], 'latest']
    passed.push(question)
  })

  let answers = []
  if (passed.length) {
    const reply = await ngx.fetch(besu, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(passed),
    })
    if (reply.status !== 200) return r.return(502, 'Besu answered ' + reply.status)
    answers = await reply.json()
  }
  answers = answers.concat(refused)
  r.headersOut['Content-Type'] = 'application/json'
  r.return(200, JSON.stringify(Array.isArray(body) ? answers : answers[0]))
}

export default { forward }
