package dev.atof;

import com.google.gson.JsonParser;
import java.io.File;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.security.MessageDigest;
import java.util.HexFormat;

/** Fixed user installation, never an executable path supplied by a project. */
final class ManagedRuntime {
    record Install(Path python,int port,String id,boolean autostart,boolean packaged){
        String origin(){return "http://127.0.0.1:"+port;}
    }
    private static String lastId="";
    private static long lastSuccess=0;
    private static final String PLUGIN_VERSION="0.18.0";
    static boolean compatibleVersion(String version){
        if(version==null)return false;
        String[] runtime=version.split("\\."),plugin=PLUGIN_VERSION.split("\\.");
        return runtime.length>=2&&runtime[0].equals(plugin[0])&&runtime[1].equals(plugin[1]);
    }
    static void validateService(com.google.gson.JsonObject status,Install install){
        try{
            if(!"atof-local-runtime/1".equals(status.get("schema").getAsString())||
               !install.id().equals(status.get("id").getAsString())||
               install.port()!=status.get("port").getAsInt()||
               !compatibleVersion(status.get("version").getAsString()))
                throw new IllegalStateException("Installed runtime identity, API or version is incompatible");
        }catch(RuntimeException e){throw new IllegalStateException("Installed runtime identity, API or version is incompatible");}
    }
    static Path bundledRuntime(){
        try{
            Path jar=Path.of(ManagedRuntime.class.getProtectionDomain().getCodeSource().getLocation().toURI()).toAbsolutePath();
            Path plugin=Files.isDirectory(jar)?jar:jar.getParent().getParent();
            return plugin.resolve("runtime/windows-x64").normalize();
        }catch(Exception e){throw new IllegalStateException("Cannot locate bundled ATOF runtime");}
    }
    static void verifyBundle(Path bundle) throws Exception{
        String arch=System.getProperty("os.arch").toLowerCase();
        if(!System.getProperty("os.name").toLowerCase().contains("windows")||!(arch.equals("amd64")||arch.equals("x86_64")))throw new IllegalStateException("Runtime provisioning requires Windows x64");
        var manifest=JsonParser.parseString(Files.readString(bundle.resolve("runtime-manifest.json"))).getAsJsonObject();
        if(!"atof-runtime-distribution/1".equals(manifest.get("schema").getAsString())||!"windows".equals(manifest.get("operating_system").getAsString())||!"x64".equals(manifest.get("architecture").getAsString())||!compatibleVersion(manifest.get("runtime_version").getAsString())||!"APPROVED".equals(manifest.get("production_status").getAsString()))throw new IllegalStateException("Bundled runtime is not approved or compatible");
        var files=manifest.getAsJsonObject("files");
        if(!files.has("ATOF-Runtime.exe"))throw new IllegalStateException("Runtime manifest omits executable");
        java.util.Set<String> actual=new java.util.HashSet<>();
        for(var entry:files.entrySet()){
            Path file=bundle.resolve(entry.getKey()).normalize();if(!file.startsWith(bundle)||Files.isSymbolicLink(file)||!Files.isRegularFile(file,LinkOption.NOFOLLOW_LINKS)||!file.toRealPath().equals(file.toAbsolutePath()))throw new IllegalStateException("Unsafe or missing bundle file: "+entry.getKey());
            byte[] bytes=Files.readAllBytes(file);var meta=entry.getValue().getAsJsonObject();if(bytes.length!=meta.get("size").getAsLong()||!HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes)).equals(meta.get("sha256").getAsString()))throw new IllegalStateException("Runtime checksum failed: "+entry.getKey());
            actual.add(entry.getKey().replace('\\','/'));
        }
        try(var walk=Files.walk(bundle)){var present=walk.filter(Files::isRegularFile).map(p->bundle.relativize(p).toString().replace('\\','/')).filter(p->!p.equals("runtime-manifest.json")).collect(java.util.stream.Collectors.toSet());if(!present.equals(actual))throw new IllegalStateException("Runtime bundle file list differs from manifest");}
        String thumb=manifest.has("publisher_thumbprint")&&!manifest.get("publisher_thumbprint").isJsonNull()?manifest.get("publisher_thumbprint").getAsString().replaceAll("\\s","").toUpperCase():"";
        String script="$ErrorActionPreference='Stop'; $p=Get-ItemProperty -LiteralPath 'HKLM:\\Software\\Policies\\ATOF'; $s=Get-AuthenticodeSignature -LiteralPath $args[0]; $a=@($p.ApprovedRuntimePublisherThumbprints -split '[;, ]+' | ForEach-Object {$_.Trim().ToUpper()}); if($s.Status -ne 'Valid' -or -not $s.SignerCertificate -or $s.SignerCertificate.Thumbprint.ToUpper() -notin $a -or $s.SignerCertificate.Thumbprint.ToUpper() -ne $args[1]){exit 19}; 'approved'";
        Process check=new ProcessBuilder("powershell.exe","-NoProfile","-NonInteractive","-Command",script,bundle.resolve("ATOF-Runtime.exe").toString(),thumb).redirectErrorStream(true).start();if(!check.waitFor(20,TimeUnit.SECONDS)||check.exitValue()!=0)throw new IllegalStateException("Runtime publisher is not approved by organization policy; contact IT");
    }
    static Install provision(Path bundle) throws Exception{
        verifyBundle(bundle);
        Path local=Path.of(System.getenv("LOCALAPPDATA"),"ATOF","runtime").toAbsolutePath().normalize();Files.createDirectories(local);
        Process p=new ProcessBuilder(bundle.resolve("ATOF-Runtime.exe").toString(),"provision","--bundle",bundle.toString()).redirectErrorStream(true).start();
        if(!p.waitFor(120,TimeUnit.SECONDS)||p.exitValue()!=0)throw new IllegalStateException("Runtime provisioning failed: "+new String(p.getInputStream().readNBytes(4096),StandardCharsets.UTF_8));
        Install installed=discover();
        return installed!=null&&installed.autostart()?ensure(false):installed;
    }
    static Install discover(){
        Path installed=System.getenv("LOCALAPPDATA")==null
            ?Path.of(System.getProperty("user.home"),".atof","runtime")
            :Path.of(System.getenv("LOCALAPPDATA"),"ATOF","runtime");
        Path legacy=Path.of(System.getProperty("user.home"),".atof","runtime");
        Path root=installed.toAbsolutePath().normalize();
        Path config=root.resolve("runtime.json");
        if(!Files.exists(config)&&Files.exists(legacy.resolve("runtime.json").toAbsolutePath())){root=legacy.toAbsolutePath().normalize();config=root.resolve("runtime.json");}
        if(!Files.exists(config,LinkOption.NOFOLLOW_LINKS))return null;
        try{
            if(!Files.isRegularFile(config,LinkOption.NOFOLLOW_LINKS)||Files.size(config)>4096||!root.toRealPath().equals(root))
                throw new IllegalStateException();
            var data=JsonParser.parseString(Files.readString(config)).getAsJsonObject();
            String id=data.get("id").getAsString();
            int port=data.get("port").getAsBigDecimal().intValueExact();
            if(!"atof-local-runtime/1".equals(data.get("schema").getAsString())||!id.matches("[0-9a-f]{32}")||port<1||port>65535||!data.getAsJsonPrimitive("autostart").isBoolean())throw new IllegalStateException();
            Path packaged=root.resolve("ATOF-Runtime.exe");
            boolean isPackaged=Files.isRegularFile(packaged,LinkOption.NOFOLLOW_LINKS);
            Path python=isPackaged?packaged:root.resolve(System.getProperty("os.name").startsWith("Windows")?"venv/Scripts/python.exe":"venv/bin/python");
            if(!Files.isRegularFile(python,LinkOption.NOFOLLOW_LINKS)||!python.toRealPath().equals(python)||!python.startsWith(root))throw new IllegalStateException();
            return new Install(python,port,id,data.get("autostart").getAsBoolean(),isPackaged);
        }catch(Exception e){throw new IllegalStateException("Repair the managed ATOF runtime");}
    }
    static synchronized Install ensure(boolean resume) throws Exception{
        Install m=discover();if(m==null)return null;
        if(!m.autostart()&&!resume)throw new IllegalStateException("Runtime suspended");
        if(!resume&&lastId.equals(m.id())&&System.nanoTime()-lastSuccess<3_000_000_000L){
            try{
                validateService(com.google.gson.JsonParser.parseString(new LocalTransport(m.origin()).request("/v1/runtime/status","GET",null,Map.of())).getAsJsonObject(),m);
                return m;
            }catch(Exception ignored){lastId="";}
        }
        var command=new java.util.ArrayList<String>();
        command.add(m.python().toString());
        if(!m.packaged()){command.add("-I");command.add("-m");command.add("atof.runtime");}
        command.add(resume?"start":"ensure");
        Exception failure=null;
        for(int attempt=0;attempt<2;attempt++){
            Process p=new ProcessBuilder(command).directory(new File(System.getProperty("user.home")))
                    .redirectErrorStream(true).start();
            try{
                if(!p.waitFor(50,TimeUnit.SECONDS))throw new IllegalStateException("Runtime startup timed out");
                byte[] bytes=p.getInputStream().readNBytes(16385);
                if(p.exitValue()!=0||bytes.length>16384)throw new IllegalStateException("Runtime unavailable");
                var result=JsonParser.parseString(new String(bytes,StandardCharsets.UTF_8)).getAsJsonObject();
                var config=result.getAsJsonObject("config");
                if(!result.get("running").getAsBoolean()||!m.id().equals(config.get("id").getAsString())||m.port()!=config.get("port").getAsInt())throw new IllegalStateException("Runtime not verified");
                validateService(JsonParser.parseString(new LocalTransport(m.origin()).request("/v1/runtime/status","GET",null,Map.of())).getAsJsonObject(),m);
                lastId=m.id();lastSuccess=System.nanoTime();return discover();
            }catch(Exception e){failure=e;if(attempt==0)Thread.sleep(350);}
            finally{if(p.isAlive())p.destroyForcibly();}
        }
        throw failure==null?new IllegalStateException("Runtime unavailable"):failure;
    }
}
