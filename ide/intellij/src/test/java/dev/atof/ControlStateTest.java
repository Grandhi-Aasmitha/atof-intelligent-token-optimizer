package dev.atof;

import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

final class ControlStateTest {
    private static ControlState state(String json){return ControlState.from(JsonParser.parseString(json).getAsJsonObject());}
    @Test void strictPolicy(){
        assertEquals("ON",state("{\"available\":true,\"settings\":{\"enabled\":true}}").label());
        assertEquals("OFF",state("{\"available\":true,\"settings\":{\"enabled\":false}}").label());
        assertEquals("UNAVAILABLE",state("{\"available\":true,\"settings\":{\"enabled\":\"false\"}}").label());
        assertEquals("UNAVAILABLE",state("{\"available\":false,\"settings\":{\"enabled\":true}}").label());
        assertEquals("UNAVAILABLE",ControlState.from(null).label());
    }
    @Test void enterprisePolicyLocksToggle(){
        var c=state("{\"available\":true,\"settings\":{\"enabled\":false},\"enterprise_policy\":{\"managed\":true,\"enabled\":false}}");
        assertEquals("BLOCKED",c.label());assertTrue(c.locked());
    }
}
