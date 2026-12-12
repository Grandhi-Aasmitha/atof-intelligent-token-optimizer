package dev.atof;

import com.google.gson.JsonParser;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ManagedRuntimeTest {
    private static ManagedRuntime.Install install(){return new ManagedRuntime.Install(Path.of("C:/ATOF/runtime/ATOF-Runtime.exe"),8187,"a".repeat(32),true,true,"REGISTERED");}
    @Test void compatibleReleaseLineAndIdentityAreRequired(){
        assertTrue(ManagedRuntime.compatibleVersion("0.18.0"));
        assertTrue(ManagedRuntime.compatibleVersion("0.18.7"));
        assertFalse(ManagedRuntime.compatibleVersion("0.19.0"));
        assertFalse(ManagedRuntime.compatibleVersion("1.18.0"));
        assertFalse(ManagedRuntime.compatibleVersion("unknown"));
        var status=JsonParser.parseString("{\"schema\":\"atof-local-runtime/1\",\"id\":\""+"a".repeat(32)+"\",\"port\":8187,\"version\":\"0.18.0\"}").getAsJsonObject();
        assertDoesNotThrow(()->ManagedRuntime.validateService(status,install()));
        status.addProperty("port",8080);
        assertThrows(IllegalStateException.class,()->ManagedRuntime.validateService(status,install()));
    }
    @Test void discoveryDistinguishesFreshIncompleteCorruptSuspendedAndIncompatible(@org.junit.jupiter.api.io.TempDir Path root) throws Exception{
        assertNull(ManagedRuntime.discoverAt(root,true));
        var config=root.resolve("runtime.json");String base="{\"schema\":\"atof-local-runtime/1\",\"id\":\""+"f".repeat(32)+"\",\"port\":8123,";
        java.nio.file.Files.writeString(config,base+"\"autostart\":true}");
        var incomplete=ManagedRuntime.discoverAt(root,true);assertEquals("INCOMPLETE",incomplete.state());assertEquals("f".repeat(32),incomplete.id());assertFalse(java.nio.file.Files.exists(incomplete.python()));
        java.nio.file.Files.writeString(config,"{broken");
        var corrupted=assertThrows(IllegalStateException.class,()->ManagedRuntime.discoverAt(root,true));assertTrue(corrupted.getMessage().contains("corrupted"));
        java.nio.file.Files.writeString(config,base+"\"autostart\":false}");java.nio.file.Files.writeString(root.resolve("ATOF-Runtime.exe"),"fixture");
        assertEquals("SUSPENDED",ManagedRuntime.discoverAt(root,true).state());
        java.nio.file.Files.writeString(root.resolve("runtime-distribution.json"),"{\"runtime_version\":\"0.19.0\"}");
        assertEquals("INCOMPATIBLE",ManagedRuntime.discoverAt(root,true).state());
    }
    @Test void duplicateMigrationReusesOnlyMatchingLegacyPython(@org.junit.jupiter.api.io.TempDir Path root) throws Exception{
        var current=root.resolve("current");var old=root.resolve("old");
        java.nio.file.Files.createDirectories(current);
        var python=old.resolve("venv/Scripts/python.exe");
        java.nio.file.Files.createDirectories(python.getParent());
        java.nio.file.Files.writeString(python,"fixture");
        String m="{\"schema\":\"atof-local-runtime/1\",\"id\":\""+"b".repeat(32)+"\",\"port\":8123,\"autostart\":true}";
        java.nio.file.Files.writeString(current.resolve("runtime.json"),m);
        java.nio.file.Files.writeString(old.resolve("runtime.json"),m);
        assertEquals(python,ManagedRuntime.discoverRoots(current,old,true).python());
        java.nio.file.Files.writeString(current.resolve("runtime.json"),m.replace("true","false"));
        assertEquals("INCOMPLETE",ManagedRuntime.discoverRoots(current,old,true).state());
        java.nio.file.Files.writeString(current.resolve("runtime.json"),m);
        java.nio.file.Files.writeString(current.resolve("python-runtime-approval.json"),"{}");
        assertEquals("INCOMPLETE",ManagedRuntime.discoverRoots(current,old,true).state());
    }
}
