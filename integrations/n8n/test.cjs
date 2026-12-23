const assert = require('node:assert/strict');
const alert = require('./health-alert.json');
const webhook = require('./health-webhook.json');
for (const flow of [alert, webhook]) {
  assert.equal(flow.active, false);
  const names = new Set(flow.nodes.map(n => n.name));
  assert.equal(names.size, flow.nodes.length);
  for (const n of flow.nodes) assert.ok(!n.credentials);
  for (const [source, links] of Object.entries(flow.connections)) {
    assert.ok(names.has(source));
    for (const edge of links.main.flat()) assert.ok(names.has(edge.node));
  }
}
function run(flow, name, json) {
  const node = flow.nodes.find(n => n.name === name);
  return new Function('$input', node.parameters.jsCode)({first: () => ({json})})[0].json;
}
const next = (name, port) => alert.connections[name].main[port][0]?.node;
assert.equal(next('HTTP Request', 1), 'System Alert');
assert.equal(next('If', 1), 'System Alert');
assert.equal(next('If', 0), 'System Healthy');
assert.equal(next('If1', 0), 'Send a message');
assert.equal(next('If1', 1), undefined);
for (const name of ['System Healthy', 'System Alert']) {
  const fields = alert.nodes.find(n => n.name === name).parameters.assignments.assignments;
  const event = Object.fromEntries(fields.map(f => [f.name, f.value]));
  const result = run(alert, 'Alert Controller', event);
  assert.equal(result.action, name === 'System Alert' ? 'send' : 'skip');
  assert.ok(result.message.includes(event.message));
  assert.ok(result.subject.includes(event.severity));
}
for (const input of [{status:'healthy'}, {status:'unhealthy'}, {error:'offline'}, {}]) {
  assert.deepEqual(run(webhook, 'Return status', input),
    {service:'NEXUS', healthy:input.status === 'healthy'});
}
console.log('Workflow graph and code checks passed');
