'use strict';
const {state,agentState}=require('./control-state');
const AGENTS=Object.freeze({copilot:'GitHub Copilot',codex:'Codex',claude:'Claude Code'});
function selectedAgent(value){return Object.hasOwn(AGENTS,value)?value:'copilot';}
function describe(control,selection){
  const agent=selectedAgent(selection),global=state(control),scoped=agentState(control,agent);
  return {agent,name:AGENTS[agent],global,scoped,
    status:global.label==='ON'||global.label==='OFF'?'$(shield) ATOF '+global.label:'$(warning) ATOF '+global.label.toLowerCase(),
    agentStatus:'$(person) '+AGENTS[agent]+' · '+scoped.label,
    agentTooltip:'Selected ATOF agent: '+AGENTS[agent]+' · '+scoped.label+'. Click to switch. Agent registration and live delivery are separate.'};
}
function rows(control,selection){
  const {agent,name,global,scoped}=describe(control,selection);
  return [
    {id:'global',label:'ATOF '+global.label,description:global.locked?global.reason:'Click to turn '+(global.enabled?'OFF':'ON'),icon:global.enabled===true?'check':'circle-slash',command:global.locked?undefined:'atof.toggleOptimization'},
    {id:'selection',label:'Agent: '+name,description:'Click to switch',icon:'person',command:'atof.selectAgent'},
    {id:'scoped',label:name+' '+scoped.label,description:scoped.locked?scoped.reason:'Click to turn '+(scoped.enabled?'OFF':'ON'),icon:scoped.enabled===true?'check':'circle-slash',command:scoped.locked?undefined:'atof.toggleCurrentAgent'},
    {id:'connect',label:'Connect '+name,description:'One-time setup if required',icon:'plug',command:'atof.connectSelectedAgent'},
    {id:'console',label:'Validation Console',description:'Token and delivery evidence',icon:'output',command:'atof.showValidation'}
  ];
}
function createQuickProvider(vscode,read){
  const emitter=new vscode.EventEmitter();
  return {onDidChangeTreeData:emitter.event,refresh(){emitter.fire(undefined);},dispose(){emitter.dispose();},
    getChildren(element){
      if(element)return [];
      const {control,agent}=read();
      return rows(control,agent).map(row=>{
        const item=new vscode.TreeItem(row.label,vscode.TreeItemCollapsibleState.None);
        item.id=row.id;item.description=row.description;item.tooltip=row.description;
        if(vscode.ThemeIcon)item.iconPath=new vscode.ThemeIcon(row.icon);
        if(row.command)item.command={command:row.command,title:row.label};
        return item;
      });
    },getTreeItem(item){return item;}};
}
module.exports={AGENTS,selectedAgent,describe,rows,createQuickProvider};
