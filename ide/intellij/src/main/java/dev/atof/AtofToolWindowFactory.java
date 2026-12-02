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
        JPanel panel=new JPanel(new GridLayout(0,1,6,6));
        JLabel state=new JLabel("ATOF: checking local service");
        JLabel note=new JLabel("AI connection: unverified");
        JButton refresh=new JButton("Refresh"),on=new JButton("ON"),off=new JButton("OFF"),dashboard=new JButton("Open Control Center"),connect=new JButton("Connect Copilot (One-Time Setup)"),universal=new JButton("Open Universal Center");
        panel.add(state);panel.add(note);panel.add(connect);panel.add(on);panel.add(off);panel.add(refresh);panel.add(dashboard);panel.add(universal);
        class Control {
            boolean busy=false, disposed=false;
            void load(Boolean enabled){
                if(busy||disposed||project.isDisposed())return;
                busy=true;on.setEnabled(false);off.setEnabled(false);refresh.setEnabled(false);
                ApplicationManager.getApplication().executeOnPooledThread(()->{
                    JsonObject result=null;String connection="Universal: not registered or unavailable";
                    try{AtofClient client=UniversalSetup.client();result=enabled==null?client.control():client.enabled(enabled);
                        String id=com.intellij.ide.util.PropertiesComponent.getInstance(project).getValue("atof.universal.client","");
                        JsonObject info=UniversalSetup.status();boolean registered=false,discovered=false;String latest=null;
                        for(var item:info.getAsJsonArray("clients"))if(id.equals(item.getAsJsonObject().get("id").getAsString()))registered=true;
                        for(var item:info.getAsJsonArray("activity")){var a=item.getAsJsonObject();if(id.equals(a.get("client_id").getAsString())){String event=a.get("event").getAsString();if(latest==null)latest=event;if(event.equals("tools_list"))discovered=true;}}
                        if(registered)connection="Universal: "+(discovered?"tools discovered":"registered; awaiting discovery")+(latest==null?"":" / "+latest);
                    }catch(Exception ignored){}
                    JsonObject data=result;String connectionState=connection;
                    ApplicationManager.getApplication().invokeLater(()->{
                        if(disposed||project.isDisposed())return;
                        busy=false;refresh.setEnabled(true);note.setText(connectionState);
                        if(data==null||!data.get("available").getAsBoolean()){
                            state.setText("ATOF unavailable — start local service");return;
                        }
                        boolean active=data.getAsJsonObject("settings").get("enabled").getAsBoolean();
                        state.setText("ATOF: "+(active?"ON":"OFF"));on.setEnabled(!active);off.setEnabled(active);
                    });
                });
            }
        }
        Control control=new Control();
        on.addActionListener(e->control.load(true));off.addActionListener(e->control.load(false));
        refresh.addActionListener(e->control.load(null));
        dashboard.addActionListener(e->{try{BrowserUtil.browse(UniversalSetup.client().dashboard().toString());}
            catch(Exception ignored){state.setText("Invalid local ATOF URL");}});
        connect.addActionListener(e->UniversalSetup.connect(project,panel,()->control.load(null)));
        universal.addActionListener(e->{try{BrowserUtil.browse(UniversalSetup.dashboard().toString());}catch(Exception ignored){state.setText("Invalid local ATOF URL");}});
        Timer timer=new Timer(10000,e->{if(panel.isShowing())control.load(null);});timer.start();
        Content content=ContentFactory.getInstance().createContent(panel,"",false);
        content.setDisposer(()->{control.disposed=true;timer.stop();});
        toolWindow.getContentManager().addContent(content);control.load(null);
    }
}
