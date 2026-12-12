package dev.atof;
import java.nio.file.Path;
import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;
class AgentSetupTest {
    @Test void pythonAndFrozenManagedRuntimeCommands() {
        Path python=Path.of("runtime/venv/Scripts/python.exe");
        var managed=new ManagedRuntime.Install(python,8080,"a".repeat(32),true,false,"HEALTHY");
        assertEquals(List.of(python.toString(),"-I","-m","atof.agent_onboard"),AgentSetup.commandPrefix(managed));
        Path frozen=Path.of("runtime/ATOF-Runtime.exe");
        var packaged=new ManagedRuntime.Install(frozen,8080,"a".repeat(32),true,true,"HEALTHY");
        assertEquals(List.of(frozen.toString(),"agent-onboard"),AgentSetup.commandPrefix(packaged));
    }
}
