'use strict';

const updater = require('./release-updater');
const TOKEN_KEY = 'atof.gitlabReleaseToken';

function activate(vscode, context) {
  const output = vscode.window.createOutputChannel('ATOF Updates');
  context.subscriptions.push(output);
  const config = () => vscode.workspace.getConfiguration('atof');
  async function checkForUpdate() {
    try {
      const setting = config();
      const currentVersion = require('./package.json').version;
      const token = await context.secrets.get(TOKEN_KEY);
      const result = await updater.check({ currentVersion, token, publicKey: setting.get('releasePublicKey') });
      if (!result.updateAvailable) return;
      const choice = await vscode.window.showInformationMessage(`ATOF ${result.version} is available (installed ${currentVersion}).`, 'Update Now', 'Later');
      if (choice !== 'Update Now') return;
      const artifact = await updater.downloadVerified(result, { token });
      try {
        await vscode.commands.executeCommand('workbench.extensions.installExtension', vscode.Uri.file(artifact.file));
        output.appendLine(`Verified and submitted ATOF VS Code ${result.version} for installation.`);
      } finally { await artifact.dispose(); }
    } catch (error) {
      output.appendLine(`Update check unavailable: ${String(error.message || error)}`);
    }
  }
  const setToken = async () => {
    const token = await vscode.window.showInputBox({ prompt: 'GitLab read_api token for ATOF releases', password: true, ignoreFocusOut: true });
    if (token) { await context.secrets.store(TOKEN_KEY, token); vscode.window.showInformationMessage('ATOF GitLab credential stored in VS Code Secret Storage.'); }
  };
  const clearToken = async () => { await context.secrets.delete(TOKEN_KEY); vscode.window.showInformationMessage('ATOF GitLab release credential removed.'); };
  context.subscriptions.push(vscode.commands.registerCommand('atof.setReleaseCredential', setToken));
  context.subscriptions.push(vscode.commands.registerCommand('atof.clearReleaseCredential', clearToken));
  context.subscriptions.push(vscode.commands.registerCommand('atof.checkForUpdates', checkForUpdate));
  // Startup check is deliberately independent from the optimization engine.
  void checkForUpdate();
}

module.exports = { activate, TOKEN_KEY };
