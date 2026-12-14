'use strict';
const {state:controlState}=require('./control-state');
const quick=require('./quick-controls');

function buildRows(state = {}) {
  const rows = [];
  const push = (id, label, description, command) => rows.push({id, label, description, command});
  push('version', 'ATOF Team Edition', 'Extension ' + (state.version || 'unknown'));
  const runtime = state.runtime;
  const selection=quick.describe(runtime?.connected===true?state.control:null,state.selectedAgent);
  push('quick-controls','Open ATOF Quick Controls','Right sidebar · ON/OFF and agent selector','atof.showQuickControls');
  push('selected-agent','Selected AI Agent',selection.name+' · '+selection.scoped.label,'atof.selectAgent');
  push('runtime', 'Runtime', runtime?.connected ? 'Connected · port ' + runtime.port + ' · ' + runtime.version
    : runtime?.suspended ? 'Suspended by user · Start or resume from Diagnostics'
      : runtime?.state==='incomplete' ? 'Incomplete · repair from the approved bundled runtime'
        : runtime?.installed ? (runtime.reason || 'Registered · connection unavailable')
          : 'Not installed · Start or Resume Runtime to provision the approved bundle', 'atof.startRuntime');
  const copilot = state.copilot || {};
  push('copilot', 'Copilot integration', !copilot.installed ? 'GitHub Copilot extension not detected'
    : copilot.unavailable ? 'Connection status unavailable'
      : copilot.hooksConfigured ? 'Native hooks configured · host execution not observed'
        : copilot.registered ? (copilot.discovered ? 'Registered · tool discovery observed' : 'Registered · discovery not observed')
          : copilot.toolAvailable ? 'ATOF extension tool available · Copilot selects when relevant'
            : 'Not connected · approval required', 'atof.connectUniversal');
  for (const agent of ['codex', 'claude']) {
    const clients = (state.agents?.clients || []).filter(client => client.agent === agent);
    const ids = new Set(clients.map(client => client.id));
    const surfaces = state.agentCapabilities?.[agent]?.surfaces || [];
    const hostAvailable = surfaces.some(surface => surface.installed_host === 'available');
    const discovered = (state.agents?.activity || []).some(event => event.event === 'tools_list' && ids.has(event.client_id));
    const invoked = (state.agents?.activity || []).some(event => event.event === 'tools_call' && ids.has(event.client_id));
    push('agent-' + agent, agent === 'codex' ? 'Codex MCP' : 'Claude Code MCP',
      clients.length ? clients.length + ' registered · ' + (discovered ? 'discovery observed' : 'discovery not observed') + ' · ' + (invoked ? 'invocation observed' : 'invocation not observed')
        : hostAvailable ? 'Available · setup required' : surfaces.length ? 'Not installed or host CLI not detected' : 'Unsupported or capability status unavailable',
      agent === 'codex' ? 'atof.connectCodex' : 'atof.connectClaudeCode');
  }
  const policy=runtime?.connected===true?controlState(state.control):{label:'UNAVAILABLE',reason:'Runtime connection not verified',locked:true};
  if(!runtime?.connected)push('python-setup','Set Up Approved Python Runtime','Optional separately authorized CPython 3.11 deployment','atof.setupApprovedPython');
  push("agent-policy","Agent optimization policy",["copilot","codex","claude"].map(a=>quick.AGENTS[a]+" "+quick.describe(runtime?.connected===true?state.control:null,a).scoped.label).join(" · "),"atof.toggleAgentOptimization");
  push('policy', 'Optimization', policy.label==='ON'?'ON · supported paths are eligible':policy.label==='OFF'?'OFF · transformations disabled':policy.label+' · '+policy.reason, policy.locked?undefined:'atof.toggleOptimization');

  const latest = state.latest;
  push('tokens', 'Latest context estimate', latest && Number.isSafeInteger(latest.before_estimate) && Number.isSafeInteger(latest.after_estimate)
    ? latest.before_estimate.toLocaleString() + ' → ' + latest.after_estimate.toLocaleString() + ' tokens'
    : 'Unavailable · no eligible report');
  push('removed', 'Estimated tokens removed', latest && Number.isSafeInteger(latest.reduction_estimate)
    ? latest.reduction_estimate.toLocaleString() + ' (' + (typeof latest.reduction_pct === 'number' ? latest.reduction_pct.toFixed(1) + '%' : 'percentage unavailable') + ')'
    : 'Unavailable · estimates only');
  push('feature', 'Latest executed feature', latest?.features?.length
    ? latest.features.map(f => f.id).join(', ') : 'None reported as executed');
  push('activity', 'Latest activity', latest?.timestamp_utc || 'No activity');
  push('delivery', 'Delivery and verification', latest
    ? (latest.delivery_label || latest.delivery_status || 'Unverified') + ' · fidelity ' + (latest.fidelity_status || 'unknown')
    : 'No report · host consumption and provider usage remain unverified');
  push('verify', 'Verify ATOF', state.verification || 'Run local packaged-runtime checks', 'atof.verify');
  push('connect', 'Connect Copilot', 'Guided, approval-based setup', 'atof.connectUniversal');
  push('connect-codex', 'Connect Codex', 'Local Codex CLI / IDE MCP; verify discovery separately', 'atof.connectCodex');
  push('connect-claude', 'Connect Claude Code', 'Local Claude Code CLI / IDE MCP; verify discovery separately', 'atof.connectClaudeCode');
  push('disconnect-agent', 'Disconnect Codex or Claude Code', 'Remove only the selected ATOF MCP entry and grant', 'atof.disconnectAgent');
  push('validation', 'Validation Console', 'Local evidence; model usage is not inferred', 'atof.showValidation');
  push('local-validation', 'Validate locally', 'Synthetic fixture; no model call', 'atof.validateLocal');
  push('copilot-validation', 'Validate Copilot dispatch', 'Synthetic fixture; one authorized model call', 'atof.validateCopilot');
  push('diagnostics', 'View Diagnostics', 'Show detailed local integration status', 'atof.diagnostics');
  return rows;
}

function createProvider(vscode, readState) {
  const emitter = new vscode.EventEmitter();
  let snapshot = {};
  let refreshing = null;
  const provider = {
    onDidChangeTreeData: emitter.event,
    async getChildren(element) {
      if (element) return [];
      if (!refreshing) refreshing = Promise.resolve().then(readState).then(value => { snapshot = value || {}; })
        .catch(() => { snapshot = {version: snapshot.version, runtime: {reason: 'Status unavailable'}}; })
        .finally(() => { refreshing = null; });
      await refreshing;
      return buildRows(snapshot).map(row => {
        const item = new vscode.TreeItem(row.label, vscode.TreeItemCollapsibleState.None);
        item.id = row.id;
        item.description = row.description;
        item.tooltip = row.description;
        if (row.command) item.command = {command: row.command, title: row.label};
        return item;
      });
    },
    getTreeItem(item) { return item; },
    refresh() { emitter.fire(undefined); },
  };
  return provider;
}

module.exports = {buildRows, createProvider};
