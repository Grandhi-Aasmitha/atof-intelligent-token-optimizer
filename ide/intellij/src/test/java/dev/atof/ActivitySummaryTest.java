package dev.atof;

import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ActivitySummaryTest {
    @Test void onlyRecordedMetricsAreDisplayed(){
        var data=JsonParser.parseString("{\"latest_outcome\":{\"event\":\"candidate_returned\"},\"latest_candidate\":{\"before_estimate\":609,\"after_estimate\":28,\"saved_estimate\":581,\"reduction_pct\":95.4,\"timestamp\":\"2026-12-10T10:00:00Z\",\"delivery_stage\":\"mcp_result_prepared\"}}").getAsJsonObject();
        String summary=ActivitySummary.metrics(data);
        assertTrue(summary.contains("609"));assertTrue(summary.contains("28"));assertTrue(summary.contains("95.4%"));
        assertTrue(summary.contains("mcp_result_prepared"));assertTrue(summary.contains("backend candidate gate accepted"));
        assertFalse(summary.contains("provider savings verified"));
        assertTrue(ActivitySummary.metrics(null).contains("unavailable"));
    }
}
