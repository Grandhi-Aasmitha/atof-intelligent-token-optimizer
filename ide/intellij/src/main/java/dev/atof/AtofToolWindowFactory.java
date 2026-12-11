package dev.atof;

import com.intellij.ide.BrowserUtil;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.wm.ToolWindow;
import com.intellij.openapi.wm.ToolWindowFactory;
import com.intellij.ui.content.Content;
import com.intellij.ui.content.ContentFactory;
import com.google.gson.JsonObject;
import org.jetbrains.annotations.NotNull;
import javax.swing.*;
import java.awt.*;

/** Control shortcuts only. Reporting remains in the single web dashboard. */
public final class AtofToolWindowFactory implements ToolWindowFactory {
    @Override public void createToolWindowContent(@NotNull Project project,@NotNull ToolWindow toolWindow){
        JPanel panel=new JPanel();panel.setLayout(new BoxLayout(panel,BoxLayout.Y_AXIS));panel.setBorder(BorderFactory.createEmptyBorder(14,12,14,12));
        JLabel state=new JLabel("ATOF: checking local service");
        JLabel note=new JLabel("AI connection: unverified");
        JLabel agents=new JLabel("Agents: checking registrations");
        JLabel runtime=new JLabel("Runtime version: checking");
        JLabel verification=new JLabel("Verification: not run");
        JLabel activityMetrics=new JLabel("Estimates, timestamp, delivery, fidelity: unavailable");
        JLabel outcome=new JLabel("No retrieval observed"),candidate=new JLabel("Last reducing candidate: —"),features=new JLabel("Features: —");
        JButton guidance=new JButton("Enable automatic retrieval"),remove=new JButton("Remove retrieval guidance");
        JButton refresh=new JButton("Refresh"),toggle=new JButton("Optimization"),dashboard=new JButton("Open Dashboard"),teamReporting=new JButton("Team Reporting"),connect=new JButton("Connect Copilot");
        JLabel title=new JLabel("ATOF · Token Optimization");title.setFont(title.getFont().deriveFont(Font.BOLD));
        JLabel agent=new JLabel("GitHub Copilot");
        for(JComponent item:new JComponent[]{title,agent,runtime,state,note,agents,outcome,candidate,features,activityMetrics,verification,toggle,connect,guidance,remove,dashboard,teamReporting,refresh}){item.setAlignmentX(Component.LEFT_ALIGNMENT);panel.add(item);panel.add(Box.createVerticalStrut(8));}
        class Control {
            boolean busy=false, disposed=false, restorationChecked=false;Boolean active=null;
            void load(Boolean enabled){
                if(busy||disposed||project.isDisposed())return;
                busy=true;toggle.setEnabled(false);refresh.setEnabled(false);
                ApplicationManager.getApplication().executeOnPooledThread(()->{
                    JsonObject result=null,activity=null,agentStatus=null,capabilities=null;String connection="Copilot: not registered / unavailable",runtimeText="Runtime unavailable";
                    if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project)){
                        ApplicationManager.getApplication().invokeLater(()->{if(!disposed&&!project.isDisposed()){busy=false;refresh.setEnabled(true);runtime.setText("Project is untrusted; ATOF did not connect");note.setText("Copilot integration unavailable");state.setText("Service offline");toggle.setText("Optimization unavailable");}});
                        return;
                    }
                    try{if(com.intellij.ide.impl.TrustedProjects.isTrusted(project)){ManagedRuntime.Install install=ManagedRuntime.discover();if(install!=null&&"INCOMPLETE".equals(install.state()))runtimeText="Runtime incomplete · choose Start or Resume Runtime to repair";else if(install!=null&&"SUSPENDED".equals(install.state()))runtimeText="Runtime suspended · choose Start or Resume Runtime";else if(install!=null){ManagedRuntime.Install healthy=ManagedRuntime.ensure(false);JsonObject s=UniversalSetup.client().runtimeStatus();ManagedRuntime.validateService(s,healthy);runtimeText="Runtime "+s.get("version").getAsString()+" · port "+healthy.port();}else runtimeText="Runtime not installed · choose Start or Resume Runtime";}AtofClient client=UniversalSetup.client();result=enabled==null?client.control():client.enabled(enabled);
                        agentStatus=client.universalStatus();
                        capabilities=client.agentCapabilities();
                        String id=com.intellij.ide.util.PropertiesComponent.getInstance(project).getValue("atof.universal.client","");
                        if(!restorationChecked){restorationChecked=true;String restored=UniversalSetup.restore(project);if(restored!=null){id=restored;com.intellij.ide.util.PropertiesComponent.getInstance(project).setValue("atof.universal.client",restored);}}
                        activity=UniversalSetup.activity(project);
                        connection=CopilotActivity.connection(activity);
                    }catch(Exception ignored){}
                    JsonObject data=result,metrics=activity,registeredAgents=agentStatus,agentCapabilities=capabilities;String connectionState=connection,installedRuntime=runtimeText;
                    ApplicationManager.getApplication().invokeLater(()->{
                        if(disposed||project.isDisposed())return;
                        busy=false;refresh.setEnabled(true);note.setText(connectionState);runtime.setText(installedRuntime);agents.setText(AgentSummary.render(registeredAgents,agentCapabilities));
                        outcome.setText(CopilotActivity.outcome(metrics));candidate.setText(CopilotActivity.candidate(metrics));features.setText(CopilotActivity.features(metrics));
                        activityMetrics.setText(ActivitySummary.metrics(metrics));
                        if(data==null||!data.has("available")||!data.get("available").getAsBoolean()){
                            active=null;toggle.setText("Optimization unavailable");state.setText("Service offline");return;
                        }
                        active=data.getAsJsonObject("settings").get("enabled").getAsBoolean();
                        state.setText("Service running · "+(active?"ON":"OFF"));toggle.setText(active?"Turn OFF":"Turn ON");toggle.setEnabled(true);
                    });
                });
            }
        }
        Control control=new Control();
        Phase18Actions phase18=new Phase18Actions(project,panel,()->control.load(null),verification);phase18.install();
        toggle.addActionListener(e->{if(control.active!=null)control.load(!control.active);});
        refresh.addActionListener(e->control.load(null));
        dashboard.addActionListener(e->ApplicationManager.getApplication().executeOnPooledThread(()->{
            try{String url=UniversalSetup.client().dashboard().toString();ApplicationManager.getApplication().invokeLater(()->{if(!control.disposed&&!project.isDisposed())BrowserUtil.browse(url);});}
            catch(Exception ignored){ApplicationManager.getApplication().invokeLater(()->{if(!control.disposed&&!project.isDisposed())state.setText("Runtime unavailable");});}
        }));
        teamReporting.addActionListener(e->ApplicationManager.getApplication().executeOnPooledThread(()->{
            try{String url=UniversalSetup.client().dashboard().resolve("/dashboard#team-reporting").toString();ApplicationManager.getApplication().invokeLater(()->{if(!control.disposed&&!project.isDisposed())BrowserUtil.browse(url);});}
            catch(Exception ignored){ApplicationManager.getApplication().invokeLater(()->{if(!control.disposed&&!project.isDisposed())state.setText("Runtime unavailable");});}
        }));
        connect.addActionListener(e->UniversalSetup.connect(project,panel,()->control.load(null)));
        guidance.addActionListener(e->UniversalSetup.guidance(project,panel,()->control.load(null),true));
        remove.addActionListener(e->UniversalSetup.guidance(project,panel,()->control.load(null),false));
        Timer timer=new Timer(10000,e->{if(panel.isShowing())control.load(null);});timer.start();
        Content content=ContentFactory.getInstance().createContent(panel,"",false);
        content.setDisposer(()->{control.disposed=true;timer.stop();phase18.dispose();});
        toolWindow.getContentManager().addContent(content);control.load(null);
    }
}
