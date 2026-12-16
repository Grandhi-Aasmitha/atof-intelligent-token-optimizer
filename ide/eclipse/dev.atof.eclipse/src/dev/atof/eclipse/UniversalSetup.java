package dev.atof.eclipse;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.eclipse.core.runtime.IProgressMonitor;
import org.eclipse.core.runtime.IStatus;
import org.eclipse.core.runtime.Status;
import org.eclipse.core.runtime.jobs.Job;
import org.eclipse.core.runtime.preferences.InstanceScope;
import org.eclipse.jface.dialogs.InputDialog;
import org.eclipse.jface.dialogs.MessageDialog;
import org.eclipse.jface.window.Window;
import org.eclipse.swt.SWT;
import org.eclipse.swt.layout.GridData;
import org.eclipse.swt.layout.GridLayout;
import org.eclipse.swt.widgets.*;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/** Public Eclipse settings workflow, never edits undocumented Copilot preferences. */
final class UniversalSetup {
    private static final String NODE="dev.atof.eclipse";
    static String origin(){return InstanceScope.INSTANCE.getNode(NODE).get("atof.origin",
            System.getProperty("atof.apiUrl","http://127.0.0.1:8080"));}
    static String id(){return InstanceScope.INSTANCE.getNode(NODE).get("atof.client","");}
    static AtofClient client(){return new AtofClient(new LocalTransport(origin()));}
    static JsonObject read(String route) throws Exception{
        return JsonParser.parseString(new LocalTransport(origin()).request(route,"GET",null,Map.of())).getAsJsonObject();
    }
    static void setup(Shell shell,Runnable refresh){
        if(shell.isDisposed())return;
        String previous=id();
        if(!previous.isEmpty()&&!MessageDialog.openQuestion(shell,"ATOF",
                "A registration already exists: "+previous+". Revoke it with the ATOF CLI and remove its old Copilot entry before creating a replacement. Continue with a new approved registration?"))return;
        String defaultPort="8080";
        try{defaultPort=Integer.toString(LocalTransport.validateOrigin(origin()).getPort());}catch(Exception ignored){}
        InputDialog port=new InputDialog(shell,"Connect Copilot","Local ATOF backend port",defaultPort,s->{
            try{int n=Integer.parseInt(s);return n>=1&&n<=65535?null:"Invalid port";}catch(Exception ex){return "Invalid port";}});
        if(port.open()!=Window.OK)return;
        int number=Integer.parseInt(port.getValue());
        DirectoryDialog folder=new DirectoryDialog(shell);
        folder.setText("Select one approved local project folder");String chosen=folder.open();if(chosen==null)return;
        Path root=Path.of(chosen).toAbsolutePath().normalize();
        FileDialog exe=new FileDialog(shell,SWT.OPEN);
        exe.setText("Select installed ATOF virtual environment Python executable");String python=exe.open();
        if(python==null)return;
        if(!Files.isRegularFile(Path.of(python))||!Path.of(python).getFileName().toString().matches("(?i)python(?:3(?:\\.\\d+)?)?(?:\\.exe)?")){
            MessageDialog.openError(shell,"ATOF","Select the installed ATOF Python executable.");return;
        }
        InputDialog evidence=new InputDialog(shell,"Approved project files",
                "Enter project-relative paths, separated by commas. Only these files can be read by ATOF.","application.log",
                v->v.isBlank()?"Approve at least one file":null);
        if(evidence.open()!=Window.OK)return;
        ArrayList<String> approved=new ArrayList<>();
        try{
            for(String item:evidence.getValue().split(",",-1)){
                String name=item.trim().replace('\\','/');Path rel=Path.of(name);
                Path file=root.resolve(rel).normalize();
                if(name.isEmpty()||rel.isAbsolute()||!file.startsWith(root)||!Files.isRegularFile(file))throw new IllegalArgumentException();
                approved.add(name);
            }
            if(approved.isEmpty()||approved.size()>256)throw new IllegalArgumentException();
        }catch(Exception ex){MessageDialog.openError(shell,"ATOF","Choose 1–256 existing relative files in the approved project.");return;}
        if(!MessageDialog.openQuestion(shell,"ATOF consent",
                "Register this local project for Copilot retrieval on port "+number+"?\n"+root+"\n"+String.join("\n",approved)+
                "\nOnly authorize data you may share with Copilot. Other sessions using this personal Copilot profile may invoke the same grant; disable the server outside this project."))return;
        var cmd=new ArrayList<>(List.of(python,"-I","-m","atof.universal_onboard","--ide","eclipse",
                "--workspace",root.toString(),"--port",Integer.toString(number),"--export-eclipse","--confirm"));
        for(String file:approved){cmd.add("--allow");cmd.add(file);}
        Display display=shell.getDisplay();
        Job job=new Job("ATOF: Register Eclipse Copilot"){
            @Override protected IStatus run(IProgressMonitor monitor){
                JsonObject result=null;Process process=null;
                try{
                    if(monitor.isCanceled())return Status.CANCEL_STATUS;
                    process=new ProcessBuilder(cmd).directory(new File(System.getProperty("user.home"))).redirectErrorStream(true).start();
                    if(!process.waitFor(30,TimeUnit.SECONDS)){process.destroyForcibly();throw new IllegalStateException();}
                    byte[] output=process.getInputStream().readNBytes(65537);
                    if(process.exitValue()!=0||output.length>65536)throw new IllegalStateException();
                    JsonObject response=JsonParser.parseString(new String(output,StandardCharsets.UTF_8)).getAsJsonObject();
                    if(!response.get("registered").getAsBoolean()||!"eclipse".equals(response.get("ide").getAsString())||
                            !response.get("client_id").getAsString().matches("eclipse-[0-9a-f]{16}")||
                            response.get("configured").getAsBoolean()||!response.get("configuration").isJsonObject())throw new IllegalStateException();
                    result=response;
                }catch(Exception ignored){}finally{if(process!=null&&process.isAlive())process.destroyForcibly();}
                JsonObject data=result;
                if(!display.isDisposed())display.asyncExec(()->{
                    if(shell.isDisposed())return;
                    if(data==null){MessageDialog.openError(shell,"ATOF","Registration failed. Check the universal backend, installed Python and approved files.");return;}
                    var prefs=InstanceScope.INSTANCE.getNode(NODE);
                    prefs.put("atof.origin","http://127.0.0.1:"+number);prefs.put("atof.client",data.get("client_id").getAsString());
                    try{prefs.flush();}catch(Exception ignored){}
                    refresh.run();
                    showConfiguration(shell,new GsonBuilder().setPrettyPrinting().create().toJson(data.get("configuration")));
                });
                return Status.OK_STATUS;
            }
        };job.setUser(true);job.schedule();
    }
    private static void showConfiguration(Shell parent,String configuration){
        Shell shell=new Shell(parent,SWT.DIALOG_TRIM|SWT.RESIZE);
        shell.setText("ATOF: Finish Copilot connection");shell.setLayout(new GridLayout(1,false));
        Label note=new Label(shell,SWT.WRAP);note.setLayoutData(new GridData(SWT.FILL,SWT.TOP,true,false));
        note.setText("Open GitHub Copilot → Edit preferences → MCP → Server Configurations. Merge only the atof-universal server below, preserve existing entries, save, and approve it. Registration is not discovery. No token is included.");
        Text text=new Text(shell,SWT.MULTI|SWT.BORDER|SWT.READ_ONLY|SWT.V_SCROLL|SWT.H_SCROLL);
        text.setLayoutData(new GridData(SWT.FILL,SWT.FILL,true,true));text.setText(configuration);
        Button copy=new Button(shell,SWT.PUSH);copy.setText("Copy configuration");copy.addListener(SWT.Selection,x->{text.selectAll();text.copy();});
        Button close=new Button(shell,SWT.PUSH);close.setText("Close");close.addListener(SWT.Selection,x->shell.dispose());
        shell.setSize(690,380);shell.open();
    }
    static String count(JsonObject o,String k){
        try{var x=o.get(k);if(x==null||x.isJsonNull()||!x.getAsJsonPrimitive().isNumber())return "—";return String.format(java.util.Locale.US,"%,d",x.getAsBigDecimal().longValueExact());}catch(Exception ex){return "—";}
    }
    static JsonObject object(JsonObject o,String k){return o!=null&&o.has(k)&&o.get(k).isJsonObject()?o.getAsJsonObject(k):new JsonObject();}
}
