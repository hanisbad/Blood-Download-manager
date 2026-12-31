const host = 'org.blooddm.bridge'
const timeoutMs = 60000
// Each host probes one URL at a time. Let an idle host take the oldest
// unsent request while another host is starting, up to four hosts.
const ports = []
const waiting = []
let opening = false

function idlePort() {
  const idle = ports.find(port => !port.busy)
  if (idle || ports.length === 4) return idle
  const client = connect(host, { batch: false, maxInFlight: 1, timeoutMs })
  const port = { client, busy: false }
  ports.push(port)
  return port
}

async function dispatch() {
  while (waiting.length) {
    const warm = ports.find(port => !port.busy && port.client.connected)
    if (warm) {
      warm.busy = true
      waiting.shift().resolve(warm)
      continue
    }
    if (opening) return
    const next = idlePort()
    if (!next) return
    const request = waiting[0]
    opening = true
    try {
      await next.client.ready()
    } catch (error) {
      // A warm host may already have taken this request during negotiation.
      if (waiting[0] === request) waiting.shift().reject(error)
    } finally {
      opening = false
    }
  }
}

async function call(op, payload = {}) {
  if (waiting.length >= 64) throw new Error('BloodDM queue full')
  const request = Promise.withResolvers()
  waiting.push(request)
  dispatch()
  const timer = setTimeout(() => {
    const index = waiting.indexOf(request)
    if (index < 0) return
    waiting.splice(index, 1)
    request.reject(new Error('BloodDM handoff timed out before dispatch'))
  }, timeoutMs)
  let port
  try {
    port = await request.promise
  } catch (error) {
    // Only a rejected handshake can fall back to a pre-BloodBridge host.
    if (error.code !== 'UNSUPPORTED_SESSION' || error.ambiguous) throw error
    const runtime = globalThis.browser?.runtime ?? chrome.runtime
    return runtime.sendNativeMessage(host, { op, ...payload })
  } finally {
    clearTimeout(timer)
  }
  try {
    const reply = await port.client.call(op, payload)
    return reply.data
  } finally {
    port.busy = false
    dispatch()
  }
}

// Negotiate during icon lookup. Only call() sends the checked download.
call.prepare = () => {
  if (!opening && !ports.some(port => !port.busy && port.client.connected)) {
    idlePort()?.client.ready().catch(() => {})
  }
}
return call
