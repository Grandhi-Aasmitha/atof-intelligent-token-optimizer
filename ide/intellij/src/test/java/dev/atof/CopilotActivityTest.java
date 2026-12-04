package dev.atof;
import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class CopilotActivityTest {
    @Test void missingAndRegisteredAreNotLive(){
        assertEquals("Copilot: not registered / unavailable",CopilotActivity.connection(null));
        var data=JsonParser.parseString("{\"registered\":true,\"initialize_observed\":false,\"tools_list_observed\":false}").getAsJsonObject();
        assertTrue(CopilotActivity.connection(data).contains("awaiting"));
        assertTrue(CopilotActivity.outcome(data).contains("No retrieval"));
        data.addProperty("initialize_observed",true);
        assertTrue(CopilotActivity.connection(data).contains("initialization observed"));
        data.addProperty("tools_list_observed",true);
        assertTrue(CopilotActivity.connection(data).contains("tool discovery observed"));
    }
    @Test void skippedDoesNotHideCandidate(){
        var data=JsonParser.parseString("{\"registered\":true,\"latest_outcome\":{\"event\":\"skipped\",\"reason\":\"disabled_or_unavailable\"},\"latest_candidate\":{\"before_estimate\":150,\"after_estimate\":50,\"features\":[\"coding.error_context\"]}}").getAsJsonObject();
        assertTrue(CopilotActivity.outcome(data).contains("skipped"));
        assertEquals("Last candidate: 150 → 50 (100 estimated saved)",CopilotActivity.candidate(data));
        assertEquals("Features: coding.error_context",CopilotActivity.features(data));
    }
}
