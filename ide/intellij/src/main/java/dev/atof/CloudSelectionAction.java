package dev.atof;

import com.intellij.openapi.actionSystem.*;
import com.intellij.openapi.editor.Editor;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;
import com.intellij.openapi.application.ApplicationManager;
import com.google.gson.*;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.nio.charset.StandardCharsets;
import org.jetbrains.annotations.NotNull;

/** Explicit cloud candidate only. Does not start a local runtime or submit to AI. */
public final class CloudSelectionAction extends AnAction {
    public static URI origin(String raw) {
        URI u=URI.create(raw);
        if(!"https".equals(u.getScheme())||u.getHost()==null||u.getRawUserInfo()!=null||
           u.getRawQuery()!=null||u.getRawFragment()!=null||
           !(u.getRawPath().isEmpty()||"/".equals(u.getRawPath())))
            throw new IllegalArgumentException("Approved HTTPS origin required");
        return URI.create("https://"+u.getRawAuthority());
    }
    @Override public @NotNull ActionUpdateThread getActionUpdateThread(){return ActionUpdateThread.BGT;}
    @Override public void update(@NotNull AnActionEvent e){
        Editor editor=e.getData(CommonDataKeys.EDITOR);
        e.getPresentation().setEnabledAndVisible(editor!=null&&editor.getSelectionModel().hasSelection());
    }
    @Override public void actionPerformed(@NotNull AnActionEvent e){
        Project project=e.getProject();Editor editor=e.getData(CommonDataKeys.EDITOR);
        if(project==null||editor==null)return;
        String text=editor.getSelectionModel().getSelectedText();if(text==null||text.isBlank())return;
        String raw=System.getenv("ATOF_CLOUD_URL"), credential=System.getenv("ATOF_CLOUD_API_TOKEN");
        URI url;
        try{url=origin(raw==null?"":raw);if(credential==null||!credential.matches("[A-Za-z0-9_-]{43}"))throw new IllegalArgumentException();}
        catch(Exception ex){Messages.showErrorDialog(project,"Configure approved ATOF_CLOUD_URL and private ATOF_CLOUD_API_TOKEN in the IDE process environment.","ATOF");return;}
        String task=Messages.showInputDialog(project,"Task for cloud candidate only","ATOF",null);
        if(task==null)return;
        try{Evidence.validate(task,text);}catch(IllegalArgumentException ex){Messages.showErrorDialog(project,"Invalid evidence","ATOF");return;}
        if(Messages.showYesNoDialog(project,"Send selected text and task to "+url+"? Only approved non-sensitive evidence. Not sent to AI.","ATOF cloud consent",null)!=Messages.YES)return;
        ApplicationManager.getApplication().executeOnPooledThread(()->{
            try{
                JsonObject body=new JsonObject();body.addProperty("task",task);body.addProperty("context",text);
                String slot=Evidence.slot(text);
                body.addProperty("context_type",java.util.Set.of("context","error_output","test_output","diff","tool_output").contains(slot)?slot:"context");
                body.addProperty("ide","intellij");body.addProperty("authorized",true);body.addProperty("optimization_enabled",true);
                byte[] bytes=body.toString().getBytes(StandardCharsets.UTF_8);
                if(bytes.length>262144)throw new IllegalArgumentException();
                HttpClient client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).followRedirects(HttpClient.Redirect.NEVER).build();
                HttpRequest req=HttpRequest.newBuilder(url.resolve("/v1/cloud/optimize")).timeout(Duration.ofSeconds(15))
                    .header("Authorization","Bearer "+credential).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofByteArray(bytes)).build();
                HttpResponse<java.io.InputStream> response=client.send(req,HttpResponse.BodyHandlers.ofInputStream());
                JsonObject r;
                try(var input=response.body()){
                    if(response.statusCode()!=200)throw new IllegalArgumentException();
                    byte[] data=input.readNBytes(1000001);if(data.length>1000000)throw new IllegalArgumentException();
                    r=JsonParser.parseString(new String(data,StandardCharsets.UTF_8)).getAsJsonObject();
                }
                if(r.get("measurement_level").getAsInt()!=1||r.get("provider_savings_verified").getAsBoolean()||!r.get("actual_provider_tokens_saved").isJsonNull())throw new IllegalArgumentException();
                String value=r.get("optimized_context").isJsonNull()?text:r.get("optimized_context").getAsString();
                String title="ATOF cloud candidate: "+r.get("original_estimated_tokens").getAsInt()+" → "+r.get("optimized_estimated_tokens").getAsInt()+" estimated tokens; not sent to AI";
                ApplicationManager.getApplication().invokeLater(()->{if(!project.isDisposed())AnswerView.show(project,value,title);});
            }catch(Exception ex){ApplicationManager.getApplication().invokeLater(()->{if(!project.isDisposed())Messages.showErrorDialog(project,"Cloud candidate unavailable; original editor content unchanged.","ATOF");});}
        });
    }
}
