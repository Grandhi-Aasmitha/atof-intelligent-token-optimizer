package dev.atof;

import com.intellij.openapi.wm.ToolWindowManager;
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
        private String policyLabel="UNAVAILABLE";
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
                Boolean on=null;String label="UNAVAILABLE";JsonObject data=null,clientActivity=null;
                try{
                    if(!com.intellij.ide.impl.TrustedProjects.isTrusted(project))throw new IllegalStateException("Untrusted project");
                    ManagedRuntime.ensure(false);
                    AtofClient client=UniversalSetup.client();
                    var state=set==null?client.control():ControlState.change(client,set);
                    ControlState control=ControlState.from(state);label=control.label();
                    if(!control.locked())on=control.enabled();
                    data=JsonParser.parseString(new LocalTransport(UniversalSetup.origin()).request("/v1/universal/usage","GET",null,Map.of())).getAsJsonObject();
                    if(!"retained_universal_mcp_context_estimate".equals(data.get("measurement").getAsString()))data=null;
                    clientActivity=UniversalSetup.activity(project);
                }catch(Exception ignored){}
                Boolean result=on;String confirmedLabel=label;JsonObject metrics=data,scoped=clientActivity;
                ApplicationManager.getApplication().invokeLater(()->{
                    if(disposed||project.isDisposed())return;
                    busy=false;enabled=result;policyLabel=confirmedLabel;usage=metrics;activity=scoped;
                    trigger.setText("ATOF · "+policyLabel);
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
        static Long validCount(JsonObject value,String key){
            try{
                var v=value.get(key);
                if(v==null||!v.isJsonPrimitive()||!v.getAsJsonPrimitive().isNumber())return null;
                long n=v.getAsBigDecimal().longValueExact();
                return n>=0&&n<=9007199254740991L?n:null;
            }catch(Exception ignored){return null;}
        }
        private void renderPopup(){
            if(popup==null)return;
            popup.removeAll();
            JPanel panel=new JPanel();panel.setLayout(new BoxLayout(panel,BoxLayout.Y_AXIS));
            panel.setBorder(BorderFactory.createEmptyBorder(12,14,10,14));
            JLabel title=new JLabel("ATOF · Token Optimization");title.setFont(title.getFont().deriveFont(Font.BOLD));
            panel.add(title);panel.add(Box.createVerticalStrut(5));
            panel.add(new JLabel("Optimization: "+policyLabel));
            panel.add(Box.createVerticalStrut(8));
            JButton toggle=new JButton(enabled==null?"Optimization unavailable":enabled?"Turn OFF":"Turn ON");
            toggle.setEnabled(enabled!=null&&!busy);
            toggle.addActionListener(e->{popup.setVisible(false);if(enabled!=null)refresh(!enabled);});
            toggle.setAlignmentX(Component.LEFT_ALIGNMENT);panel.add(toggle);
            panel.add(Box.createVerticalStrut(10));panel.add(new JSeparator());panel.add(Box.createVerticalStrut(10));
            JsonObject windows=object(usage,"windows"),latest=object(usage,"latest");
            Long before=validCount(latest,"before"),after=validCount(latest,"after");
            boolean valid=before!=null&&after!=null&&after<=before;
            Long saved=valid?before-after:null;
            Double percent=valid&&before>0?saved.doubleValue()/before*100:null;
            JLabel reduction=new JLabel(percent==null?"—":String.format(Locale.US,"%.1f%% reduced",percent));
            reduction.setFont(reduction.getFont().deriveFont(Font.BOLD,22f));
            reduction.setAlignmentX(Component.LEFT_ALIGNMENT);panel.add(reduction);
            if(percent!=null){
                JProgressBar bar=new JProgressBar(0,1000);bar.setValue((int)Math.round(percent*10));
                bar.setAlignmentX(Component.LEFT_ALIGNMENT);bar.setMaximumSize(new Dimension(360,8));panel.add(bar);
            }
            panel.add(Box.createVerticalStrut(10));
            addRow(panel,"Original tokens (before ATOF)",valid?String.format(Locale.US,"%,d tokens",before):"—");
            addRow(panel,"Optimized tokens (after ATOF)",valid?String.format(Locale.US,"%,d tokens",after):"—");
            addRow(panel,"Estimated tokens reduced",valid?String.format(Locale.US,"%,d",saved):"—");
            addRow(panel,"Last 5 hours (retained)",count(object(windows,"five_hours"),"saved"));
            addRow(panel,"Last 24 hours (retained)",count(object(windows,"one_day"),"saved"));
            addRow(panel,"Last 7 days (retained)",count(object(windows,"seven_days"),"saved"));
            addRow(panel,"Last 30 days (retained)",count(object(windows,"thirty_days"),"saved"));
            panel.add(new JLabel("All clients · up to 2,000 retained events"));
            panel.add(new JLabel("Provider savings and model use unverified"));
            panel.add(new JLabel("Window totals may be partial; retained while OFF"));
            panel.add(Box.createVerticalStrut(8));panel.add(new JSeparator());panel.add(Box.createVerticalStrut(6));
            JButton controls=new JButton("Open ATOF controls / validation");
            controls.addActionListener(e->{popup.setVisible(false);var window=ToolWindowManager.getInstance(project).getToolWindow("ATOF");if(window!=null)window.activate(null);});
            controls.setAlignmentX(Component.LEFT_ALIGNMENT);panel.add(controls);
            popup.add(panel);popup.pack();
        }
    }
}
