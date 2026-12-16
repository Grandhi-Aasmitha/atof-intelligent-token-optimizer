package dev.atof;

import com.google.gson.JsonObject;

/** Strict effective control state; distinct from agent delivery readiness. */
record ControlState(String label, Boolean enabled, boolean locked, String reason) {
    private static boolean bool(JsonObject o,String key){
        return o!=null&&o.has(key)&&o.get(key).isJsonPrimitive()&&o.getAsJsonPrimitive(key).isBoolean();
    }
    static ControlState from(JsonObject o){
        if(!bool(o,"available")||!o.get("available").getAsBoolean()||!o.has("settings")||!o.get("settings").isJsonObject()||!bool(o.getAsJsonObject("settings"),"enabled"))
            return new ControlState("UNAVAILABLE",null,true,"Local control settings unavailable or invalid");
        JsonObject enterprise=o.has("enterprise_policy")&&o.get("enterprise_policy").isJsonObject()?o.getAsJsonObject("enterprise_policy"):null;
        if(bool(enterprise,"managed")&&enterprise.get("managed").getAsBoolean()&&(!bool(enterprise,"enabled")||!enterprise.get("enabled").getAsBoolean()))
            return new ControlState("BLOCKED",false,true,"Disabled by enterprise policy or unavailable lease");
        boolean enabled=o.getAsJsonObject("settings").get("enabled").getAsBoolean();
        return new ControlState(enabled?"ON":"OFF",enabled,false,enabled?"Local optimization enabled for supported paths":"Local optimization disabled");
    }
    static JsonObject change(AtofClient client,boolean requested) throws Exception{
        ControlState current=from(client.control());
        if(current.locked())throw new IllegalStateException(current.reason());
        ControlState written=from(client.enabled(requested));
        if(written.locked()||!Boolean.valueOf(requested).equals(written.enabled()))throw new IllegalStateException("Optimization change not confirmed: "+written.reason());
        JsonObject fresh=client.control();ControlState confirmed=from(fresh);
        if(confirmed.locked()||!Boolean.valueOf(requested).equals(confirmed.enabled()))throw new IllegalStateException("Optimization state changed before confirmation");
        return fresh;
    }
}
