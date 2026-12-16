package dev.atof;

import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class AgentSummaryTest {
    @Test void registrationDoesNotClaimDiscoveryOrModelUse(){
        var status=JsonParser.parseString("{\"clients\":[{\"id\":\"codex_cli-1234567890123456\",\"agent\":\"codex\"}],\"activity\":[]}").getAsJsonObject();
        String text=AgentSummary.render(status);
        assertTrue(text.contains("codex: 1 registered; discovery not observed; invocation not observed"));
        assertTrue(text.contains("claude: not registered; host availability unknown"));
    }
    @Test void reportsObservedInvocationSeparately(){
        var status=JsonParser.parseString("{\"clients\":[{\"id\":\"codex_cli-1234567890123456\",\"agent\":\"codex\"}],\"activity\":[{\"client_id\":\"codex_cli-1234567890123456\",\"event\":\"tools_call\"}]}").getAsJsonObject();
        assertTrue(AgentSummary.render(status).contains("codex: 1 registered; discovery not observed; invocation observed"));
    }
}
