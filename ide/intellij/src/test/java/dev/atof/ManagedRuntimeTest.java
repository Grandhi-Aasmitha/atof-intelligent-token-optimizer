package dev.atof;

import com.google.gson.JsonParser;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ManagedRuntimeTest {
    private static ManagedRuntime.Install install(){return new ManagedRuntime.Install(Path.of("C:/ATOF/runtime/ATOF-Runtime.exe"),8187,"a".repeat(32),true,true);}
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
}
