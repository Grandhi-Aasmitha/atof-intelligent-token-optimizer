package dev.atof;

import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ActivityNotificationsTest {
    @Test void seedAndNotifyOnlyFreshAcceptedCandidates(){
        var candidate=JsonParser.parseString("{\"latest_outcome\":{\"event\":\"candidate_returned\",\"request_id\":\"request_12345678\"},\"latest_candidate\":{\"before_estimate\":609,\"after_estimate\":28,\"saved_estimate\":581,\"reduction_pct\":95.4,\"features\":[\"coding.error_context\"]}}").getAsJsonObject();
        assertEquals("request_12345678",ActivityNotificationPolicy.freshRequest(candidate,""));
        assertEquals("request_12345678",ActivityNotificationPolicy.freshRequest(candidate,"previous_123456"));
        assertEquals("",ActivityNotificationPolicy.freshRequest(candidate,"request_12345678"));
        assertTrue(ActivityNotificationPolicy.describe(candidate).contains("Model consumption: unverified"));
        var skipped=JsonParser.parseString("{\"latest_outcome\":{\"event\":\"skipped\",\"request_id\":\"request_12345678\"}}").getAsJsonObject();
        assertEquals("",ActivityNotificationPolicy.freshRequest(skipped,""));
    }
}
