package dev.atof;

import com.intellij.ide.BrowserUtil;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.util.Disposer;
import com.intellij.openapi.wm.CustomStatusBarWidget;
import com.intellij.openapi.wm.StatusBar;
import com.intellij.openapi.wm.StatusBarWidget;
import com.intellij.openapi.wm.StatusBarWidgetFactory;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.jetbrains.annotations.NotNull;
import javax.swing.*;
import java.awt.*;
import java.util.Locale;
import java.util.Map;

/** Small, theme-native status widget; all counts come from the common service. */
public final class UsageWidgetFactory implements StatusBarWidgetFactory {
    private static final String ID="ATOF.Usage";
    @Override public @NotNull String getId(){return ID;}
    @Override public @NotNull String getDisplayName(){return "ATOF usage";}
    @Override public boolean isAvailable(@NotNull Project project){return !project.isDisposed();}
    @Override public @NotNull StatusBarWidget createWidget(@NotNull Project project){return new Widget(project);}
    @Override public void disposeWidget(@NotNull StatusBarWidget widget){Disposer.dispose(widget);}
    @Override public boolean canBeEnabledOn(@NotNull StatusBar statusBar){return true;}

    static String count(JsonObject data,String key){
        try{var value=data.get(key);if(value==null||value.isJsonNull()||!value.isJsonPrimitive()||!value.getAsJsonPrimitive().isNumber())return "—";
            long n=value.getAsBigDecimal().longValueExact();return n>=0?String.format(Locale.US,"%,d",n):"—";
        }catch(Exception e){return "—";}
    }
    static String pct(JsonObject data,String key){
        try{var value=data.get(key);if(value==null||value.isJsonNull()||!value.getAsJsonPrimitive().isNumber())return "—";
            double n=value.getAsDouble();return Double.isFinite(n)&&n>=0&&n<=100?String.format(Locale.US,"%.1f%%",n):"—";
        }catch(Exception e){return "—";}
    }
    static JsonObject object(JsonObject d,String k){
        return d!=null&&d.has(k)&&d.get(k).isJsonObject()?d.getAsJsonObject(k):new JsonObject();
    }
    private static final class Widget implements CustomStatusBarWidget {
        private final Project project;
        private final JButton trigger=new JButton("ATOF");
        private final Timer timer;
        private Boolean enabled=null;
        private JsonObject usage=null,activity=null;
        private boolean busy=false,disposed=false;
        private JPopupMenu popup;
        Widget(Project project){
            this.project=project;
            trigger.setBorder(BorderFactory.createEmptyBorder(0,6,0,6));trigger.setContentAreaFilled(false);
            trigger.setFocusable(true);trigger.setToolTipText("ATOF usage · click to open");
            trigger.addActionListener(e->showPopup());
            timer=new Timer(10000,e->refresh(null));
        }
        @Override public @NotNull String ID(){return ID;}
        @Override public @NotNull JComponent getComponent(){return trigger;}
        @Override public void install(@NotNull StatusBar bar){timer.start();refresh(null);}
        @Override public void dispose(){disposed=true;timer.stop();if(popup!=null)popup.setVisible(false);}
        private void refresh(Boolean set){
            if(disposed||busy||project.isDisposed())return;
            busy=true;
            ApplicationManager.getApplication().executeOnPooledThread(()->{
                Boolean on=null;JsonObject data=null,clientActivity=null;
                try{
                    if(com.intellij.ide.impl.TrustedProjects.isTrusted(project))ManagedRuntime.ensure(false);
                    AtofClient client=UniversalSetup.client();
                    var state=set==null?client.control():client.enabled(set);
                    if(state.get("available").getAsBoolean())on=state.getAsJsonObject("settings").get("enabled").getAsBoolean();
                    data=JsonParser.parseString(new LocalTransport(UniversalSetup.origin()).request("/v1/universal/usage","GET",null,Map.of())).getAsJsonObject();
                    if(!"retained_universal_mcp_context_estimate".equals(data.get("measurement").getAsString()))data=null;
                    clientActivity=UniversalSetup.activity(project);
                }catch(Exception ignored){}
                Boolean result=on;JsonObject metrics=data,scoped=clientActivity;
                ApplicationManager.getApplication().invokeLater(()->{
                    if(disposed||project.isDisposed())return;
                    busy=false;enabled=result;usage=metrics;activity=scoped;
                    trigger.setText(enabled==null?"ATOF · offline":enabled?"ATOF · ON":"ATOF · OFF");
                    if(popup!=null&&popup.isVisible())renderPopup();
                });
            });
        }
        private void showPopup(){
            if(disposed||!trigger.isShowing())return;
            if(popup!=null&&popup.isVisible()){popup.setVisible(false);return;}
            popup=new JPopupMenu();renderPopup();
            popup.show(trigger,Math.min(0,trigger.getWidth()-popup.getPreferredSize().width),-popup.getPreferredSize().height);
            refresh(null);
        }
        private void addRow(JPanel body,String name,String value){
            JPanel row=new JPanel(new BorderLayout(24,0));row.setOpaque(false);
            row.add(new JLabel(name),BorderLayout.WEST);
            JLabel label=new JLabel(value);label.setFont(label.getFont().deriveFont(Font.BOLD));row.add(label,BorderLayout.EAST);
            row.setAlignmentX(Component.LEFT_ALIGNMENT);body.add(row);body.add(Box.createVerticalStrut(8));
        }
        private void renderPopup(){
            if(popup==null)return;
            popup.removeAll();
            JPanel panel=new JPanel();panel.setLayout(new BoxLayout(panel,BoxLayout.Y_AXIS));
            panel.setBorder(BorderFactory.createEmptyBorder(12,14,10,14));
            JLabel title=new JLabel("ATOF · Token Optimization");title.setFont(title.getFont().deriveFont(Font.BOLD));
            panel.add(title);panel.add(Box.createVerticalStrut(5));
            panel.add(new JLabel("GitHub Copilot · "+(enabled==null?"Service unavailable":enabled?"ON":"OFF")));
            panel.add(Box.createVerticalStrut(10));panel.add(new JSeparator());panel.add(Box.createVerticalStrut(10));
            JsonObject windows=object(usage,"windows"),latest=object(usage,"latest");
            addRow(panel,"5-hour estimated savings",count(object(windows,"five_hours"),"saved"));
            addRow(panel,"7-day estimated savings",count(object(windows,"seven_days"),"saved"));
            addRow(panel,"Latest context",latest.size()==0?"—":count(latest,"before")+" → "+count(latest,"after"));
            addRow(panel,"Latest reduction",pct(latest,"reduction_pct"));
            panel.add(new JLabel("All clients · retained MCP estimates"));
            panel.add(Box.createVerticalStrut(6));
            panel.add(new JLabel(CopilotActivity.connection(activity)));
            panel.add(new JLabel(CopilotActivity.outcome(activity)));
            panel.add(new JLabel(CopilotActivity.candidate(activity)));
            panel.add(new JLabel(CopilotActivity.features(activity)));
            panel.add(new JLabel("Provider limits / credits not available"));
            panel.add(Box.createVerticalStrut(8));panel.add(new JSeparator());panel.add(Box.createVerticalStrut(6));
            JButton manage=new JButton("Manage usage");manage.addActionListener(e->{popup.setVisible(false);try{BrowserUtil.browse(UniversalSetup.client().dashboard().toString());}catch(Exception ignored){}});
            JButton connect=new JButton("Connect Copilot");connect.addActionListener(e->{popup.setVisible(false);UniversalSetup.connect(project,trigger,()->refresh(null));});
            JButton toggle=new JButton(enabled==null?"Optimization unavailable":enabled?"Turn OFF":"Turn ON");toggle.setEnabled(enabled!=null&&!busy);
            toggle.addActionListener(e->{popup.setVisible(false);if(enabled!=null)refresh(!enabled);});
            JButton guidance=new JButton("Enable automatic retrieval");guidance.addActionListener(e->{popup.setVisible(false);UniversalSetup.guidance(project,trigger,()->refresh(null),true);});
            for(JButton button:new JButton[]{manage,connect,guidance,toggle}){button.setAlignmentX(Component.LEFT_ALIGNMENT);panel.add(button);}
            popup.add(panel);popup.pack();
        }
    }
}
