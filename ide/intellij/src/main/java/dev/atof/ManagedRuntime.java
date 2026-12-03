package dev.atof;

import com.google.gson.JsonParser;
import java.io.File;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;

/** Fixed user installation, never an executable path supplied by a project. */
final class ManagedRuntime {
    record Install(Path python,int port,String id,boolean autostart){
        String origin(){return "http://127.0.0.1:"+port;}
    }
    private static String lastId="";
    private static long lastSuccess=0;
    static Install discover(){
        Path root=Path.of(System.getProperty("user.home"),".atof","runtime").toAbsolutePath().normalize();
        Path config=root.resolve("runtime.json");
        if(!Files.exists(config,LinkOption.NOFOLLOW_LINKS))return null;
        try{
            if(!Files.isRegularFile(config,LinkOption.NOFOLLOW_LINKS)||Files.size(config)>4096||!root.toRealPath().equals(root))
                throw new IllegalStateException();
            var data=JsonParser.parseString(Files.readString(config)).getAsJsonObject();
            String id=data.get("id").getAsString();
            int port=data.get("port").getAsBigDecimal().intValueExact();
            if(!"atof-local-runtime/1".equals(data.get("schema").getAsString())||!id.matches("[0-9a-f]{32}")||port<1||port>65535||!data.getAsJsonPrimitive("autostart").isBoolean())throw new IllegalStateException();
            Path python=root.resolve(System.getProperty("os.name").startsWith("Windows")?"venv/Scripts/python.exe":"venv/bin/python");
            if(!Files.isRegularFile(python))throw new IllegalStateException();
            return new Install(python,port,id,data.get("autostart").getAsBoolean());
        }catch(Exception e){throw new IllegalStateException("Repair the managed ATOF runtime");}
    }
    static synchronized Install ensure(boolean resume) throws Exception{
        Install m=discover();if(m==null)return null;
        if(!m.autostart()&&!resume)throw new IllegalStateException("Runtime suspended");
        if(!resume&&lastId.equals(m.id())&&System.nanoTime()-lastSuccess<3_000_000_000L)return m;
        Process p=new ProcessBuilder(m.python().toString(),"-I","-m","atof.runtime",resume?"start":"ensure")
                .directory(new File(System.getProperty("user.home"))).redirectErrorStream(true).start();
        try{
            if(!p.waitFor(50,TimeUnit.SECONDS))throw new IllegalStateException("Runtime startup timed out");
            byte[] bytes=p.getInputStream().readNBytes(16385);
            if(p.exitValue()!=0||bytes.length>16384)throw new IllegalStateException("Runtime unavailable");
            var result=JsonParser.parseString(new String(bytes,StandardCharsets.UTF_8)).getAsJsonObject();
            var config=result.getAsJsonObject("config");
            if(!result.get("running").getAsBoolean()||!m.id().equals(config.get("id").getAsString())||m.port()!=config.get("port").getAsInt())throw new IllegalStateException("Runtime not verified");
            lastId=m.id();lastSuccess=System.nanoTime();return discover();
        }finally{if(p.isAlive())p.destroyForcibly();}
    }
}
