package dev.atof;

import com.intellij.ide.impl.TrustedProjects;
import com.intellij.ide.util.PropertiesComponent;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.project.Project;
import com.google.gson.JsonParser;
import javax.swing.*;
import java.awt.*;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.concurrent.TimeUnit;

/** A UI-only adapter. The approved Python installation handles all registration. */
final class UniversalSetup {
    static String origin(){
        var managed=ManagedRuntime.discover();
        if(managed==null)throw new IllegalStateException("Install the ATOF Team Edition runtime first");
        return managed.origin();
    }
    static AtofClient client(){return new AtofClient(new LocalTransport(origin()));}
    static com.google.gson.JsonObject status() throws Exception {
        return JsonParser.parseString(new LocalTransport(origin()).request("/v1/universal/status","GET",null,java.util.Map.of())).getAsJsonObject();
    }
    static com.google.gson.JsonObject activity(Project project) throws Exception {
        if(project.isDisposed()||!TrustedProjects.isTrusted(project)||!copilotDetected())return null;
        String id=PropertiesComponent.getInstance(project).getValue("atof.universal.client","");
        if(!id.matches("intellij-[0-9a-f]{16}"))return null;
        var data=JsonParser.parseString(new LocalTransport(origin()).request("/v1/universal/clients/"+id+"/activity","GET",null,java.util.Map.of())).getAsJsonObject();
        if(!id.equals(data.get("client_id").getAsString())||!"intellij".equals(data.get("ide").getAsString()))return null;
        return data;
    }
    private static File rememberedConfig(Project project){
        String saved=PropertiesComponent.getInstance(project).getValue("atof.universal.config","");
        if(saved.isBlank())return null;
        File file=new File(saved);
        return file.isAbsolute()&&file.isFile()&&file.getName().equals("mcp.json")?file:null;
    }
    static void guidance(Project project,JComponent parent,Runnable refresh,boolean enable){
        if(project.isDisposed()||!TrustedProjects.isTrusted(project)||project.getBasePath()==null)return;
        if(enable&&!copilotDetected()){JOptionPane.showMessageDialog(parent,"Install GitHub Copilot and connect it to ATOF first.");return;}
        ManagedRuntime.Install m;
        try{m=ManagedRuntime.discover();}catch(Exception e){JOptionPane.showMessageDialog(parent,"Repair the managed runtime.");return;}
        if(m==null){JOptionPane.showMessageDialog(parent,"Install the managed ATOF runtime 0.14.0 first.");return;}
        String message=enable?
                "Enable automatic retrieval guidance in normal Copilot Agent chats? ATOF will append a small, generic instruction block to this project's .github/copilot-instructions.md. Existing instructions are preserved. This file can affect other Copilot clients and may be committed; review team policy before enabling. Copilot still chooses tools and requests approvals.":
                "Remove only the exact ATOF retrieval instruction block from .github/copilot-instructions.md? Existing instructions will be preserved. If the block was edited, remove it manually.";
        if(JOptionPane.showConfirmDialog(parent,message,enable?"Enable automatic retrieval":"Remove retrieval guidance",JOptionPane.OK_CANCEL_OPTION)!=JOptionPane.OK_OPTION)return;
        File saved=rememberedConfig(project);
        String base=project.getBasePath();
        ApplicationManager.getApplication().executeOnPooledThread(()->{
            String outcome="ATOF guidance unavailable. Check project registration, runtime version and existing instructions.";
            try{
                if(project.isDisposed()||!TrustedProjects.isTrusted(project))return;
                if(enable)ManagedRuntime.ensure(false);
                Path root=Path.of(base).toRealPath();
                ArrayList<String> cmd=runtimeCommand(m,"guidance");
                cmd.addAll(java.util.List.of("--workspace",root.toString(),"--mode",enable?"enable":"disable","--port",Integer.toString(m.port()),"--confirm"));
                if(saved!=null){cmd.add("--config");cmd.add(saved.getAbsolutePath());}
                Process proc=new ProcessBuilder(cmd).directory(new File(System.getProperty("user.home"))).redirectErrorStream(true).start();
                try{
                    if(!proc.waitFor(25,TimeUnit.SECONDS))throw new IllegalStateException();
                    byte[] bytes=proc.getInputStream().readNBytes(16385);
                    if(proc.exitValue()!=0||bytes.length>16384)throw new IllegalStateException();
                    var data=JsonParser.parseString(new String(bytes,StandardCharsets.UTF_8)).getAsJsonObject();
                    if(enable&&"configured".equals(data.get("state").getAsString()))outcome="ATOF retrieval guidance enabled. Start a new normal Copilot Agent session and approve the MCP tools. Automatic tool choice and model consumption remain unverified.";
                    else if(!enable&&"missing".equals(data.get("state").getAsString()))outcome="ATOF retrieval guidance removed. Start a new Copilot session. MCP registration and global ON/OFF are unchanged.";
                }finally{if(proc.isAlive())proc.destroyForcibly();}
            }catch(Exception ignored){}
            String result=outcome;
            ApplicationManager.getApplication().invokeLater(()->{if(!project.isDisposed()){refresh.run();JOptionPane.showMessageDialog(parent,result);}});
        });
    }
    static java.net.URI dashboard(){return new LocalTransport(origin()).dashboard().resolve("/universal");}
    static boolean copilotDetected(){
        return com.intellij.ide.plugins.PluginManagerCore.getPlugin(com.intellij.openapi.extensions.PluginId.getId("com.github.copilot"))!=null;
    }
    private static ArrayList<String> runtimeCommand(ManagedRuntime.Install install,String subcommand){
        ArrayList<String> cmd=new ArrayList<>();cmd.add(install.python().toString());
        if(install.packaged())cmd.add(subcommand);
        else{cmd.add("-I");cmd.add("-m");cmd.add(subcommand.equals("guidance")?"atof.intellij_guidance":"atof.universal_onboard");}
        return cmd;
    }
    private static com.google.gson.JsonObject query(ManagedRuntime.Install install,Path root,String mode,File config,boolean remove) throws Exception{
        ArrayList<String> cmd=runtimeCommand(install,"onboard");
        cmd.addAll(java.util.List.of("--ide","intellij","--workspace",root.toString(),"--port",Integer.toString(install.port())));
        if(!remove)cmd.add(mode);
        if(config!=null){cmd.add("--config");cmd.add(config.getAbsolutePath());}
        if(remove)cmd.add("--remove");
        Process p=new ProcessBuilder(cmd).directory(new File(System.getProperty("user.home"))).redirectErrorStream(true).start();
        try{
            if(!p.waitFor(20,TimeUnit.SECONDS))throw new IllegalStateException();
            byte[] bytes=p.getInputStream().readNBytes(16385);
            if(p.exitValue()!=0||bytes.length>16384)throw new IllegalStateException();
            return JsonParser.parseString(new String(bytes,StandardCharsets.UTF_8)).getAsJsonObject();
        }finally{if(p.isAlive())p.destroyForcibly();}
    }
    static void connect(Project project,JComponent parent,Runnable refresh){
        if(!copilotDetected()){JOptionPane.showMessageDialog(parent,"GitHub Copilot plugin not detected. Install and sign in normally first.");return;}
        if(project.isDisposed()||!TrustedProjects.isTrusted(project)||project.getBasePath()==null)return;
        ManagedRuntime.Install managed;
        try{managed=ManagedRuntime.discover();}catch(Exception e){JOptionPane.showMessageDialog(parent,"Repair the managed runtime.");return;}
        if(managed==null){JOptionPane.showMessageDialog(parent,"Install or repair the ATOF Team Edition Windows runtime first. IntelliJ will discover it automatically; no system Python is used.");return;}
        Path root=Path.of(project.getBasePath()).toAbsolutePath().normalize();
        ApplicationManager.getApplication().executeOnPooledThread(()->{
            File config=rememberedConfig(project);
            try{
                ManagedRuntime.ensure(false);
                if(config==null){
                    var discovery=query(managed,root,"--discover",null,false);
                    if("found".equals(discovery.get("state").getAsString()))config=new File(discovery.get("config").getAsString());
                }
                if(config!=null){
                    final File recoveredConfig=config;
                    var existing=query(managed,root,"--inspect",config,false);
                    String state=existing.get("state").getAsString();
                    if("registered".equals(state)){
                        String id=existing.get("client_id").getAsString();
                        ApplicationManager.getApplication().invokeLater(()->{
                            if(project.isDisposed())return;
                            PropertiesComponent.getInstance(project).setValue("atof.universal.client",id);
                            PropertiesComponent.getInstance(project).setValue("atof.universal.config",recoveredConfig.getAbsolutePath());
                            refresh.run();
                            JOptionPane.showMessageDialog(parent,"ATOF already registered. Approve/start its MCP server in Copilot if needed.");
                        });return;
                    }
                    if(!"not_configured".equals(state)){
                        ApplicationManager.getApplication().invokeLater(()->JOptionPane.showMessageDialog(parent,"Existing ATOF entry is invalid or belongs to another project. Review and revoke/remove it before connecting."));
                        return;
                    }
                }
                File found=config;
                ApplicationManager.getApplication().invokeLater(()->{if(!project.isDisposed())wizard(project,parent,refresh,found);});
            }catch(Exception e){
                ApplicationManager.getApplication().invokeLater(()->JOptionPane.showMessageDialog(parent,"ATOF discovery unavailable. Check the managed runtime and Copilot configuration."));
            }
        });
    }
    static String restore(Project project){
        // Called only on a background thread; no config or permission changes.
        if(project.isDisposed()||!TrustedProjects.isTrusted(project)||!copilotDetected()||project.getBasePath()==null)return null;
        try{
            var m=ManagedRuntime.discover();if(m==null||!m.autostart())return null;
            ManagedRuntime.ensure(false);
            Path root=Path.of(project.getBasePath()).toAbsolutePath().normalize();
            File config=rememberedConfig(project);
            if(config==null){
                var d=query(m,root,"--discover",null,false);
                if(!"found".equals(d.get("state").getAsString()))return null;
                config=new File(d.get("config").getAsString());
            }
            var r=query(m,root,"--inspect",config,false);
            if(!"registered".equals(r.get("state").getAsString()))return null;
            PropertiesComponent.getInstance(project).setValue("atof.universal.config",config.getAbsolutePath());
            return r.get("client_id").getAsString();
        }catch(Exception e){return null;}
    }
    static void disconnect(Project project,JComponent parent,Runnable refresh){
        if(project.isDisposed()||!TrustedProjects.isTrusted(project)||project.getBasePath()==null)return;
        ManagedRuntime.Install install;
        try{install=ManagedRuntime.discover();if(install==null)throw new IllegalStateException();}
        catch(Exception e){JOptionPane.showMessageDialog(parent,"Install or repair the ATOF runtime before disconnecting; settings were not changed.");return;}
        Path root=Path.of(project.getBasePath()).toAbsolutePath().normalize();
        ApplicationManager.getApplication().executeOnPooledThread(()->{
            try{
                ManagedRuntime.ensure(false);
                File config=rememberedConfig(project);
                if(config==null){var result=query(install,root,"--discover",null,false);if("found".equals(result.get("state").getAsString()))config=new File(result.get("config").getAsString());}
                if(config==null)throw new IllegalStateException();
                File selected=config;
                ApplicationManager.getApplication().invokeLater(()->{
                    if(project.isDisposed())return;
                    String prompt="Remove only the exact ATOF MCP entry from this personal Copilot configuration?\n"+selected.getAbsolutePath()+"\nOther servers and settings will be preserved.";
                    if(JOptionPane.showConfirmDialog(parent,prompt,"Disconnect ATOF",JOptionPane.OK_CANCEL_OPTION)!=JOptionPane.OK_OPTION)return;
                    ApplicationManager.getApplication().executeOnPooledThread(()->{
                        boolean removed=false;
                        try{var result=query(install,root,"",selected,true);removed=result.has("removed")&&result.get("removed").getAsBoolean();}catch(Exception ignored){}
                        boolean done=removed;
                        ApplicationManager.getApplication().invokeLater(()->{
                            if(project.isDisposed())return;
                            if(done){PropertiesComponent.getInstance(project).unsetValue("atof.universal.client");PropertiesComponent.getInstance(project).unsetValue("atof.universal.config");JOptionPane.showMessageDialog(parent,"ATOF integration removed. The shared runtime, policy and reports were retained.");}
                            else JOptionPane.showMessageDialog(parent,"The ATOF entry could not be safely removed. No unrelated Copilot settings were changed.");
                            refresh.run();
                        });
                    });
                });
            }catch(Exception ignored){ApplicationManager.getApplication().invokeLater(()->{if(!project.isDisposed())JOptionPane.showMessageDialog(parent,"No exact ATOF registration was found. No Copilot settings were changed.");});}
        });
    }
    private static void wizard(Project project,JComponent parent,Runnable refresh,File discovered){
        if(project.isDisposed()||!TrustedProjects.isTrusted(project)||project.getBasePath()==null){
            JOptionPane.showMessageDialog(parent,"Open a trusted local project first.");return;
        }
        Path root=Path.of(project.getBasePath()).toAbsolutePath().normalize();
        final int number;
        ManagedRuntime.Install installed;
        try{installed=ManagedRuntime.discover();}catch(Exception e){JOptionPane.showMessageDialog(parent,"Repair the managed runtime.");return;}
        if(installed==null){JOptionPane.showMessageDialog(parent,"Install or repair the ATOF Team Edition runtime first.");return;}
        number=installed.port();
        final File config;
        if(discovered!=null)config=discovered;
        else{
            JOptionPane.showMessageDialog(parent,"No unique personal Copilot configuration detected. Open Copilot Chat > Agent mode > Configure MCP server > Add MCP Tools, then save and close the editor.");
            JFileChooser configChooser=new JFileChooser(new File(System.getProperty("user.home")));
            configChooser.setDialogTitle("Select the existing personal Copilot mcp.json");
            if(configChooser.showOpenDialog(parent)!=JFileChooser.APPROVE_OPTION)return;
            config=configChooser.getSelectedFile();
        }
        if(!config.isFile()||!config.getName().equals("mcp.json")){
            JOptionPane.showMessageDialog(parent,"Select Copilot's existing personal mcp.json.");return;
        }
        JFileChooser files=new JFileChooser(root.toFile());
        files.setDialogTitle("Approve project files for ATOF retrieval");files.setMultiSelectionEnabled(true);
        if(files.showOpenDialog(parent)!=JFileChooser.APPROVE_OPTION)return;
        ArrayList<String> approved=new ArrayList<>();
        for(File file:files.getSelectedFiles()){
            Path p=file.toPath().toAbsolutePath().normalize();
            if(!p.startsWith(root)||p.equals(root)||!Files.isRegularFile(p)){
                JOptionPane.showMessageDialog(parent,"Choose files within this project.");return;
            }
            approved.add(root.relativize(p).toString().replace('\\','/'));
        }
        if(approved.isEmpty()||approved.size()>256){JOptionPane.showMessageDialog(parent,"Approve 1–256 files.");return;}
        String consent="Register the selected project files for local ATOF on port "+number+"?\n"+config.getAbsolutePath()+
                "\nApproved files:\n"+String.join("\n",approved)+
                "\nThis personal Copilot server is bound to the selected project; other sessions using the same profile can invoke it. Disable it outside this project. Existing ATOF entries will not be overwritten.";
        JTextArea area=new JTextArea(consent,12,60);area.setEditable(false);area.setLineWrap(true);
        if(JOptionPane.showConfirmDialog(parent,new JScrollPane(area),"Connect Copilot",JOptionPane.OK_CANCEL_OPTION)!=JOptionPane.OK_OPTION)return;
        if(project.isDisposed()||!TrustedProjects.isTrusted(project))return;
        ArrayList<String> cmd=runtimeCommand(installed,"onboard");
        cmd.addAll(java.util.List.of("--ide","intellij","--workspace",root.toString(),"--port",Integer.toString(number),"--config",config.getAbsolutePath(),"--confirm"));
        for(String file:approved){cmd.add("--allow");cmd.add(file);}
        ApplicationManager.getApplication().executeOnPooledThread(()->{
            boolean ok=false;String clientId=null;Process process=null;
            try{
                ManagedRuntime.ensure(false);
                process=new ProcessBuilder(cmd).directory(new File(System.getProperty("user.home"))).redirectErrorStream(true).start();
                if(!process.waitFor(30,TimeUnit.SECONDS)){process.destroyForcibly();throw new IllegalStateException();}
                byte[] bytes=process.getInputStream().readNBytes(65537);
                if(process.exitValue()!=0||bytes.length>65536)throw new IllegalStateException();
                var data=JsonParser.parseString(new String(bytes,StandardCharsets.UTF_8)).getAsJsonObject();
                clientId=data.get("client_id").getAsString();
                ok=data.get("configured").getAsBoolean()&&"intellij".equals(data.get("ide").getAsString())&&clientId.matches("intellij-[0-9a-f]{16}");
            }catch(Exception ignored){}finally{if(process!=null&&process.isAlive())process.destroyForcibly();}
            boolean success=ok;String id=clientId;
            ApplicationManager.getApplication().invokeLater(()->{
                if(project.isDisposed())return;
                if(success){
                    PropertiesComponent.getInstance(project).setValue("atof.universal.client",id);
                    PropertiesComponent.getInstance(project).setValue("atof.universal.config",config.getAbsolutePath());
                    refresh.run();
                    JOptionPane.showMessageDialog(parent,"ATOF registered. Reload Copilot MCP and approve atof-universal in Agent mode. Live discovery is not yet verified.");
                    guidance(project,parent,refresh,true);
                }else JOptionPane.showMessageDialog(parent,"ATOF setup failed. Check backend port, personal JSON and existing ATOF entries. No credentials are logged.");
            });
        });
    }
}
