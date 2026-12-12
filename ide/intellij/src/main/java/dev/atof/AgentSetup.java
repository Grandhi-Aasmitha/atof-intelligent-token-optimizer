package dev.atof;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.intellij.ide.impl.TrustedProjects;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.project.Project;
import javax.swing.*;
import java.awt.*;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.concurrent.TimeUnit;

/** Thin UI for the installed runtime's agent-specific MCP handlers. */
final class AgentSetup {
    private AgentSetup(){}
    static ArrayList<String> commandPrefix(ManagedRuntime.Install install){
        ArrayList<String> command=new ArrayList<>();command.add(install.python().toString());
        command.addAll(install.packaged()?java.util.List.of("agent-onboard"):java.util.List.of("-I","-m","atof.agent_onboard"));
        return command;
    }
    static void connect(Project project,JComponent parent,String surface,Runnable refresh){
        if(project.isDisposed()||!TrustedProjects.isTrusted(project)||project.getBasePath()==null){
            JOptionPane.showMessageDialog(parent,"Open a trusted local project before connecting an agent.");return;
        }
        ManagedRuntime.Install install;
        try{install=ManagedRuntime.discover();}catch(Exception e){JOptionPane.showMessageDialog(parent,"Repair the managed Team Edition runtime first.");return;}
        if(install==null){
            JOptionPane.showMessageDialog(parent,"Install the managed ATOF runtime before connecting Codex or Claude Code.");return;
        }
        Path root=Path.of(project.getBasePath()).toAbsolutePath().normalize();
        JFileChooser chooser=new JFileChooser(root.toFile());chooser.setDialogTitle("Choose project files ATOF may read for "+surface);
        chooser.setMultiSelectionEnabled(true);
        if(chooser.showOpenDialog(parent)!=JFileChooser.APPROVE_OPTION)return;
        ArrayList<String> files=new ArrayList<>();
        for(File selected:chooser.getSelectedFiles()){
            Path file=selected.toPath().toAbsolutePath().normalize();
            if(!file.startsWith(root)||file.equals(root)||!file.toFile().isFile()){
                JOptionPane.showMessageDialog(parent,"Select regular files inside this project.");return;
            }
            files.add(root.relativize(file).toString().replace('\\','/'));
        }
        if(files.isEmpty()||files.size()>256){JOptionPane.showMessageDialog(parent,"Approve between 1 and 256 project files.");return;}
        String consent="Register ATOF with "+surface+" for the selected local project?\n\nApproved files:\n"+String.join("\n",files)+
                "\n\nATOF uses a local MCP process and the shared runtime. The agent retains its existing login and permissions. Tool discovery and invocation will be reported only after observed.";
        JTextArea text=new JTextArea(consent,12,56);text.setEditable(false);text.setLineWrap(true);
        if(JOptionPane.showConfirmDialog(parent,new JScrollPane(text),"Connect "+surface,JOptionPane.OK_CANCEL_OPTION)!=JOptionPane.OK_OPTION)return;
        ApplicationManager.getApplication().executeOnPooledThread(()->{
            String message="Agent setup failed. Check that the selected agent is installed and its MCP command is available.";
            try{
                ManagedRuntime.ensure(false);
                ArrayList<String> command=commandPrefix(install);command.add("connect");
                command.addAll(java.util.List.of("--surface",surface,"--workspace",root.toString(),"--port",Integer.toString(install.port()),"--confirm"));
                for(String file:files)command.addAll(java.util.List.of("--allow",file));
                Process process=new ProcessBuilder(command).directory(new File(System.getProperty("user.home"))).redirectErrorStream(true).start();
                try{
                    if(!process.waitFor(30,TimeUnit.SECONDS))throw new IllegalStateException("Timed out");
                    byte[] output=process.getInputStream().readNBytes(16385);
                    if(process.exitValue()!=0||output.length>16384)throw new IllegalStateException("Registration failed");
                    JsonObject result=JsonParser.parseString(new String(output,StandardCharsets.UTF_8)).getAsJsonObject();
                    if(!result.get("registered").getAsBoolean()||!surface.equals(result.get("surface").getAsString()))throw new IllegalStateException("Registration was not verified");
                    message="Registered "+result.get("agent").getAsString()+" for this project. Tool discovery and invocation are not yet observed.";
                }finally{if(process.isAlive())process.destroyForcibly();}
            }catch(Exception ignored){}
            String result=message;
            ApplicationManager.getApplication().invokeLater(()->{if(!project.isDisposed()){refresh.run();JOptionPane.showMessageDialog(parent,result,"ATOF agent setup",JOptionPane.INFORMATION_MESSAGE);}});
        });
    }
    static void disconnect(Project project,JComponent parent,String surface,Runnable refresh){
        if(project.isDisposed()||!TrustedProjects.isTrusted(project)||project.getBasePath()==null)return;
        ManagedRuntime.Install install;
        try{install=ManagedRuntime.discover();if(install==null)throw new IllegalStateException();}
        catch(Exception e){JOptionPane.showMessageDialog(parent,"Install or repair the managed runtime before disconnecting.");return;}
        if(JOptionPane.showConfirmDialog(parent,"Remove only this ATOF "+surface+" MCP registration and revoke its workspace grant? Other MCP servers and authentication remain unchanged.","Disconnect "+surface,JOptionPane.OK_CANCEL_OPTION)!=JOptionPane.OK_OPTION)return;
        String root=Path.of(project.getBasePath()).toAbsolutePath().normalize().toString();
        ApplicationManager.getApplication().executeOnPooledThread(()->{
            String message="Disconnect failed. The local authorization was retained.";
            try{
                ManagedRuntime.ensure(false);
                ArrayList<String> command=commandPrefix(install);command.addAll(java.util.List.of("disconnect","--surface",surface,"--workspace",root));
                Process process=new ProcessBuilder(command)
                        .directory(new File(System.getProperty("user.home"))).redirectErrorStream(true).start();
                try{
                    if(!process.waitFor(25,TimeUnit.SECONDS))throw new IllegalStateException("Timed out");
                    byte[] output=process.getInputStream().readNBytes(16385);
                    if(process.exitValue()!=0||output.length>16384)throw new IllegalStateException("Removal failed");
                    JsonObject result=JsonParser.parseString(new String(output,StandardCharsets.UTF_8)).getAsJsonObject();
                    if(result.get("removed").getAsBoolean())message="Disconnected "+surface+". Other agents, MCP servers and local reports were preserved.";
                }finally{if(process.isAlive())process.destroyForcibly();}
            }catch(Exception ignored){}
            String result=message;
            ApplicationManager.getApplication().invokeLater(()->{if(!project.isDisposed()){refresh.run();JOptionPane.showMessageDialog(parent,result,"ATOF agent disconnect",JOptionPane.INFORMATION_MESSAGE);}});
        });
    }
}
