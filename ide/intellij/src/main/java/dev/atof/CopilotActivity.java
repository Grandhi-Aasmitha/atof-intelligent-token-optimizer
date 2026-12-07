package dev.atof;

import com.google.gson.JsonObject;
import java.util.Locale;

/** Pure projection of retained per-client metadata. No claims of host consumption. */
final class CopilotActivity {
    private static JsonObject object(JsonObject value,String name){
        if(value==null||!value.has(name)||!value.get(name).isJsonObject())return null;
        return value.getAsJsonObject(name);
    }
    private static String string(JsonObject value,String name){
        return value!=null&&value.has(name)&&value.get(name).isJsonPrimitive()?value.get(name).getAsString():"";
    }
    private static boolean flag(JsonObject value,String name){return "true".equals(string(value,name));}
    static String connection(JsonObject data){
        if(!flag(data,"registered"))return "Copilot: not registered / unavailable";
        if(flag(data,"tools_list_observed"))return "Copilot: tool discovery observed";
        if(flag(data,"initialize_observed"))return "Copilot: initialization observed";
        return "Copilot: registered; awaiting approval / discovery";
    }
    static String outcome(JsonObject data){
        JsonObject last=object(data,"latest_outcome");
        return switch(string(last,"event")){
            case "candidate_returned" -> "adapter_output_emitted".equals(string(object(data,"latest_candidate"),"delivery_stage"))
                    ? "Latest retrieval: local output emitted; model use unverified" : "Latest retrieval: candidate returned";
            case "original_returned" -> "Latest retrieval: original retained";
            case "skipped" -> "Latest retrieval: skipped ("+string(last,"reason")+")";
            default -> "No retrieval observed for this client";
        };
    }
    static String candidate(JsonObject data){
        JsonObject c=object(data,"latest_candidate");
        if(c==null)return "Last reducing candidate: —";
        try{
            long before=c.get("before_estimate").getAsBigDecimal().longValueExact();
            long after=c.get("after_estimate").getAsBigDecimal().longValueExact();
            if(after<0||before<=after)return "Last reducing candidate: —";
            return String.format(Locale.US,"Last candidate: %,d → %,d (%,d estimated saved)",before,after,before-after);
        }catch(Exception e){return "Last reducing candidate: —";}
    }
    static String features(JsonObject data){
        JsonObject c=object(data,"latest_candidate");
        if(c==null||!c.has("features")||!c.get("features").isJsonArray())return "Features: —";
        var ids=new java.util.ArrayList<String>();
        for(var value:c.getAsJsonArray("features"))if(value.isJsonPrimitive()&&value.getAsString().matches("[a-zA-Z0-9_.-]{1,100}"))ids.add(value.getAsString());
        return "Features: "+(ids.isEmpty()?"—":String.join(", ",ids));
    }
}
