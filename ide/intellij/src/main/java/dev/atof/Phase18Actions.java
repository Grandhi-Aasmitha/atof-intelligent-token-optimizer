package dev.atof;

import com.google.gson.JsonObject;
import com.intellij.ide.util.PropertiesComponent;
import com.intellij.notification.NotificationGroupManager;
import com.intellij.notification.NotificationType;
import com.intellij.openapi.Disposable;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;
import javax.swing.*;
import java.awt.*;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.Future;

/** Background actions and project-scoped activity polling for the IntelliJ Control Center. */
final class Phase18Actions implements Disposable {
    @FunctionalInterface private interface Operation {String run() throws Exception;}
    private static final String CURSOR="atof.intellij.notification.cursor";
    private static final String SEEDED="atof.intellij.notification.seeded";
    private static final String AGENT_SEEN="atof.intellij.agent.notification.seen";
    private static final String AGENT_SEEDED="atof.intellij.agent.notification.seeded";
    private final Project project;
    private final JPanel panel;
    private final Runnable refresh;
    private final JLabel verification;
    private final Timer timer;
    private volatile Future<?> task;
    private volatile boolean disposed,busy;

    Phase18Actions(Project project,JPanel panel,Runnable refresh,JLabel verification){
        this.project=project;this.panel=panel;this.refresh=refresh;this.verification=verification;
        timer=new Timer(10000,e->poll());
    }
    void install(){
        add("Start or Resume Runtime",this::startRuntime);
        add("Set Up Embedded Python Runtime",this::setupEmbeddedPython);
        add("Set Up Approved Python Runtime",this::setupApprovedPython);
        add("Check for Runtime Updates",this::updateRuntime);
        add("Toggle Selected Agent Optimization",this::toggleAgent);
        add("Verify ATOF",this::verify);
        add("Ask Codex with ATOF (Read-Only)",this::askCodexSelected);
        add("Validate Codex or Claude Dispatch (Synthetic A/B)",this::validateAgentDispatch);
        add("View Diagnostics",this::diagnostics);
        add("View Validation Report",this::validationReport);
        add("Disconnect Copilot",()->UniversalSetup.disconnect(project,panel,refresh));
        add("Connect Codex",()->connectAgent(new String[]{"codex_cli","codex_ide"}));
        add("Connect Claude Code",()->connectAgent(new String[]{"claude_code_cli","claude_code_ide"}));
        add("Disconnect Codex or Claude Code",()->disconnectAgent());
        JCheckBox notifications=new JCheckBox("Notify about new optimization candidates",
                PropertiesComponent.getInstance(project).getBoolean("atof.notificationsEnabled",true));
        notifications.setAlignmentX(Component.LEFT_ALIGNMENT);
        notifications.addActionListener(e->PropertiesComponent.getInstance(project).setValue("atof.notificationsEnabled",notifications.isSelected()));
        panel.add(notifications);panel.add(Box.createVerticalStrut(7));
        timer.start();poll();
    }
    private void add(String label,Runnable action){
        JButton button=new JButton(label);button.setAlignmentX(Component.LEFT_ALIGNMENT);button.addActionListener(e->action.run());
        panel.add(button);panel.add(Box.createVerticalStrut(7));
    }
    private static boolean scopedState(JsonObject value,String agent){
        if(!value.get("available").getAsBoolean()||!value.getAsJsonObject("settings").get("enabled").getAsBoolean())
            throw new IllegalStateException("Global optimization is OFF or blocked; agent switch cannot override it");
        var scope=value.getAsJsonObject("agent_states").getAsJsonObject(agent);
        var local=scope.getAsJsonPrimitive("local_enabled");var effective=scope.getAsJsonPrimitive("effective_enabled");
        if(!local.isBoolean()||!effective.isBoolean()||local.getAsBoolean()!=effective.getAsBoolean())
            throw new IllegalStateException("Invalid agent policy");
        return effective.getAsBoolean();
    }
    private void toggleAgent(){
        if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project)){Messages.showErrorDialog(project,"Open a trusted project first","ATOF");return;}
        String[] agents={"copilot","codex","claude"};
        String agent=(String)JOptionPane.showInputDialog(panel,"Select the agent policy to toggle","ATOF",JOptionPane.QUESTION_MESSAGE,null,agents,agents[0]);
        if(agent==null)return;
        run("start",()->{
            var client=UniversalSetup.client();
            boolean wanted=!scopedState(client.control(),agent);
            if(scopedState(client.agentEnabled(agent,wanted),agent)!=wanted||scopedState(client.control(),agent)!=wanted)
                throw new IllegalStateException("Agent policy readback failed");
            return agent+" "+(wanted?"ON":"OFF")+" · policy confirmed; agent configuration and delivery separate";
        });
    }
    private void connectAgent(String[] surfaces){
        String surface=(String)JOptionPane.showInputDialog(panel,"Select the local host surface to configure.","Connect ATOF agent",JOptionPane.QUESTION_MESSAGE,null,surfaces,surfaces[0]);
        if(surface!=null)AgentSetup.connect(project,panel,surface,refresh);
    }
    private void disconnectAgent(){
        String[] surfaces={"codex_cli","codex_ide","claude_code_cli","claude_code_ide"};
        String surface=(String)JOptionPane.showInputDialog(panel,"Select the ATOF registration to remove.","Disconnect ATOF agent",JOptionPane.QUESTION_MESSAGE,null,surfaces,surfaces[0]);
        if(surface!=null)AgentSetup.disconnect(project,panel,surface,refresh);
    }
    private void run(String label,Operation operation){
        if(disposed||project.isDisposed())return;
        task=ApplicationManager.getApplication().executeOnPooledThread(()->{
            String result;
            try{result=operation.run();}catch(Exception e){result="BLOCKED · "+(e.getMessage()==null?"inspect diagnostics":e.getMessage());}
            String message=result;
            ApplicationManager.getApplication().invokeLater(()->{
                if(disposed||project.isDisposed())return;
                if(label.equals("verify"))verification.setText("Verification: "+message);
                else Messages.showInfoMessage(project,message,label.equals("start")?"ATOF Runtime":"ATOF Diagnostics");
                if(label.equals("start"))refresh.run();
            });
        });
    }
    private void setupEmbeddedPython(){
        if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project)){Messages.showErrorDialog(project,"Open a trusted local project first.","ATOF Runtime");return;}
        if(Messages.showYesNoDialog(project,"Initialize the separately approved embedded Python runtime? No existing installation will be replaced.","ATOF Embedded Python",Messages.getQuestionIcon())!=Messages.YES)return;
        run("start",()->{var installed=ApprovedPythonRuntime.setupEmbedded();return "Embedded Python runtime connected · port "+installed.port();});
    }
    private void setupApprovedPython(){
        if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project)){Messages.showErrorDialog(project,"Open a trusted local project first.","ATOF Python Setup");return;}
        if(Messages.showYesNoDialog(project,"Set up the separately approved CPython 3.11 runtime from the offline wheel bundle? This is not a fallback from an executable denial.","ATOF Python Setup",Messages.getQuestionIcon())!=Messages.YES)return;
        run("start",()->{var installed=ApprovedPythonRuntime.setup();return installed.autostart()?"Approved Python runtime connected · port "+installed.port():"Python runtime registered · suspended";});
    }
    private void startRuntime(){
        boolean provisioningConsent;
        ManagedRuntime.Install found;
        try{found=ManagedRuntime.discover();}catch(Exception e){Messages.showErrorDialog(project,e.getMessage(),"ATOF Runtime");return;}
        if(found==null&&ApprovedPythonRuntime.embeddedAvailable()){setupEmbeddedPython();return;}
        provisioningConsent=found==null||"INCOMPLETE".equals(found.state());
        if(provisioningConsent&&Messages.showYesNoDialog(project,found==null?"Install the ATOF runtime bundled with this plugin? Windows publisher approval and your organization's policy will be verified before any runtime executable is launched. Files will be placed under %LOCALAPPDATA%\\ATOF\\runtime.":"ATOF registration exists, but its runtime executable is missing. Repair it from the approved plugin bundle? Existing runtime identity, analytics and configuration will be preserved.","ATOF Runtime Provisioning",Messages.getQuestionIcon())!=Messages.YES)return;
        run("start",()->{
            ManagedRuntime.Install install;
            try{install=ManagedRuntime.discover();}catch(Exception e){return "Runtime discovery failed · "+e.getMessage();}
            if(install==null||"INCOMPLETE".equals(install.state())){try{install=ManagedRuntime.provision(ManagedRuntime.bundledRuntime());}catch(Exception e){return "Runtime provisioning blocked · "+e.getMessage();}}
            try{ManagedRuntime.ensure(true);return "Runtime connected · ID "+install.id()+" · port "+install.port();}
            catch(Exception e){return "Runtime could not start · "+e.getMessage();}
        });
    }
    private void updateRuntime(){
        Path bundle=ManagedRuntime.bundledRuntime();String bundled="unknown",installed="not installed";
        try{
            bundled=com.google.gson.JsonParser.parseString(Files.readString(bundle.resolve("runtime-manifest.json"))).getAsJsonObject().get("runtime_version").getAsString();
            Path versionFile=Path.of(System.getenv("LOCALAPPDATA"),"ATOF","runtime","runtime-distribution.json");
            if(Files.isRegularFile(versionFile))installed=com.google.gson.JsonParser.parseString(Files.readString(versionFile)).getAsJsonObject().get("runtime_version").getAsString();
        }catch(Exception e){Messages.showErrorDialog(project,"Cannot inspect bundled runtime metadata: "+e.getMessage(),"ATOF Runtime Update");return;}
        ManagedRuntime.Install existing;try{existing=ManagedRuntime.discover();}catch(Exception e){Messages.showErrorDialog(project,e.getMessage(),"ATOF Runtime Update");return;}
        if(installed.equals(bundled)&&(existing==null||!"INCOMPLETE".equals(existing.state()))){Messages.showInfoMessage(project,"Runtime is current ("+installed+")","ATOF Runtime Update");return;}
        String updatePrompt=existing!=null&&"INCOMPLETE".equals(existing.state())?"The registered ATOF runtime executable is missing. Repair it using the approved bundled version "+bundled+"? Existing identity and user data will be preserved.":"Update shared ATOF runtime from "+installed+" to "+bundled+"? Publisher approval is checked before execution. A failed health check restores the previous runtime.";
        if(Messages.showYesNoDialog(project,updatePrompt,"ATOF Runtime Update",Messages.getQuestionIcon())!=Messages.YES)return;
        String targetVersion=bundled;
        run("start",()->{try{ManagedRuntime.Install result=ManagedRuntime.provision(bundle);return "Runtime updated and connected · "+targetVersion+" · ID "+result.id()+" · port "+result.port();}catch(Exception e){return "Runtime update blocked or rolled back · "+e.getMessage();}});
    }
    private void askCodexSelected(){
        if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project))return;
        var editor=com.intellij.openapi.fileEditor.FileEditorManager.getInstance(project).getSelectedTextEditor();
        String selected=editor==null?null:editor.getSelectionModel().getSelectedText();
        final String evidence=selected==null?"":selected;
        String task=JOptionPane.showInputDialog(panel,"Enter a read-only Codex task for the selected text");
        if(task==null)return;
        try{Evidence.validate(task,evidence);}catch(Exception e){Messages.showErrorDialog(project,e.getMessage(),"ATOF");return;}
        String model=JOptionPane.showInputDialog(panel,"Enter a supported Codex model ID");
        if(model==null||!model.matches("[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}"))return;
        if(Messages.showYesNoDialog(project,"Send the task and "+evidence.length()+" selected characters to your approved Codex account? Read-only CLI turn; may consume quota.","ATOF Codex",Messages.getQuestionIcon())!=Messages.YES)return;
        run("diagnostics",()->{
            if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project))throw new IllegalStateException("Project trust changed");
            var m=ManagedRuntime.ensure(false);
            java.util.List<String> cmd=new java.util.ArrayList<>();
            cmd.add(m.python().toString());
            cmd.addAll(m.packaged()?java.util.List.of("agent-dispatch"):java.util.List.of("-I","-m","atof.agent_dispatch"));
            cmd.addAll(java.util.List.of("--agent","codex","--model",model,"--selected","--confirm"));
            JsonObject input=new JsonObject();input.addProperty("task",task);input.addProperty("evidence",evidence);
            Process p=new ProcessBuilder(cmd).directory(new java.io.File(System.getProperty("user.home"))).redirectError(ProcessBuilder.Redirect.DISCARD).start();
            try{
                try(var out=p.getOutputStream()){out.write(input.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));}
                var reader=java.util.concurrent.CompletableFuture.supplyAsync(()->{try{return p.getInputStream().readNBytes(4*1024*1024+1);}catch(java.io.IOException e){throw new java.io.UncheckedIOException(e);}});
                byte[] raw=reader.get(210,java.util.concurrent.TimeUnit.SECONDS);
                if(raw.length>4*1024*1024||!p.waitFor(5,java.util.concurrent.TimeUnit.SECONDS)||p.exitValue()!=0)throw new IllegalStateException("Codex request failed; no retry");
                JsonObject result=com.google.gson.JsonParser.parseString(new String(raw,java.nio.charset.StandardCharsets.UTF_8)).getAsJsonObject();
                if(!"host_response_returned".equals(result.get("status").getAsString()))throw new IllegalStateException("Submission unconfirmed");
                com.intellij.openapi.diagnostic.Logger.getInstance(Phase18Actions.class).info("ATOF Codex validation: "+result.getAsJsonObject("report"));
                return result.get("answer").getAsString();
            }finally{if(p.isAlive())p.destroyForcibly();}
        });
    }
    private void validateAgentDispatch(){
        if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project)){Messages.showErrorDialog(project,"Open a trusted local project first","ATOF");return;}
        String[] agents={"codex","claude"};
        String agent=(String)JOptionPane.showInputDialog(panel,"Select installed CLI","ATOF",JOptionPane.QUESTION_MESSAGE,null,agents,agents[0]);
        if(agent==null)return;
        String model=JOptionPane.showInputDialog(panel,"Enter the explicit supported model ID");
        if(model==null||!model.matches("[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}"))return;
        String[] orders={"AB","BA"};
        String order=(String)JOptionPane.showInputDialog(panel,"AB = OFF then ON; BA = ON then OFF","ATOF",JOptionPane.QUESTION_MESSAGE,null,orders,orders[0]);
        if(order==null)return;
        if(Messages.showYesNoDialog(project,"Run two synthetic requests via your approved CLI account? This may consume quota. No project input is supplied; host policies remain in effect.","ATOF CLI Validation",Messages.getQuestionIcon())!=Messages.YES)return;
        run("diagnostics",()->{
            if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project))throw new IllegalStateException("Project trust changed");
            ManagedRuntime.Install m=ManagedRuntime.ensure(false);
            java.util.List<String> command=new java.util.ArrayList<>();
            command.add(m.python().toString());
            command.addAll(m.packaged()?java.util.List.of("agent-dispatch"):java.util.List.of("-I","-m","atof.agent_dispatch"));
            command.addAll(java.util.List.of("--agent",agent,"--model",model,"--order",order,"--confirm"));
            Path output=Files.createTempFile("atof-validation-", ".json");
            Process process=null;
            try{
                process=new ProcessBuilder(command).directory(new java.io.File(System.getProperty("user.home")))
                    .redirectError(ProcessBuilder.Redirect.DISCARD).redirectOutput(output.toFile()).start();
                if(!process.waitFor(390,java.util.concurrent.TimeUnit.SECONDS)||process.exitValue()!=0||Files.size(output)>65536)
                    throw new IllegalStateException("CLI validation blocked or failed; no automatic retry");
                String result=Files.readString(output);
                com.google.gson.JsonParser.parseString(result).getAsJsonObject();
                com.intellij.openapi.diagnostic.Logger.getInstance(Phase18Actions.class).info("ATOF synthetic CLI comparison: "+result);
                return result;
            }finally{if(process!=null&&process.isAlive())process.destroyForcibly();Files.deleteIfExists(output);}
        });
    }
    private void verify(){
        verification.setText("Verification: running local Phase 13 checks");
        run("verify",()->{
            ManagedRuntime.ensure(false);JsonObject report=UniversalSetup.client().verify();
            String status=report.has("status")?report.get("status").getAsString():"BLOCKED";
            String count=report.has("total_features")?report.get("total_features").getAsString():"unavailable";
            String agents="agent status unavailable";
            try{AtofClient client=UniversalSetup.client();agents=AgentSummary.render(client.universalStatus(),client.agentCapabilities());}catch(Exception ignored){}
            return status+" · "+count+" features · "+agents+" · no paid calls; model consumption and provider usage unverified";
        });
    }
    private void validationReport(){
        run("diagnostics",()->{
            if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project))return "Untrusted project; no validation data read";
            ManagedRuntime.ensure(false);
            JsonObject activity=UniversalSetup.activity(project);
            ControlState current=ControlState.from(UniversalSetup.client().control());
            return "ATOF Status: "+current.label()+" (current effective policy; not historical dispatch)\n"+"Agent Used: Copilot (workspace report; Codex/Claude events in idea.log)\n"+"ATOF native integration (local metadata only)\n"+ActivityNotifications.describe(activity)+
                "\nOriginal/optimized prompt: unavailable through native MCP observation"+
                "\nOptimized user prompt sent: NOT VERIFIED"+
                "\nProvider usage and billed savings: NOT VERIFIED";
        });
    }
    private void diagnostics(){
        run("diagnostics",()->{
            ManagedRuntime.Install install=ManagedRuntime.discover();if(install==null)return "Runtime not installed";
            ManagedRuntime.ensure(false);AtofClient client=UniversalSetup.client();
            JsonObject status=client.runtimeStatus(),live=client.verificationStatus(),universal=client.universalStatus();
            return "Runtime version: "+status.get("version").getAsString()+"\nRuntime ID: "+status.get("id").getAsString()+
                    "\nLoopback port: "+status.get("port").getAsString()+"\nAPI identity: verified"+
                    "\nRegistered MCP clients: "+universal.getAsJsonArray("clients").size()+
                    "\nModel consumption: "+live.get("model_consumption_verified").getAsString()+
                    "\nProvider usage: "+live.get("provider_savings_verified").getAsString();
        });
    }
    private void poll(){
        if(disposed||busy||project.isDisposed()||!panel.isShowing())return;busy=true;
        task=ApplicationManager.getApplication().executeOnPooledThread(()->{
            JsonObject activity=null,agentStatus=null;
            try{
                if(com.intellij.ide.impl.TrustedProjects.isTrusted(project)){
                    ManagedRuntime.ensure(false);activity=UniversalSetup.activity(project);agentStatus=UniversalSetup.status();
                }
            }catch(Exception ignored){}
            JsonObject current=activity,currentAgents=agentStatus;PropertiesComponent settings=PropertiesComponent.getInstance(project);String request="";
            if(!settings.getBoolean(SEEDED,false)){
                if(current!=null&&current.has("latest_outcome")&&current.getAsJsonObject("latest_outcome").has("request_id"))
                    settings.setValue(CURSOR,current.getAsJsonObject("latest_outcome").get("request_id").getAsString());
                settings.setValue(SEEDED,"true");
            }else if(current!=null){request=ActivityNotificationPolicy.freshRequest(current,settings.getValue(CURSOR,""));if(!request.isEmpty())settings.setValue(CURSOR,request);}
            String fresh=request;boolean enabled=settings.getBoolean("atof.notificationsEnabled",true);
            ApplicationManager.getApplication().invokeLater(()->{
                busy=false;if(disposed||project.isDisposed())return;
                if(!fresh.isEmpty()&&enabled&&current!=null)showCandidate(current,fresh);
                if(enabled&&currentAgents!=null)showNewAgentCandidates(currentAgents,settings);
            });
        });
    }
    private void showCandidate(JsonObject activity,String requestId){showCandidate(activity,requestId,"Copilot");}
    private void showCandidate(JsonObject activity,String requestId,String agent){
        var notification=NotificationGroupManager.getInstance().getNotificationGroup("ATOF Activity")
                .createNotification("ATOF · "+agent+" optimization candidate prepared",ActivityNotifications.describe(activity),NotificationType.INFORMATION);
        com.intellij.openapi.diagnostic.Logger.getInstance(Phase18Actions.class).info("ATOF Status: UNVERIFIED_AT_DISPATCH · Agent Used: "+agent+" · "+requestId+" · "+ActivityNotifications.describe(activity)+" · Native prompt dispatch not verified");
        notification.notify(project);
    }
    private void showNewAgentCandidates(JsonObject status,PropertiesComponent settings){
        if(!status.has("clients")||!status.get("clients").isJsonArray()||!status.has("activity")||!status.get("activity").isJsonArray())return;
        java.util.Map<String,String> agents=new java.util.HashMap<>();
        for(var value:status.getAsJsonArray("clients"))if(value.isJsonObject()){
            JsonObject client=value.getAsJsonObject();if(client.has("id")&&client.has("agent"))agents.put(client.get("id").getAsString(),client.get("agent").getAsString());
        }
        java.util.Set<String> seen=new java.util.LinkedHashSet<>();
        String saved=settings.getValue(AGENT_SEEN,"");if(!saved.isBlank())seen.addAll(java.util.List.of(saved.split(",")));
        boolean seeded=settings.getBoolean(AGENT_SEEDED,false);
        for(var value:status.getAsJsonArray("activity"))if(value.isJsonObject()){
            JsonObject event=value.getAsJsonObject();
            if(!event.has("event")||!"candidate_returned".equals(event.get("event").getAsString())||!event.has("request_id")||!event.has("client_id"))continue;
            String requestId=event.get("request_id").getAsString(),agent=agents.get(event.get("client_id").getAsString());
            if(agent==null||requestId.isBlank())continue;
            if(seeded&&!seen.contains(requestId)&&!agent.equals("copilot"))showCandidate(agentCandidate(event),requestId,agent.equals("claude")?"Claude Code":"Codex");
            seen.add(requestId);
        }
        settings.setValue(AGENT_SEEDED,"true");
        while(seen.size()>200)seen.remove(seen.iterator().next());
        settings.setValue(AGENT_SEEN,String.join(",",seen));
    }
    private static JsonObject agentCandidate(JsonObject event){
        JsonObject latest=new JsonObject();
        for(String key:new String[]{"request_id","before_estimate","after_estimate","features"})if(event.has(key))latest.add(key,event.get(key));
        if(event.has("before_estimate")&&event.has("after_estimate")){
            long before=event.get("before_estimate").getAsLong(),after=event.get("after_estimate").getAsLong();
            latest.addProperty("saved_estimate",Math.max(0,before-after));
            if(before>0)latest.addProperty("reduction_pct",Math.round(10000.0*Math.max(0,before-after)/before)/100.0);
        }
        JsonObject result=new JsonObject();result.add("latest_candidate",latest);return result;
    }
    @Override public void dispose(){disposed=true;timer.stop();Future<?> current=task;if(current!=null)current.cancel(true);}
}
