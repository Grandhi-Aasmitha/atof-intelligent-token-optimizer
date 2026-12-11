package dev.atof;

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

/** Lightweight IDE controls and validation status; no dashboard launch. */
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
        JButton refresh=new JButton("Refresh"),toggle=new JButton("Optimization"),connect=new JButton("Connect Copilot");
        JLabel title=new JLabel("ATOF · Token Optimization");title.setFont(title.getFont().deriveFont(Font.BOLD));
        JLabel agent=new JLabel("GitHub Copilot");
        for(JComponent item:new JComponent[]{title,agent,runtime,state,note,agents,outcome,candidate,features,activityMetrics,verification,toggle,connect,guidance,remove,refresh}){item.setAlignmentX(Component.LEFT_ALIGNMENT);panel.add(item);panel.add(Box.createVerticalStrut(8));}
        class Control {
            boolean busy=false, disposed=false, restorationChecked=false;Boolean active=null;String lastStatus="";
            void load(Boolean enabled){
                if(busy||disposed||project.isDisposed())return;
                busy=true;toggle.setEnabled(false);refresh.setEnabled(false);
                ApplicationManager.getApplication().executeOnPooledThread(()->{
                    JsonObject result=null,activity=null,agentStatus=null,capabilities=null;String connection="Copilot: not registered / unavailable",runtimeText="Runtime unavailable";
                    if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project)){
                        ApplicationManager.getApplication().invokeLater(()->{if(!disposed&&!project.isDisposed()){busy=false;refresh.setEnabled(true);runtime.setText("Project is untrusted; ATOF did not connect");note.setText("Copilot integration unavailable");state.setText("Service offline");toggle.setText("Optimization unavailable");}});
                        return;
                    }
                    try{
                        ManagedRuntime.Install install=ManagedRuntime.discover();
                        if(install==null)throw new IllegalStateException("Runtime not installed · choose Start or Resume Runtime");
                        ManagedRuntime.Install healthy=ManagedRuntime.ensure(false);
                        AtofClient client=new AtofClient(new LocalTransport(healthy.origin()));
                        JsonObject s=client.runtimeStatus();ManagedRuntime.validateService(s,healthy);
                        runtimeText="Runtime "+s.get("version").getAsString()+" · port "+healthy.port();
                        result=enabled==null?client.control():ControlState.change(client,enabled);
                        agentStatus=client.universalStatus();
                        capabilities=client.agentCapabilities();
                        String id=com.intellij.ide.util.PropertiesComponent.getInstance(project).getValue("atof.universal.client","");
                        if(!restorationChecked){restorationChecked=true;String restored=UniversalSetup.restore(project);if(restored!=null){id=restored;com.intellij.ide.util.PropertiesComponent.getInstance(project).setValue("atof.universal.client",restored);}}
                        activity=UniversalSetup.activity(project);
                        connection=CopilotActivity.connection(activity);
                    }catch(Exception error){if(result==null)runtimeText=error.getMessage()==null?"Runtime or policy unavailable":error.getMessage();}
                    JsonObject data=result,metrics=activity,registeredAgents=agentStatus,agentCapabilities=capabilities;String connectionState=connection,installedRuntime=runtimeText;
                    ApplicationManager.getApplication().invokeLater(()->{
                        if(disposed||project.isDisposed())return;
                        busy=false;refresh.setEnabled(true);note.setText(connectionState);runtime.setText(installedRuntime);agents.setText(AgentSummary.render(registeredAgents,agentCapabilities));
                        outcome.setText(CopilotActivity.outcome(metrics));candidate.setText(CopilotActivity.candidate(metrics));features.setText(CopilotActivity.features(metrics));
                        activityMetrics.setText(ActivitySummary.metrics(metrics));
                        ControlState effective=ControlState.from(data);
                        active=effective.locked()?null:effective.enabled();
                        state.setText("ATOF "+effective.label()+" · "+effective.reason());
                        toggle.setText(active==null?"Optimization unavailable":active?"Turn OFF":"Turn ON");
                        toggle.setEnabled(active!=null);
                        String statusLine="ATOF Status: "+effective.label()+" · "+effective.reason()+" · "+installedRuntime;
                        if(!statusLine.equals(lastStatus)){lastStatus=statusLine;com.intellij.openapi.diagnostic.Logger.getInstance(AtofToolWindowFactory.class).info(statusLine);}

                    });
                });
            }
        }
        Control control=new Control();
        Phase18Actions phase18=new Phase18Actions(project,panel,()->control.load(null),verification);phase18.install();
        toggle.addActionListener(e->{if(control.active!=null)control.load(!control.active);});
        refresh.addActionListener(e->control.load(null));
        connect.addActionListener(e->UniversalSetup.connect(project,panel,()->control.load(null)));
        guidance.addActionListener(e->UniversalSetup.guidance(project,panel,()->control.load(null),true));
        remove.addActionListener(e->UniversalSetup.guidance(project,panel,()->control.load(null),false));
        Timer timer=new Timer(10000,e->{if(panel.isShowing())control.load(null);});timer.start();
        Content content=ContentFactory.getInstance().createContent(panel,"",false);
        content.setDisposer(()->{control.disposed=true;timer.stop();phase18.dispose();});
        toolWindow.getContentManager().addContent(content);control.load(null);
    }
}
