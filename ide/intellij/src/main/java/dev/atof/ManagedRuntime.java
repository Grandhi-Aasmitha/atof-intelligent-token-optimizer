package dev.atof;

import com.google.gson.JsonParser;
import java.io.File;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.nio.file.attribute.BasicFileAttributes;

/** Fixed user installation, never an executable path supplied by a project. */
final class ManagedRuntime {
    record Install(Path python,int port,String id,boolean autostart,boolean packaged,String state){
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
        Path manifestPath=bundle.resolve("runtime-manifest.json");if(!Files.isRegularFile(manifestPath,LinkOption.NOFOLLOW_LINKS)||Files.isSymbolicLink(manifestPath))throw new IllegalStateException("Provisioning BLOCKED: bundled runtime manifest is missing or unsafe. Reinstall the approved IDE package.");if(Files.size(manifestPath)>65536)throw new IllegalStateException("Provisioning BLOCKED: bundled runtime manifest exceeds its size limit.");
        com.google.gson.JsonObject manifest;try{manifest=JsonParser.parseString(Files.readString(manifestPath)).getAsJsonObject();}catch(AccessDeniedException e){throw new IllegalStateException("Access to the bundled runtime manifest was denied. Check IDE package permissions.",e);}catch(Exception e){throw new IllegalStateException("Provisioning BLOCKED: bundled runtime manifest is corrupted. Reinstall the approved IDE package.",e);}
        if(!"APPROVED".equals(manifest.get("production_status").getAsString()))throw new IllegalStateException("Provisioning BLOCKED: runtime package is not organization-approved (production_status is BLOCKED). Ask IT to approve the signer.");
        if(!"atof-runtime-distribution/1".equals(manifest.get("schema").getAsString())||!"windows".equals(manifest.get("operating_system").getAsString())||!"x64".equals(manifest.get("architecture").getAsString())||!compatibleVersion(manifest.get("runtime_version").getAsString()))throw new IllegalStateException("Bundled runtime is incompatible with this Windows x64 IDE package");
        var files=manifest.getAsJsonObject("files");
        if(files.size()>1000||!files.has("ATOF-Runtime.exe"))throw new IllegalStateException("Runtime manifest omits executable or exceeds safe file limits");
        java.util.Set<String> actual=new java.util.HashSet<>();
        for(var entry:files.entrySet()){
            if(entry.getKey().contains("\\")||entry.getKey().contains(":")||entry.getKey().contains(".."))throw new IllegalStateException("Unsafe runtime bundle path: "+entry.getKey());
            Path file=bundle.resolve(entry.getKey()).normalize();if(!file.startsWith(bundle)||Files.isSymbolicLink(file)||!Files.isRegularFile(file,LinkOption.NOFOLLOW_LINKS)||!file.toRealPath().equals(file.toAbsolutePath()))throw new IllegalStateException("Unsafe or missing bundle file: "+entry.getKey());
            var meta=entry.getValue().getAsJsonObject();String digest=meta.get("sha256").getAsString();if(!digest.matches("[a-f0-9]{64}"))throw new IllegalStateException("Invalid runtime digest metadata: "+entry.getKey());byte[] bytes=Files.readAllBytes(file);if(bytes.length!=meta.get("size").getAsLong()||!HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes)).equals(digest))throw new IllegalStateException("Runtime checksum failed: "+entry.getKey());
            actual.add(entry.getKey().replace('\\','/'));
        }
        try(var walk=Files.walk(bundle)){var paths=walk.toList();if(paths.stream().anyMatch(Files::isSymbolicLink))throw new IllegalStateException("Linked runtime bundle entries are forbidden");var present=paths.stream().filter(Files::isRegularFile).map(p->bundle.relativize(p).toString().replace('\\','/')).filter(p->!p.equals("runtime-manifest.json")).collect(java.util.stream.Collectors.toSet());if(!present.equals(actual))throw new IllegalStateException("Runtime bundle file list differs from manifest");}
        String thumb=manifest.has("publisher_thumbprint")&&!manifest.get("publisher_thumbprint").isJsonNull()?manifest.get("publisher_thumbprint").getAsString().replaceAll("\\s","").toUpperCase():"";
        String script="$ErrorActionPreference='Stop'; $p=Get-ItemProperty -LiteralPath 'HKLM:\\Software\\Policies\\ATOF'; $s=Get-AuthenticodeSignature -LiteralPath $args[0]; $a=@($p.ApprovedRuntimePublisherThumbprints -split '[;, ]+' | ForEach-Object {$_.Trim().ToUpper()}); if($s.Status -ne 'Valid' -or -not $s.SignerCertificate -or $s.SignerCertificate.Thumbprint.ToUpper() -notin $a -or $s.SignerCertificate.Thumbprint.ToUpper() -ne $args[1]){exit 19}; 'approved'";
        Process check=new ProcessBuilder("powershell.exe","-NoProfile","-NonInteractive","-Command",script,bundle.resolve("ATOF-Runtime.exe").toString(),thumb).redirectErrorStream(true).start();if(!check.waitFor(20,TimeUnit.SECONDS)){check.destroyForcibly();throw new IllegalStateException("Runtime publisher verification timed out. No executable was launched; retry or contact IT.");}if(check.exitValue()!=0)throw new IllegalStateException("Provisioning BLOCKED: Windows did not confirm a valid Authenticode signature from the publisher approved in HKLM\\Software\\Policies\\ATOF\\ApprovedRuntimePublisherThumbprints. Contact IT; Windows security controls were left unchanged.");
    }
    static Install provision(Path bundle) throws Exception{
        verifyBundle(bundle);
        Path local=Path.of(System.getenv("LOCALAPPDATA"),"ATOF","runtime").toAbsolutePath().normalize();Files.createDirectories(local);
        Process p=new ProcessBuilder(bundle.resolve("ATOF-Runtime.exe").toString(),"provision","--bundle",bundle.toString()).redirectErrorStream(true).start();
        if(!p.waitFor(120,TimeUnit.SECONDS)||p.exitValue()!=0)throw new IllegalStateException("Runtime provisioning failed: "+new String(p.getInputStream().readNBytes(4096),StandardCharsets.UTF_8));
        Install installed=discover();
        return installed!=null&&installed.autostart()?ensure(false):installed;
    }
    static BasicFileAttributes attributesOrMissing(Path path) throws Exception{
        try{return Files.readAttributes(path,BasicFileAttributes.class,LinkOption.NOFOLLOW_LINKS);}
        catch(NoSuchFileException e){return null;}
        catch(AccessDeniedException e){throw new IllegalStateException("Access to the managed ATOF runtime was denied. Check folder permissions or contact IT.",e);}
    }
    static Install discoverAt(Path root,boolean windows){
        root=root.toAbsolutePath().normalize();Path config=root.resolve("runtime.json");
        try{
            BasicFileAttributes configAttrs=attributesOrMissing(config);if(configAttrs==null)return null;
            if(!configAttrs.isRegularFile()||Files.isSymbolicLink(config)||configAttrs.size()>4096)throw new IllegalStateException("ATOF runtime manifest is unsafe or corrupted. Contact IT for repair.");
            if(!root.toRealPath().equals(root))throw new IllegalStateException("ATOF runtime folder resolves through an unsafe path.");
            com.google.gson.JsonObject data;
            try{data=JsonParser.parseString(Files.readString(config)).getAsJsonObject();}catch(AccessDeniedException e){throw new IllegalStateException("Access to the ATOF runtime manifest was denied. Check folder permissions or contact IT.",e);}catch(Exception e){throw new IllegalStateException("ATOF runtime manifest is unreadable or corrupted. Contact IT for repair.",e);}
            if(!data.has("schema")||!data.has("id")||!data.has("port")||!data.has("autostart")||!data.get("schema").isJsonPrimitive()||!data.get("id").isJsonPrimitive()||!data.get("port").isJsonPrimitive()||!data.get("autostart").isJsonPrimitive()||!data.getAsJsonPrimitive("schema").isString()||!data.getAsJsonPrimitive("id").isString()||!data.getAsJsonPrimitive("port").isNumber()||!data.getAsJsonPrimitive("autostart").isBoolean())throw new IllegalStateException("ATOF runtime manifest uses an unsupported format. Contact IT for an approved repair.");
            String id=data.get("id").getAsString();int port=data.get("port").getAsBigDecimal().intValueExact();boolean autostart=data.getAsJsonPrimitive("autostart").getAsBoolean();
            if(!data.has("schema")||!"atof-local-runtime/1".equals(data.get("schema").getAsString())||!id.matches("[0-9a-f]{32}")||port<1||port>65535)throw new IllegalStateException("ATOF runtime manifest uses an unsupported format. Contact IT for an approved repair.");
            Path exe=root.resolve("ATOF-Runtime.exe");BasicFileAttributes exeAttrs=attributesOrMissing(exe);
            if(exeAttrs!=null&&(!exeAttrs.isRegularFile()||Files.isSymbolicLink(exe)))throw new IllegalStateException("ATOF runtime executable is linked or is not a regular file. Contact IT.");
            boolean packaged=exeAttrs!=null;Path python=packaged?exe:root.resolve(windows?"venv/Scripts/python.exe":"venv/bin/python");
            BasicFileAttributes pythonAttrs=packaged?exeAttrs:attributesOrMissing(python);
            if(pythonAttrs!=null&&(!pythonAttrs.isRegularFile()||Files.isSymbolicLink(python)))throw new IllegalStateException("ATOF runtime executable is linked or is not a regular file. Contact IT.");
            if(pythonAttrs!=null&&(!python.toRealPath().equals(python)||!python.startsWith(root)))throw new IllegalStateException("ATOF runtime executable resolves outside its installation folder.");
            Path versionFile=root.resolve("runtime-distribution.json");BasicFileAttributes versionAttrs=attributesOrMissing(versionFile);String state=autostart?"REGISTERED":"SUSPENDED";
            if(versionAttrs!=null){if(!versionAttrs.isRegularFile()||Files.isSymbolicLink(versionFile)||versionAttrs.size()>4096)throw new IllegalStateException("Installed ATOF version record is unsafe or corrupted.");try{var version=JsonParser.parseString(Files.readString(versionFile)).getAsJsonObject().get("runtime_version").getAsString();if(!compatibleVersion(version))state="INCOMPATIBLE";}catch(AccessDeniedException e){throw new IllegalStateException("Access to installed ATOF version record was denied.",e);}catch(Exception e){throw new IllegalStateException("Installed ATOF version record is corrupted. Contact IT.",e);}}
            if(pythonAttrs==null)return new Install(python,port,id,autostart,false,"INCOMPLETE");
            return new Install(python,port,id,autostart,packaged,state);
        }catch(AccessDeniedException e){throw new IllegalStateException("Access to the managed ATOF runtime was denied. Check folder permissions or contact IT.",e);}
        catch(IllegalStateException e){throw e;}
        catch(Exception e){throw new IllegalStateException("ATOF runtime discovery failed safely: "+e.getMessage(),e);}
    }
    static Install discover(){
        Path installed=System.getenv("LOCALAPPDATA")==null
            ?Path.of(System.getProperty("user.home"),".atof","runtime")
            :Path.of(System.getenv("LOCALAPPDATA"),"ATOF","runtime");
        Path legacy=Path.of(System.getProperty("user.home"),".atof","runtime");
        return discoverRoots(installed,legacy,System.getProperty("os.name").startsWith("Windows"));
    }
    static Install discoverRoots(Path installed,Path legacy,boolean windows){
        Install current=discoverAt(installed,windows);
        if(installed.toAbsolutePath().normalize().equals(legacy.toAbsolutePath().normalize()))return current;
        if(current==null)return discoverAt(legacy,windows);
        if(!"INCOMPLETE".equals(current.state()))return current;
        try{
            for(Path root:new Path[]{installed,legacy})
                for(String marker:new String[]{"runtime-distribution.json","python-runtime-approval.json"})
                    if(attributesOrMissing(root.resolve(marker))!=null)return current;
        }catch(Exception e){throw new IllegalStateException("Cannot safely verify runtime migration markers",e);}
        Install old=discoverAt(legacy,windows);
        if(old!=null&&!old.packaged()&&("REGISTERED".equals(old.state())||"SUSPENDED".equals(old.state()))
                &&old.id().equals(current.id())&&old.port()==current.port()&&old.autostart()==current.autostart())
            return old;
        return current;
    }
    private static Install healthy(Install m){return new Install(m.python(),m.port(),m.id(),m.autostart(),m.packaged(),"HEALTHY");}
    static synchronized Install ensure(boolean resume) throws Exception{
        Install m=discover();if(m==null)return null;
        if("INCOMPLETE".equals(m.state()))throw new IllegalStateException("ATOF runtime registration exists, but both managed executables are missing. Choose Start or Resume Runtime to repair from the approved bundled runtime.");
        if("INCOMPATIBLE".equals(m.state()))throw new IllegalStateException("Installed ATOF runtime is incompatible with this plugin. Use Check for Runtime Updates to install an approved matching runtime.");
        if(!m.autostart()&&!resume)throw new IllegalStateException("Runtime suspended");
        if(!resume&&lastId.equals(m.id())&&System.nanoTime()-lastSuccess<3_000_000_000L){
            try{
                validateService(com.google.gson.JsonParser.parseString(new LocalTransport(m.origin()).request("/v1/runtime/status","GET",null,Map.of())).getAsJsonObject(),m);
                return healthy(m);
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
                if(p.exitValue()!=0||bytes.length>16384){if(new String(bytes,StandardCharsets.UTF_8).contains("Use the installed managed runtime interpreter"))throw new IllegalStateException("Existing Python runtime needs the matching approved Core Windows maintenance update");throw new IllegalStateException("Runtime unavailable");}
                var result=JsonParser.parseString(new String(bytes,StandardCharsets.UTF_8)).getAsJsonObject();
                var config=result.getAsJsonObject("config");
                if(!result.get("running").getAsBoolean()||!m.id().equals(config.get("id").getAsString())||m.port()!=config.get("port").getAsInt())throw new IllegalStateException("Runtime not verified");
                validateService(JsonParser.parseString(new LocalTransport(m.origin()).request("/v1/runtime/status","GET",null,Map.of())).getAsJsonObject(),m);
                lastId=m.id();lastSuccess=System.nanoTime();return healthy(discover());
            }catch(Exception e){failure=e;if(attempt==0)Thread.sleep(350);}
            finally{if(p.isAlive())p.destroyForcibly();}
        }
        throw failure==null?new IllegalStateException("Runtime unavailable"):failure;
    }
}
