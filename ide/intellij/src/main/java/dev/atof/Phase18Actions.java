package dev.atof;

import com.google.gson.JsonObject;
import com.intellij.ide.BrowserUtil;
import com.intellij.ide.util.PropertiesComponent;
import com.intellij.notification.NotificationAction;
import com.intellij.notification.NotificationGroupManager;
import com.intellij.notification.NotificationType;
import com.intellij.openapi.Disposable;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;
import javax.swing.*;
import java.awt.*;
import java.util.concurrent.Future;

/** Background actions and project-scoped activity polling for the IntelliJ Control Center. */
final class Phase18Actions implements Disposable {
    @FunctionalInterface private interface Operation {String run() throws Exception;}
    private static final String CURSOR="atof.intellij.notification.cursor";
    private static final String SEEDED="atof.intellij.notification.seeded";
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
        add("Verify ATOF",this::verify);
        add("View Diagnostics",this::diagnostics);
        add("Disconnect Copilot",()->UniversalSetup.disconnect(project,panel,refresh));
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
    private void startRuntime(){
        run("start",()->{
            ManagedRuntime.Install install;
            try{install=ManagedRuntime.discover();}catch(Exception e){return "Runtime manifest is invalid · repair Team Edition";}
            if(install==null)return "Runtime not installed · install Team Edition runtime";
            try{ManagedRuntime.ensure(true);return "Runtime connected · ID "+install.id()+" · port "+install.port();}
            catch(Exception e){return "Runtime could not start · "+e.getMessage();}
        });
    }
    private void verify(){
        verification.setText("Verification: running local Phase 13 checks");
        run("verify",()->{
            ManagedRuntime.ensure(false);JsonObject report=UniversalSetup.client().verify();
            String status=report.has("status")?report.get("status").getAsString():"BLOCKED";
            String count=report.has("total_features")?report.get("total_features").getAsString():"unavailable";
            return status+" · "+count+" features · no paid calls; live Copilot use unverified";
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
            JsonObject activity=null;
            try{
                if(com.intellij.ide.impl.TrustedProjects.isTrusted(project)){
                    ManagedRuntime.ensure(false);activity=UniversalSetup.activity(project);
                }
            }catch(Exception ignored){}
            JsonObject current=activity;PropertiesComponent settings=PropertiesComponent.getInstance(project);String request="";
            if(!settings.getBoolean(SEEDED,false)){
                if(current!=null&&current.has("latest_outcome")&&current.getAsJsonObject("latest_outcome").has("request_id"))
                    settings.setValue(CURSOR,current.getAsJsonObject("latest_outcome").get("request_id").getAsString());
                settings.setValue(SEEDED,"true");
            }else if(current!=null){request=ActivityNotificationPolicy.freshRequest(current,settings.getValue(CURSOR,""));if(!request.isEmpty())settings.setValue(CURSOR,request);}
            String fresh=request;boolean enabled=settings.getBoolean("atof.notificationsEnabled",true);
            ApplicationManager.getApplication().invokeLater(()->{
                busy=false;if(disposed||project.isDisposed())return;
                if(!fresh.isEmpty()&&enabled&&current!=null)showCandidate(current,fresh);
            });
        });
    }
    private void showCandidate(JsonObject activity,String requestId){
        var notification=NotificationGroupManager.getInstance().getNotificationGroup("ATOF Activity")
                .createNotification("ATOF · Optimization candidate prepared",ActivityNotifications.describe(activity),NotificationType.INFORMATION);
        notification.addAction(NotificationAction.createSimpleExpiring("View report",()->
                ApplicationManager.getApplication().executeOnPooledThread(()->{
                    try{String report=UniversalSetup.client().dashboard()+"?request_id="+java.net.URLEncoder.encode(requestId,java.nio.charset.StandardCharsets.UTF_8);
                        ApplicationManager.getApplication().invokeLater(()->BrowserUtil.browse(report));}catch(Exception ignored){}
                })));
        notification.notify(project);
    }
    @Override public void dispose(){disposed=true;timer.stop();Future<?> current=task;if(current!=null)current.cancel(true);}
}
