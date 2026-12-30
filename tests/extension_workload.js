// Appended only to a temporary copy of the real worker. Time through the
// native reply, leaving fixture synchronization and file checks outside.
async function measureExtension({ base, token, singles, waves }) {
  const samples = { first: [], single: [], burst: [], ping: [] };
  const sync = async data => {
    const result = await fetch(base + '/' + token, {
      method: 'POST', body: JSON.stringify(data), cache: 'no-store'
    });
    if (!result.ok) throw Error('Fixture rejected ' + result.status);
  };
  let count = 0;
  async function group(kind, width) {
    const names = Array.from({length: width}, () => 'file-' + (++count) + '.bin');
    const start = performance.now();
    const accepted = await Promise.all(names.map(name => send(base + '/tiny/' + name, name, 1027)));
    samples[kind].push(performance.now() - start);
    if (!accepted.every(Boolean)) throw Error('Declined ' + names.filter((_, i) => !accepted[i]));
    await sync({ names });
  }
  try {
    await group('first', 1);
    for (let i=0; i<singles; i++) await group('single', 1);
    for (let i=0; i<waves; i++) await group('burst', 4);
    for (let i=0; i<singles; i++) {
      const start = performance.now();
      const reply = typeof bloodDM === 'function'
        ? await bloodDM('ping') : await api.runtime.sendNativeMessage(HOST, { op: 'ping' });
      samples.ping.push(performance.now() - start);
      if (!reply?.accepted) throw Error('Ping rejected');
    }
    await sync({ samples, count });
  } catch (error) {
    await sync({ error: String(error), count, samples });
  }
}
